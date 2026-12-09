"""Bounded conditional scenario research, never a calibrated signal model.

Only a copied closed prefix is sampled. Generated paths are hypothetical and
must never become independent Audit, Forward, trade or model-training rows.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import re
import time

from performance import net_result
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe
from trade_tracker import TARGET_WEIGHTS, default_max_hold_bars, evaluate_tracking

REVISION = 'closed_prefix_block_scenarios_v48'
PATHS = 128
BLOCK_LENGTH = 4
MAX_PREFIX = 768
MIN_RETURNS = 64
MAX_HORIZON = 48
MAX_SNAPSHOT_AGE = 300


def _number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('invalid_number')
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError('invalid_number') from None
    if not math.isfinite(result):
        raise ValueError('invalid_number')
    return result


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
        allow_nan=False).encode()).hexdigest()


def _identity(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', value))


def freeze_input(status, symbol, timeframe, candles, *, now=None):
    """Validate and copy a fresh exact analysis without consulting any archive."""
    moment = _number(time.time() if now is None else now)
    frame = normalize_timeframe(timeframe)
    seconds = TIMEFRAME_SECONDS[frame]
    if (not isinstance(status, dict) or status.get('exact') is not True
            or status.get('sources_consistent') is not True):
        raise ValueError('exact_consistent_source_required')
    if not isinstance(symbol, str) or not re.fullmatch(r'[A-Za-z0-9:._/-]{2,80}', symbol):
        raise ValueError('invalid_symbol')
    evaluated_at = _number(status.get('evaluated_at'))
    if evaluated_at > moment + 5 or moment - evaluated_at > MAX_SNAPSHOT_AGE:
        raise ValueError('context_stale')
    identity = {key: status.get(key) for key in
        ('source_id', 'provider_key', 'configuration_id', 'recipe_id', 'input_digest')}
    if not all(_identity(value) for value in identity.values()):
        raise ValueError('input_identity_missing')
    policy = status.get('policy')
    if not isinstance(policy, dict) or not _identity(policy.get('policy_id')):
        raise ValueError('policy_identity_missing')
    candidate = status.get('candidate')
    if not isinstance(candidate, dict):
        raise ValueError('candidate_unavailable')
    if candidate.get('symbol', symbol).upper() != symbol.upper() or normalize_timeframe(candidate.get('timeframe', frame)) != frame:
        raise ValueError('candidate_context_mismatch')
    side = {'BUY': 'LONG', 'SELL': 'SHORT', 'LONG': 'LONG', 'SHORT': 'SHORT'}.get(str(candidate.get('side', '')).upper())
    if not side:
        raise ValueError('invalid_side')
    plan = {'side': side, 'symbol': symbol.upper(), 'timeframe': frame}
    for key in ('entry', 'stop', 'tp1', 'tp2', 'tp3'):
        plan[key] = _number(candidate.get(key))
        if plan[key] <= 0:
            raise ValueError('invalid_plan_price')
    entry, stop, t1, t2, t3 = (plan[k] for k in ('entry', 'stop', 'tp1', 'tp2', 'tp3'))
    if not (stop < entry < t1 <= t2 <= t3 if side == 'LONG' else stop > entry > t1 >= t2 >= t3):
        raise ValueError('invalid_plan_geometry')
    last = _number(status.get('last_closed_time'))
    signal_time = _number(candidate.get('signal_time'))
    if signal_time != last + seconds or signal_time > moment:
        raise ValueError('candidate_origin_mismatch')
    if moment >= signal_time + seconds:
        raise ValueError('context_stale')
    hold = _number(candidate.get('max_hold_bars') or default_max_hold_bars(frame, TIMEFRAME_SECONDS))
    if hold != int(hold) or not 1 <= hold <= 1200:
        raise ValueError('invalid_holding_horizon')
    plan.update(signal_time=int(signal_time), max_hold_bars=int(hold))
    # This API receives only confirmed bars. Reject a contaminated prefix rather
    # than silently dropping future/in-progress rows that would change identity.
    if not isinstance(candles, (list, tuple)) or not MIN_RETURNS + 1 <= len(candles) <= 100000:
        raise ValueError('insufficient_closed_prefix')
    prefix = []
    for raw in candles[-MAX_PREFIX:]:
        if not isinstance(raw, dict):
            raise ValueError('invalid_closed_prefix')
        stamp = _number(raw.get('time'))
        if stamp != int(stamp) or stamp <= 0 or stamp > last or stamp + seconds > moment:
            raise ValueError('future_or_incomplete_candle')
        row = {'time': int(stamp)}
        for key in ('open', 'high', 'low', 'close'):
            row[key] = _number(raw.get(key))
            if row[key] <= 0:
                raise ValueError('invalid_candle_price')
        row['volume'] = _number(raw.get('volume', 0))
        if (row['volume'] < 0 or row['low'] > min(row['open'], row['close'])
                or row['high'] < max(row['open'], row['close']) or row['low'] > row['high']):
            raise ValueError('invalid_candle_geometry')
        if prefix and row['time'] != prefix[-1]['time'] + seconds:
            raise ValueError('noncontiguous_closed_prefix')
        prefix.append(row)
    if prefix[-1]['time'] != last:
        raise ValueError('prefix_origin_mismatch')
    costs = status.get('execution_costs')
    if not isinstance(costs, dict):
        raise ValueError('execution_cost_assumption_missing')
    bps = _number(costs.get('effective_round_trip_bps'))
    if not 0 <= bps <= 5000 or not _identity(costs.get('cost_basis')):
        raise ValueError('invalid_execution_cost_assumption')
    binding = {**identity, 'symbol': symbol.upper(), 'timeframe': frame,
        'policy_id': policy['policy_id'], 'last_closed_time': int(last),
        'prefix_digest': _digest(prefix), 'plan_digest': _digest(plan),
        'revision': REVISION, 'cost_assumption_digest': _digest({
            'round_trip_bps': bps, 'cost_basis': costs['cost_basis']})}
    return {'context_id': _digest(binding), 'binding': binding, 'plan': plan,
        'candles': prefix, 'evaluated_at': evaluated_at,
        'expires_at': int(signal_time + seconds),
        'cost_assumption': {'round_trip_bps': bps, 'basis': costs['cost_basis'],
            'actual_execution_observed': costs.get('actual_execution_observed') is True,
            'fully_observed': costs.get('fully_observed') is True}}


def _paths(snapshot):
    prefix, plan = snapshot['candles'], snapshot['plan']
    ratios = []
    for previous, bar in zip(prefix, prefix[1:]):
        ratios.append({key: bar[key] / previous['close'] for key in ('open', 'high', 'low', 'close')})
    horizon = min(plan['max_hold_bars'], MAX_HORIZON)
    seconds = TIMEFRAME_SECONDS[plan['timeframe']]
    rng = random.Random(int(snapshot['context_id'][:16], 16))
    for _ in range(PATHS):
        path, anchor = [], prefix[-1]['close']
        while len(path) < horizon:
            start = rng.randrange(0, len(ratios) - BLOCK_LENGTH + 1)
            for relative in ratios[start:start + BLOCK_LENGTH]:
                if len(path) >= horizon:
                    break
                row = {key: anchor * relative[key] for key in ('open', 'high', 'low', 'close')}
                row['time'] = plan['signal_time'] + len(path) * seconds
                row['volume'] = 0.
                if not all(math.isfinite(row[key]) and row[key] > 0 for key in ('open', 'high', 'low', 'close')):
                    raise ValueError('path_numeric_overflow')
                path.append(row)
                anchor = row['close']
        yield path


def evaluate_paths(plan, paths, round_trip_bps):
    """Evaluate bounded synthetic paths with the production conservative tracker."""
    bps = _number(round_trip_bps)
    if not 0 <= bps <= 10000:
        raise ValueError('invalid_execution_cost_assumption')
    counts = dict(paths=0, activated=0, invalidated=0, terminal=0, unresolved=0,
        stopped=0, ambiguous=0, tp1=0, tp2=0, tp3=0, net_positive=0, stress_net_positive=0)
    results, stressed = [], []
    for path in paths:
        if counts['paths'] >= PATHS or not 1 <= len(path) <= MAX_HORIZON:
            raise ValueError('scenario_resource_limit')
        counts['paths'] += 1
        state, events = evaluate_tracking(plan, None, path,
            path[-1]['time'] + TIMEFRAME_SECONDS[plan['timeframe']], TIMEFRAME_SECONDS)
        counts['activated'] += bool(state.get('entry_hit_at'))
        counts['invalidated'] += state['status'] == 'INVALIDATED'
        counts['unresolved'] += state['status'] in {'PENDING_ENTRY', 'OPEN', 'PARTIAL'}
        counts['stopped'] += state['status'] == 'STOPPED'
        counts['ambiguous'] += bool(state.get('ambiguous'))
        for stage in (1, 2, 3):
            counts['tp' + str(stage)] += state['target_stage'] >= stage
        row = {**plan, **state, 'round_trip_cost_bps': bps}
        net, _ = net_result(row)
        stress, _ = net_result({**row, 'round_trip_cost_bps': 2 * bps})
        if net is not None:
            counts['terminal'] += 1
            results.append(net)
            stressed.append(stress)
            counts['net_positive'] += net > 1e-9
            counts['stress_net_positive'] += stress > 1e-9
    denominator = counts['paths']
    fractions = {key + '_fraction_of_paths': counts[key] / denominator if denominator else None
        for key in ('activated', 'invalidated', 'unresolved', 'stopped', 'tp1', 'tp2', 'tp3', 'net_positive', 'stress_net_positive')}
    return {'counts': counts, 'fractions': fractions,
        'terminal_mean_net_r': sum(results) / len(results) if results else None,
        'terminal_worst_net_r': min(results) if results else None,
        'terminal_mean_double_cost_net_r': sum(stressed) / len(stressed) if stressed else None,
        'terminal_metrics_exclude_unresolved_and_invalidated': True}


def run_scenario(snapshot):
    """Fixed simulation, no fitting, external calls, promotion or ledger writes."""
    # Rebuild from immutable copied inputs to detect inconsistent private use.
    if not isinstance(snapshot, dict) or snapshot.get('context_id') != _digest(snapshot.get('binding')):
        raise ValueError('invalid_frozen_context')
    if (_digest(snapshot['candles']) != snapshot['binding']['prefix_digest']
            or _digest(snapshot['plan']) != snapshot['binding']['plan_digest']):
        raise ValueError('frozen_input_changed')
    costs = snapshot['cost_assumption']
    if _digest({'round_trip_bps': costs['round_trip_bps'], 'cost_basis': costs['basis']}) != snapshot['binding']['cost_assumption_digest']:
        raise ValueError('frozen_input_changed')
    plan = snapshot['plan']
    return {'revision': REVISION, 'context_id': snapshot['context_id'],
        'plan_binding': copy.deepcopy(snapshot['binding']),
        'plan': copy.deepcopy(plan),
        'configuration': {'paths': PATHS, 'block_length': BLOCK_LENGTH,
            'prefix_bars': len(snapshot['candles']), 'horizon_bars': min(plan['max_hold_bars'], MAX_HORIZON),
            'plan_holding_bars': plan['max_hold_bars'], 'target_weights': list(TARGET_WEIGHTS),
            'stop_first_when_ambiguous': True, 'next_open_entry': True,
            'continuous_24h_timestamps': True, 'double_cost_stress': True},
        'cost_assumption': copy.deepcopy(snapshot['cost_assumption']),
        'metrics': evaluate_paths(plan, _paths(snapshot), snapshot['cost_assumption']['round_trip_bps']),
        'entry_authority': False, 'calibrated_probability': False,
        'independent_market_observations': 0, 'audit_samples': 0, 'forward_samples': 0,
        'limitations': ['Conditional block-bootstrap scenarios are not calibrated winning probabilities.',
            'This is the fresh analysis plan; an older held chart plan has a different binding.',
            'Historical patterns may not represent the next market regime.',
            'Unresolved and invalidated paths are excluded from terminal-only metrics.',
            'Execution costs and double-cost stress are assumptions, not observed broker fills.',
            'Simulation paths never qualify an entry or replace prospective market evidence.']}
