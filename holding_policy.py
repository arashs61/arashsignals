"""Bounded numerical holding-policy challenger; never an entry/order authority.

All choices shorten the original hard cap. Labels replay the production tracker
on one frozen geometry and complete exact-source OHLC horizon. Independent
origins and chronological partitions are selected before outcome filtering.
The Audit is historical exploration, not prospective or broker profit evidence.
"""
from bisect import bisect_left
from collections import Counter
import copy
import math

import numpy as np

from timeframes import TIMEFRAME_SECONDS
from trade_archive import source_context, validate_closed_bars
from trade_outcome_model import (FEATURE_NAMES, MAX_AGE_SECONDS, _context,
    _feature_vector, _fit_return, _lower_bound, _number, _seal, _timestamp,
    _trade_metrics)

REVISION = 'bounded_holding_return_v49'
FRACTIONS = (.25, .5, .75, 1.)
PENALTIES = (10., 1., .1)
MINIMUM = {'train': 60, 'development': 20, 'audit': 30}
MAX_ORIGINS = 2000
MAX_BARS = 64000
PARTITIONS = ('train', 'development', 'audit')


def horizons(max_hold_bars):
    if type(max_hold_bars) is not int or not 1 <= max_hold_bars <= 1200:
        raise ValueError('invalid_holding_hard_cap')
    return sorted({max(1, min(max_hold_bars, int(round(max_hold_bars * ratio))))
                   for ratio in FRACTIONS})


def _cohort(value):
    result = _context(value)
    source = source_context(result)
    if any(result[key] != source[key] for key in source):
        raise ValueError('holding_context_not_canonical')
    return result


def _cancelled(callback):
    if callback and callback():
        raise ValueError('research_cancelled')


def _origins(samples, *, cancelled=None):
    """Common maximum occupancy is reserved even for invalid/censored labels."""
    if not isinstance(samples, (list, tuple)) or len(samples) > MAX_BARS:
        raise ValueError('invalid_holding_samples')
    pool = []
    for raw in samples:
        _cancelled(cancelled)
        if not isinstance(raw, dict):
            raise ValueError('invalid_holding_origin')
        stamp = _timestamp(raw['decision_time'])
        hold = raw['max_hold_bars']
        horizons(hold)
        frame = _cohort(raw['context'])['timeframe']
        identifier = raw.get('id')
        if isinstance(identifier, bool) or not isinstance(identifier, (str, int)) or not str(identifier):
            raise ValueError('invalid_holding_origin_id')
        pool.append((stamp, str(identifier), stamp + hold * TIMEFRAME_SECONDS[frame], raw))
    pool.sort(key=lambda value: (value[0], value[1]))
    selected = []; busy = 0; seen = set()
    for stamp, identifier, occupied, raw in pool:
        if identifier in seen:
            raise ValueError('duplicate_holding_origin')
        seen.add(identifier)
        if stamp < busy:
            continue
        selected.append(raw); busy = occupied
    # Keep a recent, outcome-blind window after reserving the complete schedule.
    # An old first window must not make every future refresh permanently stale.
    return selected[-MAX_ORIGINS:]


