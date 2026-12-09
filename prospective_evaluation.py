"""Prospective paper evidence for a frozen final decision recipe; never orders.

The recipe/configuration is frozen, not the weights of an online-refitted ML
model. Only decisions observed after activation enter this ledger. Entry uses
the first bar which starts strictly after the final decision was recorded.
"""
from contextlib import contextmanager
from collections import Counter
import hashlib
import json
import math
import re
import secrets
import sqlite3
import statistics
import time

from performance import qualify_closed_outcome
from timeframes import TIMEFRAME_SECONDS
from trade_archive import data_fingerprint, source_context, validate_closed_bars
from trade_tracker import ACTIVE_STATES, TERMINAL_STATES, evaluate_tracking, parse_utc_timestamp, sql_time


CONTEXT_FIELDS = ('symbol', 'timeframe', 'provider', 'source_id', 'policy_id',
                  'model_version', 'configuration_id', 'cost_bps', 'recipe_id')
PLAN_FIELDS = ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3')
CLOSED_STATES = {'STOPPED', 'TARGET_COMPLETE', 'TIME_EXIT'}
SOURCE_FIELDS = ('symbol', 'timeframe', 'provider', 'source_id')


def _trusted_source(status, context, observed):
    """A failed fetch cannot establish that the configured data source changed."""
    if (status.get('exact') is not True or status.get('sources_consistent') is not True
            or status.get('confirmation_history_complete') is not True
            or not re.fullmatch(r'[a-f0-9]{64}', str(status.get('input_digest') or ''))):
        return False
    if str(status.get('state') or '').startswith(('stale_', 'market_data_', 'configuration_')):
        return False
    try:
        source = source_context(context)
        if any(context.get(key) != value for key, value in source.items()):
            return False
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        closed = parse_utc_timestamp(status.get('last_closed_time'))
        # Timestamps denote candle opens. Require a completed, recent input;
        # stale exact flags must not turn a cached source into a new context.
        return closed > 0 and closed + seconds <= observed <= closed + 3*seconds
    except (ValueError, TypeError, KeyError, OverflowError):
        return False


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _stamp(value):
    value = time.time() if value is None else value
    if isinstance(value, bool):
        raise ValueError('invalid_timestamp')
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError('invalid_timestamp')
    return value


