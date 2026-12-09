"""Free public news + bounded rotating market surveillance. No order execution.

Article availability is first-seen time, not merely the publisher's timestamp.
News screening is a transparent event-risk rule, not a trained sentiment model.
"""
import copy
import hashlib
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from recommendation_evidence import NEWS_FEEDS,MARKET_URLS,fetch_public,parse_news,market_rows,ALIASES
from timeframes import SIGNAL_TIMEFRAMES
from trade_recommendations import public_row
from news_context import assess_news

FEEDS=(*NEWS_FEEDS,('Federal Reserve','https://www.federalreserve.gov/feeds/press_monetary.xml','federalreserve.gov'))
NEWS_COVERAGE_MAX_AGE = 900
NEWS_REFRESH_SECONDS = 300
NEWS_RETRY_SECONDS = 75
KNOWN={'BTC':('bitcoin',),'ETH':('ethereum','ether'),'SOL':('solana',),'XRP':('ripple','xrp'),'ADA':('cardano',),'BNB':('bnb','binance coin'),'DOGE':('dogecoin',),'XAU':('gold',),'XAG':('silver',),**ALIASES}
STABLE={'USDT','USDC','DAI','TUSD','FDUSD','USDP','BUSD','USDD','USD1','USDE','PYUSD','EUR','EURI','PAXG','XAUT'}
EVENT=re.compile(r'\b(hack(?:ed)?|exploit(?:ed)?|delist(?:ing|ed)?|rug\s*pull|trading\s+suspend(?:ed)?|insolven(?:t|cy)|bankrupt(?:cy)?)\b',re.I)
MACRO=re.compile(r'\b(FOMC|interest\s+rates?|monetary\s+policy|inflation|CPI|payrolls|central\s+bank|federal\s+reserve)\b',re.I)


# Only completed reopenings described as a retrospective about a named,
# separate venue incident are exempt. Extra clauses leave the veto in place.
_RECAP_VENUE = r"bybit|binance|coinbase|kraken|kucoin|okx|thorchain"
_REOPENING_RECAP = re.compile(
    rf"\s*(?:(?:exclusive|analysis):\s*)?how\s+(?P<operator>{_RECAP_VENUE})\s+"
    r"(?:reopened|resumed)\s+(?P<traded_asset>[a-z0-9$][a-z0-9$ -]{0,47}?)\s+trading\s+after\s+the\s+"
    rf"(?:\$\d+(?:\.\d+)?\s*[kmb]\s+)?(?P<incident_venue>{_RECAP_VENUE})\s+(?:hack|exploit)[.!?]?\s*",
    re.I,
)


def asset_name(symbol):
    ticker=symbol.split(':')[-1]
    for quote in ('USDT','USDC','USD'):
        if ticker.endswith(quote):return ticker[:-len(quote)]
    return ticker


def relevant(title,asset):
    aliases=KNOWN.get(asset,())
    if any(re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)',title,re.I) for a in aliases):return True
    # A short ticker alone (ONE, GAS, etc.) can be an ordinary word.
    return bool(re.search(r'\$'+re.escape(asset)+r'\b',title) or
                re.search(r'\b'+re.escape(asset)+r'\s+(?:token|coin)\b',title,re.I))


def _is_reopening_recap(title, asset):
    match = _REOPENING_RECAP.fullmatch(title)
    if not match or match['operator'].casefold() == match['incident_venue'].casefold():
        return False
    aliases = {name.casefold() for name in KNOWN.get(asset, ())}
    aliases.update((asset.casefold(), '$' + asset.casefold()))
    return match['traded_asset'].strip().casefold() in aliases


def _last_news_success(source, checked_at):
    return source.get('last_ok_at', checked_at if source.get('status') == 'ok' else 0)


def news_decision(symbol,articles,sources,now,checked_at):
    asset=asset_name(symbol);matched=[];macro=[]
    for a in articles:
        if not 0<=now-a['published_at']<=72*3600 or not 0<=now-a['first_seen_at']:continue
        if relevant(a['title'],asset):matched.append(a)
        elif MACRO.search(a['title']):macro.append(a)
    risks=[a for a in matched if EVENT.search(a['title']) and not _is_reopening_recap(a['title'],asset)]
    # A short event pause is symmetric: a rate headline is not a buy/sell forecast.
    events=[a for a in macro if now-a['published_at']<3600 and now-a['first_seen_at']<3600]
    coverage_checked_at = max((_last_news_success(source, checked_at) for source in sources
                               if source['name'] != 'Federal Reserve'), default=0)
    coverage = bool(coverage_checked_at and 0 <= now - coverage_checked_at <= NEWS_COVERAGE_MAX_AGE)
    state='unavailable' if not coverage else 'risk' if risks else 'event_pause' if events else 'clear'
    evidence=sorted(matched+macro,key=lambda a:a['published_at'],reverse=True)[:12]
    signature=hashlib.sha256(json.dumps({'state':state,'articles':[(a['url'],a['first_seen_at'],a['title']) for a in evidence]},sort_keys=True).encode()).hexdigest()
    return {'state':state,'allow_entry':state=='clear','checked_at':checked_at,'asset':asset,
        'coverage_checked_at':coverage_checked_at,
        'asset_articles':matched[:6],'macro_articles':macro[:6],'risks':[a['url'] for a in risks],
        'sources':sources,'signature':signature,'coverage':'configured_public_headlines_only',
        'method':'event_risk_rules_not_trained_sentiment','all_news_covered':False,
        'calendar_coverage':'published_headlines_only_not_future_event_calendar',
        'semantic_shadow':assess_news(evidence,asset,KNOWN.get(asset,()),as_of=now)}


