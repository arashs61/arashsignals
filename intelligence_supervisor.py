"""Bounded numerical error analysis and learning decisions, never entry authority.

This is a deterministic supervisor around real ML evidence, not another paid LLM
role. It records falsifiable diagnoses, delayed-label error clusters and the
conditions for another shadow experiment. Prediction/gate code is unchanged.
"""
from collections import Counter
import hashlib
import json
import math
import re
import sqlite3
import time

from performance_supervisor import PerformanceSupervisor, _context
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe

REVISION = 'intelligence_supervisor_v1'
REVIEW_SECONDS = 900
MAX_MARKETS_PER_TICK = 2
MAX_REGISTERED_MARKETS = 16
MAX_LABEL_ROWS = 5000
MAX_REPORT_BYTES = 12000
CLASSES = ('SHORT', 'WAIT', 'LONG')
DRIFT_WINDOW = 50


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _dict(value):
    return value if isinstance(value, dict) else {}


def _number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError, OverflowError):
        return None


def _code(value, fallback='unavailable'):
    return value if isinstance(value, str) and re.fullmatch('[a-z][a-z0-9_]{0,100}', value) else fallback


def _rows(con, query, values=()):
    cursor = con.execute(query, values)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _quality(model):
    model, failures = _dict(model), []
    validation = _dict(model.get('validation'))
    target = _dict(validation.get('quality_target'))
    skill = _dict(validation.get('forecast_skill'))
    gates = _dict(model.get('gates'))
    if model.get('available') is not True:
        failures.append('numeric_model_unavailable')
    else:
        if gates.get('confidence') is not True:
            failures.append('direction_confidence_or_edge_below_policy')
        if gates.get('validation') is not True:
            failures.append('held_out_validation_not_passed')
        if target.get('supported') is not True:
            failures.append('held_out_quality_target_not_supported')
        if skill.get('supported') is not True:
            failures.append('causal_baseline_not_beaten')
        if gates.get('regime') is not True:
            failures.append('regime_not_admitted')
    fields = ('folds', 'samples', 'directional_predictions', 'balanced_accuracy',
              'net_expectancy_bps', 'positive_folds', 'brier_multiclass', 'log_loss')
    return {'available': model.get('available') is True, 'approved': model.get('approved') is True,
            'signal': model.get('signal') if model.get('signal') in CLASSES else 'WAIT',
            'predictor_revision': _code(model.get('predictor_revision'), 'prior_predictor'),
            'training_samples': _number(model.get('training_samples')),
            'model_input_candles': _number(model.get('model_input_candles')),
            'maximum_training_candles': _number(model.get('maximum_training_candles')),
            'audit_diagnostics': _dict(validation.get('diagnostics')),
            'confidence': _number(model.get('confidence')), 'minimum_confidence': _number(model.get('min_confidence')),
            'quality_failures': failures,
            'validation': {key: _number(validation.get(key)) for key in fields},
            'held_out_quality_target': {key: (_number(target.get(key)) if key != 'supported' else target.get(key) is True)
                 for key in ('target', 'minimum_samples', 'samples', 'observed_rate', 'lower_95', 'supported')},
            'causal_baseline': {key: (_number(skill.get(key)) if key != 'supported' else skill.get(key) is True)
                 for key in ('development_model_log_loss', 'development_reference_log_loss',
                             'audit_model_log_loss', 'audit_reference_log_loss', 'supported')},
            'direction_confidence_is_trade_profit_probability': False}


