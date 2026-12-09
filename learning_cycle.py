"""Bounded research refresh and append-only Forward lifecycle.

Only the server supplies authoritative market contexts. This service queues
the existing costed, purged research runner; it never changes risk gates,
promotes a model, relabels a source, backfills a Forward study, or places orders.
"""
from contextlib import contextmanager
from collections import OrderedDict
import copy
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import threading
import time

from prospective_evaluation import _context as prospective_context
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe
from trade_archive import canonical_json, coverage, data_fingerprint, source_context
from trade_model_service import MAX_BARS, MIN_BARS, maximum_research_bars
from trade_research import RESEARCH_CONFIRMATION_SOURCES, research_policy_id

SCHEMA_VERSION = 1
DEFAULT_MAX_BARS = MAX_BARS
DAY_SECONDS = 86400
MIN_NEW_BARS = 48
MIN_FEEDBACK_NEW_BARS = 12
MIN_NEW_MATURE_LABELS = 30


def required_entry_recipe_id():
    """Outcome-blind contract: unavailable estimates still satisfy this recipe."""
    from entry_path_model import MODEL_VERSION as path_version
    from trade_entry_model import MODEL_VERSION as baseline_version
    return _hash({'execution_delay_bars':1,'baseline_model_version':baseline_version,
                  'entry_path_model_version':path_version})


def _hash(value):
    return hashlib.sha256(canonical_json(value).encode('utf-8')).hexdigest()


def _owner(actor):
    if type(actor) is not int or actor <= 0:
        raise ValueError('invalid_learning_owner')
    return actor


def _cost(context, supplied):
    value = context.get('cost_bps', context.get('round_trip_cost_bps')) if supplied is None else supplied
    if value is None or isinstance(value, bool):
        raise ValueError('explicit_research_cost_required')
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 600:
        raise ValueError('invalid_research_cost')
    declared = context.get('cost_bps', context.get('round_trip_cost_bps'))
    if declared is not None and (isinstance(declared, bool) or float(declared) != value):
        raise ValueError('research_cost_context_mismatch')
    return value


def _reason(error, fallback='learning_context_invalid'):
    value = str(error)
    return value if value and len(value) < 121 and all(c.islower() or c.isdigit() or c == '_' for c in value) else fallback


def _public_cohort(cohort):
    return {key: value for key, value in cohort.items() if key != 'user_id'}