def replay_samples(records, candles, *, context, round_trip_cost_bps, as_of,
                   cancelled=None):
    """Build one complete common-horizon counterfactual per scheduled origin."""
    cohort = _cohort(context); now = _timestamp(as_of)
    if not isinstance(candles, (list, tuple)) or len(candles) > MAX_BARS:
        raise ValueError('holding_bar_limit')
    costs = _number(round_trip_cost_bps)
    if not 0 <= costs <= 600:
        raise ValueError('invalid_holding_cost')
    rows = validate_closed_bars(candles, cohort, now=now)
    rows.sort(key=lambda row: row['time'])
    stamps = [row['time'] for row in rows]
    if len(set(stamps)) != len(stamps):
        raise ValueError('duplicate_holding_bars')
    prepared = []
    for record in records:
        if record.get('context') != cohort:
            raise ValueError('holding_context_mismatch')
        candidate = record.get('candidate') or {}
        prepared.append({**record, 'max_hold_bars': candidate.get('max_hold_bars')})
    scheduled = _origins(prepared, cancelled=cancelled)
    result = []; seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
    from trade_research import label_candidate
    for raw in scheduled:
        _cancelled(cancelled)
        decision = _timestamp(raw['decision_time']); hold = raw['max_hold_bars']
        sample = {'id': str(raw['id']), 'context': copy.deepcopy(raw['context']),
            'decision_time': decision, 'max_hold_bars': hold,
            'round_trip_cost_bps': costs,
            'label_end_time': decision + hold * seconds,
            'features': copy.deepcopy(raw.get('features')),
            'eligible': False, 'complete_horizon': False,
            'exclusion_reason': '', 'arms': []}
        result.append(sample)
        if raw['context'] != cohort:
            sample['exclusion_reason'] = 'context_mismatch'; continue
        start = bisect_left(stamps, decision); future = rows[start:start + hold]
        if (sample['label_end_time'] > now or len(future) != hold
                or any(row['time'] != decision + i * seconds for i, row in enumerate(future))):
            sample['exclusion_reason'] = 'common_horizon_incomplete'; continue
        sample['complete_horizon'] = True
        if raw.get('exclusion_reason') == 'decision_history_gap':
            sample['exclusion_reason'] = 'decision_history_gap'; continue
        try:
            _feature_vector(sample['features'])
            candidate = copy.deepcopy(raw['candidate'])
            if (candidate.get('symbol') != cohort['symbol']
                    or candidate.get('timeframe') != cohort['timeframe']
                    or _timestamp(candidate.get('signal_time')) != decision
                    or not math.isclose(_number(candidate.get('round_trip_cost_bps')), costs, abs_tol=1e-10)):
                raise ValueError('candidate_context_mismatch')
            for cap in horizons(hold):
                _cancelled(cancelled)
                plan = {**candidate, 'max_hold_bars': cap}
                labeled = label_candidate(plan, future, context=cohort,
                    round_trip_cost_bps=costs, as_of=sample['label_end_time'],
                    features=sample['features'])
                if not labeled['eligible']:
                    raise ValueError(labeled['exclusion_reason'] or 'unqualified_holding_arm')
                sample['arms'].append({'max_hold_bars': cap,
                    'net_r': labeled['net_r'], 'cost_r': labeled['cost_r'],
                    'terminal_status': labeled['tracking']['status'],
                    'outcome_end_time': labeled['label_end_time']})
            sample['eligible'] = True
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            if str(exc) == 'research_cancelled':
                raise
            sample['exclusion_reason'] = str(exc) if isinstance(exc, ValueError) else 'invalid_holding_record'
            sample['arms'] = []
    return result


def _qualified(raw, cohort, hold, costs_bps, as_of):
    if (raw.get('context') != cohort or raw.get('max_hold_bars') != hold
            or raw.get('eligible') is not True or raw.get('complete_horizon') is not True
            or raw.get('exclusion_reason')):
        raise ValueError('unqualified_common_horizon')
    if not math.isclose(_number(raw.get('round_trip_cost_bps')), costs_bps, abs_tol=1e-10):
        raise ValueError('holding_cost_context_mismatch')
    decision = _timestamp(raw['decision_time']); end = _timestamp(raw['label_end_time'])
    seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
    if end != decision + hold * seconds or end > as_of:
        raise ValueError('holding_label_not_mature')
    vector = _feature_vector(raw.get('features'))
    if not math.isclose(float(raw['features']['max_hold_days']) * 86400,
                        hold * seconds, rel_tol=1e-9, abs_tol=1e-6):
        raise ValueError('holding_feature_cap_mismatch')
    arms = raw.get('arms')
    if not isinstance(arms, list) or [a.get('max_hold_bars') for a in arms] != horizons(hold):
        raise ValueError('holding_arm_schema')
    returns = []; costs = []
    for arm in arms:
        net = _number(arm['net_r']); cost = _number(arm['cost_r'])
        arm_end = _timestamp(arm['outcome_end_time'])
        if (abs(net) > 100 or not 0 <= cost <= 100
                or not decision < arm_end <= decision + arm['max_hold_bars'] * seconds
                or arm_end > end or (arm_end - decision) % seconds
                or arm['terminal_status'] not in {'STOPPED', 'TARGET_COMPLETE', 'TIME_EXIT'}):
            raise ValueError('invalid_holding_arm_label')
        returns.append(net); costs.append(cost)
    if not all(math.isclose(cost, costs[0], abs_tol=1e-9) for cost in costs):
        raise ValueError('holding_arm_cost_mismatch')
    return vector, returns, costs[0]


def _pick(predictions):
    # Equal estimated returns retain the longest original cap.
    return predictions.shape[1] - 1 - np.argmax(predictions[:, ::-1], axis=1)


