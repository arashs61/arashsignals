"""Prospective, costed diagnostics for frozen decisions; never orders or refits.

The shadow ledger is deliberately separate from confirmed Forward trades. It
compares the ORIGINAL technical candidates at their first authoritative
observation using the same future-open protocol in both gate groups. Group
differences are descriptive selection effects, not causal estimates. Numeric
ML calibration uses its declared three-class return target, never LLM scores
or the probability of a profitable trade.
"""
from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import math
import re
import sqlite3
import statistics
import time
from entry_validation import approved_entry_model

from performance import qualify_closed_outcome
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe
from trade_archive import data_fingerprint, source_context, validate_closed_bars
from trade_tracker import (ACTIVE_STATES, TERMINAL_STATES, default_max_hold_bars,
                           evaluate_tracking, parse_utc_timestamp, sql_time)


CONTEXT_FIELDS = ('symbol', 'timeframe', 'provider', 'source_id', 'policy_id',
                  'model_version', 'configuration_id', 'cost_bps', 'recipe_id')
PLAN_FIELDS = ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3')
CLASSES = ('SHORT', 'WAIT', 'LONG')
CLOSED = {'STOPPED', 'TARGET_COMPLETE', 'TIME_EXIT'}
MAX_REPORT_ROWS = 5000
MAX_ACTIVE_PER_TICK = 256
MAX_AUDITS_PER_TICK = 32
MAX_FORWARD_REVIEWS_PER_TICK = 256
MIN_CALIBRATION_SAMPLES = 100
MIN_COMPARISON_SAMPLES = 30
MAX_PUBLIC_FORWARD_COHORTS = 3
MAX_PUBLIC_FORWARD_REVIEWS = 3
MAX_PUBLIC_REPORT_BYTES = 14000


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('invalid_numeric_value')
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('invalid_numeric_value')
    return number


def _timestamp(value):
    number = _number(value)
    if number < 0:
        raise ValueError('invalid_timestamp')
    return number


def _confidence(value):
    try:
        value = _number(value)
        return value if 0 <= value <= 1 else None
    except (ValueError, TypeError, OverflowError):
        return None


def _code(value, fallback='unavailable'):
    value = str(value or '')
    # Free-text provider exceptions, keys and article content never enter this
    # ledger or its reports. Only short machine codes survive the whitelist.
    return value if re.fullmatch(r'[A-Za-z][A-Za-z0-9_.:-]{0,119}', value) else fallback


def _context(value):
    value = _mapping(value)
    result = source_context(value)
    for key in CONTEXT_FIELDS[4:]:
        item = value.get(key)
        if key == 'cost_bps':
            item = _number(item)
            if not 0 <= item <= 600:
                raise ValueError('invalid_cost')
        elif not isinstance(item, str) or not item.strip() or len(item) > 256:
            raise ValueError('missing_' + key)
        result[key] = item
    return result


def _rows(con, query, args=()):
    cursor = con.execute(query, args)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _row(con, query, args=()):
    rows = _rows(con, query, args)
    return rows[0] if rows else None


def _metrics(returns):
    n = len(returns)
    equity = peak = drawdown = 0.
    for value in returns:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak-equity)
    wins = sum(value > 1e-9 for value in returns)
    negative = sum(max(0., -value) for value in returns)
    positive = sum(max(0., value) for value in returns)
    return {'samples': n, 'wins': wins,
            'losses': sum(value < -1e-9 for value in returns),
            'breakeven': sum(abs(value) <= 1e-9 for value in returns),
            'win_rate': round(100*wins/n, 3) if n else None,
            'net_r': round(sum(returns), 6),
            'expectancy_r': round(statistics.mean(returns), 6) if n else None,
            'max_drawdown_r': round(drawdown, 6),
            'profit_factor': round(positive/negative, 6) if negative > 1e-12 else None,
            'minimum_samples': MIN_COMPARISON_SAMPLES,
            'sample_sufficient': n >= MIN_COMPARISON_SAMPLES}


def _performance_change(returns):
    """A descriptive monitor, never a significance test or trading gate."""
    window = 30
    base = {'method':'last_30_qualified_closes_vs_previous_30','window_samples':window,
            'minimum_samples':2*window,'samples':len(returns),'available':len(returns)>=2*window,
            'deterioration_observed':False,'statistical_significance_claimed':False,
            'entry_authority':False,'automatic_promotion':False}
    if len(returns)<2*window:return base
    previous,recent=statistics.mean(returns[-2*window:-window]),statistics.mean(returns[-window:])
    return {**base,'previous_expectancy_r':round(previous,6),'recent_expectancy_r':round(recent,6),
            'change_r':round(recent-previous,6),'deterioration_observed':recent<0 and recent<previous}


def _bounded_report(report):
    """Keep complete current metrics within the agent observation byte limit.

    Drop older display details explicitly; never slice JSON, pool contexts,
    shorten a source identity, or remove current metric samples.
    """
    def oversized():return len(_json(report).encode('utf-8'))>MAX_PUBLIC_REPORT_BYTES
    if not oversized():return report
    report['detail_truncated']=True
    report['detail_limit_bytes']=MAX_PUBLIC_REPORT_BYTES
    actual=report.get('actual_forward') or {}
    for owner,key in ((report,'cohorts'),(actual,'cohorts'),(report,'reviews'),(actual,'reviews')):
        values=owner.get(key,[])
        while oversized() and len(values)>1:values.pop()
    health=report.get('health') or {}
    events=health.get('observation_issues',[])
    while oversized() and len(events)>1:events.pop()
    for owner,key in ((health,'gate_reason_counts'),(health,'evidence_issue_counts'),
                      (report.get('calibration') or {},'exclusion_reasons')):
        values=owner.get(key,{})
        while oversized() and len(values)>1:values.pop(next(reversed(values)))
    # A context already appears with its full frozen hashable identity in the
    # current shadow/Forward metrics. Repeated historical header contexts are
    # optional display detail, so retain their digest if pathological strings
    # would otherwise exceed the transport bound.
    if oversized():
        for item in report.get('cohorts',[]):
            if 'context' in item:item['context_digest']=_hash(item.pop('context'))
    return report


def _calibration(samples):
    """Multiclass Brier, logarithmic score and top-label reliability bins."""
    bins = [{'lower': index/10, 'upper': (index+1)/10, 'count': 0,
             'mean_confidence': None, 'observed_accuracy': None} for index in range(10)]
    members = [[] for _ in range(10)]
    brier = log_loss = 0.
    outcomes = Counter()
    for probabilities, label in samples:
        actual = CLASSES.index(label)
        predicted = max(range(3), key=lambda index: probabilities[index])
        confidence = probabilities[predicted]
        members[min(9, int(confidence*10))].append((confidence, int(predicted == actual)))
        brier += sum((probabilities[index] - int(index == actual))**2 for index in range(3))
        log_loss -= math.log(max(1e-15, probabilities[actual]))
        outcomes[label] += 1
    n = len(samples)
    ece = 0.
    for item, values in zip(bins, members):
        if values:
            confidence = statistics.mean(value[0] for value in values)
            accuracy = statistics.mean(value[1] for value in values)
            item.update(count=len(values), mean_confidence=round(confidence, 6),
                        observed_accuracy=round(accuracy, 6))
            ece += len(values)*abs(confidence-accuracy)
    return {'state': 'available' if n else 'awaiting_realized_labels',
            'target': 'declared_ml_three_class_horizon_return',
            'classes': list(CLASSES), 'samples': n,
            'minimum_samples': MIN_CALIBRATION_SAMPLES,
            'sample_sufficient': n >= MIN_CALIBRATION_SAMPLES,
            'brier_multiclass': round(brier/n, 6) if n else None,
            'brier_definition': 'mean_sum_squared_error_across_three_classes_range_0_to_2',
            'log_loss': round(log_loss/n, 6) if n else None,
            'expected_calibration_error': round(ece/n, 6) if n else None,
            'reliability': bins, 'label_counts': dict(outcomes),
            'is_profit_probability': False, 'llm_confidence_used': False,
            'refit_or_promotion': False,
            'dependence_caveat': 'Overlapping forecast horizons are dependent; diagnostics are descriptive.'}


