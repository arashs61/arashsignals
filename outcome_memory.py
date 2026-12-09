"""Read-only public market outcome memory, separate from personal trade history.

This is retrieval over qualified, immutable first-observation evidence. It never
fits a model, changes weights, creates labels, advances tracking or writes SQL.
"""
import copy
import hashlib
import json
import math
import sqlite3

import outcome_diagnostics as diagnostics
from timeframes import TIMEFRAME_SECONDS

REVISION = 'public_market_outcome_memory_v57'
MAX_MEMORY_BYTES = 6500
DECISION_DIMENSIONS = ('side', 'regime', 'entry_mode', 'stop_distance_atr', 'news_gate', 'cost_evidence')
METRIC_FIELDS = ('samples', 'wins', 'losses', 'breakeven', 'net_r', 'expectancy_r', 'sample_sufficient', 'minimum_samples')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError, OverflowError):
        return None


def _scope(context):
    result = diagnostics._context({'context': context, 'kind': 'frozen_observation'}, {})
    if (result['configuration_id'] == 'legacy_unknown' or result['recipe_id'] == 'legacy_unknown'
            or result['cost_bps'] is None or not 0 <= result['cost_bps'] <= 600):
        raise ValueError('memory_context_incomplete')
    return result


def _seal(value):
    value = copy.deepcopy(value)
    value.pop('digest',None)
    value['digest'] = hashlib.sha256(_json(value).encode()).hexdigest()
    return value


def unavailable(reason='outcome_memory_unavailable', *, as_of=None):
    return _seal({'revision': REVISION, 'available': False, 'state': reason, 'as_of': as_of,
                  'entry_authority': False, 'model_weights_changed': False,
                  'paid_ai_calls': 0, 'personal_account_data_included': False})


def decision_cutoff(status, frame):
    """The closed input boundary is stable across polls and async role turns."""
    stamp = _number(status.get('last_closed_time'))
    if stamp is None or stamp <= 0 or str(frame) not in TIMEFRAME_SECONDS:
        raise ValueError('memory_cutoff_invalid')
    return stamp + TIMEFRAME_SECONDS[str(frame)]


def context_for(core, status, symbol, frame):
    policy = status.get('policy') or (core.live_policy() if callable(getattr(core, 'live_policy', None)) else {})
    cost = policy.get('round_trip_cost_bps')
    if cost is None and callable(getattr(core, 'configured_engine_cost_bps', None)):
        cost = core.configured_engine_cost_bps()
    return {'symbol': symbol, 'timeframe': str(frame), 'provider': core.provider_key(status.get('provider', '')),
            'source_id': status.get('source_id'), 'policy_id': policy.get('policy_id'),
            'configuration_id': status.get('configuration_id'), 'recipe_id': status.get('recipe_id'),
            'model_version': getattr(core, 'SIGNAL_MODEL_VERSION', None), 'cost_bps': cost}


