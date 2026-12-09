"""One fixed affine profit-calibration challenger; always research-only.

Classifier/return weights, features, chronological boundaries, labels, costs,
independent Audit identities and admission thresholds are inherited unchanged.
Only two bounded calibration parameters are fitted on the existing calibration
partition. The already-inspected Audit remains exploratory evidence.
"""
import copy
import hashlib
import json
import math
import time

import numpy as np

import trade_entry_model as entry
import trade_outcome_model as base

MODEL_VERSION = 'trade_quality_affine_calibration_v47'
CALIBRATION = {'method': 'monotonic_affine_logit', 'penalty': 1.,
               'slope_bounds': [.05, 5.], 'intercept_bounds': [-5., 5.],
               'maximum_iterations': 100, 'fit_partition': 'calibration_only',
               'target': 'terminal_net_positive', 'parameter_search': False}


def _inner(artifact):
    if artifact.get('model_version') == entry.MODEL_VERSION:
        return artifact['base_artifact'], True
    if artifact.get('model_version') == base.MODEL_VERSION:
        return artifact, False
    raise ValueError('quality_baseline_schema_mismatch')


def _probability(artifact, features):
    inner, normalized = _inner(artifact)
    features = entry.normalize_entry_features(features) if normalized else features
    vector = base._feature_vector(features)
    mean = np.asarray(inner['preprocessing']['mean'], dtype=float)
    scale = np.asarray(inner['preprocessing']['scale'], dtype=float)
    profit = inner['profit_model']
    z = (float(profit['intercept']) + np.clip((vector-mean)/scale, -12., 12.) @ np.asarray(profit['coefficients']))/float(profit['temperature'])
    return float(base._sigmoid(z)), float(z)


def _objective(z, y, parameters):
    slope, intercept = parameters
    p = base._sigmoid(z*slope+intercept)
    return len(y)*base._log_loss(y, p) + .5*CALIBRATION['penalty']*((slope-1)**2+intercept**2)


def _fit(z, labels):
    """Bounded monotonic two-parameter fit; no audit or penalty search."""
    x = np.column_stack((z, np.ones(len(z))))
    parameters = np.asarray([1., 0.])
    center = parameters.copy()
    for _ in range(CALIBRATION['maximum_iterations']):
        p = base._sigmoid(x@parameters)
        gradient = x.T@(p-labels)+CALIBRATION['penalty']*(parameters-center)
        hessian = x.T@(x*(p*(1-p))[:, None])+np.eye(2)*CALIBRATION['penalty']
        direction = np.linalg.solve(hessian, gradient)
        old = _objective(z, labels, parameters)
        step = 1.
        for _ in range(20):
            candidate = parameters-step*direction
            candidate[0] = np.clip(candidate[0], *CALIBRATION['slope_bounds'])
            candidate[1] = np.clip(candidate[1], *CALIBRATION['intercept_bounds'])
            if _objective(z, labels, candidate) <= old+1e-10:
                break
            step *= .5
        difference = float(np.max(abs(candidate-parameters)))
        parameters = candidate
        if difference < 1e-9:
            break
    return {'slope': float(parameters[0]), 'intercept': float(parameters[1])}