class PerformanceSupervisor:
    def __init__(self, db_factory, archive, *, clock=time.time, entry_pair_scorer=None):
        self.db, self.archive, self.clock = db_factory, archive, clock
        self.entry_pair_scorer = entry_pair_scorer
        with self.db() as con:
            self.init_tables(con)

    @staticmethod
    def init_tables(con):
        from gate_impact import init_tables as init_gate_tables
        init_gate_tables(con)
        from agent_pairing import init_tables as init_agent_pairs
        from holding_policy_service import init_tables as init_hold_pairs
        init_agent_pairs(con)
        init_hold_pairs(con)
        from entry_model_forward import init_tables as init_entry_models
        init_entry_models(con)
        con.executescript('''
          CREATE TABLE IF NOT EXISTS performance_supervisor_cohorts(
            id TEXT PRIMARY KEY,context_json TEXT NOT NULL,symbol TEXT NOT NULL,
            timeframe TEXT NOT NULL,activated_at REAL NOT NULL,last_observed_at REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'ACTIVE',ended_at REAL);
          CREATE INDEX IF NOT EXISTS performance_supervisor_markets
            ON performance_supervisor_cohorts(symbol,timeframe,last_observed_at);
          CREATE TABLE IF NOT EXISTS performance_supervisor_observations(
            id TEXT PRIMARY KEY,cohort_id TEXT NOT NULL,closed_bar INTEGER NOT NULL,
            observed_at REAL NOT NULL,decision_bucket INTEGER NOT NULL,admitted INTEGER NOT NULL,
            reason TEXT NOT NULL,snapshot_json TEXT NOT NULL,snapshot_digest TEXT NOT NULL,
            plan_json TEXT NOT NULL,plan_digest TEXT NOT NULL,plan_exclusion TEXT NOT NULL,
            forecast_json TEXT NOT NULL,forecast_digest TEXT NOT NULL,
            UNIQUE(cohort_id,closed_bar));
          CREATE INDEX IF NOT EXISTS performance_supervisor_observed
            ON performance_supervisor_observations(cohort_id,observed_at);
          CREATE TABLE IF NOT EXISTS performance_supervisor_tracking(
            observation_id TEXT PRIMARY KEY,status TEXT NOT NULL,state_json TEXT NOT NULL,
            processed_end INTEGER NOT NULL DEFAULT 0,processed_digest TEXT NOT NULL DEFAULT '',
            exclusion_reason TEXT NOT NULL DEFAULT '',last_error TEXT NOT NULL DEFAULT '',
            last_checked_at REAL NOT NULL DEFAULT 0,events_json TEXT NOT NULL DEFAULT '[]');
          CREATE INDEX IF NOT EXISTS performance_supervisor_tracker
            ON performance_supervisor_tracking(status,last_checked_at);
          CREATE TABLE IF NOT EXISTS performance_supervisor_labels(
            observation_id TEXT PRIMARY KEY,status TEXT NOT NULL,label_json TEXT NOT NULL DEFAULT '{}',
            processed_digest TEXT NOT NULL DEFAULT '',exclusion_reason TEXT NOT NULL DEFAULT '',
            last_error TEXT NOT NULL DEFAULT '',last_checked_at REAL NOT NULL DEFAULT 0);
          CREATE INDEX IF NOT EXISTS performance_supervisor_label_queue
            ON performance_supervisor_labels(status,last_checked_at);
          CREATE TABLE IF NOT EXISTS performance_supervisor_health(
            id TEXT PRIMARY KEY,symbol TEXT NOT NULL,timeframe TEXT NOT NULL,bucket INTEGER NOT NULL,
            reason TEXT NOT NULL,first_seen REAL NOT NULL,last_seen REAL NOT NULL,attempts INTEGER NOT NULL);
          CREATE INDEX IF NOT EXISTS performance_supervisor_health_market
            ON performance_supervisor_health(symbol,timeframe,last_seen);
          CREATE TABLE IF NOT EXISTS performance_supervisor_reviews(
            id TEXT PRIMARY KEY,cohort_id TEXT NOT NULL,kind TEXT NOT NULL,created_at REAL NOT NULL,
            observation_id TEXT NOT NULL DEFAULT '',summary_json TEXT NOT NULL);
          CREATE INDEX IF NOT EXISTS performance_supervisor_reviews_market
            ON performance_supervisor_reviews(cohort_id,created_at);
          CREATE TABLE IF NOT EXISTS performance_supervisor_state(
            name TEXT PRIMARY KEY,value_json TEXT NOT NULL,updated_at REAL NOT NULL);
          CREATE TABLE IF NOT EXISTS performance_supervisor_forward_reviews(
            trade_id TEXT PRIMARY KEY,cohort_id TEXT NOT NULL,source_digest TEXT NOT NULL,
            source_plan_digest TEXT NOT NULL,source_status TEXT NOT NULL,
            source_exclusion TEXT NOT NULL,source_processed_digest TEXT NOT NULL,
            assessment_json TEXT NOT NULL,first_reviewed_at REAL NOT NULL,last_checked_at REAL NOT NULL);
          CREATE INDEX IF NOT EXISTS performance_supervisor_forward_review_queue
            ON performance_supervisor_forward_reviews(last_checked_at);
        ''')

    def _health(self, symbol, frame, reason, observed):
        reason = _code(reason)
        bucket = int(observed)//TIMEFRAME_SECONDS[frame]*TIMEFRAME_SECONDS[frame]
        identifier = _hash([symbol, frame, bucket, reason])
        with self.db() as con:
            con.execute('''INSERT INTO performance_supervisor_health VALUES(?,?,?,?,?,?,?,1)
              ON CONFLICT(id) DO UPDATE SET last_seen=excluded.last_seen,attempts=attempts+1''',
                        (identifier, symbol, frame, bucket, reason, observed, observed))

    def _closed_reference(self, context, closed, now):
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        bars = self.archive.read(context, start=closed, end=closed+seconds)
        bars = validate_closed_bars(bars, context, now=now)
        if len(bars) != 1 or bars[0]['time'] != closed:
            raise ValueError('decision_reference_archive_missing')
        return bars[0]

    @staticmethod
    def _plan(status, context, observed):
        raw = status.get('agent_original_plan') if 'agent_original_plan' in status else status.get('candidate')
        raw = _mapping(raw)
        if not raw or raw.get('side') not in ('LONG', 'SHORT'):
            raise ValueError('technical_candidate_missing')
        plan = {key: raw.get(key) for key in PLAN_FIELDS}
        for key in PLAN_FIELDS[1:]:
            plan[key] = _number(plan[key])
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        execution = (int(observed)//seconds+1)*seconds
        # A common predeclared execution policy, including hold and expiry, is
        # used for both groups. Native/final selected plans remain elsewhere.
        plan.update(symbol=context['symbol'], timeframe=context['timeframe'],
                    signal_time=execution, expires_at=sql_time(execution+2*seconds),
                    max_hold_bars=default_max_hold_bars(context['timeframe'], TIMEFRAME_SECONDS),
                    round_trip_cost_bps=context['cost_bps'],
                    entry_policy='first_bar_open_strictly_after_observation',
                    plan_basis='original_technical_candidate', recorded_at=observed)
        evaluate_tracking(plan, None, [], int(observed), TIMEFRAME_SECONDS)
        return plan

    @staticmethod
    def _forecast(status, context, closed, reference, observed):
        model = _mapping(status.get('ml'))
        target = _mapping(model.get('prediction_target'))
        if model.get('available') is not True:
            raise ValueError('numeric_model_unavailable')
        if (target.get('schema') != 'direction_return_v1' or target.get('classes') != list(CLASSES)
                or target.get('threshold_rule') != 'max_round_trip_cost_and_0.30_atr_pct'):
            raise ValueError('prediction_target_unavailable')
        horizon = target.get('horizon_bars')
        if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 120:
            raise ValueError('prediction_target_invalid')
        threshold = _number(target.get('threshold_return'))
        close = _number(target.get('reference_close'))
        target_time = target.get('reference_time')
        if (isinstance(target_time, bool) or target_time != closed
                or model.get('last_candle_time') != closed
                or not 0 <= threshold <= 10 or close <= 0
                or not math.isclose(close, reference['close'], rel_tol=1e-10, abs_tol=1e-10)):
            raise ValueError('prediction_target_mismatch')
        if not math.isclose(_number(model.get('round_trip_cost_bps')), context['cost_bps'], abs_tol=1e-10):
            raise ValueError('prediction_target_cost_mismatch')
        if threshold < context['cost_bps']/10000-1e-12:
            raise ValueError('prediction_target_mismatch')
        probabilities = [_number(model.get('probability_'+name.lower())) for name in CLASSES]
        total = sum(probabilities)
        if any(not 0 <= value <= 1 for value in probabilities) or abs(total-1) > .001:
            raise ValueError('numeric_probabilities_invalid')
        if closed+(horizon+1)*TIMEFRAME_SECONDS[context['timeframe']] <= observed:
            raise ValueError('forecast_observed_after_label')
        return {'target': {key: target[key] for key in ('schema', 'horizon_bars', 'threshold_return',
                'reference_time', 'reference_close', 'classes', 'threshold_rule')},
                'probabilities': [value/total for value in probabilities],
                'probability_basis': 'numeric_ml_output_normalized_for_four_decimal_rounding',
                'reference_digest': data_fingerprint([reference]),
                'signal': model.get('signal') if model.get('signal') in CLASSES else 'WAIT'}

    def observe(self, symbol, frame, context, status, signal=None, observed_at=None):
        """Freeze one server-known decision per exact context and closed bar.

        signal is accepted for the observer interface but is intentionally not
        copied: final-selected/manual plans cannot replace the original plan.
        """
        now = _timestamp(self.clock())
        observed = now if observed_at is None else _timestamp(observed_at)
        symbol, frame = str(symbol).upper(), normalize_timeframe(frame)
        if observed > now+5 or observed < now-120:
            return {'recorded': False, 'reason': 'non_realtime_observation'}
        status = _mapping(status)
        try:
            context = _context(context)
            if context['symbol'] != symbol or context['timeframe'] != frame:
                raise ValueError('observation_market_mismatch')
            if (status.get('exact') is not True or status.get('sources_consistent') is not True
                    or status.get('confirmation_history_complete') is not True):
                raise ValueError('observation_nonexact_source')
            for key in ('configuration_id', 'recipe_id', 'source_id'):
                if status.get(key) is not None and status[key] != context[key]:
                    raise ValueError('observation_context_mismatch')
            closed = parse_utc_timestamp(status.get('last_closed_time'))
            seconds = TIMEFRAME_SECONDS[frame]
            if closed <= 0 or closed+seconds > observed or observed-(closed+seconds) >= 2*seconds:
                raise ValueError('observation_stale_or_open_candle')
            if not isinstance(status.get('input_digest'), str) or not re.fullmatch('[a-f0-9]{64}',status['input_digest']):
                raise ValueError('observation_input_identity_missing')
            reference = self._closed_reference(context, closed, observed)
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            reason = _code(str(exc), 'observation_invalid')
            self._health(symbol, frame, reason, observed)
            return {'recorded': False, 'reason': reason}
        except (OSError, sqlite3.Error):
            self._health(symbol, frame, 'archive_unavailable', observed)
            return {'recorded': False, 'reason': 'archive_unavailable'}
        cohort_id = _hash(context)
        identifier = _hash([cohort_id, closed])
        plan, forecast, plan_exclusion, forecast_exclusion = {}, {}, '', ''
        try:
            plan = self._plan(status, context, observed)
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            plan_exclusion = _code(str(exc), 'technical_candidate_invalid')
        try:
            forecast = self._forecast(status, context, closed, reference, observed)
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            forecast_exclusion = _code(str(exc), 'prediction_target_invalid')
        model, external = _mapping(status.get('ml')), _mapping(status.get('external_decision'))
        entry_basis='trade_outcome' if _mapping(status.get('entry_model')).get('basis')=='trade_outcome' else 'direction'
        entry_approved=(approved_entry_model(status) if entry_basis=='trade_outcome' else
            model.get('available') is True and model.get('approved') is True and model.get('signal')==plan.get('side'))
        if entry_basis=='trade_outcome' and plan:
            candidate=_mapping(status.get('candidate'))
            entry_approved=entry_approved and all(plan.get(key)==candidate.get(key) for key in PLAN_FIELDS)
        admitted = bool(plan and status.get('state') == 'ready' and status.get('technical_ready') is True
                        and entry_approved
                        and external.get('decision') == 'APPROVE'
                        and _mapping(status.get('news')).get('allow_entry') is True)
        reason = _code(status.get('reason') or status.get('state'))
        snapshot = {'state': _code(status.get('state')), 'reason': reason,
                    'exact': True, 'closed_bar': closed,
                    'input_digest': hashlib.sha256(status['input_digest'].encode()).hexdigest(),
                    'reference_digest': data_fingerprint([reference]),
                    'technical_ready': status.get('technical_ready') is True,
                    'ml_available': model.get('available') is True, 'ml_approved': model.get('approved') is True,
                    'entry_basis':entry_basis,'entry_approved':bool(entry_approved),
                    'ml_confidence': _confidence(model.get('confidence')),
                    'ml_signal': model.get('signal') if model.get('signal') in CLASSES else 'WAIT',
                    'external_decision': external.get('decision') if external.get('decision') in ('APPROVE', 'REJECT', 'CAUTION') else 'UNAVAILABLE',
                    'agent_state': _code(_mapping(status.get('agent_analysis')).get('state')),
                    'agent_reason': _code(_mapping(status.get('agent_analysis')).get('reason')),
                    'news_allow_entry': _mapping(status.get('news')).get('allow_entry') is True}
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            if con.execute('SELECT 1 FROM performance_supervisor_observations WHERE id=?', (identifier,)).fetchone():
                from gate_impact import record_event
                record_event(con,identifier,status,observed)
                return {'recorded': False, 'reason': 'decision_already_frozen', 'observation_id': identifier}
            con.execute("UPDATE performance_supervisor_cohorts SET status='SUPERSEDED',ended_at=? WHERE symbol=? AND timeframe=? AND id<>? AND status='ACTIVE'",
                        (observed, symbol, frame, cohort_id))
            con.execute('''INSERT INTO performance_supervisor_cohorts VALUES(?,?,?,?,?,?,'ACTIVE',NULL)
               ON CONFLICT(id) DO UPDATE SET last_observed_at=excluded.last_observed_at,status='ACTIVE',ended_at=NULL''',
                        (cohort_id, _json(context), symbol, frame, observed, observed))
            con.execute('INSERT INTO performance_supervisor_observations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (identifier, cohort_id, closed, observed, int(observed)//seconds*seconds,
                         int(admitted), reason, _json(snapshot), _hash(snapshot), _json(plan), _hash(plan),
                         plan_exclusion, _json(forecast), _hash(forecast)))
            con.execute('''INSERT INTO performance_supervisor_tracking(observation_id,status,state_json,exclusion_reason)
                VALUES(?,?,?,?)''', (identifier, 'EXCLUDED' if plan_exclusion else 'PENDING_ENTRY',
                    _json({'status': 'EXCLUDED' if plan_exclusion else 'PENDING_ENTRY'}), plan_exclusion))
            con.execute('''INSERT INTO performance_supervisor_labels(observation_id,status,exclusion_reason)
                VALUES(?,?,?)''', (identifier, 'EXCLUDED' if forecast_exclusion else 'PENDING', forecast_exclusion))
            from agent_pairing import register_origin
            register_origin(con,identifier)
            if plan and callable(self.entry_pair_scorer):
                con.execute('SAVEPOINT entry_model_registration')
                try:
                    bars = self.archive.read(context,start=closed-199*seconds,end=closed+seconds)
                    raw = status.get('agent_original_plan') if 'agent_original_plan' in status else status.get('candidate')
                    scoring_plan = {**_mapping(status.get('candidate')), **_mapping(raw),
                                    **plan, 'decision_time':closed+seconds}
                    predictions = self.entry_pair_scorer(scoring_plan,bars,context,now=observed)
                    from entry_model_forward import freeze as freeze_entry_models
                    registration = freeze_entry_models(con,identifier,status,bars,predictions,observed,now=self.clock())
                except Exception:
                    con.execute('ROLLBACK TO entry_model_registration')
                    registration = {'recorded':False,'reason':'entry_model_registration_unavailable'}
                finally:
                    con.execute('RELEASE entry_model_registration')
                con.execute('''INSERT INTO performance_supervisor_state VALUES(?,?,?)
                    ON CONFLICT(name) DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at''',
                    ('entry_registration:'+cohort_id,_json(registration),observed))
            self._daily_review(con, cohort_id, observed)
            from gate_impact import record_event
            record_event(con,identifier,status,observed)
        return {'recorded': True, 'observation_id': identifier, 'cohort_id': cohort_id,
                'group': 'admitted' if admitted else 'rejected',
                'shadow_eligible': not bool(plan_exclusion), 'calibration_eligible': not bool(forecast_exclusion),
                'paper_only': True, 'entry_authority': False}

    @staticmethod
    def _integrity(row):
        for name in ('snapshot', 'plan', 'forecast'):
            if _hash(json.loads(row[name+'_json'])) != row[name+'_digest']:
                raise ValueError('frozen_observation_integrity_failed')

    def _shadow_advance(self, con, row, now):
        state = json.loads(row['state_json'])
        context, plan = json.loads(row['context_json']), json.loads(row['plan_json'])
        seconds, start = TIMEFRAME_SECONDS[context['timeframe']], int(plan['signal_time'])
        self._integrity(row)
        if row['exclusion_reason']:
            return False
        snapshot = json.loads(row['snapshot_json'])
        reference = self._closed_reference(context, row['closed_bar'], now)
        if data_fingerprint([reference]) != snapshot['reference_digest']:
            raise ValueError('decision_reference_archive_changed')
        if now < start+seconds:
            con.execute("UPDATE performance_supervisor_tracking SET last_error='awaiting_closed_archive',last_checked_at=? WHERE observation_id=?", (now, row['id']))
            return False
        end = row['processed_end'] if state.get('status') in TERMINAL_STATES else min(
            int(now)//seconds*seconds, start+(plan['max_hold_bars']+1)*seconds)
        bars = validate_closed_bars(self.archive.read(context, start=start, end=max(start+seconds, end)), context, now=now)
        previous = [bar for bar in bars if bar['time'] < row['processed_end']]
        if row['processed_digest'] and data_fingerprint(previous) != row['processed_digest']:
            raise ValueError('historical_archive_changed')
        if state.get('status') in TERMINAL_STATES:
            con.execute('UPDATE performance_supervisor_tracking SET last_checked_at=? WHERE observation_id=?', (now, row['id']))
            return False
        future = [bar for bar in bars if bar['time'] >= (row['processed_end'] or start)]
        if not future:
            con.execute("UPDATE performance_supervisor_tracking SET last_error='awaiting_closed_archive',last_checked_at=? WHERE observation_id=?", (now, row['id']))
            return False
        expected, consumed, events = row['processed_end'] or start, list(previous), json.loads(row['events_json'])
        for bar in future:
            if bar['time'] != expected:
                raise ValueError('shadow_history_gap')
            state.update(exact_source=1, provider=context['provider'])
            state, fresh = evaluate_tracking(plan, state, [bar], bar['time']+seconds, TIMEFRAME_SECONDS)
            consumed.append(bar)
            events.extend(fresh)
            expected = bar['time']+seconds
            if state['status'] in TERMINAL_STATES:
                break
        con.execute('''UPDATE performance_supervisor_tracking SET status=?,state_json=?,processed_end=?,
              processed_digest=?,last_error='',last_checked_at=?,events_json=? WHERE observation_id=?''',
                    (state['status'], _json(state), expected, data_fingerprint(consumed), now,
                     _json(events), row['id']))
        if state['status'] in TERMINAL_STATES:
            assessment = qualify_closed_outcome({**plan, **state})
            self._review(con, row['cohort_id'], 'shadow_close', now, row['id'],
                         {'status': state['status'], 'eligible': assessment['eligible'],
                          'exclusion_reason': assessment['exclusion_reason'], 'net_r': assessment['net_r']})
        return True

    def _label_advance(self, con, row, now):
        self._integrity(row)
        if row['exclusion_reason']:
            return False
        forecast, context = json.loads(row['forecast_json']), json.loads(row['context_json'])
        target = forecast['target']
        seconds, start = TIMEFRAME_SECONDS[context['timeframe']], int(target['reference_time'])
        end = start+(int(target['horizon_bars'])+1)*seconds
        if now < end:
            con.execute("UPDATE performance_supervisor_labels SET last_error='awaiting_forecast_horizon',last_checked_at=? WHERE observation_id=?", (now, row['id']))
            return False
        bars = validate_closed_bars(self.archive.read(context, start=start, end=end), context, now=now)
        if not bars:
            con.execute("UPDATE performance_supervisor_labels SET last_error='awaiting_closed_archive',last_checked_at=? WHERE observation_id=?", (now, row['id']))
            return False
        if bars[0]['time'] != start or data_fingerprint(bars[:1]) != forecast['reference_digest']:
            raise ValueError('forecast_reference_archive_changed')
        if any(bar['time'] != start+index*seconds for index, bar in enumerate(bars)):
            raise ValueError('forecast_history_gap')
        if len(bars) != int(target['horizon_bars'])+1:
            con.execute("UPDATE performance_supervisor_labels SET last_error='awaiting_closed_archive',last_checked_at=? WHERE observation_id=?", (now, row['id']))
            return False
        digest = data_fingerprint(bars)
        if row['processed_digest'] and row['processed_digest'] != digest:
            raise ValueError('forecast_archive_changed')
        if row['status'] == 'LABELED':
            con.execute('UPDATE performance_supervisor_labels SET last_checked_at=? WHERE observation_id=?', (now, row['id']))
            return False
        realized_return = bars[-1]['close']/float(target['reference_close'])-1
        threshold = float(target['threshold_return'])
        label = 'LONG' if realized_return > threshold else 'SHORT' if realized_return < -threshold else 'WAIT'
        payload = {'label': label, 'return': realized_return,
                   'target_close_time': bars[-1]['time']+seconds,
                   'label_available_at': now, 'target': 'declared_ml_three_class_horizon_return'}
        con.execute("UPDATE performance_supervisor_labels SET status='LABELED',label_json=?,processed_digest=?,last_error='',last_checked_at=? WHERE observation_id=?",
                    (_json(payload), digest, now, row['id']))
        self._review(con, row['cohort_id'], 'forecast_label', now, row['id'], {'label': label})
        return True

    @staticmethod
    def _review(con, cohort_id, kind, now, observation_id, summary):
        identifier = _hash([cohort_id, kind, observation_id, summary])
        con.execute('INSERT OR IGNORE INTO performance_supervisor_reviews VALUES(?,?,?,?,?,?)',
                    (identifier, cohort_id, kind, now, observation_id, _json(summary)))

    @staticmethod
    def _forward_available(con):
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {'prospective_cohorts', 'prospective_trades', 'prospective_decisions'} <= tables

    @staticmethod
    def _forward_source_digest(row):
        # Detect a later revocation or terminal-state correction without copying
        # private account fields or changing the authoritative Forward ledger.
        return _hash([row[key] for key in ('context_json', 'plan_json', 'plan_digest',
            'state_json', 'status', 'processed_end', 'processed_digest', 'exclusion_reason')])

    def _assess_forward(self, row, now):
        result = {'status': _code(row['status']), 'eligible': False, 'net_r': None,
                  'double_cost_net_r': None, 'exclusion_reason': '', 'closed_at': 0,
                  'ledger': 'confirmed_forward', 'cost_basis': 'declared_constant_round_trip_bps'}
        try:
            if row['exclusion_reason']:
                raise ValueError(_code(row['exclusion_reason'], 'forward_evidence_excluded'))
            context = _context(json.loads(row['context_json']))
            plan, state = json.loads(row['plan_json']), json.loads(row['state_json'])
            if hashlib.sha256(row['plan_json'].encode()).hexdigest() != row['plan_digest']:
                raise ValueError('frozen_plan_integrity_failed')
            if (state.get('status') != row['status'] or context['symbol'] != plan.get('symbol')
                    or context['timeframe'] != plan.get('timeframe')):
                raise ValueError('forward_snapshot_context_mismatch')
            if not math.isclose(_number(plan.get('round_trip_cost_bps')), context['cost_bps'], abs_tol=1e-10):
                raise ValueError('forward_cost_context_mismatch')
            if state.get('exact_source') not in (True, 1):
                raise ValueError('nonexact_source')
            start, end = int(plan['signal_time']), int(row['processed_end'])
            hold = int(plan.get('max_hold_bars') or 40)
            seconds = TIMEFRAME_SECONDS[context['timeframe']]
            if (not 1 <= hold <= 1200 or end <= start or (end-start) % seconds
                    or end > start+(hold+1)*seconds or not row['processed_digest']):
                raise ValueError('forward_processed_history_invalid')
            bars = validate_closed_bars(self.archive.read(context, start=start, end=end), context, now=now)
            if (len(bars) != (end-start)//seconds
                    or any(bar['time'] != start+index*seconds for index, bar in enumerate(bars))):
                raise ValueError('forward_history_gap')
            if data_fingerprint(bars) != row['processed_digest']:
                raise ValueError('historical_archive_changed')
            assessment = qualify_closed_outcome({**plan, **state})
            result['closed_at'] = parse_utc_timestamp(state.get('closed_at'))
            if not assessment['eligible'] or assessment['net_r'] is None:
                raise ValueError(assessment['exclusion_reason'] or 'invalid_net_result')
            risk = abs(_number(state.get('entry_fill'))-_number(plan.get('stop')))
            extra_cost = state['entry_fill']*context['cost_bps']/10000/risk
            result.update(eligible=True, net_r=assessment['net_r'],
                          double_cost_net_r=assessment['net_r']-extra_cost)
        except (ValueError, TypeError, KeyError, OverflowError, ZeroDivisionError) as exc:
            result['exclusion_reason'] = _code(str(exc), 'invalid_frozen_forward_evidence')
        except (OSError, sqlite3.Error):
            result['exclusion_reason'] = 'forward_archive_unavailable'
        return result

    def _sync_forward_closes(self, con, now):
        if not self._forward_available(con):
            return 0
        query = '''SELECT t.*,c.context_json FROM prospective_trades t
          JOIN prospective_cohorts c ON c.id=t.cohort_id
          LEFT JOIN performance_supervisor_forward_reviews r ON r.trade_id=t.id
          WHERE t.status IN ('STOPPED','TARGET_COMPLETE','TIME_EXIT') AND '''
        changed = _rows(con, query + '''(r.trade_id IS NULL OR t.plan_digest<>r.source_plan_digest
          OR t.status<>r.source_status OR t.exclusion_reason<>r.source_exclusion
          OR t.processed_digest<>r.source_processed_digest)
          ORDER BY t.accepted_at,t.id LIMIT ?''', (MAX_FORWARD_REVIEWS_PER_TICK,))
        audited = _rows(con, query + '''r.trade_id IS NOT NULL
          ORDER BY r.last_checked_at,t.accepted_at,t.id LIMIT ?''', (MAX_AUDITS_PER_TICK,))
        rows = {row['id']: row for row in changed + audited}
        for row in rows.values():
            previous = _row(con, 'SELECT * FROM performance_supervisor_forward_reviews WHERE trade_id=?', (row['id'],))
            source_digest = self._forward_source_digest(row)
            assessment = self._assess_forward(row, now)
            old = json.loads(previous['assessment_json']) if previous else None
            if old != assessment or previous is None or previous['source_digest'] != source_digest:
                kind = ('actual_forward_close' if previous is None else 'actual_forward_revocation'
                        if old.get('eligible') and not assessment['eligible'] else 'actual_forward_revision')
                self._review(con, row['cohort_id'], kind, now, row['id'], assessment)
            con.execute('''INSERT INTO performance_supervisor_forward_reviews VALUES(?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(trade_id) DO UPDATE SET source_digest=excluded.source_digest,
                source_plan_digest=excluded.source_plan_digest,source_status=excluded.source_status,
                source_exclusion=excluded.source_exclusion,source_processed_digest=excluded.source_processed_digest,
                assessment_json=excluded.assessment_json,last_checked_at=excluded.last_checked_at''',
                (row['id'], row['cohort_id'], source_digest, row['plan_digest'], row['status'],
                 row['exclusion_reason'], row['processed_digest'], _json(assessment), now, now))
        return len(rows)

    def _forward_report(self, con, symbol, frame):
        base = {'scope': 'confirmed_forward_only', 'is_counterfactual': False,
                'combined_with_shadow': False, 'paper_only': True, 'entry_authority': False,
                'cost_basis': 'declared_constant_round_trip_bps_not_broker_fills',
                'review_protocol': 'after_close_and_periodic_exact_archive_integrity_audit',
                'bounded_reviews_per_tick': MAX_FORWARD_REVIEWS_PER_TICK+MAX_AUDITS_PER_TICK}
        if not self._forward_available(con):
            return {**base, 'state': 'not_initialized', 'cohorts': [], 'reviews': []}
        cohorts = _rows(con, '''SELECT * FROM prospective_cohorts WHERE symbol=? AND timeframe=?
            ORDER BY activated_at DESC,id LIMIT ?''', (symbol, frame, MAX_PUBLIC_FORWARD_COHORTS))
        results = []
        for cohort in cohorts:
            total = con.execute('SELECT count(*) FROM prospective_trades WHERE cohort_id=?', (cohort['id'],)).fetchone()[0]
            trades = _rows(con, '''SELECT t.*,c.context_json,r.source_digest AS reviewed_digest,
                r.assessment_json,r.last_checked_at AS reviewed_at FROM prospective_trades t
                JOIN prospective_cohorts c ON c.id=t.cohort_id
                LEFT JOIN performance_supervisor_forward_reviews r ON r.trade_id=t.id
                WHERE t.cohort_id=? ORDER BY t.accepted_at DESC,t.id DESC LIMIT ?''', (cohort['id'], MAX_REPORT_ROWS))
            returns, stressed, exclusions, states = [], [], Counter(), Counter()
            pending_review = reviewed = 0
            for row in trades:
                states[row['status']] += 1
                if row['status'] not in CLOSED:
                    continue
                if not row['assessment_json'] or row['reviewed_digest'] != self._forward_source_digest(row):
                    pending_review += 1
                    continue
                reviewed += 1
                assessment = json.loads(row['assessment_json'])
                if assessment['eligible']:
                    returns.append((assessment['closed_at'],row['id'],assessment['net_r']))
                    stressed.append((assessment['closed_at'],row['id'],assessment['double_cost_net_r']))
                else:
                    exclusions[_code(assessment.get('exclusion_reason'))] += 1
            context = json.loads(cohort['context_json'])
            seconds = TIMEFRAME_SECONDS[frame]
            observed = con.execute('SELECT count(*) FROM prospective_decisions WHERE cohort_id=?', (cohort['id'],)).fetchone()[0]
            end = min(self.clock(),cohort['ended_at']) if cohort['ended_at'] is not None else self.clock()
            expected = max(0,(int(end)//seconds*seconds-cohort['scheduled_start'])//seconds+1)
            qualified_returns=[row[2] for row in sorted(returns)]
            last_review=con.execute('SELECT max(created_at) FROM performance_supervisor_reviews WHERE cohort_id=? '
                "AND kind IN ('actual_forward_close','actual_forward_revision','actual_forward_revocation','actual_forward_daily')",
                (cohort['id'],)).fetchone()[0]
            results.append({'id':cohort['id'], 'context':context, 'status':cohort['status'],
                'last_review_at':last_review,
                'pause_reason':_code(cohort['pause_reason'],''), 'scheduled_start':cohort['scheduled_start'],
                'closed':sum(states[name] for name in CLOSED), 'reviewed_closed':reviewed,
                'pending_review':pending_review, 'pending':states['PENDING_ENTRY'],
                'open':states['OPEN']+states['PARTIAL'], 'excluded_closed':sum(exclusions.values()),
                'exclusion_reasons':dict(exclusions), 'metrics':_metrics(qualified_returns),
                'performance_change':_performance_change(qualified_returns),
                'double_cost_metrics':_metrics([row[2] for row in sorted(stressed)]),
                'decision_coverage':{'expected_buckets':expected,'observed_buckets':observed,
                    'missing_buckets':max(0,expected-observed)},
                'metric_window':{'total_trades':total,'included_latest_trades':len(trades),
                    'limit':MAX_REPORT_ROWS,'truncated':total>MAX_REPORT_ROWS}})
        reviews = _rows(con, '''SELECT r.kind,r.created_at,r.summary_json FROM performance_supervisor_reviews r
            JOIN prospective_cohorts c ON c.id=r.cohort_id WHERE c.symbol=? AND c.timeframe=?
            AND r.kind IN ('actual_forward_close','actual_forward_revision','actual_forward_revocation','actual_forward_daily')
            ORDER BY r.created_at DESC,r.id DESC LIMIT ?''', (symbol, frame, MAX_PUBLIC_FORWARD_REVIEWS))
        return {**base, 'state':'active' if any(item['status']=='ACTIVE' for item in results)
                else 'historical' if results else 'not_started', 'cohorts':results,
                'last_review_at':max((item['created_at'] for item in reviews),default=None),
                'reviews':[{'kind':row['kind'],'created_at':row['created_at'],
                            'summary':json.loads(row['summary_json'])} for row in reviews]}

    def _daily_review(self, con, cohort_id, now):
        day = int(now)//86400
        identifier = _hash([cohort_id, 'daily_health', day])
        if con.execute('SELECT 1 FROM performance_supervisor_reviews WHERE id=?', (identifier,)).fetchone():
            return
        cohort = _row(con, 'SELECT symbol,timeframe,activated_at,last_observed_at,status FROM performance_supervisor_cohorts WHERE id=?', (cohort_id,))
        observed = con.execute('SELECT count(*),count(DISTINCT decision_bucket) FROM performance_supervisor_observations WHERE cohort_id=?', (cohort_id,)).fetchone()
        tracking = _rows(con, '''SELECT t.status,count(*) AS count FROM performance_supervisor_tracking t
            JOIN performance_supervisor_observations o ON o.id=t.observation_id WHERE o.cohort_id=? GROUP BY t.status''', (cohort_id,))
        labels = _rows(con, '''SELECT l.status,count(*) AS count FROM performance_supervisor_labels l
            JOIN performance_supervisor_observations o ON o.id=l.observation_id WHERE o.cohort_id=? GROUP BY l.status''', (cohort_id,))
        seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
        expected = max(0, int(now)//seconds-int(cohort['activated_at'])//seconds+1)
        realized = _rows(con, '''SELECT o.*,l.label_json,l.exclusion_reason,l.status
            FROM performance_supervisor_labels l JOIN performance_supervisor_observations o
            ON o.id=l.observation_id WHERE o.cohort_id=? ORDER BY o.observed_at DESC LIMIT ?''',
            (cohort_id, MAX_REPORT_ROWS))
        samples = []
        for item in realized:
            if item['status']=='LABELED' and not item['exclusion_reason']:
                try:
                    self._integrity(item)
                    samples.append((json.loads(item['forecast_json'])['probabilities'],json.loads(item['label_json'])['label']))
                except (ValueError,TypeError,KeyError):pass
        calibration = _calibration(samples)
        findings = []
        if expected>observed[1]:findings.append('decision_coverage_incomplete')
        if now-cohort['last_observed_at']>2*seconds:findings.append('market_observations_stale')
        if calibration['samples']<MIN_CALIBRATION_SAMPLES:findings.append('insufficient_calibration_samples')
        elif calibration['expected_calibration_error']>.10:findings.append('calibration_ece_above_0_10')
        summary = {'utc_day': day, 'review_scope': 'deterministic_metrics_data_coverage_and_sample_size',
            'observations': observed[0], 'missing_buckets': max(0, expected-observed[1]),
            'tracking_states': {row['status']: row['count'] for row in tracking},
            'calibration_states': {row['status']: row['count'] for row in labels},
            'calibration':{key:calibration[key] for key in ('samples','brier_multiclass','log_loss','expected_calibration_error')},
            'findings':findings,'entry_authority':False,'auto_refit':False,
            'forward_state': self._legacy_health(con, cohort['symbol'], cohort['timeframe'])['forward_state']}
        con.execute('INSERT OR IGNORE INTO performance_supervisor_reviews VALUES(?,?,\'daily_health\',?,\'\',?)',
                    (identifier, cohort_id, now, _json(summary)))

    def _daily_forward_reviews(self, con, now):
        if not self._forward_available(con):return
        cohorts = _rows(con, 'SELECT id,symbol,timeframe FROM prospective_cohorts ORDER BY activated_at DESC,id LIMIT 40')
        reports = {}
        for cohort in cohorts:
            identifier = _hash([cohort['id'],'actual_forward_daily',int(now)//86400])
            if con.execute('SELECT 1 FROM performance_supervisor_reviews WHERE id=?',(identifier,)).fetchone():continue
            market = (cohort['symbol'],cohort['timeframe'])
            if market not in reports:reports[market]=self._forward_report(con,*market)
            current = next((item for item in reports[market]['cohorts'] if item['id']==cohort['id']),None)
            if current is None:continue
            metrics = current['metrics']
            findings=[]
            if current['status']!='ACTIVE':findings.append('forward_not_active')
            if metrics['samples']<MIN_COMPARISON_SAMPLES:findings.append('insufficient_actual_forward_samples')
            if current['decision_coverage']['missing_buckets']:findings.append('decision_coverage_incomplete')
            if current['pending_review']:findings.append('forward_close_review_pending')
            if current['excluded_closed']:findings.append('forward_outcome_evidence_excluded')
            if metrics['sample_sufficient'] and metrics['expectancy_r']<0:findings.append('negative_net_expectancy')
            if metrics['max_drawdown_r']>=5:findings.append('observed_drawdown_at_least_5r')
            if current['performance_change']['deterioration_observed']:findings.append('recent_30_closes_deteriorated')
            summary={'utc_day':int(now)//86400,'ledger':'confirmed_forward','status':current['status'],
                'decision_coverage':current['decision_coverage'],'metrics':metrics,
                'double_cost_metrics':current['double_cost_metrics'],'reviewed_closed':current['reviewed_closed'],
                'performance_change':current['performance_change'],
                'excluded_closed':current['excluded_closed'],'pending_review':current['pending_review'],
                'findings':findings,'entry_authority':False,'auto_refit':False,'auto_promotion':False}
            con.execute("INSERT OR IGNORE INTO performance_supervisor_reviews VALUES(?,?,'actual_forward_daily',?,'',?)",
                        (identifier,cohort['id'],now,_json(summary)))

    def advance(self, now=None):
        now = _timestamp(self.clock() if now is None else now)
        processed = labeled = excluded = 0
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            for table, alias, active, limit, callback in (
                ('performance_supervisor_tracking', 't', "t.status IN ('PENDING_ENTRY','OPEN','PARTIAL')", MAX_ACTIVE_PER_TICK, self._shadow_advance),
                ('performance_supervisor_tracking', 't', "t.status IN ('STOPPED','TARGET_COMPLETE','TIME_EXIT','INVALIDATED','EXPIRED')", MAX_AUDITS_PER_TICK, self._shadow_advance),
                ('performance_supervisor_labels', 't', "t.status='PENDING'", MAX_ACTIVE_PER_TICK, self._label_advance),
                ('performance_supervisor_labels', 't', "t.status='LABELED'", MAX_AUDITS_PER_TICK, self._label_advance)):
                # Frozen observations are the source of truth; unrelated live
                # settings or a new source never replace a cohort's archive.
                rows = _rows(con, f'''SELECT o.*,c.context_json,t.* FROM {table} t
                  JOIN performance_supervisor_observations o ON o.id=t.observation_id
                  JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id
                  WHERE {active} AND t.exclusion_reason='' ORDER BY t.last_checked_at,o.observed_at,o.id LIMIT ?''', (limit,))
                for row in rows:
                    try:
                        changed = callback(con, row, now)
                        if table.endswith('tracking'):
                            processed += int(changed)
                        else:
                            labeled += int(changed)
                    except (ValueError, TypeError, KeyError, OverflowError) as exc:
                        reason = _code(str(exc), 'invalid_frozen_or_archive_data')
                        # Do not rewrite terminal result or label; revoke metric
                        # eligibility visibly if evidence was later corrected.
                        con.execute(f'UPDATE {table} SET exclusion_reason=?,last_error=?,last_checked_at=? WHERE observation_id=?',
                                    (reason, reason, now, row['id']))
                        self._review(con, row['cohort_id'], 'evidence_exclusion', now,
                                     row['id'], {'reason': reason, 'ledger': 'shadow' if table.endswith('tracking') else 'calibration'})
                        excluded += 1
                    except (OSError, sqlite3.Error):
                        con.execute(f"UPDATE {table} SET last_error='archive_unavailable',last_checked_at=? WHERE observation_id=?", (now, row['id']))
            cohorts = _rows(con, 'SELECT id FROM performance_supervisor_cohorts ORDER BY last_observed_at DESC LIMIT 40')
            forward_reviewed = self._sync_forward_closes(con,now)
            for cohort in cohorts:
                self._daily_review(con, cohort['id'], now)
            self._daily_forward_reviews(con,now)
            from agent_pairing import advance as advance_agent_pairs
            from holding_policy_service import advance as advance_hold_pairs
            from entry_model_forward import advance as advance_entry_models
            def research_tick(name,advance):
                # Experimental evidence must not roll back existing trade labels.
                con.execute('SAVEPOINT '+name)
                try:
                    value=advance(con,self.archive,now)
                except Exception:
                    con.execute('ROLLBACK TO '+name)
                    value={'state':'unavailable','reason':'research_worker_failed','entry_authority':False}
                finally:
                    con.execute('RELEASE '+name)
                return value
            agent_pairs=research_tick('agent_pair_tick',advance_agent_pairs)
            holding_pairs=research_tick('holding_pair_tick',advance_hold_pairs)
            entry_pairs=research_tick('entry_model_tick',advance_entry_models)
            con.execute('''INSERT INTO performance_supervisor_state VALUES('last_advance',?,?)
                ON CONFLICT(name) DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at''',
                        (_json({'processed': processed, 'labeled': labeled, 'excluded': excluded,
                                'actual_forward_reviewed':forward_reviewed,
                                'agent_pairing':agent_pairs,'holding_policy_forward':holding_pairs,
                                'entry_model_forward':entry_pairs}), now))
        return {'processed': processed, 'labeled': labeled, 'excluded': excluded,'actual_forward_reviewed':forward_reviewed,
                'agent_pairing':agent_pairs,'holding_policy_forward':holding_pairs,'entry_model_forward':entry_pairs,
                'bounded_active_per_ledger': MAX_ACTIVE_PER_TICK,
                'bounded_audits_per_ledger': MAX_AUDITS_PER_TICK,
                'entry_authority': False, 'paper_only': True}

    @staticmethod
    def _legacy_health(con, symbol, frame):
        result = {'forward_cohorts': [], 'forward_state': 'legacy_tables_unavailable',
                  'recent_ai_error_count': None}
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'prospective_cohorts' in tables:
            columns = {row[1] for row in con.execute('PRAGMA table_info(prospective_cohorts)')}
            required = {'symbol', 'timeframe', 'status', 'pause_reason', 'activated_at'}
            if required <= columns:
                cohorts = _rows(con, '''SELECT status,pause_reason,activated_at FROM prospective_cohorts
                    WHERE symbol=? AND timeframe=? ORDER BY activated_at DESC LIMIT 6''', (symbol, frame))
                result['forward_cohorts'] = [{'status': _code(row['status']),
                    'pause_reason': _code(row['pause_reason'], '')} for row in cohorts]
                result['forward_state'] = ('active' if any(row['status'] == 'ACTIVE' for row in cohorts)
                    else 'paused_or_stopped' if cohorts else 'not_started')
        if 'agent_runs' in tables:
            columns = {row[1] for row in con.execute('PRAGMA table_info(agent_runs)')}
            if {'symbol', 'timeframe', 'state', 'created_at'} <= columns:
                values = _rows(con, '''SELECT state FROM agent_runs WHERE symbol=? AND timeframe=?
                    ORDER BY created_at DESC LIMIT 30''', (symbol, frame))
                result['recent_ai_error_count'] = sum(row['state'] not in ('complete', 'pending', 'running') for row in values)
                result['ai_window_runs'] = len(values)
        return result

    def report(self, symbol, frame):
        """Read-only bounded public report. It never advances or calls AI."""
        symbol, frame = str(symbol).upper(), normalize_timeframe(frame)
        now = _timestamp(self.clock())
        base = {'scope': 'performance_supervisor_prospective_diagnostics',
                'symbol': symbol, 'timeframe': frame, 'reported_at': now,
                'paper_only': True, 'entry_authority': False, 'profitability_verified': False,
                'paid_ai_calls': 0, 'auto_refit': False, 'auto_promotion': False}
        with self.db() as con:
            # Tables are initialized by the constructor, never by this read.
            tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'performance_supervisor_cohorts' not in tables:
                return _bounded_report({**base, 'state': 'not_initialized', 'cohorts': []})
            base['actual_forward']=self._forward_report(con,symbol,frame)
            cohorts = _rows(con, '''SELECT * FROM performance_supervisor_cohorts WHERE symbol=? AND timeframe=?
                ORDER BY last_observed_at DESC,id LIMIT 6''', (symbol, frame))
            health = self._legacy_health(con, symbol, frame)
            health_events = _rows(con, '''SELECT reason,count(*) AS buckets,max(last_seen) AS last_seen
                FROM (SELECT * FROM performance_supervisor_health WHERE symbol=? AND timeframe=?
                 ORDER BY last_seen DESC LIMIT 200) GROUP BY reason ORDER BY last_seen DESC LIMIT 12''', (symbol, frame))
            last_advance = _row(con, "SELECT updated_at FROM performance_supervisor_state WHERE name='last_advance'")
            health.update(last_advance_at=last_advance['updated_at'] if last_advance else None,
                          observation_issues=health_events,
                          tracker_interval_seconds=15,
                          tracker_stale=not last_advance or now-last_advance['updated_at'] > 120)
            if not cohorts:
                return _bounded_report({**base, 'state': 'collecting', 'cohorts': [], 'health': health,
                        'shadow_comparison': {'state': 'awaiting_observations'},
                        'calibration': _calibration([])})
            current = cohorts[0]
            cohort_id = current['id']
            from agent_pairing import report as report_agent_pairs
            from holding_policy_service import report as report_hold_pairs
            base['agent_pairing']=report_agent_pairs(con,cohort_id)
            from entry_model_forward import report as report_entry_models
            base['entry_model_forward']=report_entry_models(con,cohort_id)
            registration = con.execute('SELECT value_json FROM performance_supervisor_state WHERE name=?',
                                       ('entry_registration:'+cohort_id,)).fetchone()
            if registration:
                base['entry_model_forward']['latest_registration'] = json.loads(registration[0])
            base['holding_policy_forward']=report_hold_pairs(con,cohort_id)
            count = con.execute('SELECT count(*) FROM performance_supervisor_observations WHERE cohort_id=?', (cohort_id,)).fetchone()[0]
            observations = _rows(con, '''SELECT o.*,t.status AS tracking_status,t.state_json,t.exclusion_reason AS shadow_exclusion,
                t.last_error AS shadow_error,l.status AS label_status,l.label_json,l.exclusion_reason AS label_exclusion,
                l.last_error AS label_error FROM performance_supervisor_observations o
                JOIN performance_supervisor_tracking t ON t.observation_id=o.id
                JOIN performance_supervisor_labels l ON l.observation_id=o.id
                WHERE o.cohort_id=? ORDER BY o.observed_at DESC,o.id DESC LIMIT ?''', (cohort_id, MAX_REPORT_ROWS))
            observations.reverse()
            groups = {'admitted': {'observed_decisions': 0, 'observed_candidates': 0, 'excluded': 0, 'pending': 0, 'open': 0,
                'exclusion_reasons': Counter(), 'returns': [], 'stressed_returns': []},
                'rejected': {'observed_decisions': 0, 'observed_candidates': 0, 'excluded': 0, 'pending': 0, 'open': 0,
                'exclusion_reasons': Counter(), 'returns': [], 'stressed_returns': []}}
            samples, label_exclusions, pending_labels = [], Counter(), 0
            errors, reasons = Counter(), Counter()
            for item in observations:
                group = groups['admitted' if item['admitted'] else 'rejected']
                group['observed_decisions'] += 1
                reasons[item['reason']] += 1
                if item['shadow_error']:
                    errors[item['shadow_error']] += 1
                if item['label_error']:
                    errors[item['label_error']] += 1
                try:
                    self._integrity(item)
                    state, plan = json.loads(item['state_json']), json.loads(item['plan_json'])
                    group['observed_candidates'] += bool(plan)
                    exclusion = item['shadow_exclusion'] or item['plan_exclusion']
                    if not exclusion and item['tracking_status'] in CLOSED:
                        assessment = qualify_closed_outcome({**plan, **state})
                        exclusion = assessment['exclusion_reason'] or ''
                        if assessment['eligible'] and assessment['net_r'] is not None:
                            risk = abs(state['entry_fill']-plan['stop'])
                            extra = state['entry_fill']*json.loads(current['context_json'])['cost_bps']/10000/risk
                            group['returns'].append((parse_utc_timestamp(state['closed_at']), item['id'], assessment['net_r']))
                            group['stressed_returns'].append((parse_utc_timestamp(state['closed_at']), item['id'], assessment['net_r']-extra))
                    elif not exclusion and item['tracking_status'] in ('EXPIRED', 'INVALIDATED'):
                        exclusion = _code(state.get('close_reason'), 'not_filled')
                    if exclusion:
                        group['excluded'] += 1
                        group['exclusion_reasons'][exclusion] += 1
                    group['pending'] += not exclusion and item['tracking_status'] == 'PENDING_ENTRY'
                    group['open'] += not exclusion and item['tracking_status'] in ('OPEN', 'PARTIAL')
                    if item['label_exclusion']:
                        label_exclusions[item['label_exclusion']] += 1
                    elif item['label_status'] == 'LABELED':
                        samples.append((json.loads(item['forecast_json'])['probabilities'], json.loads(item['label_json'])['label']))
                    else:
                        pending_labels += 1
                except (ValueError, TypeError, KeyError, OverflowError):
                    group['excluded'] += 1
                    group['exclusion_reasons']['frozen_observation_integrity_failed'] += 1
                    label_exclusions['frozen_observation_integrity_failed'] += 1
            for group in groups.values():
                returns = [value[2] for value in sorted(group.pop('returns'))]
                stressed = [value[2] for value in sorted(group.pop('stressed_returns'))]
                group['metrics'] = _metrics(returns)
                group['double_cost_metrics'] = _metrics(stressed)
                group['exclusion_reasons'] = dict(group['exclusion_reasons'])
            first_bucket = int(current['activated_at'])//TIMEFRAME_SECONDS[frame]*TIMEFRAME_SECONDS[frame]
            last_bucket = int(now)//TIMEFRAME_SECONDS[frame]*TIMEFRAME_SECONDS[frame]
            expected = max(0, (last_bucket-first_bucket)//TIMEFRAME_SECONDS[frame]+1)
            observed_buckets = con.execute('SELECT count(DISTINCT decision_bucket) FROM performance_supervisor_observations WHERE cohort_id=?', (cohort_id,)).fetchone()[0]
            context = json.loads(current['context_json'])
            headers = []
            for cohort in cohorts:
                totals = con.execute('SELECT count(*),COALESCE(sum(admitted),0) FROM performance_supervisor_observations WHERE cohort_id=?', (cohort['id'],)).fetchone()
                headers.append({'id': cohort['id'], 'context': json.loads(cohort['context_json']),
                    'status': cohort['status'], 'activated_at': cohort['activated_at'],
                    'last_observed_at': cohort['last_observed_at'], 'observations': totals[0],
                    'admitted': totals[1], 'rejected': totals[0]-totals[1]})
            reviews = _rows(con, '''SELECT kind,created_at,summary_json FROM performance_supervisor_reviews
                  WHERE cohort_id=? ORDER BY created_at DESC,id DESC LIMIT 5''', (cohort_id,))
            reviews = [{'kind': item['kind'], 'created_at': item['created_at'],
                        'summary': json.loads(item['summary_json'])} for item in reviews]
            calibration = _calibration(samples)
            calibration.update(pending=pending_labels, exclusion_reasons=dict(label_exclusions))
            if not samples and label_exclusions and not pending_labels:
                calibration['state'] = 'target_or_evidence_unavailable'
            health.update(decision_coverage={'expected_buckets': expected, 'observed_buckets': observed_buckets,
                'missing_buckets': max(0, expected-observed_buckets), 'protocol': 'first_realtime_observation_per_context_and_closed_input_bar'},
                evidence_issue_counts=dict(errors), gate_reason_counts=dict(reasons.most_common(12)),
                data_stale=now-current['last_observed_at'] > 2*TIMEFRAME_SECONDS[frame])
            return _bounded_report({**base, 'state': 'active' if current['status'] == 'ACTIVE' else 'historical',
                    'current_cohort_id': cohort_id, 'cohorts': headers, 'health': health,
                    'reviews': reviews,
                    'metric_window': {'total_current_context_observations': count,
                        'included_latest_observations': len(observations), 'limit': MAX_REPORT_ROWS,
                        'truncated': count > MAX_REPORT_ROWS},
                    'shadow_comparison': {'state': 'initial_prospective_evidence' if any(group['metrics']['samples'] for group in groups.values()) else 'collecting', 'context': context, 'groups': groups,
                        'cost_basis': 'declared_constant_round_trip_bps_not_broker_fills',
                        'round_trip_cost_bps': context['cost_bps'], 'stress_cost_multiplier': 2,
                        'group_protocol': 'gate_admitted_or_not_admitted_at_immutable_first_observation',
                        'rejected_group_includes_pending_checks': True,
                        'plan_basis': 'original_technical_candidate_shared_for_both_groups',
                        'execution_policy': 'first_closed_bar_open_strictly_after_observation_stop_first_partial_targets',
                        'is_confirmed_forward_win_rate': False, 'is_causal_gate_effect': False,
                        'position_sizing_or_portfolio_simulated': False,
                        'overlapping_candidates_allowed': True,
                        'comparison_caveat': 'Nonoverlapping observation groups; trade horizons may overlap. Descriptive selection comparison, not an investable portfolio or causal experiment.'},
                    'calibration': calibration})


# Short alias for integrations which use the task specification's generic name.
Supervisor = PerformanceSupervisor