class LearningCycle:
    """Server-managed lifecycle around TradeModelService and ProspectiveEvaluation.

    ``trusted=True`` and ``authoritative=True`` are server assertions, not API
    payload fields. Callers must derive contexts from completed exact snapshots.
    All models created here remain in research shadow mode.
    """
    def __init__(self, data_dir, trade_models, prospective=None, *, clock=None,
                 maximum_bars=DEFAULT_MAX_BARS,direction_replay=False):
        if type(maximum_bars) is not int or not MIN_BARS <= maximum_bars <= MAX_BARS:
            raise ValueError('invalid_learning_bar_limit')
        self.path = Path(data_dir) / 'learning_cycle.db'
        self.models, self.prospective = trade_models, prospective
        self.clock = clock or time.time
        self.maximum_bars = maximum_bars
        self._snapshot_cache = OrderedDict()
        self._snapshot_cache_lock = threading.RLock()
        self._artifact_archive_cache = OrderedDict()
        if type(direction_replay) is not bool:raise ValueError('invalid_direction_replay_flag')
        self.direction_replay=direction_replay
        with self.connection() as con:
            con.executescript('''
                CREATE TABLE IF NOT EXISTS learning_requests(
                    request_key TEXT PRIMARY KEY,market_key TEXT NOT NULL,context_json TEXT NOT NULL,
                    dataset_fingerprint TEXT NOT NULL,cost_bps REAL NOT NULL,actor_id INTEGER NOT NULL,
                    job_id TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL,
                    reason TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS learning_events(
                    event_key TEXT PRIMARY KEY,kind TEXT NOT NULL,context_id TEXT NOT NULL,
                    dataset_fingerprint TEXT NOT NULL,payload_json TEXT NOT NULL,created_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS learning_refresh_evidence(
                    request_key TEXT PRIMARY KEY,context_id TEXT NOT NULL,mature_labels INTEGER NOT NULL,
                    created_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS learning_recipe_attempts(
                    context_id TEXT NOT NULL,recipe_id TEXT NOT NULL,job_id TEXT NOT NULL,
                    created_at REAL NOT NULL,PRIMARY KEY(context_id,recipe_id));
            ''')

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _audit(self, kind, context, fingerprint, payload, con=None):
        day = int(self.clock()) // DAY_SECONDS
        identity = _hash(context)
        key = _hash([kind, identity, fingerprint, payload, day])
        values = (key, kind, identity, fingerprint, canonical_json(payload), self.clock())
        if con is not None:
            con.execute('INSERT OR IGNORE INTO learning_events VALUES(?,?,?,?,?,?)', values)
        else:
            with self.connection() as connection:
                connection.execute('INSERT OR IGNORE INTO learning_events VALUES(?,?,?,?,?,?)', values)

    def _training_context(self, symbol, frame, context, cost):
        if not isinstance(context, dict):
            raise ValueError('learning_context_invalid')
        canonical = source_context(context)
        if str(symbol).upper() != canonical['symbol'] or normalize_timeframe(frame) != canonical['timeframe']:
            raise ValueError('learning_market_context_mismatch')
        if any(context.get(key) != value for key, value in canonical.items()):
            raise ValueError('context_not_canonical')
        value = _cost(context, cost)
        return {**canonical, 'policy_id': research_policy_id(canonical['timeframe'], value)}, value

    def reference_datasets(self, symbol, frame):
        """Public same-asset archives are references, never replacements for exact data."""
        asset = str(symbol).upper().split(':')[-1]
        frame = normalize_timeframe(frame)
        return [{**item, 'reference_only': item['context']['symbol'] != str(symbol).upper(),
                 'entry_authority': False} for item in self.models.archive.datasets(timeframe=frame)
                if item['context']['timeframe'] == frame
                and item['context']['symbol'].split(':')[-1] == asset]

    def _archive_revision(self, context):
        try:
            identity, _ = self.models.archive._identity(context)
            uri = self.models.archive.path.resolve().as_uri() + '?mode=ro'
            con = sqlite3.connect(uri, uri=True, timeout=2)
            try:
                con.execute('PRAGMA query_only=ON')
                row = con.execute('SELECT revision FROM datasets WHERE id=?', (identity,)).fetchone()
            finally:
                con.close()
            return row[0] if row else 0
        except (OSError, sqlite3.Error, TypeError, ValueError):
            return None

    def _snapshot(self, context, *, include_candles=True, include_revision=False):
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        # Exclude a still-forming candle even if another process inserted it.
        end = int(self.clock()) // seconds * seconds
        archive = self.models.archive
        revision = self._archive_revision(context)
        key = (canonical_json(context), revision, end)
        with self._snapshot_cache_lock:
            if revision is not None:
                cached = self._snapshot_cache.get(key)
                if cached is not None:
                    self._snapshot_cache.move_to_end(key)
                    result = (copy.deepcopy(cached) if include_candles
                              else (None, copy.deepcopy(cached[1])))
                    return (*result, revision) if include_revision else result
            limit = min(self.maximum_bars, maximum_research_bars(context['timeframe']))
            window = max(limit, MIN_BARS)
            for lower_bound in (end - window * seconds, None):
                candles = archive.read(context, start=lower_bound, end=end)
                start = 0
                for index in range(1, len(candles)):
                    if candles[index]['time'] - candles[index-1]['time'] != seconds:
                        start = index
                # Earlier candles cannot affect a complete window or a usable
                # contiguous suffix whose starting gap is already visible.
                if lower_bound is None or len(candles) >= window or (start and len(candles) - start >= MIN_BARS):
                    break
            contiguous = candles[start:]
            # Keep a usable recent segment. If it is too short, retain the gaps
            # so the caller reports missing history instead of implying coverage.
            if len(contiguous) >= MIN_BARS:
                candles = contiguous
            candles = candles[-limit:]
            value = (candles, coverage(candles, context['timeframe']))
            if revision is not None:
                self._snapshot_cache[key] = value
                self._snapshot_cache.move_to_end(key)
                while len(self._snapshot_cache) > 2:
                    self._snapshot_cache.popitem(last=False)
            result = (copy.deepcopy(value) if include_candles
                      else (None, copy.deepcopy(value[1])))
            return (*result, revision) if include_revision else result

    def _verified_training_artifact(self, run_id, now):
        row = self.models._run(run_id)
        if row is None:
            raise ValueError('research_run_unavailable')
        artifact = self.models._read_json(row['artifact_file'], row['artifact_digest'])
        context = json.loads(row['context'])
        if artifact.get('context') != context:
            raise ValueError('artifact_context_mismatch')
        trained = float(artifact.get('trained_as_of') or 0)
        expires = float(artifact.get('expires_at') or 0)
        if (not math.isfinite(trained + expires) or now < trained
                or artifact.get('available') is True and now > expires):
            raise ValueError('artifact_stale')
        if context['timeframe'] in RESEARCH_CONFIRMATION_SOURCES:
            # Separate confirmation histories have revisions independent of
            # the chart archive; a chart-only cache cannot validate this fit.
            return self.models._artifact(row, now)
        revision = self._archive_revision(context)
        key = (row['id'], row['artifact_digest'], row['archive_start'], row['archive_end'],
               row['archive_fingerprint'], revision)
        if revision is None or key not in self._artifact_archive_cache:
            # Preserve the model service's exact range/digest validation on a
            # cache miss. A later archive revision forces the same full check.
            value, verified_context = self.models._artifact(row, now)
            if verified_context != context:
                raise ValueError('artifact_context_mismatch')
            if revision is not None:
                self._artifact_archive_cache[key] = True
                self._artifact_archive_cache.move_to_end(key)
                while len(self._artifact_archive_cache) > 32:
                    self._artifact_archive_cache.popitem(last=False)
            return value, verified_context
        self._artifact_archive_cache.move_to_end(key)
        return artifact, context

    def _existing_job(self, context, fingerprint, cost, *, require_recipe=False):
        # Recover an already-submitted job after a crash between databases.
        with self.models.connection() as con:
            rows = con.execute('SELECT * FROM research_jobs ORDER BY created_at DESC,id DESC').fetchall()
        for row in rows:
            payload = json.loads(row['payload'])
            if (payload.get('context') == context and payload.get('fingerprint') == fingerprint
                    and payload.get('round_trip_cost_bps') == cost
                    and payload.get('direction_ml') is self.direction_replay):
                if (require_recipe and row['status']=='COMPLETED'
                        and not self._has_entry_recipe(self.models.report(row['run_id']))):
                    continue
                return self.models._job(row), int(row['user_id'])
        return None, None

    @staticmethod
    def _has_entry_recipe(report):
        from entry_path_model import MODEL_VERSION as path_version
        from trade_entry_model import MODEL_VERSION as baseline_version
        if (not isinstance(report,dict) or type(report.get('entry_pair_execution_delay_bars')) is not int
                or report['entry_pair_execution_delay_bars']!=1):
            return False
        return all(isinstance(report.get(key),dict) and report[key].get('model_version')==version
            for key,version in (('entry_pair_baseline_artifact',baseline_version),
                                ('entry_path_artifact',path_version)))

    def _recipe_upgrade(self,context,cost,con):
        identity=_hash([context,cost]);recipe=required_entry_recipe_id()
        if con.execute('SELECT 1 FROM learning_recipe_attempts WHERE context_id=? AND recipe_id=?',
                       (identity,recipe)).fetchone():
            return None
        prior=con.execute('SELECT * FROM learning_requests WHERE context_json=? AND cost_bps=? '
                          'ORDER BY created_at DESC,request_key DESC LIMIT 1',
                          (canonical_json(context),cost)).fetchone()
        job=self.models.get_job(prior['actor_id'],prior['job_id']) if prior else None
        if not job or job['status']!='COMPLETED' or not job.get('run_id'):
            return None
        report=self.models.report(job['run_id'])
        # An integrity error or foreign context is not evidence of a code upgrade.
        if (not isinstance(report,dict) or report.get('context')!=context
                or not isinstance(report.get('coverage'),dict) or not isinstance(report.get('artifact'),dict)
                or self._has_entry_recipe(report)):
            return None
        return {'reason':'required_entry_model_recipe_upgrade','required_recipe_id':recipe,
                'previous_job_id':job['id']}

    def _record_recipe_attempt(self,context,cost,job_id,created_at,con):
        con.execute('INSERT OR IGNORE INTO learning_recipe_attempts VALUES(?,?,?,?)',
                    (_hash([context,cost]),required_entry_recipe_id(),job_id,created_at))

    @staticmethod
    def _feedback(value):
        value = value if isinstance(value, dict) else {}
        count = value.get('mature_labels', 0)
        identity = value.get('context_id', '')
        if type(count) is not int or not 0 <= count <= 1_000_000:
            count = 0
        if not isinstance(identity, str) or len(identity) != 64 or any(c not in '0123456789abcdef' for c in identity):
            identity, count = '', 0
        return {'context_id': identity, 'mature_labels': count,
                'direction_drift': bool(identity and count >= 100 and value.get('direction_drift') is True)}

    def _artifact_problem(self, job):
        """Inspect a completed fit without changing its evidence or expiration."""
        if not job or job.get('status') != 'COMPLETED' or not job.get('run_id'):
            return ''
        try:
            self.models._artifact(self.models._run(job['run_id']), self.clock())
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            return _reason(exc, 'research_model_unavailable')
        return ''

    def _next_closed_check(self, context):
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        return (int(self.clock())//seconds+1)*seconds

    def _reuse_status(self, job, fallback_status, reason):
        if self._artifact_problem(job) == 'artifact_stale':
            return {'ok': False, 'status': 'WAITING_NEW_DATA', 'reason': 'artifact_stale'}
        return {'ok': True, 'status': job['status'] if job else fallback_status, 'reason': reason}

    def _refresh_eligibility(self, context, snapshot, cost, feedback, con):
        """A changed hash alone is not a reason to repeat a large failed experiment."""
        previous = con.execute('SELECT * FROM learning_requests WHERE context_json=? AND cost_bps=? '
                               'ORDER BY created_at DESC,request_key DESC LIMIT 1',
                               (canonical_json(context), cost)).fetchone()
        job = self.models.get_job(previous['actor_id'], previous['job_id']) if previous else None
        base = {'eligible': True, 'reason': 'initial_exact_context_research', 'entry_authority': False,
                'new_closed_bars': None, 'minimum_new_closed_bars': MIN_NEW_BARS,
                'minimum_feedback_new_bars': MIN_FEEDBACK_NEW_BARS,
                'minimum_new_mature_labels': MIN_NEW_MATURE_LABELS,
                'current_mature_labels': feedback['mature_labels'], 'new_mature_labels': 0,
                'remaining_new_mature_labels': MIN_NEW_MATURE_LABELS,
                'next_due': self._next_closed_check(context),
                'policy': 'new_evidence_before_repeating_shadow_research'}
        if not job:
            return base
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        old_end = int(job.get('end') or 0)
        end = int(snapshot.get('end_exclusive') or 0)
        old_bars = int(job.get('bars') or 0)
        new_bars = max(0, (end-old_end)//seconds)
        minimum = max(MIN_NEW_BARS, math.ceil(old_bars*.01))
        base.update(previous_job_id=job['id'], new_closed_bars=new_bars,
                    minimum_new_closed_bars=minimum,
                    remaining_new_closed_bars=max(0, minimum-new_bars),
                    remaining_feedback_new_closed_bars=max(0, MIN_FEEDBACK_NEW_BARS-new_bars))
        stored = con.execute('SELECT * FROM learning_refresh_evidence WHERE request_key=?',
                             (previous['request_key'],)).fetchone()
        if stored and feedback['context_id'] and stored['context_id'] == feedback['context_id']:
            base['new_mature_labels'] = max(0, feedback['mature_labels']-stored['mature_labels'])
            base['remaining_new_mature_labels'] = max(0, MIN_NEW_MATURE_LABELS-base['new_mature_labels'])
        upgrade=self._recipe_upgrade(context,cost,con)
        if upgrade:
            return {**base,**upgrade}
        problem = self._artifact_problem(job)
        if snapshot['fingerprint'] == job.get('fingerprint'):
            return {**base, 'eligible': False,
                    'reason': 'artifact_stale' if problem == 'artifact_stale' else 'dataset_already_requested'}
        if job['status'] in ('QUEUED', 'RUNNING'):
            return {**base, 'eligible': False, 'reason': 'research_training_in_progress'}
        if end == old_end and snapshot['bars'] == old_bars:
            return {**base, 'reason': 'archive_correction_requires_research'}
        if snapshot['bars'] >= old_bars+max(MIN_BARS, math.ceil(old_bars*.25)):
            return {**base, 'reason': 'declared_history_expansion'}
        if new_bars >= minimum:
            return {**base, 'reason': 'sufficient_new_closed_bars'}
        if new_bars >= MIN_FEEDBACK_NEW_BARS:
            if base['new_mature_labels'] >= MIN_NEW_MATURE_LABELS:
                return {**base, 'reason': 'new_mature_forecast_evidence'}
            if feedback['context_id'] and feedback['direction_drift']:
                return {**base, 'reason': 'mature_forecast_drift_review'}
            if problem == 'artifact_stale':
                return {**base, 'reason': 'stale_artifact_with_new_bars'}
        return {**base, 'eligible': False, 'reason': 'new_evidence_threshold_not_met',
                'remaining_new_closed_bars': max(0, minimum-new_bars)}

    def refresh_eligibility(self, symbol, frame, context, *, round_trip_cost_bps=None, refresh_feedback=None):
        """Read-only eligibility; no training or paid AI is dispatched."""
        try:
            cohort, cost = self._training_context(symbol, frame, context, round_trip_cost_bps)
            _, snapshot = self._snapshot(cohort, include_candles=False)
            with self.connection() as con:
                result = self._refresh_eligibility(cohort, snapshot, cost, self._feedback(refresh_feedback), con)
            return {**result, 'dataset': snapshot, 'context': cohort}
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            return {'eligible': False, 'reason': _reason(exc), 'entry_authority': False}

    def ensure_training(self, actor, symbol, frame, context, *, authoritative=False,
                        round_trip_cost_bps=None, refresh_feedback=None):
        """Idempotently queue at most one new exact-source research job/market/UTC day."""
        base = {'schema_version': SCHEMA_VERSION, 'mode': 'shadow', 'entry_authority': False,
                'automatic_promotion': False, 'profitability_verified': False}
        if authoritative is not True:
            return {**base, 'ok': False, 'status': 'BLOCKED', 'reason': 'authoritative_context_required'}
        try:
            actor = _owner(actor)
            cohort, cost = self._training_context(symbol, frame, context, round_trip_cost_bps)
            candles, snapshot = self._snapshot(cohort)
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            return {**base, 'ok': False, 'status': 'BLOCKED', 'reason': _reason(exc)}
        fingerprint = snapshot['fingerprint']
        if len(candles) < MIN_BARS:
            references = self.reference_datasets(symbol, frame)
            mismatch = any(item['context'] != source_context(cohort) and item['bars'] >= MIN_BARS for item in references)
            reason = 'exact_source_history_insufficient' if mismatch else 'insufficient_archived_bars'
            self._audit('training_blocked', cohort, fingerprint, {'reason': reason, 'bars': len(candles)})
            return {**base, 'ok': False, 'status': 'WAITING_DATA', 'reason': reason,
                    'context': cohort, 'dataset': snapshot, 'reference_datasets': references,
                    'minimum_bars': MIN_BARS}
        if snapshot['gap_count']:
            self._audit('training_blocked', cohort, fingerprint, {'reason': 'archive_has_gaps', 'gap_count': snapshot['gap_count']})
            return {**base, 'ok': False, 'status': 'WAITING_DATA', 'reason': 'archive_has_gaps',
                    'context': cohort, 'dataset': snapshot}
        key = _hash({'context': cohort, 'fingerprint': fingerprint, 'cost': cost,
                     'direction_ml': self.direction_replay, 'maximum_bars': self.maximum_bars,
                     'required_entry_recipe':required_entry_recipe_id()})
        market = _hash([cohort['symbol'], cohort['timeframe']])
        now = self.clock()
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            refresh = self._refresh_eligibility(cohort, snapshot, cost, self._feedback(refresh_feedback), con)
            stored = con.execute('SELECT * FROM learning_requests WHERE request_key=?', (key,)).fetchone()
            if stored:
                job = self.models.get_job(stored['actor_id'], stored['job_id'])
                state = self._reuse_status(job, stored['status'], (job or {}).get('reason') or 'dataset_already_requested')
                return {**base, **state, 'refresh_eligibility': refresh, 'next_due': refresh['next_due'],
                        'reused': True, 'context': cohort, 'dataset': snapshot, 'job': job}
            job, owner = self._existing_job(cohort, fingerprint, cost,require_recipe=True)
            if job:
                con.execute('INSERT INTO learning_requests VALUES(?,?,?,?,?,?,?,?,?,?)',
                            (key, market, canonical_json(cohort), fingerprint, cost, owner,
                             job['id'], job['status'], job['created_at'], 'existing_job_recovered'))
                self._record_recipe_attempt(cohort,cost,job['id'],job['created_at'],con)
                self._audit('training_reused', cohort, fingerprint, {'job_id': job['id']}, con)
                return {**base, **self._reuse_status(job, job['status'], 'existing_job_recovered'),
                        'refresh_eligibility': refresh, 'next_due': refresh['next_due'],
                        'reused': True, 'context': cohort, 'dataset': snapshot, 'job': job}
            if not refresh['eligible']:
                self._audit('training_waiting_evidence', cohort, fingerprint,
                            {'reason': refresh['reason'], 'new_closed_bars': refresh.get('new_closed_bars')}, con)
                return {**base, 'ok': False, 'status': 'WAITING_EVIDENCE', 'reason': refresh['reason'],
                        'refresh_eligibility': refresh, 'next_due': refresh['next_due'],
                        'context': cohort, 'dataset': snapshot}
            day_start = int(now)//DAY_SECONDS*DAY_SECONDS
            limited = con.execute('SELECT job_id FROM learning_requests WHERE market_key=? AND created_at>=? LIMIT 1',
                                  (market, day_start)).fetchone()
            if limited:
                self._audit('training_deferred', cohort, fingerprint, {'reason': 'daily_training_quota'}, con)
                return {**base, 'ok': False, 'status': 'DEFERRED', 'reason': 'daily_training_quota',
                        'retry_after': day_start+DAY_SECONDS, 'next_due': day_start+DAY_SECONDS,
                        'refresh_eligibility': refresh, 'context': cohort, 'dataset': snapshot}
            # This creates a numeric-data job, never runs arbitrary code in a request.
            job, code = self.models.submit(actor, {'context': cohort, 'round_trip_cost_bps': cost,
                'direction_ml': self.direction_replay, 'max_bars': min(self.maximum_bars,maximum_research_bars(cohort['timeframe'])),
                'start': candles[0]['time'], 'end': snapshot['end_exclusive']})
            if code != 202:
                reason = job.get('reason') or 'research_queue_unavailable'
                self._audit('training_deferred', cohort, fingerprint, {'reason': reason}, con)
                return {**base, 'ok': False, 'status': 'DEFERRED', 'reason': reason, 'context': cohort}
            con.execute('INSERT INTO learning_requests VALUES(?,?,?,?,?,?,?,?,?,?)',
                        (key, market, canonical_json(cohort), fingerprint, cost, actor,
                         job['id'], job['status'], now, 'queued_shadow_research'))
            self._record_recipe_attempt(cohort,cost,job['id'],now,con)
            feedback = self._feedback(refresh_feedback)
            con.execute('INSERT INTO learning_refresh_evidence VALUES(?,?,?,?)',
                        (key, feedback['context_id'], feedback['mature_labels'], now))
            self._audit('training_queued', cohort, fingerprint, {'job_id': job['id'], 'bars': len(candles),
                        'cost_bps': cost, 'mode': 'shadow','required_entry_recipe_id':required_entry_recipe_id(),
                        'refresh_reason':refresh['reason']}, con)
        return {**base, 'ok': True, 'status': job['status'], 'reason': 'queued_shadow_research',
                'reused': False, 'context': cohort, 'dataset': snapshot, 'job': job,
                'refresh_eligibility': refresh, 'next_due': refresh['next_due']}

    def training_status(self, symbol, frame, context, *, round_trip_cost_bps=None,
                        include_references=True, _include_archive_revision=False):
        """Read-only public evidence; never triggers training or source substitution."""
        base = {'mode': 'shadow', 'entry_authority': False, 'automatic_promotion': False,
                'profitability_verified': False}
        try:
            cohort, cost = self._training_context(symbol, frame, context, round_trip_cost_bps)
            if _include_archive_revision:
                _, snapshot, archive_revision = self._snapshot(
                    cohort, include_candles=False, include_revision=True)
            else:
                _, snapshot = self._snapshot(cohort, include_candles=False)
                archive_revision = None
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            result = {**base, 'available': False, 'reason': _reason(exc)}
            return (result, None) if _include_archive_revision else result
        runs, jobs = self._training_status_records(cohort, cost)
        latest = runs[0] if runs else None
        if latest:
            # A report can still exist after its historic inputs were corrected.
            # Expose the same integrity/staleness state as the actual scorer.
            try:
                self._verified_training_artifact(latest['id'], self.clock())
            except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
                latest = {**latest, 'available': False, 'approved': False,
                          'reason': _reason(exc, 'research_model_unavailable')}
        evidence = self.baseline_comparison(self.models.report(latest['id'])) if latest else None
        if jobs:
            reason = 'research_training_in_progress'
        elif latest:
            reason = ('artifact_stale' if latest.get('expires_at') is not None
                      and self.clock() > float(latest['expires_at']) else latest.get('reason') or 'research_complete')
        else:
            reason = 'insufficient_archived_bars' if snapshot['bars'] < MIN_BARS else 'research_training_not_requested'
        stale = reason == 'artifact_stale'
        status = ('RUNNING' if any(job['status'] == 'RUNNING' for job in jobs) else
                  'QUEUED' if jobs else 'WAITING_NEW_DATA' if stale else
                  'COMPLETED' if latest else 'WAITING_DATA' if snapshot['bars'] < MIN_BARS else 'NOT_REQUESTED')
        result = {**base, 'available': bool(latest and latest.get('available') and not stale),
                'research_approved': bool(latest and latest.get('approved') and not stale),
                'status': status, 'reason': reason, 'next_due': self._next_closed_check(cohort),
                'context': cohort, 'dataset': snapshot, 'latest_run': latest,
                'jobs': jobs, 'comparison': evidence}
        if include_references:
            result['reference_datasets'] = self.reference_datasets(symbol, frame)
        return (result, archive_revision) if _include_archive_revision else result

    def training_status_with_archive_revision(self, symbol, frame, context, *,
                                               round_trip_cost_bps=None,
                                               include_references=True):
        """Internal status variant for reusing only a revision-matched archive summary."""
        return self.training_status(symbol, frame, context,
            round_trip_cost_bps=round_trip_cost_bps,
            include_references=include_references,
            _include_archive_revision=True)

    def _training_status_records(self, cohort, cost):
        """Read status records directly without constructing full model summaries."""
        with self.models.connection() as con:
            con.execute('PRAGMA query_only=ON')
            run_rows = con.execute('SELECT * FROM research_runs ORDER BY created_at DESC,id DESC LIMIT 100').fetchall()
            job_rows = con.execute("SELECT * FROM research_jobs WHERE status IN ('QUEUED','RUNNING') ORDER BY created_at,id").fetchall()
        runs = []
        for row in run_rows:
            saved_context = json.loads(row['context'])
            if saved_context != cohort:
                continue
            item = {'id': row['id'], 'context': saved_context, 'created_at': row['created_at'],
                    'round_trip_cost_bps': row['round_trip_cost_bps'], 'start': row['archive_start'],
                    'end': row['archive_end'], 'fingerprint': row['archive_fingerprint']}
            try:
                artifact = self.models._read_json(row['artifact_file'], row['artifact_digest'])
                item.update(available=bool(artifact.get('available')), approved=bool(artifact.get('approved')),
                            reason=artifact.get('reason'), model_version=artifact.get('model_version'),
                            expires_at=artifact.get('expires_at'))
            except (OSError, ValueError, TypeError):
                item.update(available=False, approved=False, reason='artifact_integrity_unavailable')
            runs.append(item)
        jobs = []
        for row in job_rows:
            payload = json.loads(row['payload'])
            if payload.get('context') == cohort:
                jobs.append(self.models._job(row))
        return ([item for item in runs if item['round_trip_cost_bps'] == cost],
                [item for item in jobs if item['round_trip_cost_bps'] == cost])

    @staticmethod
    def baseline_comparison(report):
        """Extract cost/purge/baseline evidence without treating it as realized profit."""
        if not isinstance(report, dict):
            return {'available': False, 'reason': 'research_report_unavailable', 'entry_authority': False}
        artifact = report.get('artifact') or {}
        evidence = artifact.get('evidence') or {}
        benchmark = report.get('benchmark') or {}
        partitions = evidence.get('partitions') or {}
        lifecycle=report.get('lifecycle_backtest')
        if isinstance(lifecycle,dict):
            lifecycle={**lifecycle,'arms':{name:{key:value for key,value in arm.items() if key!='selected_trades'}
                for name,arm in (lifecycle.get('arms') or {}).items()}}
        return {'available': bool(report.get('coverage')), 'context': report.get('context'),
                'dataset_fingerprint': (report.get('coverage') or {}).get('fingerprint'),
                'bars': (report.get('coverage') or {}).get('bars'),
                'costs': report.get('costs'), 'candidate_count': report.get('candidate_count'),
                'eligible_labels': report.get('eligible_labels'), 'partitions': partitions,
                'label_end_purge': {name: item.get('purged_label_overlap', 0)
                                    for name, item in partitions.items()},
                'audit': evidence.get('audit'), 'approval': evidence.get('approval'),
                'model_reason': artifact.get('reason'), 'baselines': evidence.get('baselines'),
                'benchmark': benchmark,'direction_replay':report.get('direction_replay'),
                'holding_policy':report.get('holding_policy'),'lifecycle_backtest':lifecycle,
                'entry_path_comparison':__import__('entry_model_comparison').compact_comparison(report.get('entry_path_comparison')),
                'same_candidate_pool': benchmark.get('same_candidate_pool') is True,
                'full_live_policy_replayed': benchmark.get('full_live_policy_replayed') is True,
                'entry_authority': False, 'paper_only': True, 'profitability_verified': False,
                'disclaimer': report.get('disclaimer')}

    def ensure_forward(self, actor, context, *, authorized_upgrade=False, trusted=False):
        """Reuse ACTIVE; only a context-change pause may create a new cohort.

        A manual STOP or any other pause always wins. Existing cohorts and
        their decisions/trades are untouched. Pending/open trades must settle.
        """
        base = {'paper_only': True, 'entry_authority': False, 'profitability_verified': False}
        if self.prospective is None:
            return {**base, 'ok': False, 'reason': 'forward_service_unavailable'}
        if trusted is not True:
            return {**base, 'ok': False, 'reason': 'trusted_forward_context_required'}
        try:
            actor = _owner(actor)
            cohort = prospective_context(context)
            # Stronger source validation than the existing Forward string fields.
            source = source_context(cohort)
            if any(cohort[key] != source[key] for key in source):
                raise ValueError('context_not_canonical')
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            return {**base, 'ok': False, 'reason': _reason(exc)}
        # The durable transaction serializes automatic lifecycle calls, including
        # separate processes. Prospective.start also has its own ACTIVE uniqueness.
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            reports = [item for item in self.prospective.summary(now=self.clock())['cohorts']
                       if item['context']['symbol'] == cohort['symbol']
                       and item['context']['timeframe'] == cohort['timeframe']]
            active = next((item for item in reports if item['status'] == 'ACTIVE'), None)
            if active:
                if active['context'] == cohort and active['user_id'] == actor:
                    return {**base, 'ok': True, 'reused': True, 'reason': 'forward_already_active',
                            'cohort': _public_cohort(active)}
                return {**base, 'ok': False, 'reason': 'forward_active_context_differs'}
            latest = reports[0] if reports else None
            if latest and latest['status'] == 'STOPPED':
                return {**base, 'ok': False, 'reason': 'forward_manually_stopped'}
            if latest and (latest['status'] != 'PAUSED' or latest['pause_reason'] != 'prospective_context_changed'):
                return {**base, 'ok': False, 'reason': 'forward_pause_requires_manual_review'}
            if latest and latest['user_id'] != actor:
                return {**base, 'ok': False, 'reason': 'forward_owner_differs'}
            if authorized_upgrade is not True:
                return {**base, 'ok': False, 'reason': 'forward_upgrade_authorization_required'}
            if any(item['trades'].get('pending', 0) or item['trades'].get('open', 0) for item in reports):
                return {**base, 'ok': False, 'reason': 'forward_pending_trades'}
            try:
                new = self.prospective.start_replacement(cohort, actor,
                    previous_cohort_id=latest['id'] if latest else None, now=self.clock())
            except (ValueError, TypeError, sqlite3.Error) as exc:
                return {**base, 'ok': False, 'reason': _reason(exc, 'forward_start_unavailable')}
            restored = bool(latest and latest['context'] == cohort)
            self._audit('forward_started', cohort, '', {'cohort_id': new['id'],
                        'previous_cohort_id': latest['id'] if latest else None,
                        'restored_context': restored,
                        'scheduled_start': new['scheduled_start'], 'paper_only': True}, con)
        return {**base, 'ok': True, 'reused': False,
                'reason': 'forward_restored_context_started' if restored else 'forward_new_context_started',
                'cohort': _public_cohort(new), 'previous_cohort_id': latest['id'] if latest else None}

    def public_summary(self, *, limit=40):
        limit = max(1, min(100, int(limit)))
        with self.connection() as con:
            events = con.execute('SELECT kind,context_id,dataset_fingerprint,payload_json,created_at '
                                 'FROM learning_events ORDER BY created_at DESC,event_key DESC LIMIT ?', (limit,)).fetchall()
        return {'schema_version': SCHEMA_VERSION, 'mode_default': 'shadow',
                'entry_authority': False, 'automatic_promotion': False, 'profitability_verified': False,
                'limits': {'maximum_bars': self.maximum_bars, 'minimum_bars': MIN_BARS,
                           'new_training_per_market_per_utc_day': 1,
                           'minimum_new_bars': MIN_NEW_BARS,
                           'minimum_prior_dataset_new_fraction': .01,
                           'minimum_feedback_new_bars': MIN_FEEDBACK_NEW_BARS,
                           'minimum_new_mature_labels': MIN_NEW_MATURE_LABELS,
                           'required_entry_recipe_id':required_entry_recipe_id(),
                           'required_recipe_attempts_per_context':1},
                'events': [{**{key: item[key] for key in item.keys() if key != 'payload_json'},
                            'payload': json.loads(item['payload_json'])} for item in events]}
