"""Bounded public market/news evidence. Headlines are untrusted data, never instructions."""
from __future__ import annotations
import copy
import html
import json
import math
import re
import threading
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from urllib.request import Request
from provider_http import public_urlopen

# Deliberately excludes the old major-coin universe. Listing and liquidity are
# checked live; membership here is neither a recommendation nor a market-cap claim.
MEME_ASSETS = ('PEPE','FLOKI','BONK','WIF','BOME','POPCAT','MOG','TURBO','NEIRO','PNUT','BRETT','MEW')
ALIASES = {a:(a.lower(),) for a in MEME_ASSETS}
ALIASES.update(WIF=('dogwifhat','$wif','wif token'), BOME=('book of meme','bome'),
               MOG=('mog coin','$mog','mog token'), TURBO=('turbo token','turbo coin','$turbo'),
               PNUT=('peanut the squirrel','pnut'), MEW=('cat in a dogs world','$mew','mew token'))
NEWS_FEEDS = (('CoinDesk','https://www.coindesk.com/arc/outboundfeeds/rss','coindesk.com'),
              ('Cointelegraph','https://cointelegraph.com/rss','cointelegraph.com'),
              ('Decrypt','https://decrypt.co/feed','decrypt.co'))
MARKET_URLS = {'BINANCE':'https://data-api.binance.vision/api/v3/ticker/24hr',
               'BYBIT':'https://api.bybit.com/v5/market/tickers?category=spot',
               'OKX':'https://www.okx.com/api/v5/market/tickers?instType=SPOT',
               'KUCOIN':'https://api.kucoin.com/api/v1/market/allTickers'}
NEWS_MAX_AGE = 72*3600

def fetch_public(url):
    # Only caller-owned constant endpoints are fetched, with no auth headers.
    request=Request(url,headers={'User-Agent':'ArashAI/12 public-feed-reader','Accept':'application/json,application/rss+xml,application/xml'})
    with public_urlopen(request,timeout=5) as response:
        body=response.read(4_000_001)
    if len(body)>4_000_000:raise ValueError('response_too_large')
    return body


def number(value):
    if isinstance(value,bool):return None
    try:
        n=float(value)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):return None


def safe_article_url(url,host):
    try:
        p=urlparse(url)
        return bool(p.scheme=='https' and not p.username and not p.password and p.port in (None,443)
                    and (p.hostname==host or p.hostname.endswith('.'+host)) and len(url)<=1000)
    except (ValueError,AttributeError):return False


def parse_news(raw,publisher,host,now):
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('unsafe_xml')
    root=ET.fromstring(raw);result=[]
    for item in root.findall('.//item')[:100]:
        title=html.unescape(re.sub('<[^>]*>','',item.findtext('title') or '')).strip()[:240]
        url=(item.findtext('link') or '').strip()
        try:stamp=parsedate_to_datetime(item.findtext('pubDate') or '').timestamp()
        except (ValueError,TypeError,OverflowError):continue
        if not title or not safe_article_url(url,host) or not 0<=now-stamp<=NEWS_MAX_AGE:continue
        result.append({'title':title,'url':url,'publisher':publisher,'published_at':stamp})
    return result


def market_rows(venue,data,now,*,all_assets=False):
    if venue=='BINANCE':rows=data if isinstance(data,list) else []
    elif venue=='BYBIT':rows=data.get('result',{}).get('list',[]) if data.get('retCode')==0 else []
    elif venue=='KUCOIN':
        if not isinstance(data,dict) or data.get('code')!='200000':return {}
        payload=data.get('data')
        if not isinstance(payload,dict) or not isinstance(payload.get('ticker'),list):return {}
        rows=payload['ticker']
    else:rows=data.get('data',[]) if data.get('code')=='0' else []
    result={}
    for item in rows:
        if not isinstance(item,dict):continue
        if venue=='KUCOIN' and not re.fullmatch(r'[A-Z0-9]{2,25}-USDT',str(item.get('symbol',''))):continue
        symbol=str(item.get('instId' if venue=='OKX' else 'symbol','')).replace('-','')
        if all_assets:
            if not re.fullmatch(r'[A-Z0-9]{2,25}USDT',symbol):continue
        elif symbol not in {asset+'USDT' for asset in MEME_ASSETS}:continue
        if venue=='BINANCE':
            last,bid,ask,volume,change,stamp=(number(item.get(k)) for k in ('lastPrice','bidPrice','askPrice','quoteVolume','priceChangePercent','closeTime'))
        elif venue=='BYBIT':
            last,bid,ask,volume,change=(number(item.get(k)) for k in ('lastPrice','bid1Price','ask1Price','turnover24h','price24hPcnt'))
            change=change*100 if change is not None else None;stamp=number(data.get('time'))
        elif venue=='KUCOIN':
            last,bid,ask,volume,change=(number(item.get(k)) for k in ('last','buy','sell','volValue','changeRate'))
            # KuCoin Spot volValue is quote-currency turnover; vol is base
            # quantity. Its changeRate is a fraction, not a percentage.
            change=change*100 if change is not None else None;stamp=number(payload.get('time'))
        else:
            last,bid,ask,volume,opening,stamp=(number(item.get(k)) for k in ('last','bidPx','askPx','volCcy24h','open24h','ts'))
            # OKX SPOT volCcy24h is quote-currency volume.
            change=(last/opening-1)*100 if last and opening and opening>0 else None
        if any(v is None for v in (last,bid,ask,volume,change,stamp)):continue
        if not 0<bid<=ask or last<=0 or volume<0 or not 0<=now-stamp/1000<=120:continue
        result[symbol]={'venue':venue,'price':last,'quote_volume_24h':volume,
                        'spread_bps':(ask-bid)/((ask+bid)/2)*10000,
                        'change_24h_percent':change,'source_time':stamp/1000,'received_at':now}
    return result


