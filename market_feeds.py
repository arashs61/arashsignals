"""Direct market feeds, validation, automatic failover and safe diagnostics.

Never substitute USD for USDT, futures for spot, or fabricate missing bars.
Quotes are requested from the same venue as the displayed candles.
"""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from collections import OrderedDict
from urllib.request import Request
from provider_http import public_urlopen as urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
import copy
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import math
import re
import socket
import ssl
import threading
import time

REQUEST_BUDGET = None

_PINNED_PROVIDER = ContextVar("pinned_market_provider", default=None)
_PINNED_RESULT = ContextVar("pinned_market_feed_result", default=None)
PINNED_HISTORY_CAPACITY = 128
_CLOSED_HISTORY = ContextVar("closed_market_history", default=False)

CRYPTO_VENUES = ("BINANCE", "BYBIT", "OKX", "KUCOIN", "KRAKEN", "COINBASE")
PARALLEL_FAILOVER_TIMEOUT_SECONDS = 3.5


def history_source_id(symbol, timeframe, provider, config):
    """Opaque binding to the actual venue, instrument and credential revision."""
    return hashlib.sha256(json.dumps([symbol, timeframe, provider, config], sort_keys=True).encode()).hexdigest()
NAMES = {k: k.title() + " Spot" for k in CRYPTO_VENUES}
NAMES.update(BINANCE="Binance Spot", OKX="OKX Spot", KUCOIN="KuCoin Spot", COINBASE="Coinbase Exchange", TWELVEDATA="Twelve Data", OANDA="OANDA v20")
from timeframes import TIMEFRAME_SECONDS as TIMEFRAMES
INTERVALS = {
 "BINANCE": {60:"1m",300:"5m",900:"15m",1800:"30m",3600:"1h",7200:"2h",14400:"4h",28800:"8h",86400:"1d"},
 "BYBIT": {60:"1",300:"5",900:"15",1800:"30",3600:"60",7200:"120",14400:"240",86400:"D"},
 "OKX": {60:"1m",300:"5m",900:"15m",1800:"30m",3600:"1H",7200:"2H",14400:"4H",86400:"1Dutc"},
 "KUCOIN": {60:"1min",300:"5min",900:"15min",1800:"30min",3600:"1hour",7200:"2hour",14400:"4hour",28800:"8hour",86400:"1day"},
 "KRAKEN": {60:1,300:5,900:15,1800:30,3600:60,14400:240,86400:1440},
 "COINBASE": {60:60,300:300,900:900,3600:3600,21600:21600,86400:86400},
 "OANDA": {60:"M1",300:"M5",900:"M15",1800:"M30",3600:"H1",7200:"H2",14400:"H4",28800:"H8",86400:"D"},
 "TWELVEDATA": {60:"1min",300:"5min",900:"15min",1800:"30min",2700:"45min",3600:"1h",7200:"2h",14400:"4h",28800:"8h",86400:"1day"},
}

class FeedError(ValueError):
    def __init__(self, reason, *, attempts=()):
        super().__init__(reason)
        self.attempts = safe_feed_attempts(attempts)


FEED_ATTEMPT_REASONS = frozenset({
    '', 'access_denied', 'authentication', 'connection', 'dns', 'entitlement',
    'failover_deadline', 'http_error', 'insufficient_history', 'invalid_ohlc',
    'invalid_request', 'invalid_response', 'invalid_symbol', 'local_daily_quota',
    'market_data_busy', 'missing_candles', 'provider_rejected',
    'provider_unavailable', 'rate_limit', 'region_restricted', 'response_too_large',
    'stale_candles', 'timeout', 'timestamp_alignment', 'tls',
    'unsupported_market', 'unsupported_provider', 'unsupported_quote',
})


def safe_feed_attempts(attempts):
    states = {'ok', 'error', 'timeout', 'cooldown', 'short_history'}
    result = []
    for attempt in attempts:
        venue = attempt.get('provider')
        state = attempt.get('state')
        if (venue not in NAMES or state not in states) and (
                venue is not None or state != 'busy'):
            continue
        reason = attempt.get('reason')
        item = {'provider': venue, 'state': state,
                'reason': reason if reason in FEED_ATTEMPT_REASONS else 'invalid_response'}
        for field in ('retry_in', 'received_closed', 'required_closed', 'latency_ms'):
            value = attempt.get(field)
            if type(value) is int and value >= 0:
                item[field] = value
        if item not in result:
            result.append(item)
    return result


