"""Execution-time reward/risk diagnostics for a frozen plan; shadow research only.

An executable price is observed at entry time. It must never be supplied to a
model as a feature available at the earlier signal decision. This module neither
changes a saved plan nor reclassifies its recorded loss as a non-trade. Costs
use the same declared constant round-trip bps approximation as trade research.
"""
from collections import Counter
import copy
import hashlib
import json
import math

from timeframes import TIMEFRAME_SECONDS, normalize_timeframe
from trade_tracker import parse_utc_timestamp

REVISION = 'entry_execution_quality_v51'
MINIMUM_NET_TP1_REWARD_RISK = 1.0
MINIMUM_NET_REWARD_RISK_RETENTION = .8
MAX_RECORDS = 100000
MAX_ORIGINS = 4000
CONTEXT_KEYS = ('symbol', 'timeframe', 'provider', 'source_id', 'policy_id')
PRICES = ('entry', 'stop', 'tp1', 'tp2', 'tp3')
TERMINAL = {'STOPPED', 'TARGET_COMPLETE', 'TIME_EXIT'}
NO_FILL = {'INVALIDATED', 'EXPIRED'}
DISCLAIMER = (
    'Historical execution-time diagnostics on fixed independent opportunities, '
    'not a complete portfolio strategy, broker execution or fresh Forward. '
    'The fixed thresholds are hypotheses, not optimized or validated rules. '
    'Original trades, stops, targets and outcomes remain unchanged.')


def policy():
    """A fresh copy of the predeclared policy; callers cannot tune this fit."""
    return {'revision': REVISION,
        'minimum_net_tp1_reward_risk': MINIMUM_NET_TP1_REWARD_RISK,
        'minimum_net_reward_risk_retention': MINIMUM_NET_REWARD_RISK_RETENTION,
        'reward_risk_definition': '(tp1_reward_minus_round_trip_cost)/(stop_risk_plus_round_trip_cost)',
        'tp1_net_r_definition': '(tp1_reward_minus_round_trip_cost)/stop_price_risk',
        'cost_model': 'declared_round_trip_bps_at_execution_price',
        'input_availability': 'execution_time_only_not_earlier_model_feature',
        'thresholds_fitted': False, 'shadow_only': True,
        'changes_original_prices': False, 'order_execution_authority': False}


