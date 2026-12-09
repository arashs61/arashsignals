"""Research-only economic review of an existing frozen candidate benchmark.

Selections and occupancy come from trade_research.benchmark_variants. This
module never reruns admission, selects a winner, modifies thresholds, fits a
model, or grants permission to enter. Fixed-selection cost stress is not a new
strategy replay. Unselected profitable reference plans are descriptive identity
differences; overlapping plans and different re-entry paths make causal claims
about missed profit invalid.
"""
import json
import math

from timeframes import TIMEFRAME_SECONDS
from trade_outcome_model import ADMISSION, CONSTRAINTS, _seal, _trade_metrics

REVISION = 'economic_research_review_v41'
VARIANTS = ('technical_only', 'current_direction_ml', 'trade_outcome_ml')
CONTEXT_KEYS = ('symbol', 'timeframe', 'provider', 'source_id', 'policy_id')


def _number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('invalid_number')
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('invalid_number')
    return result


def _integer(value):
    result = _number(value)
    if result != int(result):
        raise ValueError('invalid_integer')
    return int(result)


def _context(value):
    if not isinstance(value, dict):
        raise ValueError('missing_context')
    result = {key: value.get(key) for key in CONTEXT_KEYS}
    if any(not isinstance(v, str) or not v.strip() for v in result.values()):
        raise ValueError('missing_context')
    if result['timeframe'] not in TIMEFRAME_SECONDS:
        raise ValueError('unsupported_timeframe')
    return result


def _qualified(row, settlement_end):
    if row.get('eligible') is not True or row.get('exclusion_reason'):
        return False
    try:
        decision = _integer(row.get('decision_time'))
        end = _integer(row.get('label_end_time'))
        net, cost = _number(row.get('net_r')), _number(row.get('cost_r'))
        return 0 < decision < end <= settlement_end and abs(net) <= 100 and cost >= 0
    except (ValueError, TypeError, OverflowError):
        return False


def _exclusions(rows, settlement_end):
    counts = {}
    for row in rows:
        if _qualified(row, settlement_end):
            continue
        code = row.get('exclusion_reason')
        # Never include free provider text, credentials or account data.
        if not isinstance(code, str) or not code or len(code) > 100 or not all(c.islower() or c.isdigit() or c == '_' for c in code):
            code = 'invalid_or_incomplete_costed_label'
        counts[code] = counts.get(code, 0) + 1
    return counts


def _selected(pool_by_id, variant, settlement_end, seconds):
    ids = variant.get('selected_record_ids')
    if not isinstance(ids, list) or len(ids) > 100000:
        raise ValueError('benchmark_selection_unavailable')
    canonical = [str(value) for value in ids]
    if len(set(canonical)) != len(canonical) or any(value not in pool_by_id for value in canonical):
        raise ValueError('invalid_benchmark_selected_ids')
    rows = [pool_by_id[value] for value in canonical]
    if rows != sorted(rows, key=lambda row: (row['decision_time'], str(row['id']))):
        raise ValueError('benchmark_selection_not_chronological')
    busy_until = 0
    for row in rows:
        decision = _integer(row['decision_time'])
        if decision < busy_until:
            raise ValueError('benchmark_selection_overlap')
        end = row.get('label_end_time')
        end = _integer(end) if end is not None else settlement_end
        busy_until = max(decision + seconds, end)
    return rows


