"""Bounded, paginated direct history. Never concatenate different venues."""
import math
import time

from market_feeds import (CRYPTO_VENUES, NAMES, OKX_CANDLE_PAGE_SIZE, TIMEFRAMES, FeedError, error_code, candle_alignment,
                          fetch_bars, instrument, interval_for, normalize)
from signal_engine import confirmation_history_requirement
from decision_policy import technical_window_bars


HISTORY_ERROR_CODES = frozenset({
    'invalid_request', 'authentication', 'entitlement', 'access_denied',
    'unsupported_market', 'rate_limit', 'local_daily_quota', 'region_restricted', 'provider_unavailable',
    'http_error', 'dns', 'timeout', 'tls', 'connection', 'invalid_response',
    'timestamp_alignment', 'invalid_ohlc', 'response_too_large', 'provider_rejected',
    'insufficient_history', 'history_has_gaps', 'missing_candles', 'stale_candles',
    'history_time_budget', 'unsupported_quote', 'invalid_symbol', 'unsupported_provider',
})


def history_error_code(exc):
    # Provider bodies/URLs can contain credentials. Only named codes may leave
    # this module, including in the command-line diagnostic report.
    code = error_code(exc)
    return code if code in HISTORY_ERROR_CODES else 'invalid_response'


class HistoryError(ValueError):
    def __init__(self, code, details):
        super().__init__(code)
        self.details=details


def history_bars(venue,symbol,timeframe,limit,config,*,now=None,fetcher=fetch_bars,end_time=None):
    now=time.time() if now is None else now
    seconds=TIMEFRAMES[timeframe];src,_=interval_for(venue,seconds)
    needed=min(24000,math.ceil(limit*seconds/src)+2*math.ceil(seconds/src))
    page_size={'OKX':OKX_CANDLE_PAGE_SIZE,'COINBASE':300,'KUCOIN':1500,'KRAKEN':720,'TWELVEDATA':5000,'OANDA':5000}.get(venue,1000)
    end=int(now)//src*src-1
    if end_time is not None:end=min(end,int(end_time))
    collected={};warnings=[]
    deadline=min(time.monotonic()+75,config.get('_history_deadline',float('inf')))
    for _ in range(min(80,math.ceil(needed/page_size)+3)):
        if time.monotonic()>deadline:warnings.append('history_time_budget');break
        params={**config,'_history_raw':True,'_history_end':end,'_history_count':min(page_size,needed-len(collected))}
        try:page=fetcher(venue,symbol,seconds,params)
        except Exception as exc:
            if not collected:raise
            warnings.append(history_error_code(exc));break
        page=[b for b in page if int(b['time'])<=end and int(b['time'])+src<=now]
        if not page:break
        oldest=min(int(b['time']) for b in page)
        before=len(collected)
        collected.update({int(b['time']):b for b in page})
        if len(collected)==before or venue=='KRAKEN':break
        if len(collected)>=needed:
            # Count usable closed aggregates, not raw source rows. A forming
            # aggregate or a gap can otherwise consume the last requested slot.
            try:
                complete=normalize(list(collected.values()),src,seconds,now,limit=limit+2,minimum=1,
                                   alignment_seconds=candle_alignment(venue,symbol,src))
                available=sum(b['time']+seconds<=now for b in complete)
            except FeedError as exc:
                if str(exc)!='insufficient_history':raise
                available=0
            if available>=limit:break
            needed=min(24000,needed+math.ceil((limit-available+2)*seconds/src))
            if needed<=len(collected):break
        end=oldest-1
    if not collected:raise FeedError('history_time_budget' if 'history_time_budget' in warnings else 'insufficient_history')
    bars=normalize(list(collected.values()),src,seconds,now,limit=len(collected),minimum=1,
                   alignment_seconds=candle_alignment(venue,symbol,src))
    return [b for b in bars if b['time']+seconds<=now][-limit:],warnings