def error_analysis(samples):
    """Pure, chronological three-class diagnostics from already verified labels."""
    matrix = [[0]*3 for _ in CLASSES]
    errors = Counter(correct=0, directional_reversal=0, direction_predicted_but_wait_realized=0,
                     wait_predicted_but_direction_realized=0, high_confidence_error=0)
    losses, labels = [], []
    for probabilities, label in samples:
        if (label not in CLASSES or not isinstance(probabilities, (list, tuple)) or len(probabilities) != 3
                or any(_number(value) is None or not 0 <= _number(value) <= 1 for value in probabilities)):
            raise ValueError('invalid_numeric_forecast_label')
        probabilities = [_number(value) for value in probabilities]
        if abs(sum(probabilities)-1) > .001:
            raise ValueError('invalid_numeric_forecast_label')
        total = sum(probabilities)
        probabilities = [value/total for value in probabilities]
        predicted = max(range(3), key=lambda index: probabilities[index])
        actual = CLASSES.index(label)
        matrix[actual][predicted] += 1
        labels.append(actual)
        losses.append(sum((probability-int(index == actual))**2 for index, probability in enumerate(probabilities)))
        if actual == predicted:
            errors['correct'] += 1
        else:
            errors['high_confidence_error'] += probabilities[predicted] >= .70
            if predicted == 1:
                errors['wait_predicted_but_direction_realized'] += 1
            elif actual == 1:
                errors['direction_predicted_but_wait_realized'] += 1
            else:
                errors['directional_reversal'] += 1
    classes = {}
    for index, name in enumerate(CLASSES):
        support = sum(matrix[index])
        predicted = sum(row[index] for row in matrix)
        classes[name] = {'support': support, 'predicted': predicted,
                         'precision': matrix[index][index]/predicted if predicted else None,
                         'recall': matrix[index][index]/support if support else None}
    drift = {'state': 'awaiting_two_fixed_label_windows', 'warning': False,
             'minimum_samples': DRIFT_WINDOW*2, 'window_samples': DRIFT_WINDOW,
             'brier_deterioration_threshold': .10, 'class_distribution_l1_threshold': .40,
             'is_statistical_significance_test': False, 'entry_authority': False}
    if len(samples) >= DRIFT_WINDOW*2:
        prior, recent = losses[-100:-50], losses[-50:]
        prior_labels, recent_labels = Counter(labels[-100:-50]), Counter(labels[-50:])
        old_loss, new_loss = sum(prior)/50, sum(recent)/50
        distance = sum(abs(recent_labels[index]/50-prior_labels[index]/50) for index in range(3))
        drift.update(state='descriptive_comparison', prior_brier=old_loss, recent_brier=new_loss,
                     brier_change=new_loss-old_loss, label_distribution_l1=distance,
                     warning=new_loss-old_loss >= .10 or distance >= .40)
    return {'samples': len(samples), 'confusion_matrix': matrix,
            'matrix_rows': 'realized_SHORT_WAIT_LONG', 'matrix_columns': 'predicted_SHORT_WAIT_LONG',
            'class_metrics': classes, 'error_clusters': dict(errors), 'drift': drift,
            'target': 'declared_ml_three_class_horizon_return', 'is_trade_win_rate': False,
            'overlapping_horizons_may_be_dependent': True,
            'brier_multiclass': sum(losses)/len(losses) if losses else None}