def build(rows, context, *, as_of):
    """Pure bounded retrieval; all outcome selection uses one frozen cutoff."""
    cutoff = _number(as_of)
    if cutoff is None or cutoff <= 0:
        raise ValueError('memory_cutoff_invalid')
    expected = _scope(context)
    retained, foreign, future, unverified = [], 0, 0, 0
    for raw in rows:
        try:
            actual = _scope(raw.get('context') or {})
            if actual != expected:
                foreign += 1
                continue
            observed = _number(raw.get('observed_at'))
            if observed is None or observed > cutoff:
                future += 1
                continue
            item = copy.deepcopy(raw)
            if raw.get('ledger_integrity_verified') is not True or raw.get('timing_verified') is not True:
                # Keep occupancy without allowing the row to become an outcome.
                item['tracking_exclusion'] = 'memory_integrity_unverified'
                item['accepted'] = None
                unverified += 1
            feature_at = _number(raw.get('features_observed_at'))
            if (raw.get('feature_timing_verified') is not True or feature_at is None
                    or feature_at > observed or feature_at > cutoff):
                item.update(features={}, feature_timing_verified=False)
            retained.append(item)
        except (ValueError, TypeError, KeyError, OverflowError, AttributeError):
            unverified += 1
    result = diagnostics.report(retained, now=cutoff, example_limit=3)
    cohorts = result.get('cohorts') or []
    cohort = cohorts[0] if len(cohorts) == 1 else {}
    metrics = cohort.get('independent_metrics') or {}
    public = {'revision': REVISION, 'available': bool(metrics.get('samples')),
        'state': 'qualified_history_available' if metrics.get('samples') else 'collecting_qualified_history',
        'context': expected, 'as_of': cutoff, 'cohort_id': cohort.get('cohort_id'),
        'independent_metrics': {key: metrics.get(key) for key in METRIC_FIELDS},
        'coverage': {'loaded_rows': len(rows), 'matching_observations': len(retained),
            'foreign_context_rows': foreign, 'future_observation_rows': future,
            'unverified_rows': unverified, 'counts': cohort.get('counts', {}),
            'exclusions': cohort.get('exclusions', {}), 'invalid_rows': result.get('invalid_row_reasons', {})},
        'decision_condition_groups': [], 'observed_failure_patterns': [],
        'loss_examples_with_counterexamples': cohort.get('loss_examples_with_counterexamples', []),
        'recent_success_examples': cohort.get('recent_success_examples', []),
        'interpretation': 'observational_evidence_not_causal_explanations',
        'cause_hypotheses_verified': False, 'entry_authority': False,
        'model_weights_changed': False, 'paid_ai_calls': 0, 'personal_account_data_included': False,
        'limitations': ['Stop loss does not establish a wrong direction forecast or an overly tight stop.',
            'Post-entry paths and costs are observed outcomes, never prospective matching features.',
            'Unknown decision features stay unknown; no missing legacy data is reconstructed.',
            'Success counterexamples use the same recorded pre-entry conditions; absence proves no rule.',
            'Overlapping observations are excluded from independent metrics before outcome selection.',
            'Small samples support description only; causes require a separate held-out test.']}
    groups = cohort.get('groups') or {}
    for dimension in DECISION_DIMENSIONS:
        for bucket, group in (groups.get(dimension) or {}).items():
            values = group['metrics']
            public['decision_condition_groups'].append({'dimension': dimension, 'condition': bucket,
                **{key: values.get(key) for key in METRIC_FIELDS}})
    for dimension in ('trade_path', 'net_outcome'):
        for bucket, group in (groups.get(dimension) or {}).items():
            values = group['metrics']
            public['observed_failure_patterns'].append({'dimension': dimension, 'observed_pattern': bucket,
                **{key: values.get(key) for key in METRIC_FIELDS}, 'known_only_after_entry': True})
    public['omitted_examples_for_size'] = 0
    while len(_json(public).encode()) + 80 > MAX_MEMORY_BYTES:
        if public['recent_success_examples']:
            public['recent_success_examples'].pop(0)
        elif len(public['loss_examples_with_counterexamples']) > 1:
            public['loss_examples_with_counterexamples'].pop()
        elif public['decision_condition_groups']:
            public['decision_condition_groups'].pop()
        else:
            return unavailable('outcome_memory_budget_unavailable', as_of=cutoff)
        public['omitted_examples_for_size'] += 1
    return _seal(public)


def load_snapshot(db_factory, context, *, as_of, limit=diagnostics.MAXIMUM_ROWS):
    """Read the existing public ledger; never initializes or advances anything."""
    try:
        scope = _scope(context)
        rows = diagnostics.load_rows(db_factory, scope['symbol'], scope['timeframe'],
                                     provider=scope['provider'], source_id=scope['source_id'], limit=limit)
        current=build(rows,scope,as_of=as_of)
        # Other recorded releases are learning references, never substitutes for
        # exact current evidence, validation samples or an automatic gate.
        groups={}
        stable=('symbol','timeframe','provider','source_id','cost_bps','population')
        for row in rows:
            try:
                other=_scope(row.get('context')or{})
                if other==scope or any(other[k]!=scope[k]for k in stable):continue
                key=_json(other);groups.setdefault(key,[]).append(row)
            except (ValueError,TypeError,KeyError):continue
        references=[]
        ordered=sorted(groups.items(),key=lambda item:max(float(r.get('observed_at')or 0)for r in item[1]),reverse=True)
        for encoded,items in ordered[:3]:
            other=json.loads(encoded);past=build(items,other,as_of=as_of)
            if not past.get('available'):continue
            references.append({'context':other,'scope':'historical_different_release_reference',
                'differences':[k for k in scope if scope[k]!=other[k]],
                'independent_metrics':past['independent_metrics'],
                'decision_condition_groups':past['decision_condition_groups'][:4],
                'observed_failure_patterns':past['observed_failure_patterns'][:3],
                'loss_examples_with_counterexamples':past['loss_examples_with_counterexamples'][:1],
                'recent_success_examples':past['recent_success_examples'][:1],
                'usable_for_current_validation':False,'entry_authority':False,
                'cause_hypotheses_verified':False})
        current['historical_references']=references
        current['historical_reference_use']='hypothesis_generation_only_never_current_training_or_validation'
        while len(_json(current).encode())+80>MAX_MEMORY_BYTES and references:references.pop()
        return _seal(current)
    except (ValueError, TypeError, KeyError, OverflowError, sqlite3.Error, OSError):
        return unavailable(as_of=_number(as_of))