def _number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('invalid_number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('invalid_number')
    return value


def _timestamp(value):
    if isinstance(value, bool):
        raise ValueError('invalid_timestamp')
    if isinstance(value, str) and not value.replace('.', '', 1).isdigit():
        value = parse_utc_timestamp(value)
    stamp = _number(value)
    if stamp <= 0 or stamp != int(stamp):
        raise ValueError('invalid_timestamp')
    return int(stamp)


def _context(context):
    if not isinstance(context, dict):
        raise ValueError('invalid_context')
    result = {}
    for key in CONTEXT_KEYS:
        value = context.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > 200:
            raise ValueError('invalid_context')
        result[key] = value
    if normalize_timeframe(result['timeframe']) != result['timeframe']:
        raise ValueError('noncanonical_timeframe')
    return result


def _cost(value):
    try:
        value = _number(value)
        if not 0 <= value <= 600:
            raise ValueError()
        return value
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError('missing_or_invalid_cost') from exc


def _binding(candidate, context):
    if not isinstance(candidate, dict):
        raise ValueError('invalid_candidate')
    prices = {key: _number(candidate[key]) for key in PRICES}
    side = candidate.get('side')
    e, s, a, b, c = [prices[key] for key in PRICES]
    if min(prices.values()) <= 0 or not (
            s < e < a <= b <= c if side == 'LONG' else
            s > e > a >= b >= c if side == 'SHORT' else False):
        raise ValueError('invalid_geometry')
    bound = {**prices, 'side': side}
    for key in ('symbol', 'timeframe', 'signal_time', 'policy_id', 'data_provider', 'source_id'):
        if key in candidate:
            bound[key] = copy.deepcopy(candidate[key])
    if candidate.get('signal_time') is not None:
        bound['signal_time'] = _timestamp(candidate['signal_time'])
    if candidate.get('timeframe') is not None:
        if normalize_timeframe(candidate['timeframe']) != candidate['timeframe']:
            raise ValueError('noncanonical_timeframe')
    if context is not None:
        cohort = _context(context)
        for candidate_key, context_key in (
                ('symbol', 'symbol'), ('timeframe', 'timeframe'),
                ('data_provider', 'provider'), ('source_id', 'source_id'),
                ('policy_id', 'policy_id')):
            if candidate_key in candidate and candidate[candidate_key] != cohort[context_key]:
                raise ValueError('context_mismatch')
        bound['context'] = cohort
    return bound


def assess_entry_quality(candidate, execution_price, cost_bps, *, context=None,
                         observed_at=None, execution_open_time=None):
    """Assess a hypothetical execution without changing frozen plan geometry.

    ``cost_bps`` is required even for a known zero-cost assumption. When given,
    the source context is bound to any identities already present in the plan;
    no source, quote or broker execution is independently verified here. The
    optional times reject a quote opening before its recorded observation or
    decision. Publication/closed-candle checks remain the caller's obligation.
    """
    result = {'revision': REVISION, 'available': False, 'passed': False,
        'reason': 'invalid_execution_quality_input', 'reasons': [],
        'shadow_only': True, 'entry_authority': False,
        'geometry_unchanged': True, 'policy': policy(),
        'plan_binding': None, 'metrics': None,
        'input_timing': {'execution_open_time': None, 'observed_at': None},
        'price_source_independently_verified': False}
    try:
        bound = _binding(candidate, context)
        result['plan_binding'] = bound
        costs = _cost(cost_bps)
        if ('round_trip_cost_bps' in candidate
                and not math.isclose(_cost(candidate['round_trip_cost_bps']), costs,
                                     rel_tol=0, abs_tol=1e-10)):
            raise ValueError('cost_binding_mismatch')
        if execution_price is None:
            raise ValueError('execution_price_unavailable')
        execution = _number(execution_price)
        if execution <= 0:
            raise ValueError('invalid_execution_price')
        if (observed_at is None) != (execution_open_time is None):
            raise ValueError('incomplete_execution_timing')
        if observed_at is not None:
            observation = _number(observed_at)
            opening = _timestamp(execution_open_time)
            if observation <= 0 or opening < observation:
                raise ValueError('execution_precedes_observation')
            if bound.get('signal_time') and opening < bound['signal_time']:
                raise ValueError('execution_precedes_decision')
            result['input_timing'] = {'observed_at': observation, 'execution_open_time': opening}
        entry, stop, tp1 = bound['entry'], bound['stop'], bound['tp1']
        sign = 1 if bound['side'] == 'LONG' else -1
        if (execution - stop) * sign <= 0:
            raise ValueError('execution_at_or_beyond_stop')
        if (tp1 - execution) * sign <= 0:
            raise ValueError('execution_at_or_beyond_tp1')
        planned_risk, actual_risk = abs(entry - stop), abs(execution - stop)
        planned_reward, actual_reward = (tp1 - entry) * sign, (tp1 - execution) * sign
        planned_cost, actual_cost = entry * costs / 10000, execution * costs / 10000
        original_rr = (planned_reward - planned_cost) / (planned_risk + planned_cost)
        actual_rr = (actual_reward - actual_cost) / (actual_risk + actual_cost)
        retention = actual_rr / original_rr if original_rr > 0 else None
        reasons = []
        if original_rr <= 0:
            reasons.append('original_net_tp1_reward_nonpositive')
        if actual_rr < MINIMUM_NET_TP1_REWARD_RISK - 1e-12:
            reasons.append('net_tp1_reward_risk_below_minimum')
        if retention is None or retention < MINIMUM_NET_REWARD_RISK_RETENTION - 1e-12:
            reasons.append('net_reward_risk_retention_below_minimum')
        metrics = {
            'execution_price': execution, 'round_trip_cost_bps': costs,
            'planned_price_risk': planned_risk, 'execution_price_risk': actual_risk,
            'planned_tp1_reward': planned_reward, 'execution_tp1_reward': actual_reward,
            'planned_round_trip_cost': planned_cost, 'execution_round_trip_cost': actual_cost,
            'planned_gross_tp1_r': planned_reward / planned_risk,
            'execution_gross_tp1_r': actual_reward / actual_risk,
            'planned_tp1_net_r': (planned_reward - planned_cost) / planned_risk,
            'execution_tp1_net_r': (actual_reward - actual_cost) / actual_risk,
            'planned_net_tp1_reward_risk': original_rr,
            'execution_net_tp1_reward_risk': actual_rr,
            'net_reward_risk_retention': retention,
            'price_change_from_plan': execution - entry,
        }
        if not all(value is None or math.isfinite(value) for value in metrics.values()):
            raise ValueError('nonfinite_execution_metrics')
        result.update(available=True, passed=not reasons, reasons=reasons,
            reason=reasons[0] if reasons else 'execution_quality_passed', metrics=metrics)
    except (ValueError, TypeError, KeyError, OverflowError, AttributeError) as exc:
        known = {'invalid_candidate', 'invalid_geometry', 'invalid_context',
            'noncanonical_timeframe', 'context_mismatch', 'invalid_number',
            'invalid_timestamp', 'missing_or_invalid_cost', 'cost_binding_mismatch',
            'invalid_execution_price', 'incomplete_execution_timing',
            'execution_price_unavailable',
            'execution_precedes_observation', 'execution_precedes_decision',
            'execution_at_or_beyond_stop', 'execution_at_or_beyond_tp1',
            'nonfinite_execution_metrics'}
        reason = str(exc) if str(exc) in known else 'invalid_execution_quality_input'
        result.update(reason=reason, reasons=[reason], available=False, passed=False)
    return result


def _summary(values):
    values = list(values)
    n = len(values)
    wins = sum(value > 1e-9 for value in values)
    losses = sum(value < -1e-9 for value in values)
    positive = sum(value for value in values if value > 1e-9)
    negative = -sum(value for value in values if value < -1e-9)
    return {'qualified_closed_opportunities': n, 'wins': wins, 'losses': losses,
        'breakeven': n - wins - losses, 'net_r': sum(values),
        'mean_net_r': sum(values) / n if n else None,
        'win_rate': wins / n if n else None,
        'profit_factor': positive / negative if negative > 1e-12 else None}


def compare_entry_quality(records, *, context, as_of, round_trip_cost_bps=None):
    """Compare a fixed entry filter on common independent frozen opportunities.

    This is an execution-time opportunity proxy, not a trading-strategy replay:
    both arms reserve the original maximum horizon, even for rejected, no-fill,
    open or excluded outcomes. Rejection never releases extra opportunities.
    Next-open fills are consulted only after this outcome-blind schedule is set.
    The comparison does not modify records or re-label an actual recorded trade.
    """
    cohort, cutoff = _context(context), _timestamp(as_of)
    if not isinstance(records, (list, tuple)) or len(records) > MAX_RECORDS:
        raise ValueError('invalid_or_oversized_records')
    expected_cost = _cost(round_trip_cost_bps) if round_trip_cost_bps is not None else None
    seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
    pool, seen, duplicate_count, cost_values = [], {}, 0, set()
    for raw in records:
        if not isinstance(raw, dict) or _context(raw.get('context')) != cohort:
            raise ValueError('execution_comparison_context_mismatch')
        candidate = raw.get('candidate')
        if not isinstance(candidate, dict):
            raise ValueError('execution_comparison_missing_candidate')
        decision = _timestamp(raw.get('decision_time'))
        if _timestamp(candidate.get('signal_time')) != decision:
            raise ValueError('execution_comparison_decision_mismatch')
        if decision <= cutoff:
            try:
                known_cost = _cost(candidate.get('round_trip_cost_bps'))
            except ValueError:
                known_cost = None
            if known_cost is not None:
                if expected_cost is not None and not math.isclose(known_cost, expected_cost,
                        rel_tol=0, abs_tol=1e-10):
                    raise ValueError('execution_comparison_cost_mismatch')
                cost_values.add(known_cost)
                if len(cost_values) > 1:
                    raise ValueError('execution_comparison_mixed_costs')
        hold = candidate.get('max_hold_bars')
        if type(hold) is not int or not 1 <= hold <= 1200:
            raise ValueError('execution_comparison_invalid_hard_cap')
        first = _timestamp(candidate.get('first_eligible_open',
            candidate.get('tracking_expected_first_open', decision)))
        if first < decision or (first - decision) % seconds:
            raise ValueError('execution_comparison_invalid_entry_time')
        identifier = raw.get('id')
        if isinstance(identifier, bool) or not isinstance(identifier, (str, int)) or not str(identifier):
            raise ValueError('execution_comparison_invalid_id')
        digest = hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        if str(identifier) in seen:
            if seen[str(identifier)] != digest:
                raise ValueError('execution_comparison_duplicate_conflict')
            duplicate_count += 1
            continue
        seen[str(identifier)] = digest
        if decision <= cutoff:
            pool.append((decision, str(identifier), first, first + hold * seconds, raw))
    pool.sort(key=lambda item: (item[0], item[1]))
    independent, busy = [], 0
    for item in pool:
        decision, _, _, end, _ = item
        if decision >= busy:
            independent.append(item)
            busy = end
    if len(independent) > MAX_ORIGINS:
        raise ValueError('execution_comparison_origin_limit')
    baseline, admitted, baseline_stress, admitted_stress = [], [], [], []
    rejected, decisions, exclusions = [], Counter(), Counter()
    evidence, available, pass_count = [], 0, 0
    for decision, identifier, first, _, row in independent:
        candidate, state = row['candidate'], row.get('tracking') or {}
        cost = candidate.get('round_trip_cost_bps')
        try:
            cost_value = _cost(cost)
            if expected_cost is not None and not math.isclose(cost_value, expected_cost, rel_tol=0, abs_tol=1e-10):
                raise ValueError('execution_comparison_cost_mismatch')
            cost_values.add(cost_value)
            if len(cost_values) > 1:
                raise ValueError('execution_comparison_mixed_costs')
        except (ValueError, TypeError, OverflowError) as exc:
            if str(exc) in {'execution_comparison_cost_mismatch', 'execution_comparison_mixed_costs'}:
                raise
        status = state.get('status')
        detail = {'id': identifier, 'decision_time': decision,
            'quality_available': False, 'quality_passed': False,
            'qualified_closed': False, 'net_r': None}
        if first > cutoff:
            exclusions['entry_not_yet_observable'] += 1
            detail['reason'] = 'entry_not_yet_observable'
            evidence.append(detail)
            continue
        if status in NO_FILL:
            no_fill_end = row.get('label_end_time')
            if no_fill_end is not None and _timestamp(no_fill_end) > cutoff:
                exclusions['not_mature_as_of'] += 1
                detail['reason'] = 'not_mature_as_of'
                evidence.append(detail)
                continue
            exclusions['no_fill'] += 1
            detail['reason'] = 'no_fill'
            evidence.append(detail)
            continue
        fill_time = parse_utc_timestamp(state.get('entry_hit_at'))
        if fill_time != first:
            exclusions['missing_or_invalid_next_open_fill'] += 1
            detail['reason'] = 'missing_or_invalid_next_open_fill'
            evidence.append(detail)
            continue
        quality = assess_entry_quality(candidate, state.get('entry_fill'), cost,
            context=cohort, observed_at=first, execution_open_time=first)
        decisions[quality['reason']] += 1
        available += quality['available']
        pass_count += quality['passed']
        detail.update(quality_available=quality['available'], quality_passed=quality['passed'],
            reason=quality['reason'], metrics=quality['metrics'])
        if not quality['available']:
            exclusions['execution_quality_unavailable'] += 1
            evidence.append(detail)
            continue
        if status not in TERMINAL or not row.get('label_end_time'):
            exclusions['open_or_censored'] += 1
            evidence.append(detail)
            continue
        try:
            label_end = _timestamp(row['label_end_time'])
            closed_at = parse_utc_timestamp(state.get('closed_at'))
            if label_end > cutoff:
                reason = 'not_mature_as_of'
            elif row.get('eligible') is not True or row.get('exclusion_reason') or state.get('ambiguous'):
                reason = str(row.get('exclusion_reason') or 'unqualified_or_ambiguous_outcome')
            elif not closed_at or label_end != closed_at + seconds or closed_at < first or (closed_at - first) % seconds:
                reason = 'invalid_terminal_timing'
            elif closed_at >= first + candidate['max_hold_bars'] * seconds:
                reason = 'terminal_after_original_horizon'
            else:
                net, gross = _number(row.get('net_r')), _number(state.get('gross_r'))
                actual_cost_r = quality['metrics']['execution_round_trip_cost'] / quality['metrics']['execution_price_risk']
                if abs(net) > 100 or not math.isclose(net, gross - actual_cost_r, rel_tol=0, abs_tol=1e-8):
                    reason = 'net_label_cost_mismatch'
                else:
                    reason = ''
        except (ValueError, TypeError, KeyError, OverflowError):
            reason = 'invalid_terminal_evidence'
        if reason:
            exclusions[reason] += 1
        else:
            detail.update(qualified_closed=True, net_r=net)
            baseline.append(net)
            baseline_stress.append(gross - 2 * actual_cost_r)
            if quality['passed']:
                admitted.append(net)
                admitted_stress.append(gross - 2 * actual_cost_r)
            else:
                rejected.append(net)
        evidence.append(detail)
    total = len(baseline)
    comparison_cost = expected_cost if expected_cost is not None else next(iter(cost_values), None)
    return {'revision': REVISION, 'context': cohort, 'as_of': cutoff,
        'mode': 'historical_execution_time_opportunity_proxy', 'policy': policy(),
        'entry_authority': False, 'shadow_only': True,
        'historical_exploration': True, 'fresh_independent_validation': False,
        'statistical_superiority_established': False, 'automatic_promotion': False,
        'full_trading_strategy_replayed': False,
        'schedule': 'common_original_maximum_horizon_before_outcome_filtering',
        'costs': {'round_trip_cost_bps': comparison_cost,
            'historical_execution_observations': False,
            'double_cost_stress_keeps_original_selections': True},
        'input_records': len(records), 'duplicate_records': duplicate_count,
        'candidates_as_of': len(pool), 'independent_opportunities': len(independent),
        'overlapping_opportunities_skipped': len(pool) - len(independent),
        'quality_available': available, 'quality_passed': pass_count,
        'quality_rejected': available - pass_count,
        'decision_reasons': dict(sorted(decisions.items())),
        'exclusions': dict(sorted(exclusions.items())),
        'baseline': _summary(baseline), 'quality_filter': _summary(admitted),
        'rejected_counterfactual_outcomes': _summary(rejected),
        'double_cost_stress': {'baseline': _summary(baseline_stress),
            'quality_filter': _summary(admitted_stress)},
        'opportunity_comparison': {'qualified_common_denominator': total,
            'baseline_net_r_per_opportunity': sum(baseline) / total if total else None,
            'filtered_net_r_per_opportunity': sum(admitted) / total if total else None,
            'net_r_delta': sum(admitted) - sum(baseline) if total else None,
            'abstention_assumed_zero_return': True,
            'not_account_equity_or_strategy_profit': True},
        'origins': evidence, 'disclaimer': DISCLAIMER}