def fuse_news(result,news):
    result=copy.deepcopy(result)
    if result.get('candidate'):
        result['candidate'].setdefault('ai_payload',{})['news_evidence']=news
        result['candidate']['intelligence_audit']={'local_model_required':True,'news_effect':news['state'],'forecast_target':.8,'guaranteed':False}
    if result.get('ready') and not news.get('allow_entry'):
        result.update(ready=False,reason={'risk':'news_risk_alert','event_pause':'macro_event_pause'}.get(news.get('state'),'news_coverage_unavailable'))
    if result.get('candidate'):result['candidate']['setup_reason']=result.get('reason','')
    return result


class MarketIntelligence:
    def __init__(self,db,analyze,*,fetcher=fetch_public,clock=time.time,context=lambda:''):
        self.db,self.analyze,self.fetcher,self.clock,self.context=db,analyze,fetcher,clock,context
        self.lock=threading.RLock();self.thread=None;self.news_thread=None;self.wake=threading.Event();self.stopped=threading.Event()
        self.articles=[];self.news_sources=[];self.news_checked=0;self.markets={};self.market_sources=[];self.universe_checked=0
        self.liquidity_by_venue={};self.jobs={};self.active_frames=[];self.last_error='';self.active_symbol=None;self._initialized=False;self.next_cycle=0

    def initialize(self):
        with self.lock:
            if self._initialized:return
            with self.db() as con:
                con.executescript('''CREATE TABLE IF NOT EXISTS intelligence_news(url TEXT PRIMARY KEY,title TEXT NOT NULL,publisher TEXT NOT NULL,published_at REAL NOT NULL,first_seen_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS intelligence_state(name TEXT PRIMARY KEY,payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS intelligence_subscriptions(user_id INTEGER NOT NULL,timeframe TEXT NOT NULL,updated_at REAL NOT NULL,PRIMARY KEY(user_id,timeframe));''')
                self.articles=[dict(r) for r in con.execute('SELECT * FROM intelligence_news WHERE published_at>? ORDER BY published_at DESC LIMIT 500',(self.clock()-72*3600,))]
                row=con.execute("SELECT payload FROM intelligence_state WHERE name='news'").fetchone()
                if row:
                    saved=json.loads(row[0]);self.news_sources=saved['sources'];self.news_checked=saved['checked_at']
                for row in con.execute("SELECT name,payload FROM intelligence_state WHERE name LIKE 'scan:%'"):
                    frame=row[0].split(':',1)[1]
                    if frame in SIGNAL_TIMEFRAMES:
                        try:
                            job=json.loads(row[1])
                            if isinstance(job.get('rows'),dict):self.jobs[frame]=job
                        except (ValueError,TypeError,AttributeError):pass
                self.active_frames=[r[0] for r in con.execute('SELECT DISTINCT timeframe FROM intelligence_subscriptions WHERE updated_at>?',(self.clock()-86400,))]
            self._initialized=True

    def refresh_news(self):
        self.initialize();now=self.clock();sources=[];articles=[]
        with self.lock:
            last_success = {source['name']: _last_news_success(source, self.news_checked)
                            for source in self.news_sources}
        def get(feed):
            publisher,url,host=feed
            try:
                items=parse_news(self.fetcher(url),publisher,host,now)
                return {'name':publisher,'status':'ok' if items else 'no_recent_headlines'},items
            except Exception:return {'name':publisher,'status':'unavailable'},[]
        with ThreadPoolExecutor(max_workers=4) as pool:
            for source,items in pool.map(get,FEEDS):
                # Keep the last successful poll's real timestamp. A failed or
                # empty refresh cannot extend the existing freshness window.
                source['last_ok_at'] = now if items else last_success.get(source['name'], 0)
                sources.append(source);articles.extend(items)
        with self.db() as con:
            for a in articles:
                # Immutable first-seen snapshots prevent edited headlines from backdating information.
                con.execute('INSERT OR IGNORE INTO intelligence_news VALUES(?,?,?,?,?)',(a['url'],a['title'],a['publisher'],a['published_at'],now))
            con.execute('DELETE FROM intelligence_news WHERE published_at<?',(now-8*86400,))
            rows=[dict(r) for r in con.execute('SELECT * FROM intelligence_news WHERE published_at>? ORDER BY published_at DESC LIMIT 500',(now-72*3600,))]
            con.execute('INSERT OR REPLACE INTO intelligence_state VALUES(?,?)',('news',json.dumps({'sources':sources,'checked_at':now})))
        with self.lock:self.articles=rows;self.news_sources=sources;self.news_checked=now

    def news(self,symbol,now=None):
        with self.lock:return news_decision(symbol,copy.deepcopy(self.articles),copy.deepcopy(self.news_sources),self.clock() if now is None else now,self.news_checked)

    def refresh_universe(self):
        markets={};sources=[];liquidity={}
        for venue,url in MARKET_URLS.items():
            try:
                # A fresh venue snapshot can be generated during this request.
                # Validate against receipt time, not the earlier cycle start;
                # genuinely future timestamps remain rejected by market_rows.
                rows=market_rows(venue,json.loads(self.fetcher(url)),self.clock(),all_assets=True)
                liquidity[venue]=rows
                sources.append({'name':venue,'status':'ok' if rows else 'no_recent_quotes','quoted_pairs':len(rows)})
                for symbol,row in rows.items():
                    asset=symbol[:-4]
                    if asset in STABLE or re.search(r'(?:3L|3S|5L|5S)$',asset):continue
                    if row['quote_volume_24h']<2_000_000 or row['spread_bps']>35 or abs(row['change_24h_percent'])>40:continue
                    if symbol not in markets or row['quote_volume_24h']>markets[symbol]['quote_volume_24h']:markets[symbol]=row
            except Exception:sources.append({'name':venue,'status':'unavailable','quoted_pairs':0})
        with self.lock:self.liquidity_by_venue=liquidity;self.markets=markets;self.market_sources=sources;self.universe_checked=self.clock()

    def subscribe(self,user_id,timeframe):
        if timeframe not in SIGNAL_TIMEFRAMES:raise ValueError('invalid_timeframe')
        self.initialize();now=self.clock()
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('DELETE FROM intelligence_subscriptions WHERE updated_at<?',(now-86400,))
            own=con.execute('SELECT timeframe FROM intelligence_subscriptions WHERE user_id=?',(user_id,)).fetchall()
            frames={r[0] for r in con.execute('SELECT DISTINCT timeframe FROM intelligence_subscriptions')}
            if timeframe not in frames and len(frames)>=3:return False
            if len(own)>=3 and timeframe not in {r[0] for r in own}:return False
            con.execute('INSERT OR REPLACE INTO intelligence_subscriptions VALUES(?,?,?)',(user_id,timeframe,now))
        with self.lock:
            self.active_frames=sorted(frames|{timeframe})
            self.jobs.setdefault(timeframe,{'rows':{},'cursor':0,'examined':0,'cycle':0,'identity':self.context()})
        self.wake.set();return True

    def unsubscribe(self,user_id,timeframe):
        self.initialize()
        with self.db() as con:
            con.execute('DELETE FROM intelligence_subscriptions WHERE user_id=? AND timeframe=?',(user_id,timeframe))
            frames=[r[0] for r in con.execute('SELECT DISTINCT timeframe FROM intelligence_subscriptions WHERE updated_at>?',(self.clock()-86400,))]
        with self.lock:self.active_frames=frames
        return True

    def scan_batch(self,timeframe,limit=6):
        identity=self.context();now=self.clock()
        with self.lock:
            job=self.jobs.setdefault(timeframe,{'rows':{},'cursor':0,'examined':0,'cycle':0,'identity':identity})
            if job['identity']!=identity:job.update(rows={},cursor=0,examined=0,identity=identity)
            symbols=sorted(self.markets)
            if not symbols or now-self.universe_checked>900:return
            offset=job['cursor']%len(symbols);batch=(symbols[offset:]+symbols[:offset])[:limit]
        for ticker in batch:
            if self.stopped.is_set():break
            symbol='AUTO:'+ticker
            with self.lock:self.active_symbol=symbol
            try:
                payload=self.analyze(symbol,timeframe);row=public_row(symbol,timeframe,payload,self.clock())
                ml=(payload.get('engine') or {}).get('ml') or {}
                row['quality']=copy.deepcopy((ml.get('validation') or {}).get('quality_target',{}))
                row['model']=ml.get('selected_model');row['news']=self.news(symbol)
                with self.lock:liq=copy.deepcopy(self.liquidity_by_venue.get(row.get('provider_key'),{}).get(ticker,{}))
                row['liquidity']=liq
                if row['state']=='eligible' and (not liq or self.clock()-liq['source_time']>900 or liq['spread_bps']>35 or liq['quote_volume_24h']<2_000_000 or abs(liq['change_24h_percent'])>40):row.update(state='watch',reason='liquidity_evidence_incomplete')
                if row['state']=='eligible' and (not row['quality'].get('supported') or not row['news']['allow_entry']):row.update(state='watch',reason='intelligence_evidence_incomplete')
            except Exception:row={'symbol':symbol,'asset':ticker[:-4],'timeframe':timeframe,'state':'unavailable','reason':'analysis_unavailable','valid_until':self.clock(),'checked_at':self.clock()}
            with self.lock:
                if self.context()!=identity:job.update(rows={},identity='',examined=0);break
                job['rows'][symbol]=row;job['examined']+=1;job['cursor']=(job['cursor']+1)%len(symbols)
                if job['cursor']==0:job['cycle']+=1
                # Listings removed from the current universe are not retained as recommendations.
                allowed={'AUTO:'+s for s in symbols};job['rows']={s:r for s,r in job['rows'].items() if s in allowed}
        with self.lock:self.active_symbol=None
        with self.db() as con:con.execute('INSERT OR REPLACE INTO intelligence_state VALUES(?,?)',('scan:'+timeframe,json.dumps(job)))

    def snapshot(self,timeframe):
        now=self.clock()
        with self.lock:
            job=copy.deepcopy(self.jobs.get(timeframe,{}))
            if job and job.get('identity')!=self.context():job={}
            rows=list(job.get('rows',{}).values());sources=copy.deepcopy(self.market_sources)
            for r in rows:
                if now>=r.get('valid_until',0) and r['state']=='eligible':r.update(state='expired',reason='snapshot_expired')
                if r.get('quality',{}).get('supported') and not self.news(r['symbol'])['allow_entry']:r.update(state='watch',reason='news_coverage_unavailable')
            rows.sort(key=lambda r:(r['state']!='eligible',-(r.get('rank_score') or 0),r['symbol']))
            return {'timeframe':timeframe,'status':'running' if self.active_symbol else 'monitoring' if timeframe in self.active_frames else 'idle','active_symbol':self.active_symbol,
                'universe_count':len(self.markets),'quoted_pairs':sum(s.get('quoted_pairs',0) for s in sources),
                'analyzed_count':len(rows),'cycle':job.get('cycle',0),'sources':sources,'news_sources':copy.deepcopy(self.news_sources),
                'news_checked_at':self.news_checked,'universe_checked_at':self.universe_checked,'server_time':now,
                'eligible':[r for r in rows if r['state']=='eligible'][:5],'rows':rows[:100],
                'active_timeframes':list(self.active_frames),'scope':'liquid_USDT_pairs_from_available_Binance_Bybit_OKX_KuCoin_bulk_feeds','all_markets_covered':False,
                'target':.8,'minimum_audit_samples':50,'external_ai_auto_calls':False,'last_error':self.last_error,
                'news_method':'transparent_risk_rules','scan_batch_size':6,'max_active_timeframes':3}

    def _loop(self):
        while not self.stopped.is_set():
            try:
                now=self.clock()

                with self.db() as con:frames=[r[0] for r in con.execute('SELECT DISTINCT timeframe FROM intelligence_subscriptions WHERE updated_at>?',(now-86400,))]
                with self.lock:self.active_frames=frames
                if frames and now-self.universe_checked>=300:self.refresh_universe()
                if now>=self.next_cycle:
                    for frame in frames:self.scan_batch(frame)
                    self.next_cycle=self.clock()+90
                self.last_error=''
            except Exception:self.last_error='background_retry_pending'
            self.wake.wait(90);self.wake.clear()

    def _news_loop(self):
        while not self.stopped.is_set():
            delay = NEWS_RETRY_SECONDS
            try:
                self.refresh_news()
                with self.lock:
                    if any(s['status'] == 'ok' and s['name'] != 'Federal Reserve' for s in self.news_sources):
                        delay = NEWS_REFRESH_SECONDS
            except Exception:pass  # Old evidence expires; failures cannot approve new entries.
            self.stopped.wait(delay)

    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():return
            self.initialize()
            self.news_thread=threading.Thread(target=self._news_loop,name='arash-news',daemon=True);self.news_thread.start()
            self.thread=threading.Thread(target=self._loop,name='arash-intelligence',daemon=True);self.thread.start()
