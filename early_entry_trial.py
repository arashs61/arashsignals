"""Narrow, opt-in technical admission trial for ETH 1h and 8h."""
import hashlib
import json
import math
import os


REVISION = 'eth_fresh_pivot_entry_v1'
DISABLED_GATE = 'early_level_not_reached'
MARKETS = frozenset({('BINANCE:ETHUSDT', '60'), ('BINANCE:ETHUSDT', '480')})
BLOCKED_CONTEXTS = frozenset({'ambiguous_direction', 'untrusted_market_data',
                              'higher_timeframes_incomplete', 'inconsistent_data_sources',
                              'insufficient_technical_history'})
PRICE_FIELDS = ('entry', 'stop', 'tp1', 'tp2', 'tp3')
REMAINING_EARLY_CHECKS = frozenset({
    'higher_timeframes_not_aligned', 'local_trend_incomplete', 'structural_stop_too_wide',
    'abnormal_signal_candle', 'ranging_market', 'cost_too_high_for_stop',
    'trend_overextended', 'insufficient_room', 'quality_votes_insufficient',
    'score_or_edge_insufficient',
})


def enabled():
    return os.getenv('ARASH_EARLY_ENTRY_TRIAL', '0') == '1'


def in_scope(symbol, timeframe):
    return (symbol.upper(), timeframe) in MARKETS


def _positive_number(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def apply(result, symbol, timeframe, *, enabled, trusted):
    """Leave other technical outcomes and the five price levels intact."""
    if not (enabled and trusted and in_scope(symbol, timeframe)):
        return result, None
    receipt = {'revision': REVISION, 'applied': False}
    if result.get('ready') or result.get('reason') in BLOCKED_CONTEXTS:
        return result, receipt
    candidate = result.get('candidate') or {}
    if (candidate.get('symbol') != symbol or candidate.get('timeframe') != timeframe
            or candidate.get('data_exact') is not True):
        return result, receipt
    evidence = candidate.get('entry_evidence') or {}
    if evidence.get('pivot_fresh') is not True or not _positive_number(evidence.get('pivot_price')):
        return result, receipt
    prices = tuple(candidate.get(field) for field in PRICE_FIELDS)
    if not all(_positive_number(price) for price in prices):
        return result, receipt
    entry, stop, first, second, third = prices
    side = candidate.get('side')
    if not (side == 'LONG' and stop < entry < first <= second <= third
            or side == 'SHORT' and stop > entry > first >= second >= third):
        return result, receipt
    routes = (candidate.get('entry_diagnostics') or {}).get('routes') or []
    for route in routes:
        checks = route.get('checks') or {}
        if (route.get('name') == 'EARLY' and route.get('missing') == [DISABLED_GATE]
                and checks.get(DISABLED_GATE) is False and REMAINING_EARLY_CHECKS.issubset(checks)
                and all(passed is True for code, passed in checks.items() if code != DISABLED_GATE)):
            receipt.update(applied=True, gate=DISABLED_GATE, original_reason=result.get('reason'))
            return {**result, 'ready':True, 'reason':'ready',
                    'candidate':{**candidate, 'setup_reason':'ready', 'preview_complete':True}}, receipt
    return result, receipt


def cohort_policy(base):
    """Keep the original policy identity for every strict admission."""
    policy = {**base, 'entry_filter_trial': REVISION}
    policy.pop('policy_id', None)
    policy['policy_id'] = hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
    return policy