def load_history_bundle(symbol,timeframe,requested,mid_frame,high_frame,config,*,use_ml=True,now=None,loader=history_bars,require_confirmations=True):
    """Get the requested evaluation bars plus warmup and earlier HTF context."""
    now=int(time.time() if now is None else now)
    warmup=1400 if use_ml else 60
    if require_confirmations and timeframe == '1':warmup=max(warmup,technical_window_bars(timeframe))
    required_context=confirmation_history_requirement(timeframe) if require_confirmations else 0
    desired=requested+warmup
    config={**config,'_history_deadline':time.monotonic()+120}
    prefix,_,_,_,crypto=instrument(symbol)
    venues=list(CRYPTO_VENUES) if crypto else []
    if not crypto:
        if config.get('api_key') and config.get('provider')=='twelvedata':venues.append('TWELVEDATA')
        if config.get('oanda_token') and config.get('oanda_environment')=='live':venues.append('OANDA')
    if prefix in venues:venues.remove(prefix);venues.insert(0,prefix)
    best=None;attempts=[]
    for venue in venues:
        stage='chart';failed_frame=timeframe;requested_bars=desired;completed=[]
        warnings=[]
        try:
            if time.monotonic()>=config['_history_deadline']:raise FeedError('history_time_budget')
            chart,warnings=loader(venue,symbol,timeframe,desired,config,now=now)
            if not chart:raise FeedError('insufficient_history')
            completed.append({'timeframe':timeframe,'received_bars':len(chart)})
            seconds=TIMEFRAMES[timeframe]
            if crypto and any(b['time']-a['time']!=seconds for a,b in zip(chart,chart[1:])):
                raise FeedError('history_has_gaps')
            start=chart[0]['time']
            mid,high=[],[]
            if require_confirmations:
                mid_need=min(6000,math.ceil((now-start)/TIMEFRAMES[mid_frame])+required_context+5)
                high_need=min(6000,math.ceil((now-start)/TIMEFRAMES[high_frame])+required_context+5)
                stage='mid';failed_frame=mid_frame;requested_bars=mid_need
                mid,wm=loader(venue,symbol,mid_frame,mid_need,config,now=now)
                warnings=warnings+wm
                completed.append({'timeframe':mid_frame,'received_bars':len(mid)})
                stage='high';failed_frame=high_frame;requested_bars=high_need
                high,wh=loader(venue,symbol,high_frame,high_need,config,now=now)
                warnings=warnings+wh
                completed.append({'timeframe':high_frame,'received_bars':len(high)})
            first_test=chart[min(warmup-1,len(chart)-1)]['time']+seconds
            mid_before=sum(b['time']+TIMEFRAMES[mid_frame]<=first_test for b in mid)
            high_before=sum(b['time']+TIMEFRAMES[high_frame]<=first_test for b in high)
            details={'requested_test_bars':requested,'received_bars':len(chart),'warmup_bars':warmup,
                     'required_bars':warmup+2,'test_bars':max(0,len(chart)-warmup),
                     'mid_frame':mid_frame,'high_frame':high_frame,'mid_context_bars':mid_before,
                     'high_context_bars':high_before,'required_context_bars':required_context,'provider':NAMES[venue],'provider_key':venue,
                     'warnings':warnings,'partial':len(chart)<desired}
            attempts.append({'provider':venue,'received_bars':len(chart),'test_bars':details['test_bars']})
            bundle={'chart':chart,'mid':mid,'high':high,'details':details}
            sufficient=len(chart)>=warmup+2 and mid_before>=required_context and high_before>=required_context
            rank=(sufficient,len(chart))
            if best is None or rank>best[0]:best=(rank,bundle)
            if sufficient and len(chart)>=desired:break
        except Exception as exc:
            attempts.append({'provider':venue,'error':history_error_code(exc),
                             'stage':stage,'timeframe':failed_frame,'requested_bars':requested_bars,
                             'completed':completed,'warnings':warnings})
    if not best:
        raise HistoryError('historical_market_data_unavailable',{'attempts':attempts,'reason':'no_direct_provider' if not venues else 'all_sources_failed','requested_test_bars':requested})
    bundle=best[1];bundle['details']['attempts']=attempts
    if not best[0][0]:
        code='not_enough_backtest_candles' if len(bundle['chart'])<warmup+2 else 'not_enough_confirmation_history'
        raise HistoryError(code,bundle['details'])
    return bundle
