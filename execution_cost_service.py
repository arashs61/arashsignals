"""Bounded public Spot Bid/Ask receipts for explicit execution-cost profiles.

Only six fixed official public endpoints are used. The default fetcher keeps
market_feeds.REQUEST_BUDGET and its four-second timeout. No provider keys, broker
credentials, fees, synthetic quotes, Futures substitution or order calls exist.
"""
from collections import OrderedDict, deque
import copy
import re
import threading
import time

import market_feeds
from execution_costs import (QUOTE_TTL_SECONDS, candle_context, cost_breakdown,
                             normalize_profile, number)

VENUES = frozenset(market_feeds.CRYPTO_VENUES)
DOCUMENTATION = {
    'BINANCE': 'https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints',
    'BYBIT': 'https://bybit-exchange.github.io/docs/v5/market/tickers',
    'OKX': 'https://www.okx.com/docs-v5/en/#order-book-trading-market-data-get-ticker',
    'KUCOIN': 'https://www.kucoin.com/docs-new/rest/spot-trading/market-data/get-ticker',
    'KRAKEN': 'https://docs.kraken.com/api-reference/market-data/get-ticker-information',
    'COINBASE': 'https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-ticker',
}
QUOTE_ERRORS = frozenset({'invalid_quote_response', 'quote_instrument_mismatch',
    'quote_instrument_or_market_mismatch', 'invalid_exchange_time', 'invalid_bid_ask',
    'unsupported_quote_currency', 'unsupported_execution_venue', 'invalid_cost_number'})


def _milliseconds(value):
    stamp = number(value) / 1000.
    if stamp <= 0:
        raise ValueError('invalid_exchange_time')
    return stamp


def _kraken_pair_keys(base, quote):
    alias = {'BTC': 'XBT', 'DOGE': 'XDG'}.get(base, base)
    values = {alias+quote, base+quote}
    if base in {'BTC', 'ETH', 'LTC', 'XRP', 'DOGE'}:
        values.add('X'+alias+('ZUSD' if quote == 'USD' else quote))
    return values


def request_spec(venue, canonical):
    base, quote = canonical.split('-')
    # Existing six-venue crypto feeds support actual USD or USDT markets.
    # No USD/USDT substitution and no derivative instrument-name guessing.
    if quote not in {'USD', 'USDT'}:
        raise ValueError('unsupported_quote_currency')
    pair = base + quote
    if venue == 'BINANCE':
        return 'https://data-api.binance.vision/api/v3/ticker/bookTicker', {'symbol': pair}
    if venue == 'BYBIT':
        return 'https://api.bybit.com/v5/market/tickers', {'category': 'spot', 'symbol': pair}
    if venue == 'OKX':
        return 'https://www.okx.com/api/v5/market/ticker', {'instId': canonical}
    if venue == 'KUCOIN':
        return 'https://api.kucoin.com/api/v1/market/orderbook/level1', {'symbol': canonical}
    if venue == 'KRAKEN':
        return 'https://api.kraken.com/0/public/Ticker', {'pair': ('XBT' if base == 'BTC' else 'XDG' if base == 'DOGE' else base)+quote}
    if venue == 'COINBASE':
        return f'https://api.exchange.coinbase.com/products/{canonical}/ticker', None
    raise ValueError('unsupported_execution_venue')


def parse_quote(venue, canonical, data):
    """Keep timestamp semantics honest: last-trade time is not Bid/Ask time."""
    if not isinstance(data, dict):
        raise ValueError('invalid_quote_response')
    pair = canonical.replace('-', '')
    stamp, kind, identity = None, 'receipt_only', 'response_instrument'
    if venue == 'BINANCE':
        if data.get('symbol') != pair:
            raise ValueError('quote_instrument_mismatch')
        bid, ask = data['bidPrice'], data['askPrice']
    elif venue == 'BYBIT':
        result = data.get('result') or {}
        rows = result.get('list')
        if (data.get('retCode') != 0 or result.get('category') != 'spot'
                or not isinstance(rows, list) or len(rows) != 1 or rows[0].get('symbol') != pair):
            raise ValueError('quote_instrument_or_market_mismatch')
        bid, ask = rows[0]['bid1Price'], rows[0]['ask1Price']
        if data.get('time') is not None:
            stamp, kind = _milliseconds(data['time']), 'server_response'
    elif venue == 'OKX':
        rows = data.get('data')
        if (data.get('code') != '0' or not isinstance(rows, list) or len(rows) != 1
                or rows[0].get('instId') != canonical or rows[0].get('instType') != 'SPOT'):
            raise ValueError('quote_instrument_or_market_mismatch')
        bid, ask = rows[0]['bidPx'], rows[0]['askPx']
        stamp, kind = _milliseconds(rows[0]['ts']), 'ticker_generation'
    elif venue == 'KUCOIN':
        row = data.get('data')
        if (data.get('code') != '200000' or not isinstance(row, dict)
                or row.get('symbol', canonical) != canonical):
            raise ValueError('quote_instrument_mismatch')
        bid, ask = row['bestBid'], row['bestAsk']
        stamp, kind, identity = _milliseconds(row['time']), 'level1_timestamp', 'request_scoped_endpoint'
    elif venue == 'KRAKEN':
        rows = data.get('result')
        base, quote = canonical.split('-')
        if (data.get('error') or not isinstance(rows, dict) or len(rows) != 1
                or next(iter(rows)) not in _kraken_pair_keys(base, quote)):
            raise ValueError('quote_instrument_mismatch')
        row = next(iter(rows.values()))
        bid, ask = row['b'][0], row['a'][0]
    elif venue == 'COINBASE':
        if data.get('product_id', canonical) != canonical:
            raise ValueError('quote_instrument_mismatch')
        bid, ask = data['bid'], data['ask']
        # Coinbase ticker.time identifies its last trade. It must not be
        # presented as the time at which the current Bid/Ask was updated.
        kind, identity = 'receipt_only_last_trade_not_quote_time', 'request_scoped_endpoint'
    else:
        raise ValueError('unsupported_execution_venue')
    bid, ask = number(bid), number(ask)
    if bid <= 0 or ask < bid:
        raise ValueError('invalid_bid_ask')
    return {'bid': bid, 'ask': ask, 'exchange_time': stamp,
            'timestamp_kind': kind, 'identity_basis': identity}


