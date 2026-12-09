"""Predeclared costed TP-before-original-SL challenger, with no live authority.

Four probability heads and a net-R head share a fixed economic feature basis.
Parameters use train only, penalty uses development only, temperatures use
calibration only, and Audit reports a frozen experiment. This model cannot
approve a trade, change its levels, or select itself for production.
"""
from __future__ import annotations

from collections import Counter
import copy
import hashlib
import json
import math
import time

import numpy as np

import trade_outcome_model as base
from trade_entry_model import normalize_entry_features
from target_path_model import label_path
from timeframes import TIMEFRAME_SECONDS

SCHEMA_VERSION = 1
MODEL_VERSION = 'entry_path_outcome_v51'
TRANSFORM_REVISION = 'side_normalized_economic_interactions_v51'
PARTITIONS = ('train', 'development', 'calibration', 'audit')
HEADS = ('profit', 'tp1', 'tp2', 'tp3')
INTERACTIONS = ('direction_body', 'momentum_volume', 'momentum_efficiency',
    'range_reversion_pressure', 'trend_rejection_wick', 'range_risk_atr',
    'cost_over_tp1', 'net_tp1_r', 'net_tp2_r', 'net_tp3_r',
    'tp1_distance_pct', 'cost_times_risk_atr')
FEATURE_NAMES = tuple(base.FEATURE_NAMES) + INTERACTIONS
ADMISSION = {**base.ADMISSION, 'tp1_probability_min': .55}
CONSTRAINTS = {**base.CONSTRAINTS, 'minimum_fit_audit': 10,
               'minimum_path_baseline_improvement': True}
PROJECTION = 'cumulative_minimum_tp_order_v1'
PENALTIES = base.PENALTIES
TEMPERATURES = base.TEMPERATURES
FEATURE_CUTOFF_CONTRACTS = {
    0: 'closed_prefix_ends_at_execution_open_immediate_research',
    1: 'closed_prefix_ends_one_bar_before_execution_open',
}


def _execution_delay(value):
    if type(value) is not int or value not in FEATURE_CUTOFF_CONTRACTS:
        raise ValueError('invalid_entry_path_execution_delay')
    return value