def _context(value):
    if not isinstance(value, dict):
        raise ValueError('invalid_prospective_context')
    out = {}
    for key in CONTEXT_FIELDS:
        item = value.get(key)
        if key == 'cost_bps':
            if isinstance(item, bool) or item is None:
                raise ValueError('missing_cost')
            item = float(item)
            if not math.isfinite(item) or not 0 <= item <= 600:
                raise ValueError('invalid_cost')
        elif not isinstance(item, str) or not item.strip() or len(item) > 256:
            raise ValueError('missing_' + key)
        out[key] = item
    out['symbol'] = out['symbol'].upper()
    out['provider'] = out['provider'].upper()
    if out['timeframe'] not in TIMEFRAME_SECONDS:
        raise ValueError('invalid_timeframe')
    return out


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _metrics(returns):
    n = len(returns)
    positive = sum(max(0., value) for value in returns)
    negative = sum(max(0., -value) for value in returns)
    equity = peak = drawdown = 0.
    for value in returns:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    interval = None
    if n >= 30:
        blocks = [statistics.mean(returns[n*i//5:n*(i+1)//5]) for i in range(5)]
        center = statistics.mean(blocks)
        margin = 2.776 * statistics.stdev(blocks) / math.sqrt(5)
        interval = [center - margin, center + margin]
    wins = sum(value > 1e-9 for value in returns)
    return {'samples': n, 'wins': wins, 'losses': sum(value < -1e-9 for value in returns),
            'breakeven': sum(abs(value) <= 1e-9 for value in returns),
            'win_rate': 100*wins/n if n else None, 'net_r': sum(returns),
            'expectancy_r': statistics.mean(returns) if n else None,
            'profit_factor': positive/negative if negative > 1e-12 else None,
            'max_drawdown_r': drawdown, 'expectancy_interval_95_r': interval,
            'interval_method': 'five_chronological_block_means_student_t_approximation',
            'sample_state': 'insufficient_for_interval' if n < 30 else 'initial_prospective_evidence',
            'interval_caveat': 'Approximate descriptive interval; market dependence and future regime changes are not guaranteed.'}


class ProspectiveEvaluation:
    def __init__(self, db, archive):
        self.db, self.archive = db, archive

    @staticmethod
    def init_tables(con):
        con.executescript('''
          CREATE TABLE IF NOT EXISTS prospective_cohorts(
            id TEXT PRIMARY KEY,user_id INTEGER NOT NULL,context_json TEXT NOT NULL,
            symbol TEXT NOT NULL,timeframe TEXT NOT NULL,status TEXT NOT NULL,
            activated_at REAL NOT NULL,scheduled_start INTEGER NOT NULL,
            ended_at REAL,pause_reason TEXT NOT NULL DEFAULT '');
          CREATE UNIQUE INDEX IF NOT EXISTS prospective_one_active_market
            ON prospective_cohorts(symbol,timeframe) WHERE status='ACTIVE';
          CREATE TABLE IF NOT EXISTS prospective_decisions(
            cohort_id TEXT NOT NULL,bucket INTEGER NOT NULL,observed_at REAL NOT NULL,
            reason TEXT NOT NULL,accepted INTEGER NOT NULL,snapshot_json TEXT NOT NULL,
            snapshot_digest TEXT NOT NULL,PRIMARY KEY(cohort_id,bucket));
          CREATE TABLE IF NOT EXISTS prospective_attempts(
            id INTEGER PRIMARY KEY,cohort_id TEXT NOT NULL,bucket INTEGER NOT NULL,
            observed_at REAL NOT NULL,reason TEXT NOT NULL,accepted INTEGER NOT NULL,
            snapshot_json TEXT NOT NULL,snapshot_digest TEXT NOT NULL,
            UNIQUE(cohort_id,bucket,snapshot_digest));
          CREATE TABLE IF NOT EXISTS prospective_trades(
            id TEXT PRIMARY KEY,cohort_id TEXT NOT NULL,signal_id INTEGER NOT NULL,
            accepted_at REAL NOT NULL,plan_json TEXT NOT NULL,plan_digest TEXT NOT NULL,
            state_json TEXT NOT NULL,status TEXT NOT NULL,processed_end INTEGER NOT NULL DEFAULT 0,
            processed_digest TEXT NOT NULL DEFAULT '',exclusion_reason TEXT NOT NULL DEFAULT '',
            last_error TEXT NOT NULL DEFAULT '',events_json TEXT NOT NULL DEFAULT '[]',
            UNIQUE(cohort_id,signal_id));
        ''')

    @contextmanager
    def _con(self):
        with self.db() as con:
            self.init_tables(con)
            yield con

    @staticmethod
    def _row(con, query, args=()):
        cursor = con.execute(query, args)
        row = cursor.fetchone()
        return dict(zip((column[0] for column in cursor.description), row)) if row else None

    @staticmethod
    def _rows(con, query, args=()):
        cursor = con.execute(query, args)
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def start(self, context, user_id, now=None):
        context, now = _context(context), _stamp(now)
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id < 1:
            raise ValueError('invalid_user_id')
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        with self._con() as con:
            con.execute('BEGIN IMMEDIATE')
            existing = self._row(con, "SELECT * FROM prospective_cohorts WHERE symbol=? AND timeframe=? AND status='ACTIVE'",
                                 (context['symbol'], context['timeframe']))
            if existing:
                if existing['context_json'] != _json(context) or existing['user_id'] != user_id:
                    raise ValueError('prospective_cohort_already_active')
                return self._report(con, existing, now)
            identifier = secrets.token_hex(16)
            con.execute('INSERT INTO prospective_cohorts VALUES(?,?,?,?,?,?,?, ?,NULL,?)',
                        (identifier, user_id, _json(context), context['symbol'], context['timeframe'],
                         'ACTIVE', now, (int(now)//seconds + 1)*seconds, ''))
            return self._report(con, self._row(con, 'SELECT * FROM prospective_cohorts WHERE id=?', (identifier,)), now)

    def start_replacement(self, context, user_id, *, previous_cohort_id=None, now=None):
        """Atomically create a future study after an authorized context-change pause.

        The caller authorizes the upgrade. Recheck the lifecycle inside the
        insertion transaction so a concurrent manual stop or pending trade
        cannot be overridden by an earlier summary. A restored context still
        creates a new cohort; historical decisions never resume or backfill.
        """
        context, now = _context(context), _stamp(now)
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id < 1:
            raise ValueError('invalid_user_id')
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        with self._con() as con:
            con.execute('BEGIN IMMEDIATE')
            rows = self._rows(con, 'SELECT * FROM prospective_cohorts WHERE symbol=? AND timeframe=? '
                              'ORDER BY activated_at DESC,id', (context['symbol'], context['timeframe']))
            active = next((item for item in rows if item['status'] == 'ACTIVE'), None)
            if active:
                if active['context_json'] != _json(context) or active['user_id'] != user_id:
                    raise ValueError('forward_active_context_differs')
                return self._report(con, active, now)
            latest = rows[0] if rows else None
            if (latest['id'] if latest else None) != previous_cohort_id:
                raise ValueError('forward_lifecycle_changed')
            if latest:
                if latest['status'] == 'STOPPED':
                    raise ValueError('forward_manually_stopped')
                if latest['status'] != 'PAUSED' or latest['pause_reason'] != 'prospective_context_changed':
                    raise ValueError('forward_pause_requires_manual_review')
                if latest['user_id'] != user_id:
                    raise ValueError('forward_owner_differs')
            held = con.execute("SELECT 1 FROM prospective_trades t JOIN prospective_cohorts c ON c.id=t.cohort_id "
                "WHERE c.symbol=? AND c.timeframe=? AND t.status IN ('PENDING_ENTRY','OPEN','PARTIAL') LIMIT 1",
                (context['symbol'], context['timeframe'])).fetchone()
            if held:
                raise ValueError('forward_pending_trades')
            identifier = secrets.token_hex(16)
            con.execute('INSERT INTO prospective_cohorts VALUES(?,?,?,?,?,?,?, ?,NULL,?)',
                        (identifier, user_id, _json(context), context['symbol'], context['timeframe'],
                         'ACTIVE', now, (int(now)//seconds + 1)*seconds, ''))
            return self._report(con, self._row(con, 'SELECT * FROM prospective_cohorts WHERE id=?', (identifier,)), now)

    def stop(self, identifier, now=None):
        now = _stamp(now)
        with self._con() as con:
            con.execute('BEGIN IMMEDIATE')
            row = self._row(con, 'SELECT * FROM prospective_cohorts WHERE id=?', (identifier,))
            if not row:
                raise ValueError('prospective_cohort_not_found')
            if now < row['activated_at']:
                raise ValueError('stop_before_activation')
            con.execute("UPDATE prospective_cohorts SET status='STOPPED',ended_at=COALESCE(ended_at,?) WHERE id=?", (now, identifier))
            row.update(status='STOPPED', ended_at=row['ended_at'] if row['ended_at'] is not None else now)
            return self._report(con, row, now)

    def active_contexts(self):
        with self._con() as con:
            rows = self._rows(con, "SELECT * FROM prospective_cohorts WHERE status='ACTIVE' ORDER BY activated_at")
        return [{**json.loads(row['context_json']), 'cohort_id': row['id'], 'user_id': row['user_id']} for row in rows]

    def has_cohort(self, symbol, timeframe):
        with self._con() as con:
            return con.execute('SELECT 1 FROM prospective_cohorts WHERE symbol=? AND timeframe=? LIMIT 1',
                               (symbol,timeframe)).fetchone() is not None

    def watched_contexts(self):
        with self._con() as con:
            rows = self._rows(con, """SELECT c.* FROM prospective_cohorts c WHERE c.status='ACTIVE'
                OR EXISTS(SELECT 1 FROM prospective_trades t WHERE t.cohort_id=c.id
                AND t.status IN ('PENDING_ENTRY','OPEN','PARTIAL')) ORDER BY c.activated_at""")
        return [{**json.loads(row['context_json']), 'cohort_id': row['id'], 'user_id': row['user_id']} for row in rows]

    @staticmethod
    def _plan(signal, observed, context, bucket, activation):
        if not isinstance(signal, dict) or signal.get('signal_source') != 'server_native':
            raise ValueError('no_new_confirmed_signal')
        signal_time = parse_utc_timestamp(signal.get('signal_time'))
        if signal_time < activation or signal_time != bucket:
            raise ValueError('existing_plan_before_observation')
        if signal.get('model_version') != context['model_version'] or signal.get('policy_id') != context['policy_id']:
            raise ValueError('signal_policy_mismatch')
        if (str(signal.get('source_symbol') or signal.get('symbol') or '').upper() != context['symbol']
                or str(signal.get('timeframe')) != context['timeframe']
                or str(signal.get('data_provider') or '').upper() != context['provider']):
            raise ValueError('signal_source_mismatch')
        cost = signal.get('round_trip_cost_bps')
        if isinstance(cost, bool) or cost is None or not math.isclose(float(cost), context['cost_bps'], rel_tol=0, abs_tol=1e-10):
            raise ValueError('signal_cost_mismatch')
        identifier = signal.get('id')
        if isinstance(identifier, bool) or not isinstance(identifier, int) or identifier < 1:
            raise ValueError('missing_signal_id')
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        execution_from = (int(observed)//seconds + 1)*seconds
        expiry = parse_utc_timestamp(signal.get('expires_at'))
        if expiry <= execution_from:
            raise ValueError('plan_expired_before_prospective_entry')
        plan = {key: signal[key] for key in PLAN_FIELDS}
        for key in ('entry', 'stop', 'tp1', 'tp2', 'tp3'):
            if isinstance(plan[key], bool):
                raise ValueError('invalid_price')
            plan[key] = float(plan[key])
        plan.update(symbol=context['symbol'], timeframe=context['timeframe'],
                    signal_time=execution_from, original_signal_time=signal_time,
                    expires_at=sql_time(expiry), original_signal_id=identifier,
                    round_trip_cost_bps=context['cost_bps'], recorded_at=observed,
                    max_hold_bars=int(signal.get('max_hold_bars') or 40),
                    entry_policy='first_bar_open_strictly_after_final_observation')
        # Validate final geometry before admitting it, without executing a bar.
        evaluate_tracking(plan, None, [], int(observed), TIMEFRAME_SECONDS)
        if not 1 <= plan['max_hold_bars'] <= 1200:
            raise ValueError('invalid_max_hold')
        return plan

    def observe(self, symbol, timeframe, context, status, signal, observed_at=None):
        observed = _stamp(observed_at)
        if timeframe not in TIMEFRAME_SECONDS:
            return {'recorded': False, 'reason': 'unsupported_timeframe'}
        bucket = int(observed)//TIMEFRAME_SECONDS[timeframe]*TIMEFRAME_SECONDS[timeframe]
        with self._con() as con:
            con.execute('BEGIN IMMEDIATE')
            cohort = self._row(con, "SELECT * FROM prospective_cohorts WHERE symbol=? AND timeframe=? AND status='ACTIVE'",
                               (str(symbol).upper(), timeframe))
            if not cohort or bucket < cohort['scheduled_start'] or observed < cohort['activated_at']:
                return {'recorded': False, 'reason': 'before_prospective_window'}
            frozen = json.loads(cohort['context_json'])
            status = status if isinstance(status, dict) else {}
            reason = str(status.get('reason') or status.get('state') or 'decision_unavailable')[:120]
            plan, accepted = None, False
            try:
                # Static fields originate in current server configuration even
                # when a feed fails. Source fields originate in an observation
                # and require trusted fresh evidence before pausing the study.
                supplied = _mapping(context)
                source_trusted = _trusted_source(status, supplied, observed)
                changed = False
                for key in CONTEXT_FIELDS:
                    if key in SOURCE_FIELDS and not source_trusted:
                        continue
                    value = supplied.get(key)
                    if value is None or value == '':
                        continue
                    if key == 'cost_bps':
                        value = float(value)
                    elif key in ('symbol', 'provider') and isinstance(value, str):
                        value = value.upper()
                    if value != frozen[key]:
                        changed = True
                current = _context(supplied) if all(supplied.get(key) not in (None, '') for key in CONTEXT_FIELDS) else None
                if changed:
                    reason = 'prospective_context_changed'
                    con.execute("UPDATE prospective_cohorts SET status='PAUSED',ended_at=?,pause_reason=? WHERE id=?",
                                (observed, reason, cohort['id']))
                elif current is None:
                    reason = reason or 'context_unavailable'
                elif status.get('state') == 'ready' and source_trusted:
                    external = _mapping(status.get('external_decision'))
                    if external.get('decision') != 'APPROVE':
                        raise ValueError('final_ai_approval_missing')
                    plan = self._plan(signal, observed, frozen, bucket, cohort['activated_at'])
                    held = con.execute("SELECT 1 FROM prospective_trades WHERE cohort_id=? AND status IN ('PENDING_ENTRY','OPEN','PARTIAL')", (cohort['id'],)).fetchone()
                    previous = con.execute('SELECT 1 FROM prospective_trades WHERE cohort_id=? AND signal_id=?', (cohort['id'], signal['id'])).fetchone()
                    if held or previous:
                        raise ValueError('existing_prospective_plan')
                    accepted, reason = True, 'final_plan_observed'
                elif status.get('state') == 'ready':
                    reason = 'untrusted_final_data'
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                reason = str(exc)[:120] or 'invalid_final_plan'
                plan = None
            # Public whitelist only: no raw model/news/configuration or keys.
            preview = {}
            for key in PLAN_FIELDS:
                value = _mapping(status.get('candidate')).get(key)
                if key == 'side':
                    preview[key] = str(value or '')[:12]
                else:
                    try:
                        number = float(value)
                        preview[key] = number if math.isfinite(number) else None
                    except (ValueError, TypeError, OverflowError):
                        preview[key] = None
            snapshot = {'state': str(status.get('state') or 'unavailable')[:80],
                        'reason': reason, 'exact': status.get('exact') is True,
                        'sources_consistent': status.get('sources_consistent') is True,
                        'confirmation_history_complete': status.get('confirmation_history_complete') is True,
                        'source_context_trusted': source_trusted,
                        'input_closed_time': parse_utc_timestamp(status.get('last_closed_time')),
                        'technical_ready': status.get('technical_ready') is True,
                        'ml_approved': _mapping(status.get('ml')).get('approved') is True,
                        'external_decision': str(_mapping(status.get('external_decision')).get('decision') or '')[:32],
                        'external_decision_id': str(_mapping(status.get('external_decision')).get('id') or '')[:128],
                        'news_signature': str(_mapping(status.get('news')).get('signature') or '')[:128],
                        'input_digest': str(status.get('input_digest') or status.get('candle_signature') or '')[:128],
                        'candidate_levels': preview,
                        'final_plan': plan if accepted else None}
            encoded = _json(snapshot)
            digest = hashlib.sha256(encoded.encode()).hexdigest()
            previous_attempt = con.execute('SELECT 1 FROM prospective_attempts WHERE cohort_id=? AND bucket=? AND snapshot_digest=?',
                                           (cohort['id'], bucket, digest)).fetchone()
            if previous_attempt:
                return {'recorded': False, 'accepted': False, 'reason': 'decision_already_frozen', 'cohort_id': cohort['id']}
            con.execute('INSERT OR IGNORE INTO prospective_decisions VALUES(?,?,?,?,?,?,?)',
                        (cohort['id'], bucket, observed, reason, int(accepted), encoded, hashlib.sha256(encoded.encode()).hexdigest()))
            con.execute('INSERT INTO prospective_attempts(cohort_id,bucket,observed_at,reason,accepted,snapshot_json,snapshot_digest) VALUES(?,?,?,?,?,?,?)',
                        (cohort['id'], bucket, observed, reason, int(accepted), encoded, digest))
            if accepted:
                plan_json = _json(plan)
                con.execute('INSERT INTO prospective_trades(id,cohort_id,signal_id,accepted_at,plan_json,plan_digest,state_json,status) VALUES(?,?,?,?,?,?,?,?)',
                            (secrets.token_hex(16), cohort['id'], signal['id'], observed, plan_json,
                             hashlib.sha256(plan_json.encode()).hexdigest(), _json({'status': 'PENDING_ENTRY'}), 'PENDING_ENTRY'))
            return {'recorded': True, 'accepted': accepted, 'reason': reason, 'cohort_id': cohort['id'], 'bucket': bucket}

    def advance(self, now=None):
        now, processed = _stamp(now), 0
        with self._con() as con:
            con.execute('BEGIN IMMEDIATE')
            trades = self._rows(con, 'SELECT t.*,c.context_json FROM prospective_trades t JOIN prospective_cohorts c ON c.id=t.cohort_id ORDER BY t.accepted_at,t.id')
            for row in trades:
                state = {'status': row['status']}
                try:
                    plan, context = json.loads(row['plan_json']), json.loads(row['context_json'])
                    state = json.loads(row['state_json'])
                    seconds = TIMEFRAME_SECONDS[context['timeframe']]
                    if hashlib.sha256(row['plan_json'].encode()).hexdigest() != row['plan_digest']:
                        raise ValueError('frozen_plan_integrity_failed')
                    start = int(plan['signal_time'])
                    if now < start+seconds:
                        con.execute("UPDATE prospective_trades SET last_error='awaiting_closed_archive' WHERE id=?", (row['id'],))
                        continue
                    end = (row['processed_end'] if state.get('status') in TERMINAL_STATES and row['processed_end']
                           else max(start+seconds, int(now)//seconds*seconds))
                    bars = self.archive.read(context, start=start, end=end)
                    bars = validate_closed_bars(bars, context, now=now)
                    previous = [bar for bar in bars if bar['time'] < row['processed_end']]
                    if row['processed_digest'] and data_fingerprint(previous) != row['processed_digest']:
                        raise ValueError('historical_archive_changed')
                    if row['exclusion_reason'] or state.get('status') in TERMINAL_STATES:
                        continue
                    future = [bar for bar in bars if bar['time'] >= (row['processed_end'] or start)]
                    if not future:
                        con.execute("UPDATE prospective_trades SET last_error='awaiting_closed_archive' WHERE id=?", (row['id'],))
                        continue
                    expected = row['processed_end'] or start
                    consumed = list(previous)
                    events = json.loads(row['events_json'])
                    for bar in future:
                        if bar['time'] != expected:
                            raise ValueError('prospective_history_gap')
                        state.update(exact_source=1, provider=context['provider'])
                        state, fresh = evaluate_tracking(plan, state, [bar], bar['time']+seconds, TIMEFRAME_SECONDS)
                        events.extend(fresh)
                        consumed.append(bar)
                        expected = bar['time']+seconds
                        if state['status'] in TERMINAL_STATES:
                            break
                    con.execute('UPDATE prospective_trades SET state_json=?,status=?,processed_end=?,processed_digest=?,last_error=?,events_json=? WHERE id=?',
                                (_json(state), state['status'], expected, data_fingerprint(consumed), '', _json(events), row['id']))
                    processed += 1
                except (ValueError, TypeError, KeyError, OverflowError) as exc:
                    exclusion = str(exc)[:120] or 'invalid_archive_data'
                    # Closed outcomes remain immutable; qualification is revoked
                    # explicitly when the already-consumed archive is corrected.
                    if state.get('status') not in TERMINAL_STATES:
                        state.update(status='INVALIDATED', closed_at=sql_time(now), close_reason=exclusion, result='NO_TRADE')
                    con.execute('UPDATE prospective_trades SET exclusion_reason=?,state_json=?,status=?,last_error=? WHERE id=?',
                                (exclusion, _json(state), state['status'], exclusion, row['id']))
                except (OSError, sqlite3.Error):
                    con.execute("UPDATE prospective_trades SET last_error='archive_unavailable' WHERE id=?", (row['id'],))
        return {'processed': processed, 'paper_only': True, 'entry_authority': False}

    def _report(self, con, cohort, now):
        context = json.loads(cohort['context_json'])
        decisions = self._rows(con, 'SELECT bucket,observed_at,reason,accepted FROM prospective_decisions WHERE cohort_id=? ORDER BY bucket', (cohort['id'],))
        attempts = self._rows(con, 'SELECT bucket,observed_at,reason,accepted FROM prospective_attempts WHERE cohort_id=? ORDER BY observed_at,id', (cohort['id'],))
        trades = self._rows(con, 'SELECT * FROM prospective_trades WHERE cohort_id=? ORDER BY accepted_at,id', (cohort['id'],))
        end = min(now, cohort['ended_at']) if cohort['ended_at'] is not None else now
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        expected = max(0, (int(end)//seconds*seconds - cohort['scheduled_start'])//seconds + 1)
        counts = Counter(row['status'] for row in trades)
        exclusions, qualified, excluded_closed = Counter(), [], 0
        for row in trades:
            exclusion = row['exclusion_reason']
            try:
                plan, state = json.loads(row['plan_json']), json.loads(row['state_json'])
                if hashlib.sha256(row['plan_json'].encode()).hexdigest() != row['plan_digest']:
                    raise ValueError('frozen_plan_integrity_failed')
                if not exclusion and row['status'] in CLOSED_STATES:
                    result = qualify_closed_outcome({**plan, **state})
                    exclusion = result['exclusion_reason']
                    if result['eligible'] and result['net_r'] is not None:
                        risk = abs(state['entry_fill'] - plan['stop'])
                        extra_cost = state['entry_fill']*context['cost_bps']/10000/risk
                        qualified.append((parse_utc_timestamp(state['closed_at']), row['id'], result['net_r'], result['net_r']-extra_cost))
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                exclusion = str(exc)[:120] or 'invalid_frozen_snapshot'
            if exclusion:
                exclusions[exclusion] += 1
                excluded_closed += row['status'] in CLOSED_STATES
        qualified.sort()
        returns = [row[2] for row in qualified]
        observed = len(decisions)
        return {'id': cohort['id'], 'user_id': cohort['user_id'], 'status': cohort['status'],
                'context': context, 'activated_at': cohort['activated_at'], 'scheduled_start': cohort['scheduled_start'],
                'stopped_at': cohort['ended_at'], 'pause_reason': cohort['pause_reason'],
                'decision_coverage': {'expected_buckets': expected, 'observed_buckets': observed,
                    'missing_buckets': max(0, expected-observed), 'percent': 100*observed/expected if expected else None,
                    'protocol': 'immutable_first_observation_coverage_append_only_distinct_attempts'},
                'decisions': {'observed': observed, 'attempts': len(attempts),
                    'accepted': sum(row['accepted'] for row in attempts),
                    'rejected': sum(not row['accepted'] for row in attempts),
                    'first_attempt_accepted': sum(row['accepted'] for row in decisions),
                    'first_attempt_rejected': sum(not row['accepted'] for row in decisions),
                    'reason_counts': dict(Counter(row['reason'] for row in attempts))},
                'trades': {'accepted': len(trades), 'pending': counts['PENDING_ENTRY'],
                    'open': counts['OPEN']+counts['PARTIAL'], 'closed': sum(counts[state] for state in CLOSED_STATES),
                    'expired': counts['EXPIRED'], 'invalidated': counts['INVALIDATED'],
                    'qualified_closed': len(qualified), 'excluded_closed': excluded_closed,
                    'excluded_terminal': sum(exclusions.values()),
                    'exclusion_reason_counts': dict(exclusions),
                    'waiting_for_archive': sum(row['last_error'] == 'awaiting_closed_archive' for row in trades)},
                'metrics': _metrics(returns), 'stress_metrics': {'cost_multiplier': 2, **_metrics([row[3] for row in qualified])},
                'recent_decisions': attempts[-25:],
                'freeze_scope': 'fixed_recipe_and_configuration_online_model_refits_allowed',
                'cost_basis': 'declared_constant_round_trip_bps_not_broker_observations',
                'paper_only': True, 'entry_authority': False, 'profitability_verified': False}

    def summary(self, now=None, *, symbol=None, timeframe=None, limit=None):
        now = _stamp(now)
        query = 'SELECT * FROM prospective_cohorts'
        arguments = ()
        if symbol is not None or timeframe is not None or limit is not None:
            if not isinstance(symbol, str) or timeframe not in TIMEFRAME_SECONDS or type(limit) is not int or limit < 1:
                raise ValueError('invalid_prospective_scope')
            query += ' WHERE symbol=? AND timeframe=?'
            arguments = (symbol.upper(), timeframe, limit)
        query += ' ORDER BY activated_at DESC,id'
        if arguments:
            query += ' LIMIT ?'
        with self._con() as con:
            cohorts = self._rows(con, query, arguments)
            reports = [self._report(con, cohort, now) for cohort in cohorts]
        return {'cohorts': reports, 'paper_only': True, 'entry_authority': False, 'profitability_verified': False}