class ExecutionCostService:
    def __init__(self, *, fetch_json=None, clock=time.time, maximum_cache=128,
                 minute_requests=20, daily_requests=1500):
        self.fetch_json = fetch_json or market_feeds.get_json
        self.clock = clock
        self.maximum_cache = max(1, min(256, int(maximum_cache)))
        self.minute_requests = max(1, min(60, int(minute_requests)))
        self.daily_requests = max(1, min(10000, int(daily_requests)))
        self.guard = threading.RLock()
        self.locks = [threading.Lock() for _ in range(32)]
        self.cache = OrderedDict()
        self.attempts = deque()

    def _reserve(self, now):
        with self.guard:
            while self.attempts and self.attempts[0] <= now - 86400:
                self.attempts.popleft()
            recent = sum(stamp > now - 60 for stamp in self.attempts)
            if recent >= self.minute_requests or len(self.attempts) >= self.daily_requests:
                return False
            self.attempts.append(now)
            return True

    def _quote(self, context, moment):
        key = tuple(context[name] for name in ('symbol', 'timeframe', 'provider', 'source_id', 'instrument'))
        with self.locks[hash(key) % len(self.locks)]:
            with self.guard:
                cached = self.cache.get(key)
                if cached and 0 <= moment-cached['checked_at'] < QUOTE_TTL_SECONDS:
                    self.cache.move_to_end(key)
                    return copy.deepcopy(cached['quote']), cached['reason'], True
            quote, reason = None, 'execution_quote_budget_exhausted'
            if self._reserve(moment):
                try:
                    endpoint, params = request_spec(context['provider'], context['instrument'])
                    raw = self.fetch_json(endpoint, params)
                    receipt = max(moment, float(self.clock()))
                    parsed = parse_quote(context['provider'], context['instrument'], raw)
                    quote = {**parsed, 'venue': context['provider'], 'instrument': context['instrument'],
                        'market_type': 'spot', 'symbol': context['symbol'], 'timeframe': context['timeframe'],
                        'source_id': context['source_id'], 'received_at': receipt, 'request_started_at': moment,
                        'endpoint': endpoint, 'source_documentation': DOCUMENTATION[context['provider']]}
                    reason = 'fresh_public_bid_ask'
                except Exception as error:
                    code = str(error) if isinstance(error, ValueError) and str(error) in QUOTE_ERRORS else market_feeds.error_code(error)
                    reason = code if isinstance(code, str) and re.fullmatch('[a-z_]{2,70}', code) else 'quote_request_failed'
            with self.guard:
                self.cache[key] = {'quote': copy.deepcopy(quote), 'reason': reason, 'checked_at': moment}
                self.cache.move_to_end(key)
                while len(self.cache) > self.maximum_cache:
                    self.cache.popitem(last=False)
            return quote, reason, False

    def snapshot(self, symbol, timeframe, provider, source_id, profile=None,
                 fallback_bps=10., now=None):
        moment = self.clock() if now is None else number(now)
        quote, reason, cached = None, 'execution_profile_missing', False
        try:
            context = candle_context(symbol, timeframe, provider, source_id)
            if profile is not None:
                normalized = normalize_profile(profile, now=moment)
                if normalized['instrument'] != context['instrument']:
                    reason = 'execution_instrument_mismatch'
                elif (normalized['venue'] != context['provider'] or normalized['market_type'] != 'spot'
                        or context['provider'] not in VENUES):
                    reason = 'profile_quote_mismatch'
                else:
                    quote, reason, cached = self._quote(context, moment)
        except (ValueError, TypeError, KeyError, OverflowError):
            context = {'symbol': symbol, 'timeframe': timeframe, 'provider': provider, 'source_id': source_id}
            reason = 'invalid_execution_profile_or_context'
        checked = max(moment, number(quote['received_at'])) if quote else moment
        result = cost_breakdown(quote, context, profile, fallback_bps=fallback_bps,
                                now=checked, quote_reason=reason)
        result['cache_hit'] = cached
        return result