def _prediction(model, design, count):
    if model['family'] == 'fixed_full_holding':
        return np.full(len(design), count - 1, dtype=int)
    return _pick(np.clip(design @ np.asarray(model['coefficients']), -100., 100.))


def fit_policy(samples, *, context, as_of, cancelled=None):
    """Fit numerical arm-return heads; development selects, Audit only measures."""
    cohort = _cohort(context); now = _timestamp(as_of)
    if isinstance(samples, (list, tuple)) and any(not isinstance(row, dict) or row.get('context') != cohort for row in samples):
        raise ValueError('holding_context_mismatch')
    origins = _origins(samples, cancelled=cancelled)
    result = {'revision': REVISION, 'context': cohort, 'trained_as_of': now,
        'expires_at': now + MAX_AGE_SECONDS, 'evaluation_end_time': None,
        'available': False, 'approved': False, 'entry_authority': False,
        'order_execution_authority': False, 'automatic_promotion': False,
        'reason': 'insufficient_independent_holding_partitions',
        'feature_names': list(FEATURE_NAMES), 'fractions': list(FRACTIONS),
        'minimum_samples': dict(MINIMUM), 'audit_used_for_selection': False,
        'scope': 'historical_price_only_fixed_opportunities_not_live_reentry_or_broker_profit',
        'evidence': {'input_records': len(samples), 'independent_origins': len(origins),
            'partitions': {}, 'exclusions': {}, 'common_horizon_before_outcome_filter': True}}
    if not origins:
        return _seal(result)
    # Hard cap is part of this artifact's immutable policy binding.
    hold = origins[0]['max_hold_bars']; caps = horizons(hold)
    costs_bps = _number(origins[0].get('round_trip_cost_bps'))
    if not 0 <= costs_bps <= 600:
        raise ValueError('invalid_holding_cost')
    if 'cost_bps' in context and not math.isclose(_number(context['cost_bps']), costs_bps, abs_tol=1e-10):
        raise ValueError('holding_cost_context_mismatch')
    result.update(original_max_hold_bars=hold, horizons=caps, round_trip_cost_bps=costs_bps)
    result['evidence']['origin_limit_reached'] = len(origins) == MAX_ORIGINS
    n = len(origins); points = (0, int(n * .6), int(n * .8), n)
    groups = {}; excluded = Counter()
    for index, name in enumerate(PARTITIONS):
        scheduled = origins[points[index]:points[index + 1]]
        boundary = origins[points[index + 1]]['decision_time'] if index < 2 and points[index + 1] < n else None
        selected = []; purged = 0
        for raw in scheduled:
            _cancelled(cancelled)
            try:
                if boundary is not None and raw['label_end_time'] >= boundary:
                    purged += 1; continue
                vector, returns, cost = _qualified(raw, cohort, hold, costs_bps, now)
                selected.append({'id': str(raw['id']), 'decision_time': raw['decision_time'],
                    'label_end_time': raw['label_end_time'], 'x': vector, 'y': returns, 'cost_r': cost})
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                excluded[str(exc) if isinstance(exc, ValueError) else 'invalid_holding_sample'] += 1
        groups[name] = selected
        result['evidence']['partitions'][name] = {'candidate_rows': len(scheduled),
            'rows': len(selected), 'purged_label_overlap': purged,
            'start_decision_time': scheduled[0]['decision_time'] if scheduled else None,
            'end_decision_time': scheduled[-1]['decision_time'] if scheduled else None,
            'label_end_max': max((r['label_end_time'] for r in selected), default=None)}
    result['evidence']['exclusions'] = dict(sorted(excluded.items()))
    if any(len(groups[name]) < MINIMUM[name] for name in PARTITIONS):
        return _seal(result)
    x = np.asarray([r['x'] for r in groups['train']]); mean = x.mean(axis=0); scale = x.std(axis=0)
    scale = np.where(scale >= 1e-8, scale, 1.)
    design = {name: np.column_stack((np.ones(len(rows)),
        np.clip((np.asarray([r['x'] for r in rows]) - mean) / scale, -12., 12.)))
        for name, rows in groups.items()}
    y = {name: np.asarray([r['y'] for r in rows]) for name, rows in groups.items()}
    board = [{'family': 'fixed_full_holding', 'penalty': None, 'coefficients': None}]
    constant = np.zeros((len(FEATURE_NAMES) + 1, len(caps))); constant[0] = y['train'].mean(axis=0)
    board.append({'family': 'constant_return_heads', 'penalty': None, 'coefficients': constant.tolist()})
    for penalty in PENALTIES:
        _cancelled(cancelled)
        weights = np.column_stack([_fit_return(design['train'], y['train'][:, i], penalty)
                                   for i in range(len(caps))])
        board.append({'family': 'ridge_return_heads', 'penalty': penalty, 'coefficients': weights.tolist()})
    for model in board:
        selected = _prediction(model, design['development'], len(caps))
        model['development_mean_net_r'] = float(y['development'][np.arange(len(selected)), selected].mean())
    # Stable ties prefer full holding, then constants, then stronger regularization.
    chosen = max(board, key=lambda item: item['development_mean_net_r'])
    picks = _prediction(chosen, design['audit'], len(caps))
    selected = y['audit'][np.arange(len(picks)), picks]; baseline = y['audit'][:, -1]
    costs = np.asarray([r['cost_r'] for r in groups['audit']]); delta = selected - baseline
    lower, positive_blocks = _lower_bound(delta)
    audit = {'samples': len(picks), 'policy': _trade_metrics(selected),
        'original_full_holding': _trade_metrics(baseline),
        'policy_double_cost': _trade_metrics(selected - costs),
        'original_double_cost': _trade_metrics(baseline - costs),
        'paired_mean_delta_r': float(delta.mean()), 'paired_net_delta_r': float(delta.sum()),
        'paired_lower_95_mean_delta_r': lower, 'positive_delta_blocks': positive_blocks,
        'interval_method': 'five_chronological_block_means_student_t_approximation',
        'chosen_horizon_counts': {str(cap): int(np.sum(picks == i)) for i, cap in enumerate(caps)},
        'improvement_proven': False, 'prospective_evidence': False,
        'observations': [{'id': row['id'], 'decision_time': row['decision_time'],
            'label_end_time': row['label_end_time'], 'selected_max_hold_bars': caps[int(picks[i])],
            'policy_net_r': float(selected[i]), 'baseline_net_r': float(baseline[i]),
            'cost_r': float(costs[i])} for i, row in enumerate(groups['audit'])]}
    result.update(available=True, reason='holding_policy_research_only',
        evaluation_end_time=max(r['label_end_time'] for r in groups['audit']),
        preprocessing={'mean': mean.tolist(), 'scale': scale.tolist(), 'clip': 12.},
        model=copy.deepcopy(chosen),
        selection={'partition': 'development', 'metric': 'mean_realized_net_r',
            'audit_used': False, 'candidates': [{k: v for k, v in row.items() if k != 'coefficients'} for row in board]},
        audit=audit)
    result['expires_at'] = min(now, result['evaluation_end_time']) + MAX_AGE_SECONDS
    return _seal(result)