def _audit_contract(artifact, context, period):
    if not isinstance(artifact, dict) or artifact.get('available') is not True:
        return False, 'research_artifact_unavailable'
    try:
        if artifact.get('context') != context:
            raise ValueError('artifact_context_mismatch')
        if artifact.get('artifact_digest') != _seal(artifact)['artifact_digest']:
            raise ValueError('artifact_integrity_mismatch')
        if artifact.get('admission') != ADMISSION:
            raise ValueError('economic_threshold_policy_mismatch')
        partitions = artifact['evidence']['partitions']
        for current, following in (('train', 'development'), ('development', 'calibration'), ('calibration', 'audit')):
            if _integer(partitions[current]['label_end_max']) >= _integer(partitions[following]['start_decision_time']):
                raise ValueError('artifact_partition_label_overlap')
        audit = partitions['audit']
        if (_integer(audit['start_decision_time']) != period['start_decision_time']
                or _integer(audit['end_decision_time']) != period['end_decision_time']):
            raise ValueError('benchmark_period_not_artifact_audit')
        if not 0 < _integer(audit['label_end_max']) <= period['settlement_end'] <= _integer(artifact['trained_as_of']):
            raise ValueError('audit_labels_not_mature_at_evaluation')
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        reason = str(exc)
        return False, reason if reason in {
            'artifact_context_mismatch', 'artifact_integrity_mismatch', 'economic_threshold_policy_mismatch',
            'artifact_partition_label_overlap', 'benchmark_period_not_artifact_audit',
            'audit_labels_not_mature_at_evaluation'} else 'incomplete_audit_contract'
    return True, 'purged_audit_and_fixed_thresholds_verified'


def _cost_contract(pool, settlement_end, supplied):
    """Bind cost stress to the label's declared bps and actual tracked fill."""
    rows = [row for row in pool.values() if _qualified(row, settlement_end)]
    try:
        declared = _number(supplied) if supplied is not None else None
        for row in rows:
            candidate, tracked = row.get('candidate') or {}, row.get('tracking') or {}
            bps = _number(candidate.get('round_trip_cost_bps'))
            if declared is None:
                declared = bps
            fill, stop = _number(tracked.get('entry_fill')), _number(candidate.get('stop'))
            gross, net, cost = _number(tracked.get('gross_r')), _number(row['net_r']), _number(row['cost_r'])
            if (not 0 <= bps <= 600 or not math.isclose(bps, declared, abs_tol=1e-10)
                    or min(fill, stop) <= 0 or fill == stop
                    or not math.isclose(cost, fill*bps/10000/abs(fill-stop), abs_tol=1e-8)
                    or not math.isclose(net, gross-cost, abs_tol=1e-8)):
                raise ValueError()
        if not rows or declared is None:
            raise ValueError()
    except (KeyError, ValueError, TypeError, OverflowError):
        return {'verified': False, 'reason': 'costed_label_contract_unverified',
                'round_trip_cost_bps': None, 'verified_labels': 0}
    return {'verified': True, 'reason': 'same_declared_bps_actual_fill_net_r_verified',
            'round_trip_cost_bps': declared, 'verified_labels': len(rows),
            'historical_cost_observations': False}


