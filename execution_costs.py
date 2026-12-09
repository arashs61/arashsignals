"""Receipt-scoped spread plus explicit round-trip execution-cost assumptions.

Public Spot Bid/Ask is not a CFD broker, Futures quote, fill, fee schedule or
slippage receipt. Missing components remain unknown. Effective cost is a
conservative budget floor, never a claim of fully observed execution costs.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time

REVISION = 'execution_cost_evidence_v47'
QUOTE_TTL_SECONDS = 30
COMPONENTS = ('spread', 'fee', 'slippage', 'funding')
PROFILE_FIELDS = {'venue', 'instrument', 'market_type', 'declared_at', 'label'} | {
    name + suffix for name in COMPONENTS for suffix in ('_round_trip_bps', '_source')}
QUOTE_CURRENCIES = ('USDT', 'USDC', 'USD', 'EUR', 'GBP', 'JPY', 'CHF', 'AUD', 'CAD', 'BTC', 'ETH')


def number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('invalid_cost_number')
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('invalid_cost_number')
    return result


def canonical_instrument(value):
    if not isinstance(value, str) or len(value) > 80:
        raise ValueError('invalid_execution_instrument')
    text = value.upper().strip().rpartition(':')[-1]
    parts = re.split(r'[-_/\s]+', text)
    if len(parts) == 2:
        base, quote = parts
    elif len(parts) == 1:
        quote = next((q for q in QUOTE_CURRENCIES if text.endswith(q) and len(text) > len(q)), '')
        base = text[:-len(quote)] if quote else ''
    else:
        raise ValueError('invalid_execution_instrument')
    if (quote not in QUOTE_CURRENCIES or not re.fullmatch('[A-Z0-9.]{1,25}', base)
            or base == quote):
        raise ValueError('invalid_execution_instrument')
    return base + '-' + quote


def normalize_profile(profile, *, now=None):
    """Validate and copy public admin declarations; do not accept URLs or keys.

    Identity is mandatory. An absent number/source/time is represented as
    unknown by cost_breakdown; zero is a declaration only with explicit source
    and declaration time. Futures/CFD profiles are valid declarations, but this
    module never substitutes a Spot quote for their execution venue.
    """
    if not isinstance(profile, dict) or set(profile) - PROFILE_FIELDS:
        raise ValueError('invalid_execution_profile')
    venue = profile.get('venue')
    if not isinstance(venue, str) or not re.fullmatch('[A-Za-z0-9_.-]{2,64}', venue):
        raise ValueError('invalid_execution_venue')
    kind = profile.get('market_type')
    if kind not in {'spot', 'futures', 'cfd'}:
        raise ValueError('invalid_execution_market_type')
    result = {'venue': venue.upper(), 'instrument': canonical_instrument(profile.get('instrument')),
              'market_type': kind, 'declared_at': None}
    if profile.get('declared_at') is not None:
        stamp = number(profile['declared_at'])
        if stamp <= 0 or stamp > (time.time() if now is None else number(now)) + 5:
            raise ValueError('invalid_profile_declaration_time')
        result['declared_at'] = stamp
    if 'label' in profile:
        if not isinstance(profile['label'], str) or len(profile['label']) > 120:
            raise ValueError('invalid_execution_profile')
        result['label'] = profile['label']
    for name in COMPONENTS:
        key, source_key = name + '_round_trip_bps', name + '_source'
        value, source = profile.get(key), profile.get(source_key)
        if value is not None:
            value = number(value)
            if not 0 <= value <= 1000:
                raise ValueError('invalid_declared_cost')
        if source is not None and (not isinstance(source, str) or not source.strip() or len(source) > 200):
            raise ValueError('invalid_declared_cost_source')
        result[key] = value
        result[source_key] = source.strip() if isinstance(source, str) else None
    return result


def candle_context(symbol, timeframe, provider, source_id):
    from timeframes import normalize_timeframe
    if (not isinstance(symbol, str) or not re.fullmatch('[A-Za-z0-9:._/ -]{2,80}', symbol)
            or not isinstance(provider, str) or not re.fullmatch('[A-Za-z0-9_.-]{2,64}', provider)
            or not isinstance(source_id, str) or not re.fullmatch('[a-fA-F0-9]{64}', source_id)):
        raise ValueError('invalid_candle_cost_context')
    return {'symbol': symbol.upper(), 'timeframe': normalize_timeframe(timeframe),
            'provider': provider.upper(), 'source_id': source_id.lower(),
            'instrument': canonical_instrument(symbol), 'market_type': 'spot' if provider.upper() in
            {'BINANCE', 'BYBIT', 'OKX', 'KUCOIN', 'KRAKEN', 'COINBASE'} else 'unknown'}


def _declared_component(profile, name):
    value, source = profile.get(name + '_round_trip_bps'), profile.get(name + '_source')
    qualified = value is not None and bool(source) and profile.get('declared_at') is not None
    return {'status': 'declared' if qualified else 'unknown', 'bps': value if qualified else None,
            'source': source if qualified else None, 'declared_at': profile.get('declared_at') if qualified else None,
            'actual_execution_observed': False,
            'reason': 'explicit_round_trip_declaration' if qualified else 'component_not_supplied' if value is None
            else 'declaration_source_or_time_missing'}


def cost_breakdown(quote, context, profile=None, *, fallback_bps=10., now=None, quote_reason=None):
    """Pure cost attribution for one receipt and exact requested context.

    Spread is the full bid/ask difference / midpoint, counted once for a round
    trip; fee, slippage and funding declarations must already cover both legs or
    the intended holding period. No historical signal, label or level is edited.
    """
    moment = time.time() if now is None else number(now)
    fallback = number(fallback_bps)
    if fallback < 0 or fallback > 5000:
        raise ValueError('invalid_configured_cost_fallback')
    result = {'revision': REVISION, 'available': False, 'reason': 'execution_profile_missing',
        'observed': {'available': False, 'reason': quote_reason or 'execution_profile_missing'},
        'components': {name: {'status': 'unknown', 'bps': None, 'source': None,
            'actual_execution_observed': False, 'reason': 'execution_profile_missing'} for name in COMPONENTS},
        'effective_round_trip_bps': fallback, 'configured_fallback_bps': fallback,
        'known_cost_subtotal_bps': None, 'fully_observed': False,
        'actual_execution_observed': False, 'cost_basis': 'configured_fallback',
        'profile_binding': None, 'missing_components': list(COMPONENTS),
        'checked_at': moment, 'entry_authority': False,
        'limitations': ['Bid/Ask is a public quote, not a fill or broker-account cost.',
            'Missing costs are unknown; the configured fallback is an assumption, not measured cost.',
            'Declared fee/slippage/funding are round-trip assumptions, not observed execution.']}
    if profile is None:
        return result
    try:
        normalized = normalize_profile(profile, now=moment)
        expected = candle_context(context['symbol'], context['timeframe'], context['provider'], context['source_id'])
    except (ValueError, TypeError, KeyError, OverflowError):
        result.update(reason='invalid_execution_profile_or_context')
        result['observed']['reason'] = result['reason']
        return result
    identity = {key: normalized[key] for key in ('venue', 'instrument', 'market_type')}
    profile_digest = hashlib.sha256(json.dumps(normalized, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    same_instrument = identity['instrument'] == expected['instrument']
    result['profile_binding'] = {**identity, 'profile_digest': profile_digest,
        'declared_at': normalized['declared_at'], 'candle_context': expected,
        'instrument_matches_candles': same_instrument,
        'quote_context_matches_profile': False}
    if not same_instrument:
        result.update(reason='execution_instrument_mismatch')
        result['observed']['reason'] = result['reason']
        return result
    components = {name: _declared_component(normalized, name) for name in COMPONENTS}
    observed = {'available': False, 'reason': quote_reason or 'quote_unavailable'}
    quote_qualified = False
    exact_profile = (identity['venue'] == expected['provider'] and identity['market_type'] == 'spot'
                     and expected['market_type'] == 'spot')
    if not exact_profile:
        observed['reason'] = 'profile_quote_mismatch'
    elif isinstance(quote, dict):
        try:
            if (quote.get('venue') != identity['venue'] or quote.get('instrument') != identity['instrument']
                    or quote.get('market_type') != 'spot'
                    or any(quote.get(key) != expected[key] for key in ('symbol', 'timeframe', 'source_id'))):
                raise ValueError('quote_context_mismatch')
            receipt = number(quote.get('received_at'))
            if receipt > moment + 5:
                raise ValueError('quote_receipt_in_future')
            if receipt <= 0 or moment - receipt >= QUOTE_TTL_SECONDS:
                raise ValueError('quote_stale')
            exchange = quote.get('exchange_time')
            if exchange is not None:
                exchange = number(exchange)
                if exchange > receipt + 5 or exchange <= 0 or moment - exchange >= QUOTE_TTL_SECONDS:
                    raise ValueError('exchange_quote_timestamp_stale_or_future')
            bid, ask = number(quote.get('bid')), number(quote.get('ask'))
            if bid <= 0 or ask < bid:
                raise ValueError('invalid_bid_ask')
            midpoint = bid + (ask - bid) / 2
            spread = (ask - bid) / midpoint * 10000.
            if not math.isfinite(spread):
                raise ValueError('invalid_bid_ask')
            observed = {key: quote.get(key) for key in ('venue', 'instrument', 'market_type',
                'symbol', 'timeframe', 'source_id', 'received_at', 'request_started_at',
                'exchange_time', 'timestamp_kind', 'endpoint', 'source_documentation', 'identity_basis')}
            observed.update(available=True, reason='fresh_public_bid_ask', bid=bid, ask=ask,
                midpoint=midpoint, spread_round_trip_bps=spread, age_seconds=max(0., moment-receipt),
                ttl_seconds=QUOTE_TTL_SECONDS, actual_execution_observed=False)
            declared_spread = components['spread']['bps']
            components['spread'] = {'status': 'observed', 'bps': spread,
                'budgeted_bps': max(spread, declared_spread) if declared_spread is not None else spread,
                'source': 'public_bid_ask', 'received_at': receipt, 'actual_execution_observed': False,
                'declared_floor_bps': declared_spread, 'reason': 'one_full_spread_per_round_trip'}
            quote_qualified = True
        except (ValueError, TypeError, KeyError, OverflowError) as error:
            reason = str(error)
            observed['reason'] = reason if re.fullmatch('[a-z_]{2,70}', reason) else 'invalid_quote'
    known = [component.get('budgeted_bps', component['bps']) for component in components.values()
             if component['bps'] is not None]
    subtotal = sum(known) if known else None
    result.update(available=bool(known), reason='measured_spread_plus_declared' if quote_qualified
        else 'declared_execution_profile' if known else observed['reason'], observed=observed,
        components=components, known_cost_subtotal_bps=subtotal,
        effective_round_trip_bps=max(fallback, subtotal) if subtotal is not None else fallback,
        cost_basis='measured_spread_plus_declared' if quote_qualified else 'declared_execution_profile' if known else 'configured_fallback',
        missing_components=[name for name, component in components.items() if component['bps'] is None])
    result['profile_binding']['quote_context_matches_profile'] = quote_qualified
    return result