def instrument(symbol):
    raw = str(symbol).upper()
    if not re.fullmatch(r"(?:[A-Z0-9_]+:)?[A-Z0-9._-]{3,35}", raw):
        raise FeedError("invalid_symbol")
    prefix, _, ticker = raw.rpartition(":")
    ticker = ticker.replace("-", "")
    crypto = prefix in CRYPTO_VENUES or ticker.endswith("USDT") or ticker in {f"{b}USD" for b in ("BTC","ETH","SOL","XRP","DOGE","ADA","BNB")}
    quote = "USDT" if ticker.endswith("USDT") else "USD"
    base = ticker[:-len(quote)] if crypto and ticker.endswith(quote) else ticker
    if crypto and not ticker.endswith(quote):
        raise FeedError("unsupported_quote")
    return prefix, ticker, base, quote, crypto


def error_code(exc):
    if isinstance(exc, HTTPError):
        return {400:"invalid_request",401:"authentication",402:"entitlement",403:"access_denied",404:"unsupported_market",429:"rate_limit",451:"region_restricted"}.get(exc.code, "provider_unavailable" if exc.code>=500 else "http_error")
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, socket.gaierror): return "dns"
    if isinstance(reason, (TimeoutError, socket.timeout)): return "timeout"
    if isinstance(reason, ssl.SSLError): return "tls"
    if isinstance(exc, URLError): return "connection"
    if isinstance(exc, FeedError): return str(exc)
    return "invalid_response"


def get_json(url, params=None, token=""):
    if REQUEST_BUDGET is not None:
        REQUEST_BUDGET(url, params or {})
    if params: url += "?" + urlencode(params)
    headers = {"User-Agent":"ArashAI/12-data2", "Accept":"application/json"}
    if token: headers["Authorization"] = "Bearer " + token
    with urlopen(Request(url, headers=headers), timeout=4) as response:
        # Bounded response and no URL or token in diagnostics.
        body = response.read(4_000_001)
        if len(body) > 4_000_000: raise FeedError("response_too_large")
        return json.loads(body)


def interval_for(venue, seconds):
    # Non-native intraday forex frames (e.g. 16h) are assembled from whole
    # UTC hours. Native multi-hour bars may start on a provider session offset
    # and cannot safely be combined into an epoch-aligned custom interval.
    if venue in {"TWELVEDATA", "OANDA"} and 3600<seconds<86400 and seconds not in INTERVALS[venue]:
        return 3600, INTERVALS[venue][3600]
    base = max(n for n in INTERVALS[venue] if n <= seconds and seconds % n == 0)
    return base, INTERVALS[venue][base]


def candle_alignment(venue, symbol, seconds):
    # UTC conversion does not move a provider's session start to midnight.
    # Preserve the original opening times of native forex bars. Crypto keeps
    # its strict interval grid; malformed/future prices are still rejected.
    return min(seconds,3600) if venue in {"TWELVEDATA","OANDA"} and not instrument(symbol)[4] else seconds