def _seal(value):
    result = copy.deepcopy(value)
    result.pop('artifact_digest', None)
    result['artifact_digest'] = hashlib.sha256(json.dumps(result, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    return result


def entry_path_features(raw_features):
    """Decision-time deterministic basis; no fitted parameters or future paths."""
    raw = normalize_entry_features(raw_features)
    # The existing side normalizer retains the signed candle body. Normalize it
    # explicitly in the new basis rather than silently changing the old model.
    extra = {
        'direction_body': raw['body_fraction'] * raw['side_sign'],
        'momentum_volume': raw['return_3'] * min(5., max(0., raw['volume_relative_20'])),
        'momentum_efficiency': raw['return_6'] * raw['trend_efficiency_20'],
        'range_reversion_pressure': (raw['rsi_14']-.5) * raw['regime_range'],
        'trend_rejection_wick': raw['upper_wick_fraction'] * raw['trend_confirmed'],
        'range_risk_atr': raw['stop_atr'] * raw['regime_range'],
        'cost_over_tp1': raw['cost_r'] / raw['tp1_r'],
        'net_tp1_r': raw['tp1_r'] - raw['cost_r'],
        'net_tp2_r': raw['tp2_r'] - raw['cost_r'],
        'net_tp3_r': raw['tp3_r'] - raw['cost_r'],
        'tp1_distance_pct': raw['tp1_r'] * raw['risk_pct'],
        'cost_times_risk_atr': raw['cost_r'] * raw['stop_atr'],
    }
    # A fixed outlier bound is part of the representation, not fitted using
    # future distributions. Input validation still rejects missing/nonfinite raw.
    raw.update({name: float(np.clip(value, -1000., 1000.)) for name, value in extra.items()})
    return {name: float(raw[name]) for name in FEATURE_NAMES}


def _occupancy(raw, decision, seconds):
    try:
        end = base._timestamp(raw.get('label_end_time'))
        if end > decision:
            return end
    except (ValueError, TypeError, OverflowError):
        pass
    try:
        hold = base._number((raw.get('features') or {}).get('max_hold_days')) * 86400
        if not 0 < hold <= 1200 * seconds:
            raise ValueError('invalid_hold_feature')
    except (ValueError, TypeError, AttributeError, OverflowError):
        hold = max(10, min(1200, round(72000/seconds))) * seconds
    return decision + int(math.ceil(hold)) + 3 * seconds


def _records(records, cohort, as_of, delay):
    if not isinstance(records, (list, tuple)) or len(records) > 100000:
        raise ValueError('invalid_or_oversized_records')
    common, valid, seen, excluded, profiles = [], {}, set(), Counter(), set()
    seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
    for raw in records:
        try:
            if base._context(raw.get('context')) != cohort:
                raise ValueError('context_mismatch')
            decision = base._timestamp(raw.get('decision_time'))
            cutoff = decision-delay*seconds
            # Delayed labels use execution time for tracker/occupancy. The
            # technical opportunity is known at its earlier feature cutoff.
            if cutoff <= 0 or cutoff >= as_of:
                raise ValueError('decision_not_known')
            identifier = raw.get('id')
            if isinstance(identifier, bool) or not isinstance(identifier, (str, int)) or not str(identifier):
                raise ValueError('missing_record_id')
            identifier = str(identifier)
            if identifier in seen:
                raise ValueError('duplicate_record_id')
            seen.add(identifier)
            common.append({'id': identifier, 'decision_time': decision,
                           'feature_cutoff': cutoff,
                           'label_end_time': _occupancy(raw, decision, seconds)})
            if (delay == 1 or 'feature_cutoff' in raw) and (
                    type(raw.get('feature_cutoff')) is not int or raw['feature_cutoff'] != cutoff):
                raise ValueError('entry_path_record_feature_cutoff_mismatch')
            if raw.get('eligible') is not True or raw.get('exclusion_reason'):
                raise ValueError(raw.get('exclusion_reason') or 'ineligible_outcome')
            reconstructed = label_path(raw)
            if not reconstructed.get('eligible') or reconstructed.get('censored') is not False:
                raise ValueError('unqualified_or_censored_path')
            if raw.get('target_path') != reconstructed:
                raise ValueError('path_evidence_mismatch')
            end = base._timestamp(raw.get('label_end_time'))
            if end > as_of:
                raise ValueError('label_not_mature')
            features = entry_path_features(raw.get('features'))
            hold = features['max_hold_days'] * 86400
            if not math.isclose(hold, raw['candidate']['max_hold_bars'] * seconds,
                                rel_tol=1e-9, abs_tol=1e-6):
                raise ValueError('invalid_hold_feature')
            cost, net = base._number(raw.get('cost_r')), base._number(raw.get('net_r'))
            gross = base._number(raw['tracking'].get('gross_r'))
            if cost < 0 or abs(net) > base.MAX_NET_R_ABS or not math.isclose(net, gross-cost, abs_tol=1e-8):
                raise ValueError('costed_label_mismatch')
            candidate = raw['candidate']
            entry, stop = base._number(candidate['entry']), base._number(candidate['stop'])
            fill = base._number(raw['tracking']['entry_fill'])
            bps = base._number(candidate.get('round_trip_cost_bps'))
            if not 0 <= bps <= 600 or not math.isclose(cost, fill*bps/10000/abs(fill-stop), abs_tol=1e-8):
                raise ValueError('explicit_execution_cost_mismatch')
            sign = 1. if candidate['side'] == 'LONG' else -1.
            nominal = {'side_sign': sign, 'risk_pct': abs(entry-stop)/entry,
                       'cost_r': entry*bps/10000/abs(entry-stop)}
            nominal.update({f'tp{i}_r': sign*(base._number(candidate[f'tp{i}'])-entry)/abs(entry-stop)
                            for i in (1, 2, 3)})
            if any(not math.isclose(base._number(raw['features'][key]), value, rel_tol=1e-9, abs_tol=1e-8)
                   for key, value in nominal.items()):
                raise ValueError('frozen_plan_feature_mismatch')
            profiles.add(bps)
            # Raw features encode nominal costs at decision time; actual labels
            # use cost/risk at the observed entry fill and must not replace them.
            valid[identifier] = {'id': identifier, 'decision_time': decision,
                'feature_cutoff': cutoff,
                'label_end_time': end, 'features': [features[n] for n in FEATURE_NAMES],
                'net_r': net, 'targets': [bool(t['hit_before_stop']) for t in reconstructed['targets']]}
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
            excluded[str(exc)[:80] or 'invalid_record'] += 1
    common.sort(key=lambda row: (row['decision_time'], row['id']))
    return common, valid, dict(sorted(excluded.items())), profiles


def _probabilities(design, models):
    output = np.column_stack([base._sigmoid(design @ np.asarray(models[name]['coefficients'])
        / models[name]['temperature']) for name in HEADS])
    output[:, 1:] = np.minimum.accumulate(output[:, 1:], axis=1)
    return output


def _admitted(probabilities, expected):
    return ((probabilities[:, 0] >= ADMISSION['probability_min'])
        & (expected >= ADMISSION['expected_net_r_min'])
        & (probabilities[:, 1] >= ADMISSION['tp1_probability_min']))


def _probability_metrics(labels, probabilities, prior):
    return {'samples': len(labels), 'hits': int(labels.sum()),
        'log_loss': base._log_loss(labels, probabilities),
        'brier': float(np.mean((probabilities-labels)**2)),
        'baseline_log_loss': base._log_loss(labels, np.full(len(labels), prior)),
        'baseline_brier': float(np.mean((prior-labels)**2)),
        'calibration_bins': [{'lower': lower/5, 'upper': (lower+1)/5,
            'samples': int(mask.sum()),
            'mean_probability': float(probabilities[mask].mean()) if mask.any() else None,
            'observed_rate': float(labels[mask].mean()) if mask.any() else None}
            for lower in range(5) for mask in [(probabilities >= lower/5)
                & ((probabilities <= 1.) if lower == 4 else (probabilities < (lower+1)/5))]]}


def _audit(rows, pool, probabilities, expected, priors, train_mean_return):
    independent_ids = {pool[index]['id'] for index in base._independent(pool)}
    mask = np.asarray([row['id'] in independent_ids for row in rows], dtype=bool)
    returns = np.asarray([row['net_r'] for row in rows])[mask]
    labels = np.asarray([[row['net_r'] > 1e-9, *row['targets']] for row in rows], dtype=float)[mask]
    p, predicted = probabilities[mask], expected[mask]
    admitted = _admitted(p, predicted)
    opportunity = np.where(admitted, returns, 0.)
    delta = opportunity - returns
    lower, _ = base._lower_bound(delta)
    n = len(returns)
    result = {'eligible_samples': len(rows), 'independent_samples': n,
        'independent_candidate_samples': len(independent_ids),
        'excluded_candidate_samples': len(pool)-len(rows),
        'label_exclusion_fraction': (len(pool)-len(rows))/len(pool),
        'admitted': base._trade_metrics(returns[admitted]),
        'technical_always_enter': base._trade_metrics(returns),
        'opportunity_net_r': float(opportunity.sum()),
        'admission_coverage': float(admitted.mean()) if n else None,
        'incremental_expectancy_r': float(delta.mean()) if n else None,
        'incremental_expectancy_lower_95_r': lower,
        'expected_return_mae_r': float(np.mean(abs(predicted-returns))) if n else None,
        'baseline_return_mae_r': float(np.mean(abs(train_mean_return-returns))) if n else None,
        'probabilities': {name: _probability_metrics(labels[:, index], p[:, index], priors[index])
            for index, name in enumerate(HEADS)} if n else {}}
    observations = [{**copy.deepcopy(row), 'independent': bool(keep),
        'probability_profit': float(probabilities[index, 0]),
        'probabilities_tp': probabilities[index, 1:].tolist(),
        'expected_net_r': float(expected[index]),
        'research_admitted': bool(_admitted(probabilities[index:index+1], expected[index:index+1])[0])}
        for index, (row, keep) in enumerate(zip(rows, mask))]
    return result, observations


def _quality_failures(evidence, evaluation_end, trained):
    failures = []
    for name in ('train', 'development', 'calibration'):
        if evidence['partitions'][name]['rows'] < CONSTRAINTS['minimum_'+name]:
            failures.append('insufficient_'+name)
        if min(evidence['class_counts'][name]['profit']) < CONSTRAINTS['minimum_class_samples']:
            failures.append('insufficient_'+name+'_profit_classes')
        if min(evidence['class_counts'][name]['tp1']) < CONSTRAINTS['minimum_class_samples']:
            failures.append('insufficient_'+name+'_tp1_classes')
    audit = evidence['audit']; selected = audit['admitted']
    if audit['independent_samples'] < CONSTRAINTS['minimum_audit_independent']:
        failures.append('insufficient_independent_audit')
    if selected['samples'] < CONSTRAINTS['minimum_admitted_independent']:
        failures.append('insufficient_admitted_audit')
    if selected['expectancy_lower_95_r'] is None or selected['expectancy_lower_95_r'] <= 0:
        failures.append('net_expectancy_not_supported')
    if selected['positive_blocks'] < CONSTRAINTS['minimum_positive_blocks']:
        failures.append('unstable_chronological_blocks')
    if selected['max_drawdown_r'] > CONSTRAINTS['maximum_drawdown_r']:
        failures.append('drawdown_limit_failed')
    pf = selected['profit_factor']
    if (pf is not None and pf < CONSTRAINTS['minimum_profit_factor']) or (pf is None and not selected.get('all_nonnegative', False)):
        failures.append('profit_factor_not_supported')
    if audit['incremental_expectancy_lower_95_r'] is None or audit['incremental_expectancy_lower_95_r'] <= 0:
        failures.append('technical_baseline_improvement_unproven')
    for name in ('profit', 'tp1'):
        metric = audit['probabilities'].get(name)
        if metric and min(metric['hits'], metric['samples']-metric['hits']) < CONSTRAINTS['minimum_class_samples']:
            failures.append('insufficient_audit_'+name+'_classes')
        if not metric or not (metric['log_loss'] < metric['baseline_log_loss']
                              and metric['brier'] <= metric['baseline_brier']):
            failures.append(name+'_probability_baseline_improvement_unproven')
    if audit['label_exclusion_fraction'] > CONSTRAINTS['maximum_audit_exclusion_fraction']:
        failures.append('audit_label_coverage_insufficient')
    if trained-evaluation_end > base.MAX_AGE_SECONDS:
        failures.append('stale_evaluation_data')
    return failures


def train_entry_path_model(records, *, context):
    cohort = base._context(context)
    as_of = base._timestamp(context.get('as_of', int(time.time())))
    delay = _execution_delay(context.get('execution_delay_bars', 0))
    evidence = {'constraints': copy.deepcopy(CONSTRAINTS), 'partitions': {},
        'scope': 'price_only_frozen_technical_candidates_not_live_AI_news_or_broker_profit',
        'label_definition': 'TP_before_original_SL_and_terminal_costed_partial_exit_net_R',
        'historical_evidence': 'exploratory_requires_new_independent_forward',
        'selection_uses_audit': False, 'guaranteed': False}
    artifact = {'schema_version': SCHEMA_VERSION, 'model_version': MODEL_VERSION,
        'feature_transform': TRANSFORM_REVISION, 'feature_names': list(FEATURE_NAMES),
        'raw_feature_names': list(base.FEATURE_NAMES), 'context': cohort,
        'execution_delay_bars': delay, 'feature_cutoff_contract': FEATURE_CUTOFF_CONTRACTS[delay],
        'historical_execution_scope': ('one_bar_publication_delay_fixed_plan' if delay else
                                       'idealized_zero_publication_latency_research_only'),
        'admission': copy.deepcopy(ADMISSION), 'probability_projection': PROJECTION,
        'trained_as_of': as_of, 'evaluation_end_time': None, 'expires_at': as_of,
        'available': False, 'approved': False, 'entry_authority': False,
        'automatic_promotion': False, 'quality_approved': False,
        'reason': 'insufficient_qualified_costed_paths', 'evidence': evidence}
    pool, valid, exclusions, profiles = _records(records, cohort, as_of, delay)
    evidence.update(input_records=len(records), same_context_candidates=len(pool),
        eligible_mature_records=len(valid), exclusions=exclusions)
    artifact['round_trip_cost_bps'] = next(iter(profiles)) if len(profiles) == 1 else None
    if len(profiles) > 1:
        artifact['reason'] = 'mixed_entry_path_cost_profiles'
        return _seal(artifact)
    n = len(pool)
    if n < 140:
        return _seal(artifact)
    points = (0, int(n*.5), int(n*.7), int(n*.82), n)
    groups = {}
    for index, name in enumerate(PARTITIONS):
        common = pool[points[index]:points[index+1]]
        boundary = pool[points[index+1]]['decision_time'] if index < 3 else None
        original = [valid[row['id']] for row in common if row['id'] in valid]
        groups[name], detail = base._partition(original, boundary)
        detail.update(candidate_rows=len(common), start_decision_time=common[0]['decision_time'],
                      end_decision_time=common[-1]['decision_time'])
        evidence['partitions'][name] = detail
    minimum = {'train': 60, 'development': 30, 'calibration': 30, 'audit': CONSTRAINTS['minimum_fit_audit']}
    if any(len(groups[name]) < minimum[name] for name in PARTITIONS):
        artifact['reason'] = 'insufficient_purged_path_partitions'
        return _seal(artifact)
    x = np.asarray([row['features'] for row in groups['train']])
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale >= 1e-8, scale, 1.)
    design = {name: np.column_stack((np.ones(len(rows)), np.clip(
        (np.asarray([row['features'] for row in rows])-mean)/scale, -12., 12.)))
        for name, rows in groups.items()}
    returns = {name: np.asarray([row['net_r'] for row in rows]) for name, rows in groups.items()}
    labels = {name: np.asarray([[row['net_r'] > 1e-9, *row['targets']] for row in rows], dtype=float)
        for name, rows in groups.items()}
    evidence['class_counts'] = {name: {head: [int((values[:, index] == 0).sum()), int(values[:, index].sum())]
        for index, head in enumerate(HEADS)} for name, values in labels.items()}
    if any(min(evidence['class_counts'][name][head]) < CONSTRAINTS['minimum_class_samples']
           for name in ('train', 'development', 'calibration') for head in ('profit', 'tp1')):
        artifact['reason'] = 'insufficient_profit_or_tp1_classes'
        return _seal(artifact)
    priors = (labels['train'].sum(axis=0)+1)/(len(labels['train'])+2)
    boards = []
    for classifier_penalty, return_penalty in PENALTIES:
        weights = np.column_stack([base._fit_logistic(design['train'], labels['train'][:, index], classifier_penalty)
            for index in range(4)])
        return_weights = base._fit_return(design['train'], returns['train'], return_penalty)
        p = base._sigmoid(design['development'] @ weights)
        p[:, 1:] = np.minimum.accumulate(p[:, 1:], axis=1)
        losses = [base._log_loss(labels['development'][:, index], p[:, index]) for index in range(4)]
        mae = float(np.mean(abs(np.clip(design['development'] @ return_weights, -20., 20.)-returns['development'])))
        boards.append({'classifier_penalty': classifier_penalty, 'return_penalty': return_penalty,
            'development_log_losses': losses, 'development_mae_r': mae,
            'development_objective': float(np.mean(losses))+.05*mae,
            'weights': weights, 'return_weights': return_weights})
    selected = min(boards, key=lambda item: (item['development_objective'], item['classifier_penalty']))
    models, calibration, prefix = {}, {}, np.ones(len(groups['calibration']))
    for index, name in enumerate(HEADS):
        logits = design['calibration'] @ selected['weights'][:, index]
        board = []
        for temperature in TEMPERATURES:
            p = base._sigmoid(logits/temperature)
            if index >= 2:
                p = np.minimum(prefix, p)
            board.append({'temperature': temperature, 'log_loss': base._log_loss(labels['calibration'][:, index], p)})
        temperature = min(board, key=lambda item: (item['log_loss'], item['temperature']))['temperature']
        models[name] = {'coefficients': selected['weights'][:, index].tolist(),
                        'temperature': temperature, 'training_prior': float(priors[index])}
        calibration[name] = board
        if index >= 1:
            prefix = np.minimum(prefix, base._sigmoid(logits/temperature))
    predicted = np.clip(design['audit'] @ selected['return_weights'], -20., 20.)
    probabilities = _probabilities(design['audit'], models)
    audit_pool = pool[points[3]:points[4]]
    audit, observations = _audit(groups['audit'], audit_pool, probabilities, predicted, priors,
                                 float(returns['train'].mean()))
    evidence.update(audit=audit, audit_predictions=observations, audit_candidate_pool=audit_pool,
        training_mean_net_r=float(returns['train'].mean()),
        selection={'classifier_penalty': selected['classifier_penalty'], 'return_penalty': selected['return_penalty'],
            'development_candidates': [{k: v for k, v in board.items() if k not in ('weights', 'return_weights')} for board in boards],
            'calibration_candidates': calibration, 'status': 'fixed_basis_dev_selection_calibration_only_untouched_audit'})
    end = max(row['label_end_time'] for row in groups['audit'])
    failures = _quality_failures(evidence, end, as_of)
    evidence['quality'] = {'passed': not failures, 'failures': failures,
        'scope': 'internal_historical_quality_only_not_independent_forward_or_promotion'}
    artifact.update(available=True, quality_approved=not failures,
        reason='shadow_research_model_fitted', evaluation_end_time=end,
        expires_at=min(as_of, end)+base.MAX_AGE_SECONDS,
        preprocessing={'mean': mean.tolist(), 'scale': scale.tolist(), 'standardized_clip': 12.},
        models=models, return_model={'coefficients': selected['return_weights'].tolist(), 'output_clip': 20.})
    return _seal(artifact)


def _unavailable(reason):
    return {'available': False, 'approved': False, 'entry_authority': False,
        'automatic_promotion': False, 'model_version': MODEL_VERSION,
        'probability_profit': None, 'expected_net_r': None,
        'probability_tp1_before_sl': None, 'research_admitted': False,
        'target_path': {'available': False, 'approved': False, 'entry_authority': False, 'targets': []},
        'evidence': {}, 'reason': reason}


def _same_metric(actual, expected):
    if isinstance(expected, bool) or expected is None or isinstance(expected, (str, int)):
        if type(actual) is not type(expected) or actual != expected:
            raise ValueError('artifact_metric_mismatch')
    elif isinstance(expected, float):
        if not math.isclose(base._number(actual), expected, rel_tol=1e-8, abs_tol=1e-9):
            raise ValueError('artifact_metric_mismatch')
    elif isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            raise ValueError('artifact_metric_mismatch')
        for key, value in expected.items():
            _same_metric(actual[key], value)
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError('artifact_metric_mismatch')
        for left, right in zip(actual, expected):
            _same_metric(left, right)
    else:
        raise ValueError('artifact_metric_type')


def _validated_parameters(artifact, cohort, as_of):
    if (artifact.get('feature_transform') != TRANSFORM_REVISION
            or artifact.get('feature_names') != list(FEATURE_NAMES)
            or artifact.get('raw_feature_names') != list(base.FEATURE_NAMES)
            or artifact.get('admission') != ADMISSION
            or artifact.get('probability_projection') != PROJECTION
            or any(artifact.get(key) is not False for key in ('approved', 'entry_authority', 'automatic_promotion'))):
        raise ValueError('entry_path_artifact_schema_mismatch')
    delay = _execution_delay(artifact.get('execution_delay_bars'))
    if artifact.get('feature_cutoff_contract') != FEATURE_CUTOFF_CONTRACTS[delay]:
        raise ValueError('entry_path_feature_cutoff_contract_mismatch')
    if artifact.get('historical_execution_scope') != ('one_bar_publication_delay_fixed_plan' if delay else
                                                     'idealized_zero_publication_latency_research_only'):
        raise ValueError('entry_path_feature_cutoff_contract_mismatch')
    trained = base._timestamp(artifact['trained_as_of'])
    end = base._timestamp(artifact['evaluation_end_time'])
    expiry = base._timestamp(artifact['expires_at'])
    if end > trained:
        raise ValueError('artifact_labels_not_mature_at_training')
    if as_of < max(trained, end):
        raise ValueError('evaluation_not_known_at_decision_time')
    if as_of > expiry or expiry != min(trained, end)+base.MAX_AGE_SECONDS:
        raise ValueError('artifact_stale')
    e = artifact['evidence']
    if not 0 <= base._number(artifact['round_trip_cost_bps']) <= 600:
        raise ValueError('artifact_execution_cost_invalid')
    if e['constraints'] != CONSTRAINTS or e.get('selection_uses_audit') is not False:
        raise ValueError('artifact_constraint_mismatch')
    parts = e['partitions']
    for current, following in zip(PARTITIONS, PARTITIONS[1:]):
        if base._timestamp(parts[current]['label_end_max']) >= base._timestamp(parts[following]['start_decision_time']):
            raise ValueError('artifact_partition_label_overlap')
    if base._timestamp(parts['audit']['label_end_max']) != end:
        raise ValueError('inconsistent_evaluation_time')
    for name in PARTITIONS:
        rows, candidates = parts[name]['rows'], parts[name]['candidate_rows']
        if type(rows) is not int or type(candidates) is not int or not 0 < rows <= candidates <= 100000:
            raise ValueError('artifact_partition_count')
        for head in HEADS:
            counts = e['class_counts'][name][head]
            if (not isinstance(counts, list) or len(counts) != 2
                    or any(type(value) is not int or value < 0 for value in counts) or sum(counts) != rows):
                raise ValueError('artifact_class_count')
    preprocessing = artifact['preprocessing']
    mean = np.asarray([base._number(value) for value in preprocessing['mean']])
    scale = np.asarray([base._number(value) for value in preprocessing['scale']])
    if (mean.shape != (len(FEATURE_NAMES),) or scale.shape != mean.shape
            or min(scale) < 1e-8 or max(abs(mean)) > 1000 or max(scale) > 1000
            or preprocessing.get('standardized_clip') != 12.):
        raise ValueError('artifact_preprocessing_invalid')
    models = artifact['models']
    if set(models) != set(HEADS):
        raise ValueError('artifact_heads_invalid')
    priors = []
    for name in HEADS:
        model = models[name]
        coef = np.asarray([base._number(value) for value in model['coefficients']])
        if coef.shape != (len(FEATURE_NAMES)+1,) or max(abs(coef)) > 1000 or model['temperature'] not in TEMPERATURES:
            raise ValueError('artifact_parameters_invalid')
        counts = e['class_counts']['train'][name]
        prior = (counts[1]+1)/(sum(counts)+2)
        _same_metric(model['training_prior'], prior)
        priors.append(prior)
    returns = np.asarray([base._number(value) for value in artifact['return_model']['coefficients']])
    if returns.shape != (len(FEATURE_NAMES)+1,) or max(abs(returns)) > 1000 or artifact['return_model']['output_clip'] != 20.:
        raise ValueError('artifact_parameters_invalid')
    observations, pool = e['audit_predictions'], e['audit_candidate_pool']
    if len(observations) != parts['audit']['rows'] or len(pool) != parts['audit']['candidate_rows']:
        raise ValueError('artifact_audit_observation_count')
    seen, previous = set(), None
    seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
    for row in pool:
        if (not isinstance(row['id'], str) or row['id'] in seen
                or base._timestamp(row['label_end_time']) <= base._timestamp(row['decision_time'])
                or type(row.get('feature_cutoff')) is not int
                or row['feature_cutoff'] != row['decision_time']-delay*seconds
                or not parts['audit']['start_decision_time'] <= row['decision_time'] <= parts['audit']['end_decision_time']):
            raise ValueError('artifact_audit_pool')
        key = (row['decision_time'], row['id'])
        if previous is not None and key < previous:
            raise ValueError('artifact_audit_order')
        seen.add(row['id']); previous = key
    pool_by_id = {row['id']: row for row in pool}
    seen, audit_rows, previous = set(), [], None
    for row in observations:
        if (row['id'] in seen or row['id'] not in pool_by_id
                or any(row[key] != pool_by_id[row['id']][key] for key in ('decision_time', 'label_end_time', 'feature_cutoff'))
                or row['label_end_time'] > end or len(row['features']) != len(FEATURE_NAMES)
                or not isinstance(row['targets'], list) or len(row['targets']) != 3
                or any(type(value) is not bool for value in row['targets'])
                or row['targets'] != sorted(row['targets'], reverse=True)
                or abs(base._number(row['net_r'])) > base.MAX_NET_R_ABS):
            raise ValueError('artifact_audit_observation')
        vector = np.asarray([base._number(value) for value in row['features']])
        if max(abs(vector)) > 1000:
            raise ValueError('artifact_audit_features')
        key = (row['decision_time'], row['id'])
        if previous is not None and key < previous:
            raise ValueError('artifact_audit_order')
        previous = key
        seen.add(row['id']); audit_rows.append({key: copy.deepcopy(row[key]) for key in
            ('id', 'decision_time', 'feature_cutoff', 'label_end_time', 'features', 'net_r', 'targets')})
    if max(row['label_end_time'] for row in audit_rows) != end:
        raise ValueError('artifact_audit_end')
    audit_design = np.column_stack((np.ones(len(audit_rows)), np.clip(
        (np.asarray([row['features'] for row in audit_rows])-mean)/scale, -12., 12.)))
    audit_p = _probabilities(audit_design, models)
    audit_return = np.clip(audit_design @ returns, -20., 20.)
    reproduced, reproduced_rows = _audit(audit_rows, pool, audit_p, audit_return, priors,
                                         base._number(e['training_mean_net_r']))
    _same_metric(e['audit'], reproduced)
    _same_metric(observations, reproduced_rows)
    labels = np.asarray([[row['net_r'] > 1e-9, *row['targets']] for row in audit_rows], dtype=float)
    for index, head in enumerate(HEADS):
        _same_metric(e['class_counts']['audit'][head],
                     [int((labels[:, index] == 0).sum()), int(labels[:, index].sum())])
    failures = _quality_failures(e, end, trained)
    if (type(artifact['quality_approved']) is not bool or artifact['quality_approved'] != (not failures)
            or e['quality']['passed'] is not (not failures) or e['quality']['failures'] != failures):
        raise ValueError('artifact_quality_inconsistent')
    return mean, scale, models, returns


def score_entry_path_candidate(artifact, raw_features, *, context):
    """Predict research outputs; never authorize a trade even after good Audit."""
    try:
        if (not isinstance(artifact, dict) or type(artifact.get('schema_version')) is not int
                or artifact.get('schema_version') != SCHEMA_VERSION or artifact.get('model_version') != MODEL_VERSION):
            return _unavailable('entry_path_artifact_schema_mismatch')
        if artifact.get('artifact_digest') != _seal(artifact)['artifact_digest']:
            return _unavailable('entry_path_artifact_integrity_mismatch')
        cohort = base._context(context)
        if artifact.get('context') != cohort:
            return _unavailable('context_mismatch')
        if artifact.get('available') is not True:
            return _unavailable(artifact.get('reason', 'entry_path_model_unavailable'))
        if ('execution_delay_bars' in context and _execution_delay(context['execution_delay_bars'])
                != artifact.get('execution_delay_bars')):
            return _unavailable('entry_path_execution_contract_mismatch')
        as_of = base._timestamp(context.get('as_of', int(time.time())))
        mean, scale, models, returns = _validated_parameters(artifact, cohort, as_of)
        nominal_bps = base._number(raw_features['cost_r']) * base._number(raw_features['risk_pct']) * 10000
        if not math.isclose(nominal_bps, artifact['round_trip_cost_bps'], rel_tol=1e-9, abs_tol=1e-8):
            return _unavailable('entry_path_cost_profile_mismatch')
        if ('round_trip_cost_bps' in context and not math.isclose(base._number(context['round_trip_cost_bps']),
                artifact['round_trip_cost_bps'], rel_tol=1e-9, abs_tol=1e-8)):
            return _unavailable('entry_path_cost_profile_mismatch')
        vector = np.asarray(list(entry_path_features(raw_features).values()))
        design = np.r_[1., np.clip((vector-mean)/scale, -12., 12.)][None, :]
        p = _probabilities(design, models)
        expected = np.clip(design @ returns, -20., 20.)
        evidence = artifact['evidence']
        def target_supported(name):
            metric = evidence['audit']['probabilities'].get(name)
            return bool(metric and metric['samples'] >= CONSTRAINTS['minimum_audit_independent']
                and min(metric['hits'], metric['samples']-metric['hits']) >= CONSTRAINTS['minimum_class_samples']
                and all(min(evidence['class_counts'][part][name]) >= CONSTRAINTS['minimum_class_samples']
                        for part in ('train', 'development', 'calibration'))
                and metric['log_loss'] < metric['baseline_log_loss'] and metric['brier'] <= metric['baseline_brier'])
        targets = [{'target': index+1, 'estimate_available': True,
            'probability_hit_before_stop': float(p[0, index+1]),
            'validated_for_research_use': target_supported('tp'+str(index+1)),
            'conditional_time_seconds': None, 'reason': 'research_estimate_not_trade_authority'}
            for index in range(3)]
        return {'available': True, 'approved': False, 'entry_authority': False,
            'automatic_promotion': False, 'model_version': MODEL_VERSION,
            'artifact_digest': artifact['artifact_digest'], 'trained_as_of': artifact['trained_as_of'],
            'evaluation_end_time': artifact['evaluation_end_time'], 'expires_at': artifact['expires_at'],
            'execution_delay_bars': artifact['execution_delay_bars'],
            'feature_cutoff_contract': artifact['feature_cutoff_contract'],
            'round_trip_cost_bps': artifact['round_trip_cost_bps'],
            'probability_profit': float(p[0, 0]), 'expected_net_r': float(expected[0]),
            'probability_tp1_before_sl': float(p[0, 1]),
            'research_admitted': bool(_admitted(p, expected)[0]),
            'quality_approved': artifact['quality_approved'],
            'target_path': {'available': True, 'approved': False, 'entry_authority': False,
                'automatic_promotion': False, 'probability_is_trade_profit_probability': False,
                'original_stop_fixed': True, 'targets': targets},
            'evidence': {'audit': copy.deepcopy(artifact['evidence']['audit']),
                'quality': copy.deepcopy(artifact['evidence']['quality']),
                'admission': dict(ADMISSION), 'guaranteed': False},
            'reason': 'shadow_research_estimate_not_entry_approval'}
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, IndexError) as exc:
        reason = str(exc)
        recognized = ('artifact_', 'evaluation_', 'entry_path_', 'inconsistent_')
        return _unavailable(reason if reason.startswith(recognized) else 'invalid_entry_path_artifact_or_features')