def score_policy(artifact, features, *, context, as_of, max_hold_bars):
    """A research proposal only; callers must never mutate the original plan."""
    result = {'revision': REVISION, 'available': False, 'approved': False,
        'entry_authority': False, 'order_execution_authority': False,
        'automatic_promotion': False, 'profitability_verified': False,
        'reason': 'holding_policy_unavailable', 'proposed_max_hold_bars': None}
    try:
        cohort = _cohort(context); now = _timestamp(as_of); caps = horizons(max_hold_bars)
        if (not isinstance(artifact, dict) or artifact.get('revision') != REVISION
                or artifact.get('artifact_digest') != _seal(artifact)['artifact_digest']):
            raise ValueError('holding_artifact_integrity')
        if artifact.get('context') != cohort:
            raise ValueError('holding_context_mismatch')
        if artifact.get('available') is not True:
            result['reason'] = artifact.get('reason') or result['reason']; return result
        if (not 0 <= _number(artifact.get('round_trip_cost_bps')) <= 600
                or not math.isclose(_number(context.get('cost_bps')), artifact['round_trip_cost_bps'], abs_tol=1e-10)):
            raise ValueError('holding_cost_context_mismatch')
        trained = _timestamp(artifact['trained_as_of']); end = _timestamp(artifact['evaluation_end_time'])
        expiry = _timestamp(artifact['expires_at'])
        if end > trained or now < trained:
            raise ValueError('holding_artifact_not_known')
        if now > expiry or expiry != min(trained, end) + MAX_AGE_SECONDS:
            raise ValueError('holding_artifact_stale')
        if (artifact.get('original_max_hold_bars') != max_hold_bars or artifact.get('horizons') != caps
                or artifact.get('fractions') != list(FRACTIONS)
                or artifact.get('feature_names') != list(FEATURE_NAMES)
                or artifact.get('minimum_samples') != MINIMUM
                or artifact.get('audit_used_for_selection') is not False
                or artifact.get('selection', {}).get('partition') != 'development'
                or artifact.get('selection', {}).get('audit_used') is not False
                or any(artifact.get(key) is not False for key in
                       ('approved', 'entry_authority', 'order_execution_authority', 'automatic_promotion'))):
            raise ValueError('holding_artifact_schema')
        vector = _feature_vector(features)
        if not math.isclose(features['max_hold_days'] * 86400,
                            max_hold_bars * TIMEFRAME_SECONDS[cohort['timeframe']], rel_tol=1e-9, abs_tol=1e-6):
            raise ValueError('holding_feature_cap_mismatch')
        previous = 0
        parts = artifact['evidence']['partitions']
        for index, name in enumerate(PARTITIONS):
            part = parts[name]
            start = _timestamp(part['start_decision_time']); label_end = _timestamp(part['label_end_max'])
            if type(part['rows']) is not int or part['rows'] < MINIMUM[name] or start < previous:
                raise ValueError('holding_partition_evidence')
            if index < 2 and label_end >= _timestamp(parts[PARTITIONS[index + 1]]['start_decision_time']):
                raise ValueError('holding_partition_leakage')
            previous = label_end
        if parts['audit']['label_end_max'] != end or artifact['audit']['samples'] != parts['audit']['rows']:
            raise ValueError('holding_audit_evidence')
        mean = np.asarray([_number(v) for v in artifact['preprocessing']['mean']])
        scale = np.asarray([_number(v) for v in artifact['preprocessing']['scale']])
        if (mean.shape != (len(FEATURE_NAMES),) or scale.shape != mean.shape
                or min(scale) < 1e-8 or max(abs(mean)) > 1000 or max(scale) > 1000
                or artifact['preprocessing'].get('clip') != 12.):
            raise ValueError('holding_preprocessing')
        design = np.r_[1., np.clip((vector - mean) / scale, -12., 12.)][None, :]
        model = artifact['model']; family = model['family']
        if family not in {'fixed_full_holding', 'constant_return_heads', 'ridge_return_heads'}:
            raise ValueError('holding_model_family')
        expected = None
        if family == 'fixed_full_holding':
            if model.get('coefficients') is not None or model.get('penalty') is not None:
                raise ValueError('holding_fixed_model')
            chosen = len(caps) - 1
        else:
            weights = np.asarray([[_number(v) for v in row] for row in model['coefficients']])
            if weights.shape != (len(FEATURE_NAMES) + 1, len(caps)) or max(abs(weights).ravel()) > 1e6:
                raise ValueError('holding_model_parameters')
            if (family == 'ridge_return_heads' and model.get('penalty') not in PENALTIES
                    or family == 'constant_return_heads' and (model.get('penalty') is not None or np.any(weights[1:] != 0))):
                raise ValueError('holding_model_parameters')
            estimates = np.clip(design @ weights, -100., 100.)
            chosen = int(_pick(estimates)[0])
            expected = [{'max_hold_bars': cap, 'expected_net_r': float(estimates[0, i])} for i, cap in enumerate(caps)]
        result.update(available=True, reason='holding_policy_research_only', context=cohort,
            artifact_digest=artifact['artifact_digest'], original_max_hold_bars=max_hold_bars,
            round_trip_cost_bps=artifact['round_trip_cost_bps'],
            hard_cap_bars=max_hold_bars, proposed_max_hold_bars=caps[chosen],
            expected_net_r_by_horizon=expected, horizons=caps, model_family=family)
    except (ValueError, TypeError, KeyError, OverflowError, AttributeError, IndexError) as exc:
        result['reason'] = str(exc) if isinstance(exc, ValueError) else 'invalid_holding_artifact_or_features'
    return result


def build_report(records, candles, *, context, round_trip_cost_bps, as_of, cancelled=None):
    samples = replay_samples(records, candles, context=context,
        round_trip_cost_bps=round_trip_cost_bps, as_of=as_of, cancelled=cancelled)
    return fit_policy(samples, context=context, as_of=as_of, cancelled=cancelled)