def _calibration(artifact, pool_by_id, settlement_end):
    rows = ((artifact or {}).get('evidence') or {}).get('audit_predictions')
    unavailable = {'available': False, 'reason': 'independent_audit_predictions_unavailable',
                   'samples': 0, 'is_trade_win_probability_validation': False}
    if not isinstance(rows, list):
        return unavailable
    values, seen, occupied = [], set(), 0
    try:
        for prediction in sorted(rows, key=lambda p: (p['decision_time'], str(p['id']))):
            if prediction.get('independent') is not True:
                continue
            identity = str(prediction['id'])
            if identity in seen or identity not in pool_by_id:
                raise ValueError()
            seen.add(identity)
            record = pool_by_id[identity]
            if (not _qualified(record, settlement_end)
                    or prediction['decision_time'] != record['decision_time']
                    or prediction['label_end_time'] != record['label_end_time']
                    or _integer(record['decision_time']) < occupied
                    or not math.isclose(_number(prediction['net_r']), _number(record['net_r']), abs_tol=1e-10)):
                raise ValueError()
            occupied = _integer(record['label_end_time'])
            probability = _number(prediction['probability_profit'])
            if not 0 <= probability <= 1:
                raise ValueError()
            values.append((probability, int(record['net_r'] > 1e-9)))
    except (KeyError, TypeError, ValueError, OverflowError):
        return {**unavailable, 'reason': 'independent_audit_prediction_binding_invalid'}
    if not values:
        return unavailable
    bins = []
    for index in range(5):
        group = [(p, y) for p, y in values if min(4, int(p * 5)) == index]
        bins.append({'lower': index / 5, 'upper': (index + 1) / 5, 'samples': len(group),
            'mean_predicted_probability': sum(p for p, _ in group) / len(group) if group else None,
            'observed_positive_net_r_fraction': sum(y for _, y in group) / len(group) if group else None})
    count = len(values)
    return {'available': True, 'scope': 'independent_costed_audit_labels_only',
        'target': 'terminal_net_r_positive_on_declared_costs',
        'samples': count, 'brier': sum((p-y)**2 for p, y in values)/count,
        'log_loss': -sum(y*math.log(max(1e-9, p))+(1-y)*math.log(max(1e-9, 1-p)) for p, y in values)/count,
        'five_bin_descriptive_calibration_gap': sum(b['samples']*abs(b['mean_predicted_probability']-b['observed_positive_net_r_fraction']) for b in bins if b['samples'])/count,
        'bins': bins, 'calibration_fit_on_audit': False,
        'statistical_validity_established': False,
        'note': 'Bin frequencies describe this held-out sample and are not a guaranteed future trade win rate.'}