class RecommendationEvidence:
    def __init__(self,fetcher=fetch_public,clock=time.time):
        self.fetcher,self.clock=fetcher,clock;self.lock=threading.Lock();self.cached=None

    def prepare(self):
        with self.lock:
            now=self.clock()
            if self.cached and 0<=now-self.cached['checked_at']<60:return copy.deepcopy(self.cached)
            markets={};news=[];sources=[]
            for venue,url in MARKET_URLS.items():
                try:
                    data=json.loads(self.fetcher(url));markets[venue]=market_rows(venue,data,self.clock())
                    status='ok' if markets[venue] else 'empty'
                except Exception:status='unavailable'
                sources.append({'name':venue,'kind':'market','status':status})
            for publisher,url,host in NEWS_FEEDS:
                try:
                    items=parse_news(self.fetcher(url),publisher,host,self.clock());news.extend(items)
                    status='ok' if items else 'no_recent_items'
                except Exception:status='unavailable'
                sources.append({'name':publisher,'kind':'news','status':status})
            self.cached={'checked_at':self.clock(),'markets':markets,'news':news,'sources':sources}
            return copy.deepcopy(self.cached)

    def precheck(self,symbol,bundle):
        """Skip expensive ML when no supported venue has the required evidence.

        A pass is only permission to analyze; it never creates a trading plan.
        The selected analysis venue is checked again after the real engine runs.
        """
        asset=symbol.split(':')[-1].removesuffix('USDT')
        reasons=[]
        for venue,markets in bundle.get('markets',{}).items():
            market=markets.get(asset+'USDT')
            if not market:continue
            candidate={'asset':asset,'provider_key':venue,'state':'eligible',
                       'current_price':market['price'],'rank_score':100,'valid_until':self.clock()+120}
            checked=self.apply(candidate,bundle)
            if checked['state']=='eligible':return None
            reasons.append(checked['reason'])
        return reasons[0] if reasons else 'liquidity_unavailable'

    def apply(self,row,bundle):
        row=copy.deepcopy(row);now=self.clock();asset=row['asset']
        articles=[];seen=set()
        for article in sorted(bundle.get('news',[]),key=lambda x:x['published_at'],reverse=True):
            title=article['title'].casefold()
            if (0<=now-article['published_at']<=NEWS_MAX_AGE and article['url'] not in seen
                    and any(re.search(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',title) for alias in ALIASES.get(asset,()))):
                articles.append(article);seen.add(article['url'])
        row['news']={'status':'matched' if articles else 'not_found','articles':articles[:5],
                     'coverage':'bounded_publisher_headlines_72h','checked_at':bundle['checked_at']}
        market=bundle.get('markets',{}).get(row.get('provider_key'),{}).get(asset+'USDT')
        row['liquidity']=market
        row['external_ai']={'status':'not_requested','called':False}
        if row['state']!='eligible':return row
        def watch(reason):row.update(state='watch',reason=reason);return row
        if asset not in MEME_ASSETS:return watch('outside_meme_universe')
        if not market or not 0<=now-market['source_time']<=120:return watch('liquidity_unavailable')
        if market['quote_volume_24h']<2_000_000:return watch('low_liquidity')
        if market['spread_bps']>35:return watch('wide_spread')
        if abs(market['change_24h_percent'])>40:return watch('extreme_daily_move')
        if abs(market['price']/row['current_price']-1)>.03:return watch('market_price_disagreement')
        if not articles:return watch('news_evidence_missing')
        if any(re.search(r'\b(hack(?:ed)?|exploit(?:ed)?|delist(?:ing|ed)?|rug\s*pull|trading\s+suspend)',a['title'],re.I) for a in articles):
            return watch('news_risk_alert')
        row['rank_score']=round(max(0,row['rank_score']-min(5,market['spread_bps']/7)-min(5,abs(market['change_24h_percent'])/8)),2)
        row['valid_until']=min(row['valid_until'],market['source_time']+120)
        return row