def normalize(rows, source_seconds, seconds, now, limit=1000, minimum=30, *, alignment_seconds=None):
    alignment=source_seconds if alignment_seconds is None else alignment_seconds
    unique = {}
    for row in rows:
        b = {k: float(row[k]) for k in ("open","high","low","close","volume")}
        ts = float(row["time"])
        if (not all(math.isfinite(v) for v in (*b.values(),ts)) or ts < 0
                or ts != int(ts) or min(b[k] for k in ("open","high","low","close")) <= 0
                or b["volume"] < 0 or b["low"] > min(b["open"],b["close"])
                or b["high"] < max(b["open"],b["close"]) or ts > now + 5):
            raise FeedError("invalid_ohlc")
        if ts % alignment != 0: raise FeedError("timestamp_alignment")
        b["time"] = int(ts)
        unique[b["time"]] = b
    bars = sorted(unique.values(), key=lambda b:b["time"])
    if source_seconds < seconds:
        groups = {}
        for b in bars: groups.setdefault(b["time"] // seconds * seconds, []).append(b)
        bars = []
        for start, group in groups.items():
            # Drop an incomplete closed aggregate. No fabricated bars for missing ticks.
            if group[0]["time"] != start or any(b["time"]-a["time"] != source_seconds for a,b in zip(group,group[1:])): continue
            if start + seconds <= now and len(group) != seconds // source_seconds: continue
            bars.append({"time":start,"open":group[0]["open"],"high":max(b["high"] for b in group),"low":min(b["low"] for b in group),"close":group[-1]["close"],"volume":sum(b["volume"] for b in group)})
    if len(bars) < minimum: raise FeedError("insufficient_history")
    return bars[-limit:]


OKX_CANDLE_PAGE_SIZE = 300


def fetch_bars(venue, symbol, seconds, config):
    _, ticker, base, quote, crypto = instrument(symbol)
    src, interval = interval_for(venue, seconds)
    pair = base + quote
    history = config.get("_history_raw", False)
    end = config.get("_history_end")
    count = int(config.get("_history_count", 1000))
    cached = config.get("_cached_bars", [])
    if not history and cached:
        tail = cached[-1]["time"]
        needed = max(5, math.ceil((time.time()-tail)/src)+3*max(1,seconds//src))
        count = min(count, needed)

    if venue == "BINANCE":
        # Two official hosts, used on successive retries rather than serial timeouts.
        host = config.get("binance_host", "data-api.binance.vision")
        params={"symbol":pair,"interval":interval,"limit":min(count,1000)}
        if end is not None: params["endTime"]=int(end*1000)
        rows = get_json(f"https://{host}/api/v3/klines", params)
        bars = [dict(time=int(r[0])//1000,open=r[1],high=r[2],low=r[3],close=r[4],volume=r[5]) for r in rows]
    elif venue == "BYBIT":
        params={"category":"spot","symbol":pair,"interval":interval,"limit":min(count,1000)}
        if end is not None:params["end"]=int(end*1000)
        data = get_json("https://api.bybit.com/v5/market/kline",params)
        if data.get("retCode") != 0: raise FeedError("provider_rejected")
        bars = [dict(time=int(r[0])//1000,open=r[1],high=r[2],low=r[3],close=r[4],volume=r[5]) for r in data["result"]["list"]]
    elif venue == "OKX":
        params={"instId":base+"-"+quote,"bar":interval,"limit":min(count,OKX_CANDLE_PAGE_SIZE)}
        if end is not None:params["after"]=int((end+1)*1000)
        data = get_json("https://www.okx.com/api/v5/market/"+("history-candles" if history else "candles"),params)
        if data.get("code") != "0": raise FeedError("provider_rejected")
        bars = [dict(time=int(r[0])//1000,open=r[1],high=r[2],low=r[3],close=r[4],volume=r[5]) for r in data["data"]]
    elif venue == "KUCOIN":
        params={"symbol":base+"-"+quote,"type":interval}
        # The default response contains only 100 base bars. That can leave a
        # gap after cached history, especially for frames built from 15m bars.
        if end is None and not history:
            end = int(time.time())
        if end is not None:
            end_at = int(end)
            params.update(endAt=end_at, startAt=end_at - src * min(count, 1500) + 1)
        data = get_json("https://api.kucoin.com/api/v1/market/candles",params)
        if data.get("code") != "200000": raise FeedError("provider_rejected")
        bars = [dict(time=int(r[0]),open=r[1],close=r[2],high=r[3],low=r[4],volume=r[5]) for r in data["data"]]
    elif venue == "KRAKEN":
        data = get_json("https://api.kraken.com/0/public/OHLC", {"pair":("XBT" if base=="BTC" else base)+quote,"interval":interval})
        if data.get("error"): raise FeedError("provider_rejected")
        rows = next(v for k,v in data["result"].items() if k!="last")
        bars = [dict(time=int(r[0]),open=r[1],high=r[2],low=r[3],close=r[4],volume=r[6]) for r in rows]
    elif venue == "COINBASE":
        params={"granularity":interval}
        if end is not None:
            params.update(start=datetime.fromtimestamp(end-src*min(count,300)+1,timezone.utc).isoformat(),end=datetime.fromtimestamp(end,timezone.utc).isoformat())
        rows = get_json(f"https://api.exchange.coinbase.com/products/{base}-{quote}/candles",params)
        bars = [dict(time=int(r[0]),low=r[1],high=r[2],open=r[3],close=r[4],volume=r[5]) for r in rows]
    elif venue == "TWELVEDATA":
        name = ticker[:3]+"/"+ticker[3:] if len(ticker)==6 else ticker
        params={"symbol":name,"interval":interval,"outputsize":min(count,5000),"timezone":"UTC","apikey":config["api_key"]}
        if end is not None:params["end_date"]=datetime.fromtimestamp(end,timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        data = get_json("https://api.twelvedata.com/time_series",params)
        if not isinstance(data,dict):raise FeedError("invalid_response")
        if data.get("status") == "error":
            code=str(data.get("code",""))
            raise FeedError({"400":"invalid_request","401":"authentication","402":"entitlement","403":"entitlement","429":"rate_limit","500":"provider_unavailable"}.get(code,"provider_rejected"))
        if not isinstance(data.get("values"),list):raise FeedError("invalid_response")
        bars=[]
        for r in data["values"]:
            parsed=datetime.fromisoformat(r["datetime"].replace("Z","+00:00"))
            if parsed.tzinfo is None:parsed=parsed.replace(tzinfo=timezone.utc)
            bars.append(dict(time=int(parsed.timestamp()),open=r["open"],high=r["high"],low=r["low"],close=r["close"],volume=r.get("volume",0) or 0))
    elif venue == "OANDA":
        if not re.fullmatch(r"[A-Z]{6}", ticker): raise FeedError("unsupported_market")
        host = "api-fxtrade.oanda.com" if config.get("oanda_environment")=="live" else "api-fxpractice.oanda.com"
        params={"granularity":interval,"count":min(count,5000),"price":"M","dailyAlignment":0,"alignmentTimezone":"UTC"}
        if end is not None:params["to"]=datetime.fromtimestamp(end+1,timezone.utc).isoformat()
        data = get_json(f"https://{host}/v3/instruments/{ticker[:3]}_{ticker[3:]}/candles",params,config["oanda_token"])
        bars = [dict(time=int(datetime.fromisoformat(r["time"].replace("Z","+00:00")).timestamp()),open=r["mid"]["o"],high=r["mid"]["h"],low=r["mid"]["l"],close=r["mid"]["c"],volume=r["volume"]) for r in data["candles"]]
    else: raise FeedError("unsupported_provider")
    if history:return bars
    now=time.time()
    required=max(30,min(5000,int(config.get('_minimum_closed',30))))
    retained = max(1000, required + 2, len(cached))
    recent=normalize(bars,src,seconds,now,minimum=1,alignment_seconds=candle_alignment(venue,symbol,src))
    # Reuse only candles previously obtained from this venue and configuration.
    # The latest cached bar may have been forming when it was received.
    # A provider must return it again before we treat its OHLC as final.
    cached = cached[:-1]
    if crypto:
        if recent[-1]['time'] + seconds + 120 < now:
            raise FeedError("stale_candles")
        # Rebuild disconnected crypto history by paging.
        if cached and cached[-1]['time'] + seconds < recent[0]['time']:
            cached = []
    merged={b['time']:b for b in cached}
    merged.update({b['time']:b for b in recent})
    closed=sum(ts+seconds<=now for ts in merged)
    if closed<required:
        from market_history import history_bars
        timeframe=next(k for k,v in TIMEFRAMES.items() if v==seconds)
        request_config={**config,'_history_deadline':time.monotonic()+12}
        try:
            older,_=history_bars(venue,symbol,timeframe,required-closed+5,request_config,
                                 now=now,end_time=min(merged)-1,fetcher=fetch_bars)
            for b in older:merged.setdefault(b['time'],b)
        except Exception:
            # Return the actual available bars so the router can try another
            # provider and report a shortfall rather than inventing history.
            pass
    return normalize(list(merged.values()),seconds,seconds,now,limit=retained,minimum=1,alignment_seconds=candle_alignment(venue,symbol,seconds))


class FeedRouter:
    def __init__(self, fetcher=fetch_bars, clock=time.time, store=None, *, lock_timeout=1.0,
                 parallel_timeout=PARALLEL_FAILOVER_TIMEOUT_SECONDS, preserve_pinned_history=False):
        self.fetcher, self.clock, self.store = fetcher, clock, store
        self.state = OrderedDict()
        self.cooldown = OrderedDict()
        self.sticky = {}
        self.preserve_pinned_history = bool(preserve_pinned_history)
        self.pinned_history = OrderedDict()
        self.guard = threading.RLock()
        self.locks = [threading.Lock() for _ in range(32)]
        self.lock_timeout = lock_timeout
        if (type(parallel_timeout) not in (int,float) or not math.isfinite(parallel_timeout)
                or not 0 < parallel_timeout <= 10):
            raise ValueError("invalid_parallel_failover_timeout")
        self.parallel_timeout=float(parallel_timeout)
        self.pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="market-feed")

    @contextmanager
    def pin(self, provider):
        token = _PINNED_PROVIDER.set(provider)
        result_token = _PINNED_RESULT.set(False)
        try:
            yield
        finally:
            _PINNED_RESULT.reset(result_token)
            _PINNED_PROVIDER.reset(token)

    @contextmanager
    def closed_history(self):
        """Reuse OHLC for closed-bar analysis until the next candle closes.

        Callers must select closed bars before analysis. The returned source
        timestamps retain their actual receive/check time, so this cannot
        turn an earlier forming candle's close into a freshly checked quote.
        """
        token = _CLOSED_HISTORY.set(True)
        try:
            yield
        finally:
            _CLOSED_HISTORY.reset(token)

    def providers(self, symbol, config):
        prefix, _, _, _, crypto = instrument(symbol)
        venues = list(CRYPTO_VENUES) if crypto else []
        if not crypto:
            if config.get("api_key") and config.get("provider") == "twelvedata": venues.append("TWELVEDATA")
            if config.get("oanda_token") and config.get("oanda_environment") == "live": venues.append("OANDA")
        preferred = self.sticky.get(symbol) or prefix
        if preferred in venues:
            venues.remove(preferred); venues.insert(0, preferred)
        return venues

    def clear(self):
        with self.guard:
            self.state.clear()
            self.cooldown.clear()
            self.sticky.clear()
            self.pinned_history.clear()

    def snapshot(self, symbol, timeframe):
        key = symbol.upper(), timeframe.upper()
        pinned_result = _PINNED_RESULT.get()
        with self.guard:
            if pinned_result and pinned_result[0] is self and pinned_result[1] == key:
                data = copy.deepcopy(pinned_result[2])
            else:
                data = copy.deepcopy(self.state.get(key, {}))
        if not data:
            return data
        candles = data.pop("candles", [])
        if candles:
            # These describe the last received OHLC, not a new live quote.
            data.update(latest_price=candles[-1]["close"], latest_candle_time=candles[-1]["time"])
        else:
            data.update(latest_price=None, latest_candle_time=None)
        data.pop("config_id", None)
        return data

    def _attempt(self, venue, symbol, seconds, config):
        key = (venue, symbol, seconds)
        start = self.clock()
        with self.guard:
            old = dict(self.cooldown.get(key, {}))
        if start < old.get("retry_at",0): return None, dict(provider=venue,state="cooldown",reason=old.get("reason"),retry_in=math.ceil(old["retry_at"]-start))
        try:
            request_config = dict(config)
            if venue=="BINANCE" and old.get("failures",0)%2: request_config["binance_host"]="api.binance.com"
            bars = self.fetcher(venue, symbol, seconds, request_config)
            required = request_config.get('_minimum_closed', 30)
            retained = max(1000, required + 2, len(request_config.get('_cached_bars', ())))
            bars = normalize(bars, seconds, seconds, self.clock(), limit=retained,
                             minimum=1, alignment_seconds=candle_alignment(venue,symbol,seconds))
            if bars[-1]["time"] + seconds + 120 < self.clock(): raise FeedError("stale_candles")
            if instrument(symbol)[4]:
                # A confirmation may need fewer bars than the chart. Preserve a
                # longer contiguous cache, but never let an older gap qualify it.
                gap = next((i for i in range(len(bars)-1, 0, -1)
                            if bars[i]["time"] - bars[i-1]["time"] != seconds), 0)
                if gap > max(0, len(bars) - (required + 1)):
                    raise FeedError("missing_candles")
                if gap:
                    bars = bars[gap:]
            with self.guard: self.cooldown.pop(key, None)
            received=sum(b['time']+seconds<=self.clock() for b in bars)
            return bars, dict(provider=venue,state="ok" if received>=required else "short_history",
                              reason="" if received>=required else "insufficient_history",
                              received_closed=received,required_closed=required,
                              requested_at=start,
                              latency_ms=round((self.clock()-start)*1000))
        except Exception as exc:
            reason = error_code(exc)
            if reason not in FEED_ATTEMPT_REASONS:
                reason = "invalid_response"
            count = old.get("failures",0)+1
            delay = min(300, 15*2**min(count-1,5))
            with self.guard:
                self.cooldown[key] = dict(retry_at=self.clock()+delay,failures=count,reason=reason)
                while len(self.cooldown)>1024: self.cooldown.popitem(last=False)
            return None, dict(provider=venue,state="error",reason=reason,retry_in=delay)

    def load(self, symbol, timeframe, config, minimum_closed=30):
        symbol,timeframe = symbol.upper(),timeframe.upper()
        if timeframe not in TIMEFRAMES: raise FeedError("unsupported_timeframe")
        prefix,ticker,base,quote,crypto = instrument(symbol)
        key=(symbol,timeframe); seconds=TIMEFRAMES[timeframe]
        config_id = hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
        pinned = _PINNED_PROVIDER.get()
        capture = _PINNED_RESULT.get() is not None
        preserve = crypto and self.preserve_pinned_history
        pinned_view = preserve and bool(pinned)
        if crypto and _CLOSED_HISTORY.get():
            # A completed fetch started after the last close can serve every
            # closed-bar analysis in this bucket, even during a chart refresh.
            current = self.clock()
            boundary = int(current) // seconds * seconds
            with self.guard:
                history_key = (*key, config_id, pinned)
                saved = self.pinned_history.get(history_key) if pinned_view else None
                if saved is not None:
                    self.pinned_history.move_to_end(history_key)
                else:
                    saved = self.state.get(key, {})
                venue = saved.get("provider_key")
                if (saved.get("config_id") == config_id and (not pinned or venue == pinned)
                        and saved.get("status") == "direct" and saved.get("usable_for_signal")
                        and saved.get("received_closed", 0) >= max(30, min(5000, int(minimum_closed)))
                        and boundary <= saved.get("requested_at", 0) <= current
                        and any(bar["time"] == boundary - seconds for bar in saved.get("candles", [])[-2:])
                        and saved.get("history_source_id") == history_source_id(symbol, timeframe, venue, config)):
                    if capture:
                        _PINNED_RESULT.set((self, key, saved))
                    return copy.deepcopy(saved)
        stripe=self.locks[hash(key)%len(self.locks)]
        if not stripe.acquire(timeout=self.lock_timeout):
            # A stalled or expensive source must not occupy every HTTP worker.
            # This is a local non-authoritative view, not a replacement for the
            # active fetch's cache. Never refresh the age of retained history.
            with self.guard:old=copy.deepcopy(self.state.get(key,{}))
            matching=old.get('config_id')==config_id and (not pinned or old.get('provider_key')==pinned)
            data=old if matching else {}
            data.update(symbol=symbol,timeframe=timeframe,
                status='stale' if data.get('candles') else 'unavailable',
                reason='market_data_busy',usable_for_signal=False,
                source_matches_selection=False,
                attempts=[{'provider':None,'state':'busy','reason':'market_data_busy'}])
            data.setdefault('candles',[])
            data.setdefault('received_at',0)
            data.setdefault('checked_at',0)
            data.setdefault('provider_key','')
            data.setdefault('provider','')
            if capture:
                _PINNED_RESULT.set((self, key, data))
            return data
        try:
            with self.guard: old = copy.deepcopy(self.state.get(key,{}))
            disk_key = hashlib.sha256(json.dumps([symbol,timeframe,config_id]).encode()).hexdigest()
            if not old and self.store:
                old = self.store().get(disk_key)
                # Stored bars are only history; a restart always checks the live source.
                if old: old.update(checked_at=0,usable_for_signal=False,status='stale')
            same_config=old.get('config_id')==config_id
            same_provider = not pinned or old.get("provider_key") == pinned
            requested = max(30, min(5000, int(minimum_closed)))
            previous_demand = old.get('required_closed', 30) if same_config else 30
            # Pinned closed-bar analysis asks for its own minimum. A chart
            # request's deeper history should not delay higher-frame confirmation.
            required = requested if crypto and pinned and _CLOSED_HISTORY.get() else max(requested, previous_demand)
            # Share one Twelve Data history per minute across users to preserve API credits.
            ttl = 60 if old.get('reason')=='insufficient_history' or old.get("status")=="direct" and old.get("provider_key")=="TWELVEDATA" else 3
            # A response fetched before a bar closed is not its final OHLC.
            # Refresh once on crossing that boundary, even inside the normal
            # quota-saving TTL (notably the one-minute Twelve Data cache).
            anchor=old.get('candles',[])[-1]['time'] if old.get('candles') else 0
            checked_at = old.get("checked_at", 0)
            observed_at = old.get("requested_at", checked_at) if crypto and checked_at else checked_at
            same_candle_bucket = int((self.clock() - anchor) // seconds) == int((observed_at - anchor) // seconds)
            cache_age=self.clock()-old.get("checked_at",0)
            same_source=old.get('history_source_id')==history_source_id(symbol,timeframe,old.get('provider_key',''),config)
            closed_history_reuse=(
                _CLOSED_HISTORY.get() and old.get('provider_key')=='TWELVEDATA'
                and old.get('status')=='direct' and old.get('usable_for_signal')
                and old.get('history_sufficient') and same_source
            )
            if (same_config and same_provider and same_source and same_candle_bucket
                    and required<=old.get('required_closed',30) and cache_age>=0
                    and (cache_age<ttl or closed_history_reuse)):
                if capture:
                    _PINNED_RESULT.set((self, key, old))
                return old
            venues = list(CRYPTO_VENUES) if crypto else []
            if not crypto:
                if config.get("api_key") and config.get("provider")=="twelvedata": venues.append("TWELVEDATA")
                if config.get("oanda_token"): venues.append("OANDA")
            preferred = self.sticky.get(symbol) or prefix
            if preferred == "OANDA" and config.get("oanda_environment") != "live" and "TWELVEDATA" in venues:
                preferred = "TWELVEDATA"
            if preferred in venues: venues.remove(preferred); venues.insert(0, preferred)
            if pinned:
                venues = [pinned] if pinned in venues else []
            attempts=[]; chosen=None; bars=None;short=[]
            def attempt(venue):
                request_config={**config,'_minimum_closed':required}
                with self.guard:
                    warm = self.pinned_history.get((*key, config_id, venue)) if preserve else None
                if warm and warm.get('history_source_id') == history_source_id(symbol,timeframe,venue,config):
                    request_config['_cached_bars'] = copy.deepcopy(warm.get('candles', []))
                elif same_config and same_source and old.get('provider_key')==venue:
                    request_config['_cached_bars']=old.get('candles',[])
                return self._attempt(venue,symbol,seconds,request_config)
            if venues:
                bars,status = attempt(venues[0]); attempts.append(status)
                if bars and status['state']=='ok': chosen=venues[0]
                else:
                    if bars:short.append((bars,venues[0],status['received_closed']))
                    bars=None
                    pending = {self.pool.submit(attempt,v):v for v in venues[1:]}
                    remaining=set(pending)
                    deadline=time.monotonic()+self.parallel_timeout
                    while remaining:
                        done,remaining=wait(remaining,timeout=max(0.,deadline-time.monotonic()),
                                            return_when=FIRST_COMPLETED)
                        if not done:break
                        for future in done:
                            candidate,status=future.result(); attempts.append(status)
                            if candidate and status['state']=='ok':
                                bars,chosen=candidate,pending[future]
                                break
                            if candidate:short.append((candidate,pending[future],status['received_closed']))
                        if chosen:break
                    if chosen:
                        for other in pending:other.cancel()
                    elif remaining:
                        for future in remaining:
                            future.cancel()
                            attempts.append(dict(provider=pending[future],state='timeout',reason='failover_deadline'))
                if not bars and short:bars,chosen,_=max(short,key=lambda item:item[2])
            now=self.clock()
            data=dict(config_id=config_id,checked_at=now,received_at=old.get("received_at",0),attempts=attempts,
                      symbol=symbol,timeframe=timeframe,provider_key=old.get("provider_key",""),provider=old.get("provider",""),
                      status="unavailable",reason="no_direct_provider" if not venues else "all_direct_sources_failed",usable_for_signal=False,
                      source_matches_selection=False,candles=old.get("candles",[]) if same_config and same_provider else [])
            data['required_closed']=required
            if bars:
                if not pinned_view:
                    with self.guard:
                        self.sticky[symbol] = chosen
                data['requested_at'] = next(attempt['requested_at'] for attempt in attempts
                                            if attempt['provider'] == chosen and 'requested_at' in attempt)
                data.update(candles=bars,provider_key=chosen,provider=NAMES[chosen],received_at=now,status="direct",reason="",usable_for_signal=True,
                            source_matches_selection=chosen==prefix or prefix in {"","AUTO"},instrument=ticker)
                data['received_closed']=sum(b['time']+seconds<=now for b in bars)
                data['history_sufficient']=data['received_closed']>=required
                if not data['history_sufficient']:
                    # Fresh prices can still be shown; the strategy's HTF
                    # history gate remains responsible for entry approval.
                    data.update(status='direct' if data['received_closed']>=30 else 'insufficient_history',
                                reason='insufficient_history',usable_for_signal=data['received_closed']>=30)
                if chosen=="OANDA" and config.get("oanda_environment")!="live":
                    data.update(status="practice",usable_for_signal=False,reason="practice_feed",provider="OANDA Practice")
            elif data["candles"]: data.update(status="stale",reason="last_good_data")
            data['history_source_id'] = history_source_id(symbol,timeframe,data['provider_key'],config) if data['candles'] else ''
            snapshot = copy.deepcopy(data)
            if capture:
                _PINNED_RESULT.set((self, key, snapshot))
            with self.guard:
                if preserve and chosen and data['status'] == 'direct' and data['usable_for_signal']:
                    history_key = (*key, config_id, chosen)
                    self.pinned_history[history_key] = snapshot
                    self.pinned_history.move_to_end(history_key)
                    if len(self.pinned_history) > PINNED_HISTORY_CAPACITY:
                        self.pinned_history.popitem(last=False)
                current = self.state.get(key, {})
                other_direct_source = (
                    pinned_view and not bars and current.get('config_id') == config_id
                    and current.get('status') == 'direct' and current.get('usable_for_signal')
                    and current.get('provider_key') != pinned
                )
                if not other_direct_source:
                    self.state[key] = snapshot
                    self.state.move_to_end(key)
                    if len(self.state) > 200:
                        self.state.popitem(last=False)
                if len(self.sticky)>200: self.sticky.clear()
            if self.store and bars:
                self.store().put(disk_key,data)
            return data
        finally:stripe.release()


def quote_price(venue, symbol):
    """Exact venue and currency pair; only public read-only crypto endpoints."""
    _,ticker,base,quote,crypto=instrument(symbol)
    if not crypto or venue not in CRYPTO_VENUES: raise FeedError("quote_not_supported")
    stamp=None
    if venue=="BINANCE":
        d=get_json("https://data-api.binance.vision/api/v3/ticker/price",{"symbol":base+quote}); price=d["price"]
    elif venue=="BYBIT":
        d=get_json("https://api.bybit.com/v5/market/tickers",{"category":"spot","symbol":base+quote})
        if d.get("retCode")!=0: raise FeedError("provider_rejected")
        price=d["result"]["list"][0]["lastPrice"]; stamp=d.get("time")
    elif venue=="OKX":
        d=get_json("https://www.okx.com/api/v5/market/ticker",{"instId":base+"-"+quote})
        if d.get("code")!="0": raise FeedError("provider_rejected")
        price=d["data"][0]["last"]; stamp=d["data"][0].get("ts")
    elif venue=="KUCOIN":
        d=get_json("https://api.kucoin.com/api/v1/market/orderbook/level1",{"symbol":base+"-"+quote})
        if d.get("code")!="200000": raise FeedError("provider_rejected")
        price=d["data"]["price"]; stamp=d["data"].get("time")
    elif venue=="KRAKEN":
        d=get_json("https://api.kraken.com/0/public/Ticker",{"pair":("XBT" if base=="BTC" else base)+quote})
        if d.get("error"): raise FeedError("provider_rejected")
        price=next(iter(d["result"].values()))["c"][0]
    else:
        d=get_json(f"https://api.exchange.coinbase.com/products/{base}-{quote}/ticker"); price=d["price"]
        if d.get("time"): stamp=datetime.fromisoformat(d["time"].replace("Z","+00:00")).timestamp()*1000
    price=float(price)
    if not math.isfinite(price) or price<=0: raise FeedError("invalid_price")
    now=time.time()
    if stamp and (float(stamp)/1000 < now-30 or float(stamp)/1000 > now+5): raise FeedError("stale_quote")
    return dict(price=price,provider=NAMES[venue],provider_key=venue,time=now,source_time=float(stamp)/1000 if stamp else None)
