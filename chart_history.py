"""Display-only historical pages, pinned to a single feed and credential set."""
import copy
import hashlib
import json
import math
import threading
import time
from collections import OrderedDict

from market_feeds import CRYPTO_VENUES, TIMEFRAMES, FeedError, candle_alignment, instrument, normalize
from market_history import history_bars, history_error_code


class ChartHistoryError(ValueError):
    def __init__(self, code, retry_after=0):
        super().__init__(code)
        self.retry_after = retry_after


def allowed_provider(provider, symbol, config):
    crypto = instrument(symbol)[4]
    if crypto:
        return provider in CRYPTO_VENUES
    return (provider == 'TWELVEDATA' and config.get('provider') == 'twelvedata' and bool(config.get('api_key'))
            or provider == 'OANDA' and bool(config.get('oanda_token')))


class ChartHistoryPages:
    def __init__(self, loader=history_bars, clock=time.time):
        self.loader, self.clock = loader, clock
        self.cache, self.cooldowns = OrderedDict(), OrderedDict()
        self.inflight = set()
        self.guard = threading.Lock()

    def load(self, symbol, timeframe, provider, before, limit, config, source_id):
        # At most two uncached requests at once; recent chart/analysis work
        # retains server capacity. Cache hits don't consume another API credit.
        key = (source_id, before, limit)
        credential = config.get('api_key', '') if provider == 'TWELVEDATA' else config.get('oanda_token', '') if provider == 'OANDA' else ''
        account = hashlib.sha256(json.dumps([provider, credential, config.get('oanda_environment') if provider == 'OANDA' else '']).encode()).hexdigest()
        now = self.clock()
        with self.guard:
            hit = self.cache.get(key)
            if hit and now-hit[0] < hit[2]:
                self.cache.move_to_end(key)
                result = copy.deepcopy(hit[1])
                result['retry_after'] = max(0,math.ceil(self.cooldowns.get(account,0)-now))
                return result
            if account in self.inflight or len(self.inflight) >= 2:
                raise ChartHistoryError('history_busy', 2)
            remaining = self.cooldowns.get(account, 0)-now
            if remaining > 0:
                raise ChartHistoryError('history_throttled', math.ceil(remaining))
            self.inflight.add(account)
            self.cooldowns[account] = now + (20 if provider == 'TWELVEDATA' else 2)
            self.cooldowns.move_to_end(account)
            while len(self.cooldowns) > 256: self.cooldowns.popitem(last=False)
        warnings = []
        try:
            try:
                bars, warnings = self.loader(provider, symbol, timeframe, limit,
                    {**config, '_history_deadline':time.monotonic()+12}, now=now, end_time=before-1)
                bars = [b for b in bars if int(b['time']) < before and int(b['time'])+TIMEFRAMES[timeframe] <= now]
                if bars:
                    bars = normalize(bars, TIMEFRAMES[timeframe], TIMEFRAMES[timeframe], now, limit=limit, minimum=1,
                                     alignment_seconds=candle_alignment(provider,symbol,TIMEFRAMES[timeframe]))
            except Exception as exc:
                code = history_error_code(exc)
                if code == 'insufficient_history':
                    bars = []
                else:
                    retry = 60 if code == 'rate_limit' else 20
                    with self.guard: self.cooldowns[account] = self.clock()+retry
                    raise ChartHistoryError(code,retry) from None
            safe_warnings = [history_error_code(FeedError(w)) for w in warnings]
            if 'rate_limit' in safe_warnings:
                with self.guard:self.cooldowns[account] = self.clock()+60
            result = {'symbol':symbol, 'timeframe':timeframe, 'provider_key':provider,
                      'history_source_id':source_id, 'candles':bars,
                      'before':before, 'next_before':bars[0]['time'] if bars else None,
                      'has_more':bool(bars) and provider!='KRAKEN', 'warnings':safe_warnings,
                      'reason':'no_older_history' if not bars else 'provider_history_limit' if provider=='KRAKEN' else '',
                      'retry_after':max(0,math.ceil(self.cooldowns.get(account,0)-self.clock())),
                      'display_only':True}
            with self.guard:
                # Failures/empty ranges are short lived, never a permanent claim
                # that older data cannot exist on this provider.
                self.cache[key] = (self.clock(),copy.deepcopy(result),60 if not bars or safe_warnings else 3600)
                self.cache.move_to_end(key)
                while len(self.cache)>128:self.cache.popitem(last=False)
            return result
        finally:
            with self.guard:self.inflight.discard(account)