def fit_trade_quality_model(records, baseline_artifact, *, context):
    cohort = base._context(context)
    as_of = base._timestamp(context.get('as_of', int(time.time())))
    baseline = copy.deepcopy(baseline_artifact)
    inner, _ = _inner(baseline)
    if (baseline.get('artifact_digest') != base._seal(baseline)['artifact_digest']
            or inner.get('artifact_digest') != base._seal(inner)['artifact_digest']
            or baseline.get('context') != cohort):
        raise ValueError('quality_baseline_binding_invalid')
    if not isinstance(records, (list, tuple)) or not records or len(records) > 100000:
        raise ValueError('invalid_or_oversized_records')
    first = next((row for row in records if row.get('eligible') is True and not row.get('exclusion_reason')), None)
    if first is None:
        raise ValueError('quality_no_eligible_records')
    checked = entry.score_any_trade_candidate(baseline, first['features'], context={**cohort, 'as_of': as_of})
    if checked.get('available') is not True:
        raise ValueError('quality_baseline_unavailable')
    evidence = inner['evidence']
    parts = evidence['partitions']
    by_id = {}
    for row in records:
        if base._context(row.get('context')) != cohort or str(row.get('id')) in by_id:
            raise ValueError('quality_candidate_identity_mismatch')
        by_id[str(row['id'])] = row
    groups = {}
    for name, boundary in (('calibration', parts['audit']['start_decision_time']),
                           ('audit', inner['trained_as_of']+1)):
        part = parts[name]
        rows = [row for row in records if row.get('eligible') is True and not row.get('exclusion_reason')
            and part['start_decision_time'] <= base._timestamp(row['decision_time']) <= part['end_decision_time']
            and base._timestamp(row['label_end_time']) < boundary]
        rows.sort(key=lambda r: (r['decision_time'], str(r['id'])))
        if len(rows) != part['rows']:
            raise ValueError('quality_partition_identity_mismatch')
        groups[name] = rows
    calibration = groups['calibration']
    labels = np.asarray([base._number(row['net_r']) > 1e-9 for row in calibration], dtype=float)
    if len(calibration) < base.CONSTRAINTS['minimum_calibration'] or min(int(labels.sum()), len(labels)-int(labels.sum())) < base.CONSTRAINTS['minimum_class_samples']:
        raise ValueError('quality_calibration_insufficient')
    probability_logits = [_probability(baseline, row['features']) for row in calibration]
    old_p = np.asarray([p for p, _ in probability_logits])
    logits = np.asarray([z for _, z in probability_logits])
    parameters = _fit(logits, labels)
    fitted = base._sigmoid(logits*parameters['slope']+parameters['intercept'])
    receipt = [{'id': str(row['id']), 'decision_time': row['decision_time'], 'label_end_time': row['label_end_time'],
                'baseline_probability': float(p), 'label': int(y)} for row, p, y in zip(calibration, old_p, labels)]
    predictions = {str(row['id']): row for row in evidence['audit_predictions']}
    selected_rows = []
    for row in groups['audit']:
        previous = predictions.get(str(row['id']))
        if not previous or any(previous[key] != row[key] for key in ('decision_time', 'label_end_time', 'net_r')):
            raise ValueError('quality_audit_identity_mismatch')
        probability, logit = _probability(baseline, row['features'])
        if not math.isclose(probability, previous['probability_profit'], abs_tol=1e-10):
            raise ValueError('quality_baseline_probability_mismatch')
        if previous['independent']:
            selected_rows.append((row, previous, float(base._sigmoid(logit*parameters['slope']+parameters['intercept']))))
    if len(selected_rows) != evidence['audit']['independent_samples']:
        raise ValueError('quality_audit_independence_mismatch')
    returns = np.asarray([base._number(row['net_r']) for row, _, _ in selected_rows])
    costs = np.asarray([base._number(row['cost_r']) for row, _, _ in selected_rows])
    actual = (returns > 1e-9).astype(float)
    before = np.asarray([previous['probability_profit'] for _, previous, _ in selected_rows])
    after = np.asarray([p for _, _, p in selected_rows])
    expected = np.asarray([previous['expected_net_r'] for _, previous, _ in selected_rows])
    def metrics(p):
        chosen = (p >= base.ADMISSION['probability_min']) & (expected >= base.ADMISSION['expected_net_r_min'])
        opportunity = np.where(chosen, returns, 0.)
        delta = opportunity-returns
        lower, _ = base._lower_bound(delta)
        return {'log_loss': base._log_loss(actual, p), 'brier': float(np.mean((p-actual)**2)),
            'admitted': base._trade_metrics(returns[chosen]), 'double_cost_admitted': base._trade_metrics((returns-costs)[chosen]),
            'opportunity_net_r': float(opportunity.sum()), 'admission_coverage': float(chosen.mean()),
            'incremental_expectancy_r': float(delta.mean()), 'incremental_expectancy_lower_95_r': lower}
    baseline_metrics, challenger_metrics = metrics(before), metrics(after)
    future_evidence = copy.deepcopy(evidence)
    future_evidence['audit'].update({k: v for k, v in challenger_metrics.items() if k not in {'double_cost_admitted'}})
    failures = base._approval_failures(future_evidence)
    if as_of-inner['evaluation_end_time'] > base.MAX_AGE_SECONDS:
        failures.append('stale_evaluation_data')
    report = {'classification': 'exploratory_reused_historical_audit', 'fit_partition': 'calibration_only',
        'calibration_samples': len(calibration), 'calibration_profit_rate': float(labels.mean()),
        'calibration_mean_probability_before': float(old_p.mean()), 'calibration_mean_probability_after': float(fitted.mean()),
        'calibration_log_loss_before': base._log_loss(labels, old_p), 'calibration_log_loss_after': base._log_loss(labels, fitted),
        'independent_audit_samples': len(selected_rows), 'baseline': baseline_metrics, 'challenger': challenger_metrics,
        'audit_predictive_metrics_improved': challenger_metrics['log_loss'] < baseline_metrics['log_loss'] and challenger_metrics['brier'] < baseline_metrics['brier'],
        'inherited_qualification_failures': failures, 'independent_qualification_passed': not failures,
        'same_frozen_geometry_labels_costs_admission': True, 'return_model_changed': False,
        'candidate_identity_digest': hashlib.sha256(json.dumps([[row['id'], row['decision_time'], row['label_end_time'], row['net_r']] for row, _, _ in selected_rows], separators=(',', ':'), allow_nan=False).encode()).hexdigest(),
        'automatic_winner_selected': False, 'entry_authority': False, 'live_promotion': False,
        'limitations': ['Calibration residuals and Audit were inspected in previous research; this is not fresh independent validation.',
                       'Probability calibration cannot establish a missing predictive edge or actual broker profitability.',
                       'New future receipts with the same entry/fill protocol are required before any entry use.']}
    artifact = {'schema_version': 1, 'model_version': MODEL_VERSION, 'context': cohort,
        'available': True, 'approved': False, 'entry_authority': False, 'order_execution_authority': False,
        'automatic_promotion': False, 'created_at': as_of, 'expires_at': inner['expires_at'],
        'admission': dict(base.ADMISSION), 'calibration': copy.deepcopy(CALIBRATION), 'parameters': parameters,
        'fit_receipt_digest': hashlib.sha256(json.dumps(receipt, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest(),
        'baseline_artifact_digest': baseline['artifact_digest'], 'baseline_artifact': baseline,
        'evidence': report, 'reason': 'research_affine_calibration_not_entry_authority'}
    return base._seal(artifact)


def score_trade_quality_candidate(artifact, features, *, context):
    unavailable = {'available': False, 'approved': False, 'entry_authority': False,
                   'model_version': MODEL_VERSION, 'probability_profit': None, 'expected_net_r': None}
    try:
        cohort = base._context(context)
        now = base._timestamp(context.get('as_of', int(time.time())))
        if (artifact.get('schema_version') != 1 or artifact.get('model_version') != MODEL_VERSION
                or artifact.get('artifact_digest') != base._seal(artifact)['artifact_digest']
                or artifact.get('context') != cohort or artifact.get('calibration') != CALIBRATION
                or artifact.get('admission') != base.ADMISSION
                or artifact.get('approved') is not False or artifact.get('entry_authority') is not False
                or artifact.get('automatic_promotion') is not False or artifact.get('order_execution_authority') is not False):
            return {**unavailable, 'reason': 'quality_artifact_binding_invalid'}
        if now < base._timestamp(artifact['created_at']) or now > base._timestamp(artifact['expires_at']):
            return {**unavailable, 'reason': 'quality_artifact_not_current'}
        baseline = artifact['baseline_artifact']
        if artifact.get('baseline_artifact_digest') != baseline.get('artifact_digest'):
            return {**unavailable, 'reason': 'quality_baseline_binding_invalid'}
        result = entry.score_any_trade_candidate(baseline, features, context=context)
        if result.get('available') is not True:
            return {**unavailable, 'reason': 'quality_baseline_unavailable'}
        a, b = (base._number(artifact['parameters'][key]) for key in ('slope', 'intercept'))
        if not .05 <= a <= 5. or not -5. <= b <= 5.:
            return {**unavailable, 'reason': 'quality_parameters_invalid'}
        _, logit = _probability(baseline, features)
        probability = float(base._sigmoid(a*logit+b))
        return {'available': True, 'approved': False, 'entry_authority': False, 'model_version': MODEL_VERSION,
            'probability_profit': probability, 'expected_net_r': result['expected_net_r'],
            'candidate_admitted_for_research': probability >= base.ADMISSION['probability_min'] and result['expected_net_r'] >= base.ADMISSION['expected_net_r_min'],
            'artifact_digest': artifact['artifact_digest'], 'reason': 'research_probability_not_entry_permission',
            'calibration_method': CALIBRATION['method']}
    except (ValueError, TypeError, KeyError, OverflowError, AttributeError):
        return {**unavailable, 'reason': 'quality_artifact_or_features_invalid'}