class IntelligenceSupervisor:
    def __init__(self, db_factory, learning, performance, *, clock=time.time):
        self.db, self.learning, self.performance, self.clock = db_factory, learning, performance, clock
        with self.db() as con:
            con.executescript('''
                CREATE TABLE IF NOT EXISTS intelligence_markets(
                  market_key TEXT PRIMARY KEY,symbol TEXT NOT NULL,timeframe TEXT NOT NULL,
                  context_id TEXT NOT NULL,context_json TEXT NOT NULL,model_json TEXT NOT NULL,
                  closed_bar INTEGER NOT NULL,observed_at REAL NOT NULL,last_review_at REAL NOT NULL DEFAULT 0,
                  next_review_at REAL NOT NULL DEFAULT 0,last_error TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS intelligence_reviews(
                  id TEXT PRIMARY KEY,market_key TEXT NOT NULL,context_id TEXT NOT NULL,
                  created_at REAL NOT NULL,payload_json TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS intelligence_reviews_market
                  ON intelligence_reviews(market_key,created_at);
            ''')

    def observe(self, symbol, frame, context, status, observed_at=None, *, trusted=False):
        now = self.clock()
        observed = now if observed_at is None else _number(observed_at)
        if trusted is not True:
            return {'recorded': False, 'reason': 'trusted_intelligence_context_required'}
        try:
            symbol, frame = str(symbol).upper(), normalize_timeframe(frame)
            context = _context(context)
            if context['symbol'] != symbol or context['timeframe'] != frame:
                raise ValueError('intelligence_context_mismatch')
            if observed is None or not now-120 <= observed <= now+5:
                raise ValueError('non_realtime_observation')
            if any(status.get(key) is not True for key in ('exact', 'sources_consistent', 'confirmation_history_complete')):
                raise ValueError('intelligence_nonexact_source')
            closed = status.get('last_closed_time')
            seconds = TIMEFRAME_SECONDS[frame]
            if type(closed) is not int or not closed+seconds <= observed < closed+2*seconds:
                raise ValueError('intelligence_stale_or_open_candle')
            if not isinstance(status.get('input_digest'), str) or not re.fullmatch('[a-f0-9]{64}', status['input_digest']):
                raise ValueError('intelligence_input_identity_missing')
            for key in ('source_id', 'configuration_id', 'recipe_id'):
                if status.get(key) is not None and status[key] != context[key]:
                    raise ValueError('intelligence_context_mismatch')
            model = _quality(status.get('ml'))
            # Gate reason text is never copied; only bounded server-owned codes.
            model['entry_reason'] = _code(status.get('reason'), 'entry_conditions_incomplete')
            model['entry_ready'] = status.get('state') == 'ready'
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            return {'recorded': False, 'reason': _code(str(exc), 'intelligence_observation_invalid')}
        market, identity = _hash([symbol, frame]), _hash(context)
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            previous = _rows(con, 'SELECT context_id,closed_bar,observed_at FROM intelligence_markets WHERE market_key=?', (market,))
            if previous and (previous[0]['observed_at'] > observed or
                    previous[0]['context_id'] == identity and previous[0]['closed_bar'] == closed):
                return {'recorded': False, 'reason': 'intelligence_observation_already_known'}
            if not previous and con.execute('SELECT count(*) FROM intelligence_markets').fetchone()[0] >= MAX_REGISTERED_MARKETS:
                return {'recorded': False, 'reason': 'intelligence_market_limit'}
            con.execute('''INSERT INTO intelligence_markets VALUES(?,?,?,?,?,?,?,?,0,0,'')
                ON CONFLICT(market_key) DO UPDATE SET context_id=excluded.context_id,
                  context_json=excluded.context_json,model_json=excluded.model_json,
                  closed_bar=excluded.closed_bar,observed_at=excluded.observed_at,
                  next_review_at=CASE WHEN intelligence_markets.context_id!=excluded.context_id THEN 0
                                      ELSE intelligence_markets.next_review_at END''',
                (market, symbol, frame, identity, _json(context), _json(model), closed, observed))
        return {'recorded': True, 'context_id': identity, 'entry_authority': False}

    def _labels(self, context_id, now):
        samples, excluded = [], Counter()
        with self.db() as con:
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='performance_supervisor_labels'").fetchone():
                return error_analysis([])
            rows = _rows(con, '''SELECT o.*,c.context_json,l.status AS label_status,l.label_json,
                l.exclusion_reason AS label_exclusion,l.last_error AS label_error,l.processed_digest
                FROM performance_supervisor_observations o JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id
                JOIN performance_supervisor_labels l ON l.observation_id=o.id
                WHERE o.cohort_id=? ORDER BY o.observed_at DESC,o.id DESC LIMIT ?''', (context_id, MAX_LABEL_ROWS))
        for row in reversed(rows):
            if row['label_status'] != 'LABELED':
                continue
            try:
                PerformanceSupervisor._integrity(row)
                if row['label_exclusion'] or row['label_error']:
                    excluded[_code(row['label_exclusion'] or row['label_error'], 'label_evidence_excluded')] += 1
                    continue
                forecast, label = json.loads(row['forecast_json']), json.loads(row['label_json'])
                label_seconds = TIMEFRAME_SECONDS[json.loads(row['context_json'])['timeframe']]
                if (not isinstance(row['processed_digest'], str) or not re.fullmatch('[a-f0-9]{64}', row['processed_digest'])
                        or _number(label.get('target_close_time')) is None or _number(label.get('label_available_at')) is None
                        or not row['observed_at'] < label['target_close_time'] <= label['label_available_at'] <= now
                        or label.get('target') != 'declared_ml_three_class_horizon_return'
                        or label['target_close_time'] != (forecast['target']['reference_time']+
                            (forecast['target']['horizon_bars']+1)*label_seconds)):
                    raise ValueError('label_timing_or_identity_invalid')
                probabilities = forecast['probabilities']
                error_analysis([(probabilities, label['label'])])
                samples.append((probabilities, label['label']))
            except (ValueError, TypeError, KeyError, OverflowError):
                excluded['forecast_label_integrity_failed'] += 1
        result = error_analysis(samples)
        result.update(exclusions=dict(excluded), label_window_limit=MAX_LABEL_ROWS,
                      window_may_be_truncated=len(rows) == MAX_LABEL_ROWS)
        return result

    def _review(self, market, now):
        context = json.loads(market['context_json'])
        model = json.loads(market['model_json'])
        performance = self.performance.report(market['symbol'], market['timeframe']) if self.performance else {}
        # A previous context must never donate labels, comparison or health as current evidence.
        same = performance.get('current_cohort_id') == market['context_id']
        analysis = self._labels(market['context_id'], now)
        training = self.learning.training_status(market['symbol'], market['timeframe'], context,
                                                 round_trip_cost_bps=context['cost_bps'],
                                                 include_references=False)
        comparison = _dict(training.get('comparison'))
        approval = _dict(comparison.get('approval'))
        failures = [_code(value, 'research_quality_not_passed') for value in approval.get('failures', [])[:16]]
        if not training.get('research_approved') and not failures:
            failures = [_code(comparison.get('model_reason') or training.get('reason'), 'research_quality_not_passed')]
        feedback = {'context_id': market['context_id'], 'mature_labels': analysis['samples'],
                    'direction_drift': analysis['drift']['warning']}
        refresh = self.learning.refresh_eligibility(market['symbol'], market['timeframe'], context,
                    round_trip_cost_bps=context['cost_bps'], refresh_feedback=feedback)
        dataset = _dict(training.get('dataset'))
        actual = _dict(performance.get('actual_forward'))
        actual_current = next((cohort for cohort in actual.get('cohorts', [])
                              if cohort.get('context') == context), {})
        actual_metrics = _dict(actual_current.get('metrics'))
        health = _dict(performance.get('health'))
        calibration = _dict(performance.get('calibration')) if same else {}
        conditions = [
            {'code': 'held_out_direction_quality', 'met': not model['quality_failures'],
             'failures': model['quality_failures']},
            {'code': 'numeric_probability_calibration_samples', 'met': analysis['samples'] >= 100,
             'current': analysis['samples'], 'minimum': 100, 'remaining': max(0, 100-analysis['samples']),
             'is_entry_gate': False},
            {'code': 'confirmed_forward_closed_sample', 'met': actual_metrics.get('sample_sufficient') is True,
             'current': actual_metrics.get('samples', 0), 'minimum': actual_metrics.get('minimum_samples', 30),
             'is_entry_gate': False},
            {'code': 'shadow_challenger_quality', 'met': training.get('research_approved') is True,
             'failures': failures, 'is_current_predictor': False},
            {'code': 'fresh_exact_observations', 'met': now-market['observed_at'] < 2*TIMEFRAME_SECONDS[market['timeframe']]},
        ]
        actions = []
        def action(code, state='waiting', **facts):
            actions.append({'code': code, 'state': state, 'entry_authority': False, **facts})
        if health.get('tracker_stale') is True:
            action('repair_tracker_freshness', 'needed')
        if dataset.get('gap_count'):
            action('repair_exact_source_history', 'needed', gap_count=dataset['gap_count'])
        if training.get('jobs'):
            action('await_bounded_research_job', 'running')
        elif refresh.get('eligible') is True:
            action('shadow_research_eligible_on_next_authoritative_analysis', 'eligible',
                   reason=refresh.get('reason'))
        else:
            action('collect_new_evidence_before_retraining', reason=refresh.get('reason'),
                   remaining_new_closed_bars=refresh.get('remaining_new_closed_bars'),
                   minimum_new_closed_bars=refresh.get('minimum_new_closed_bars'),
                   new_closed_bars=refresh.get('new_closed_bars'))
        if analysis['samples'] < 100:
            action('collect_mature_numeric_forecast_labels', remaining=max(0, 100-analysis['samples']))
        if analysis['drift']['warning']:
            action('investigate_numeric_direction_drift', 'needed')
        if model['quality_failures']:
            action('retain_current_entry_quality_gates', 'active', failures=model['quality_failures'])
        if failures:
            action('retain_challenger_in_shadow', 'active', failures=failures)
        benchmark = _dict(comparison.get('benchmark'))
        direction = _dict(_dict(benchmark.get('variants')).get('current_direction_ml'))
        replay=_dict(comparison.get('direction_replay'))
        replay_complete=direction.get('status')=='completed' and replay.get('status')=='completed' and replay.get('prediction_count',0)>0
        if not replay_complete:
            action('bounded_causal_direction_replay_experiment', 'awaiting_next_eligible_research',
                   automatically_queued_with_eligible_research=True, maximum_predictions=32,
                   maximum_seconds=90, per_fit_timeout_seconds=8, declared_schedule_bars=384,
                   reason=replay.get('reason') or 'comparison_not_completed')
        primary = ('waiting_for_exact_observation' if not conditions[-1]['met'] else
                   'model_quality_not_passed' if model['quality_failures'] else
                   'collecting_prospective_evidence' if analysis['samples'] < 100 or not actual_metrics.get('sample_sufficient') else
                   'evidence_ready_for_review')
        # Omit the archive's 40k-bar fingerprint/gap details from the public view.
        refresh_public = {key: value for key, value in refresh.items() if key not in ('dataset', 'context')}
        return {'revision': REVISION, 'symbol': market['symbol'], 'timeframe': market['timeframe'],
                'context_id': market['context_id'], 'context': context, 'state': primary,
                'reviewed_at': now, 'next_review_at': now+REVIEW_SECONDS,
                'observation_at': market['observed_at'], 'last_closed_bar': market['closed_bar'],
                'paper_only': True, 'entry_authority': False, 'paid_ai_calls': 0,
                'automatic_promotion': False, 'profitability_verified': False,
                'predictor_changed': False, 'model': model, 'error_analysis': analysis,
                'learning': {'research_run_id': _dict(training.get('latest_run')).get('id'),
                    'research_state': _code(training.get('reason'), 'research_status_unavailable'),
                    'research_approved': training.get('research_approved') is True,
                    'challenger_state': 'quality_passed_shadow_requires_explicit_promotion' if training.get('research_approved') else 'shadow_quality_not_passed',
                    'approval_failures': failures, 'dataset_bars': dataset.get('bars'),
                    'eligible_trade_labels': comparison.get('eligible_labels'),
                    'audit': _dict(comparison.get('audit')),
                    'refresh_eligibility': refresh_public,
                    'direction_policy_replay_complete': replay_complete,
                    'direction_replay':replay},
                'forward': {'state': actual_current.get('status') or health.get('forward_state') or 'awaiting_context',
                    'current_context_matched': bool(actual_current), 'closed_samples': actual_metrics.get('samples', 0),
                    'sample_sufficient': actual_metrics.get('sample_sufficient') is True,
                    'is_shadow_comparison': False},
                'calibration': {key: calibration.get(key) for key in ('samples', 'minimum_samples', 'sample_sufficient',
                    'brier_multiclass', 'log_loss', 'expected_calibration_error')},
                'conditions': conditions, 'actions': actions,
                'feedback': feedback,
                'review_policy': {'interval_seconds': REVIEW_SECONDS, 'maximum_markets_per_tick': MAX_MARKETS_PER_TICK,
                    'paid_llm_agent': False, 'predictor_refit_here': False,
                    'research_submission': 'only_existing_authoritative_analysis_learning_hook'},
                'limitations': ['direction_accuracy_is_not_trade_profitability',
                    'overlapping_forecast_horizons_are_not_independent_trials',
                    'shadow_comparison_is_descriptive_not_causal',
                    'quality_pass_does_not_automatically_promote_a_challenger']}

    def advance(self, now=None):
        now = self.clock() if now is None else _number(now)
        if now is None:
            raise ValueError('invalid_intelligence_review_time')
        # Claim before potentially expensive readonly archive/report work. A crash
        # releases the claim on the next bounded interval; no training runs here.
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            markets = _rows(con, 'SELECT * FROM intelligence_markets WHERE next_review_at<=? '
                            'ORDER BY next_review_at,observed_at DESC,market_key LIMIT ?', (now, MAX_MARKETS_PER_TICK))
            for market in markets:
                con.execute('UPDATE intelligence_markets SET next_review_at=? WHERE market_key=?',
                            (now+REVIEW_SECONDS, market['market_key']))
        reviewed, errors = 0, []
        for market in markets:
            try:
                payload = self._review(market, now)
                # Fields are bounded by construction; reject unexpected envelopes.
                serialized = _json(payload)
                if len(serialized.encode()) > MAX_REPORT_BYTES:
                    payload['learning']['audit'] = {'detail_compacted': True}
                    serialized = _json(payload)
                if len(serialized.encode()) > MAX_REPORT_BYTES:
                    raise ValueError('intelligence_report_size_limit')
                identifier = _hash([market['market_key'], market['context_id'], int(now)//REVIEW_SECONDS,
                                    payload['last_closed_bar'], payload['error_analysis']['samples'],
                                    payload['learning']['research_run_id']])
                with self.db() as con:
                    con.execute('INSERT OR IGNORE INTO intelligence_reviews VALUES(?,?,?,?,?)',
                        (identifier, market['market_key'], market['context_id'], now, serialized))
                    # A newer observation must not inherit an older context's review.
                    con.execute('UPDATE intelligence_markets SET last_review_at=?,last_error=? '
                                'WHERE market_key=? AND context_id=?',
                                (now, '', market['market_key'], market['context_id']))
                reviewed += 1
            except Exception:
                # Only a stable code crosses the public boundary; no provider text/keys.
                errors.append('intelligence_review_unavailable')
                with self.db() as con:
                    con.execute('UPDATE intelligence_markets SET last_error=? WHERE market_key=? AND context_id=?',
                                ('intelligence_review_unavailable', market['market_key'], market['context_id']))
        return {'reviewed': reviewed, 'errors': errors, 'entry_authority': False, 'paid_ai_calls': 0}

    def report(self, symbol, frame):
        """Read-only cached report. Never advances, trains, or dispatches AI."""
        symbol, frame = str(symbol).upper(), normalize_timeframe(frame)
        now, market = self.clock(), _hash([symbol, frame])
        base = {'revision': REVISION, 'symbol': symbol, 'timeframe': frame,
                'entry_authority': False, 'paid_ai_calls': 0, 'automatic_promotion': False,
                'profitability_verified': False, 'paper_only': True}
        with self.db() as con:
            rows = _rows(con, 'SELECT * FROM intelligence_markets WHERE market_key=?', (market,))
            if not rows:
                return {**base, 'state': 'awaiting_authoritative_analysis', 'actions': [], 'conditions': []}
            current = rows[0]
            reviews = _rows(con, 'SELECT payload_json FROM intelligence_reviews WHERE market_key=? AND context_id=? '
                            'ORDER BY created_at DESC,id DESC LIMIT 1', (market, current['context_id']))
        if not reviews:
            return {**base, 'state': 'review_scheduled', 'context_id': current['context_id'],
                    'next_review_at': current['next_review_at'], 'last_error': current['last_error'],
                    'actions': [], 'conditions': []}
        result = json.loads(reviews[0]['payload_json'])
        result.update(reported_at=now, next_review_at=current['next_review_at'], last_error=current['last_error'],
                      review_stale=now-result['reviewed_at'] > 2*REVIEW_SECONDS,
                      observation_stale=now-current['observed_at'] >= 2*TIMEFRAME_SECONDS[frame])
        return result

    def feedback(self, symbol, frame):
        """Read verified current labels independently of scheduled review caches.

        This never advances labels, writes a review, fits a model or calls AI.
        A new authoritative context cannot inherit its predecessor's counters.
        """
        symbol, frame = str(symbol).upper(), normalize_timeframe(frame)
        now, key = self.clock(), _hash([symbol, frame])
        with self.db() as con:
            rows = _rows(con, 'SELECT * FROM intelligence_markets WHERE market_key=?', (key,))
        if not rows:
            return {}
        current = rows[0]
        try:
            context = _context(json.loads(current['context_json']))
            seconds = TIMEFRAME_SECONDS[frame]
            closed, observed = current['closed_bar'], _number(current['observed_at'])
            if (context['symbol'] != symbol or context['timeframe'] != frame
                    or _hash(context) != current['context_id']
                    or type(closed) is not int or observed is None
                    or not closed+seconds <= observed < closed+2*seconds
                    or not closed+seconds <= now < closed+2*seconds
                    or observed > now+5):
                return {}
            analysis = self._labels(current['context_id'], now)
        except (ValueError, TypeError, KeyError, OverflowError, sqlite3.Error):
            return {}
        # Labels can be inspected concurrently with the next market observation.
        # Recheck the authoritative receipt before donating these counters.
        with self.db() as con:
            rows = _rows(con, 'SELECT context_id,closed_bar,observed_at FROM intelligence_markets WHERE market_key=?', (key,))
        if not rows or any(rows[0][name] != current[name] for name in ('context_id', 'closed_bar', 'observed_at')):
            return {}
        return {'context_id': current['context_id'], 'mature_labels': analysis['samples'],
                'direction_drift': analysis['drift']['warning'], 'verified_at': now,
                'observation_at': observed, 'closed_bar': closed, 'next_due': closed+2*seconds,
                'state': 'verified_mature_labels' if analysis['samples'] else 'awaiting_mature_labels',
                'label_window_limit': MAX_LABEL_ROWS,
                'window_may_be_truncated': analysis.get('window_may_be_truncated', False),
                'exclusions': analysis.get('exclusions', {}), 'paid_ai_calls': 0,
                'entry_authority': False}