def review(records, benchmark, artifact, *, context, direction_replay=None, round_trip_cost_bps=None):
    """Review the supplied selections; do not change a model or live policy.

    Thresholds are the existing 0.60 profit-probability/0.05 expected-Net-R
    research recipe. No threshold is selected from audit returns. The direction
    branch remains a sparse gate diagnostic when only scheduled fits exist.
    """
    result = {'revision': REVISION, 'status': 'unavailable', 'reason': 'unverified_benchmark',
        'entry_authority': False, 'automatic_promotion': False, 'automatic_winner': None,
        'live_policy_changed': False, 'profitability_verified': False,
        'full_live_policy_replayed': False, 'current_live_policy_superiority_established': False,
        'admission': dict(ADMISSION), 'threshold_selected_from_audit': False,
        'criteria_result': 'research_evidence_only',
        'criteria_review': {'direction_target': .80,
            'direction_target_is_trade_win_rate': False,
            'economic_objective': 'costed_net_r_drawdown_calibration_and_opportunity_coverage',
            'minimum_independent_audit': CONSTRAINTS['minimum_audit_independent'],
            'minimum_qualified_selected': CONSTRAINTS['minimum_admitted_independent'],
            'minimum_profit_factor': CONSTRAINTS['minimum_profit_factor'],
            'maximum_drawdown_r': CONSTRAINTS['maximum_drawdown_r'],
            'research_evidence_passed': False, 'failures': []},
        'variants': {}, 'limitations': [
            'Historical OHLC research does not replay news, external AI, funding or actual venue execution.',
            'Direction scores may use a sparse fixed schedule; unscheduled candidates are abstentions, not model mistakes.',
            'Each supplied variant keeps its own occupancy; metrics are not a causal decomposition of re-entry effects.',
            'Unselected profitable reference plans are descriptive identity differences, not recoverable account profit.',
            'Cost stress keeps selections fixed; it does not rerun a strategy under changed costs.',
            'Five chronological block uncertainty is approximate and does not establish market independence.',
            'Research criteria do not authorize entries, select a winner or establish future profitability.']}
    try:
        cohort = _context(context)
        if (not isinstance(records, (list, tuple)) or len(records) > 100000
                or not isinstance(benchmark, dict)):
            raise ValueError('invalid_evaluation_inputs')
        if (benchmark.get('same_candidate_pool') is not True
                or benchmark.get('one_active_plan_per_variant') is not True
                or benchmark.get('candidate_geometry_frozen') is not True
                or benchmark.get('entry_policy') != 'next_bar_open'
                or benchmark.get('same_bar_policy') != 'stop_first'
                or benchmark.get('partial_weights') != [.40, .35, .25]
                or benchmark.get('full_live_policy_replayed') is not False):
            raise ValueError('unverified_benchmark_recipe')
        period = {key: _integer(benchmark['evaluation_period'][key]) for key in
                  ('start_decision_time', 'end_decision_time', 'settlement_end')}
        if not 0 <= period['start_decision_time'] <= period['end_decision_time'] <= period['settlement_end']:
            raise ValueError('invalid_evaluation_period')
        all_by_id = {}
        for row in records:
            if _context(row.get('context')) != cohort:
                raise ValueError('mixed_research_context')
            if isinstance(row.get('id'), bool) or not isinstance(row.get('id'), (str, int)):
                raise ValueError('invalid_research_record_id')
            identity = str(row['id'])
            if not identity or identity in all_by_id:
                raise ValueError('duplicate_research_record')
            _integer(row['decision_time'])
            all_by_id[identity] = row
        pool = {identity: row for identity, row in all_by_id.items()
                if period['start_decision_time'] <= row['decision_time'] <= period['end_decision_time']}
        if type(benchmark.get('candidate_pool_count')) is not int or benchmark['candidate_pool_count'] != len(pool):
            raise ValueError('benchmark_pool_count_mismatch')
        seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
        selections = {}
        for name in VARIANTS:
            variant = benchmark.get('variants', {}).get(name) or {}
            if variant.get('status') != 'completed':
                result['variants'][name] = {'status': 'not_run', 'reason': variant.get('reason') or 'benchmark_not_completed',
                                            'metrics': None, 'cost_stress': None}
                continue
            selected = _selected(pool, variant, period['settlement_end'], seconds)
            selections[name] = selected
            qualified = [r for r in selected if _qualified(r, period['settlement_end'])]
            metrics = _trade_metrics([r['net_r'] for r in qualified])
            stress_rows = [r['net_r']-r['cost_r'] for r in qualified]
            result['variants'][name] = {'status': 'descriptive', 'same_pool_candidates': len(pool),
                'selected_candidates': len(selected), 'qualified_closed_trades': len(qualified),
                'selected_fraction_of_pool': len(selected)/len(pool) if pool else None,
                'qualified_fraction_of_selected': len(qualified)/len(selected) if selected else None,
                'selected_exclusions': _exclusions(selected, period['settlement_end']),
                'metrics': metrics, 'cost_stress': {'round_trip_cost_multiplier': 2,
                    'selection_recomputed': False, 'metrics': _trade_metrics(stress_rows)}}
            if name == 'current_direction_ml':
                direction = direction_replay if isinstance(direction_replay, dict) else {}
                result['variants'][name].update(
                    scope='sparse_current_direction_gate_diagnostic_not_full_live_policy',
                    schedule_status=direction.get('status', 'schedule_not_supplied'),
                    scheduled_prediction_count=direction.get('prediction_count'),
                    declared_schedule_count=direction.get('declared_schedule_count'),
                    zero_selections_do_not_establish_poor_profitability=True)
        reference = [r for r in selections.get('technical_only', []) if _qualified(r, period['settlement_end'])]
        for name, selected in selections.items():
            identities = {str(r['id']) for r in selected}
            unselected = [r for r in reference if str(r['id']) not in identities]
            result['variants'][name]['reference_opportunity_differences'] = {
                'scope': 'descriptive_identity_differences_not_causal_missed_profit',
                'reference_qualified_opportunities': len(reference),
                'reference_unselected': len(unselected),
                'profitable_reference_unselected': sum(r['net_r'] > 1e-9 for r in unselected),
                'losing_reference_unselected': sum(r['net_r'] < -1e-9 for r in unselected)}
        audit_verified, audit_reason = _audit_contract(artifact, cohort, period)
        costs = _cost_contract(pool, period['settlement_end'], round_trip_cost_bps)
        result.update(context=cohort, evaluation_period=period, same_pool_candidates=len(pool),
            qualified_mature_pool_candidates=sum(_qualified(r, period['settlement_end']) for r in pool.values()),
            pool_exclusions=_exclusions(list(pool.values()), period['settlement_end']),
            audit_contract={'verified': audit_verified, 'reason': audit_reason},
            cost_contract=costs,
            calibration=_calibration(artifact, pool, period['settlement_end']) if audit_verified else
                        {'available': False, 'reason': audit_reason, 'samples': 0})
        failures = []
        if not audit_verified:
            failures.append(audit_reason)
        if costs['verified'] is not True:
            failures.append(costs['reason'])
        if not pool:
            failures.append('no_audit_candidates')
        outcome = result['variants'].get('trade_outcome_ml') or {}
        metrics = outcome.get('metrics')
        if not metrics:
            failures.append('outcome_variant_not_evaluated')
        else:
            if metrics['samples'] < CONSTRAINTS['minimum_admitted_independent']:
                failures.append('insufficient_qualified_outcome_trades')
            if metrics['expectancy_lower_95_r'] is None or metrics['expectancy_lower_95_r'] <= 0:
                failures.append('net_expectancy_not_supported')
            if metrics['positive_blocks'] < CONSTRAINTS['minimum_positive_blocks']:
                failures.append('unstable_chronological_blocks')
            if metrics['max_drawdown_r'] > CONSTRAINTS['maximum_drawdown_r']:
                failures.append('drawdown_limit_failed')
            pf = metrics['profit_factor']
            if (pf is not None and pf < CONSTRAINTS['minimum_profit_factor']) or (pf is None and not metrics.get('all_nonnegative')):
                failures.append('profit_factor_not_supported')
            stress = outcome['cost_stress']['metrics']
            if stress['expectancy_lower_95_r'] is None or stress['expectancy_lower_95_r'] <= 0:
                failures.append('fixed_selection_cost_stress_not_supported')
        evidence = (artifact or {}).get('evidence') or {}
        if (evidence.get('audit') or {}).get('independent_samples', 0) < CONSTRAINTS['minimum_audit_independent']:
            failures.append('insufficient_independent_model_audit')
        if artifact is None or artifact.get('approved') is not True or (evidence.get('approval') or {}).get('passed') is not True:
            failures.append('existing_outcome_artifact_evidence_not_approved')
        if result['calibration'].get('available') is not True:
            failures.append('independent_calibration_evidence_unavailable')
        result['criteria_review'].update(research_evidence_passed=not failures, failures=failures,
            direction_policy_changed=False, tested_economic_thresholds=dict(ADMISSION),
            cost_stress_lower_bound_required_positive=True)
        result.update(status='research_evidence_only' if audit_verified else 'insufficient',
                      reason='predeclared_research_checks_passed_requires_forward' if not failures else failures[0])
        # Numerical stress must not leak Infinity/NaN into a persisted report.
        try:
            json.dumps(result, allow_nan=False)
        except ValueError:
            raise ValueError('nonfinite_economic_metrics') from None
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        allowed = {'invalid_evaluation_inputs', 'unverified_benchmark_recipe', 'invalid_evaluation_period',
            'mixed_research_context', 'duplicate_research_record', 'benchmark_pool_count_mismatch',
            'benchmark_selection_unavailable', 'invalid_benchmark_selected_ids',
            'benchmark_selection_not_chronological', 'benchmark_selection_overlap',
            'missing_context', 'unsupported_timeframe', 'invalid_research_record_id',
            'nonfinite_economic_metrics'}
        reason = str(exc)
        result.update(status='unavailable', reason=reason if reason in allowed else 'invalid_evaluation_inputs', variants={})
        result['criteria_review'].update(research_evidence_passed=False, failures=[result['reason']])
    return result
