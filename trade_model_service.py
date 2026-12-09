"""Durable, explicit local research jobs; never a market feed or order service.

The archive, job database and numeric JSON artifacts are separate from arash_ai.db.
One OS-locked worker runs bounded jobs. Models observe by default; promotion is
explicit and retains the exact symbol/frame/provider/source/policy cohort.
"""
from contextlib import contextmanager
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
import uuid

from timeframes import TIMEFRAME_SECONDS, normalize_timeframe
from trade_archive import TradeArchive, canonical_json, data_fingerprint, source_context, validate_closed_bars
from trade_research import RESEARCH_CONFIRMATION_SOURCES, confirmation_input_rows, research_context

MAX_BARS = 64000
STANDARD_MAX_BARS = 40000
MIN_BARS = 260
MAX_JOBS = 4
REPORT_KEYS = {'schema_version', 'research_version', 'context', 'coverage', 'costs', 'diagnostics',
               'candidate_count', 'eligible_labels', 'excluded_labels', 'higher_timeframes',
               'direction_replay', 'artifact', 'benchmark', 'economic_evaluation', 'outcome_challenger', 'holding_policy', 'lifecycle_backtest',
               'entry_path_artifact', 'entry_pair_baseline_artifact', 'entry_pair_execution_delay_bars',
               'entry_path_comparison', 'disclaimer'}
TERMINAL = {'COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'}


def maximum_research_bars(timeframe):
    """Bound the 1m HTF burn-in separately; all other frames retain 40k."""
    return MAX_BARS if normalize_timeframe(timeframe) == '1' else STANDARD_MAX_BARS


def research_history_targets(timeframe):
    """Outcome-blind collection targets sized for the selected candle duration."""
    from signal_engine import confirmation_history_requirement
    from timeframes import confirmation_frames
    frame = normalize_timeframe(timeframe)
    seconds = TIMEFRAME_SECONDS[frame]
    highest = max(TIMEFRAME_SECONDS[value] for value in confirmation_frames(frame))
    warmup = confirmation_history_requirement(frame) * math.ceil(highest / seconds)
    maximum = maximum_research_bars(frame)
    if seconds <= 1800:
        needed = max(12000, 2 * warmup)
        return tuple(n for n in (12000, 24000, 40000, 64000) if needed <= n <= maximum) or (maximum,)

    # Reserve at least 180 calendar days of candle capacity and leave a matching
    # sample after higher-frame warmup. The separate outcome-evidence gates
    # still decide whether the collected history can support a model.
    initial = max(math.ceil(180 * 86400 / seconds), 2 * warmup)
    return tuple(min(initial * multiplier, maximum) for multiplier in (1, 2, 3, 4))


def minimum_research_history(timeframe):
    return research_history_targets(timeframe)[0]


def _identity(context):
    return hashlib.sha256(canonical_json(context).encode()).hexdigest()


def _public(value):
    if isinstance(value, dict):
        return {key: _public(item) for key, item in value.items()
                if not any(part in str(key).lower() for part in
                           ('user_id', 'account', 'credential', 'password', 'api_key', 'secret', 'token'))}
    if isinstance(value, list):
        return [_public(item) for item in value]
    return value


def _error(reason):
    return {'ok': False, 'reason': reason}


def _reason(error, fallback):
    text = str(error)
    return text if isinstance(error, ValueError) and re.fullmatch(r'[a-z][a-z0-9_]{0,119}', text) else fallback


class TradeModelService:
    def __init__(self, data_dir, *, clock=None, research_runner=None, feature_builder=None,
                 scorer=None, market_data_config=None):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / 'trade_research.db'
        self.archive = TradeArchive(self.data_dir / 'trade_history_archive.db')
        self.artifact_dir = self.data_dir / 'trade_research_artifacts'
        self.artifact_dir.mkdir(parents=True, exist_ok=True)
        self.clock = clock or time.time
        self.runner = research_runner
        self.feature_builder = feature_builder
        self.scorer = scorer
        self.market_data_config = market_data_config
        self._run_lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._lock_file = None
        with self.connection() as con:
            con.executescript('''
                CREATE TABLE IF NOT EXISTS research_jobs(
                    id TEXT PRIMARY KEY,user_id INTEGER NOT NULL,payload TEXT NOT NULL,
                    status TEXT NOT NULL,progress INTEGER NOT NULL DEFAULT 0,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,error TEXT NOT NULL DEFAULT '',run_id TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS research_runs(
                    id TEXT PRIMARY KEY,user_id INTEGER NOT NULL,job_id TEXT UNIQUE NOT NULL,
                    context TEXT NOT NULL,round_trip_cost_bps REAL NOT NULL,
                    archive_start INTEGER NOT NULL,archive_end INTEGER NOT NULL,
                    archive_fingerprint TEXT NOT NULL,report_file TEXT NOT NULL,report_digest TEXT NOT NULL,
                    artifact_file TEXT NOT NULL,artifact_digest TEXT NOT NULL,created_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS active_trade_models(
                    context_id TEXT PRIMARY KEY,context TEXT NOT NULL,run_id TEXT NOT NULL,
                    updated_by INTEGER NOT NULL,updated_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS model_activation_events(
                    id INTEGER PRIMARY KEY,context_id TEXT NOT NULL,run_id TEXT NOT NULL,
                    action TEXT NOT NULL,user_id INTEGER NOT NULL,created_at REAL NOT NULL);
            ''')
        if self._acquire_worker_lock():
            with self.connection() as con:
                con.execute("UPDATE research_jobs SET status='INTERRUPTED',error='worker_restart',updated_at=? "
                            "WHERE status='RUNNING'", (self.clock(),))

    @contextmanager
    def connection(self):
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

    def _acquire_worker_lock(self):
        if self._lock_file is not None:
            return True
        handle = (self.data_dir / 'trade_research.worker.lock').open('a+b')
        if handle.seek(0, 2) == 0:
            handle.write(b'0'); handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, IOError):
            handle.close()
            return False
        self._lock_file = handle
        return True

    def _release_worker_lock(self):
        handle, self._lock_file = self._lock_file, None
        if handle is not None:
            try:
                handle.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            finally:
                handle.close()

    def close(self):
        self._stop.set(); self._wake.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
            if self._thread.is_alive():
                return False
        if self._run_lock.locked():
            return False
        self._release_worker_lock()
        return True

    def collect(self, context, candles, now=None):
        return self.archive.append(source_context(context), candles,
                                   now=self.clock() if now is None else now)

    @staticmethod
    def _job(row):
        if row is None:
            return None
        payload = json.loads(row['payload'])
        return {'id': row['id'], 'status': row['status'], 'progress': row['progress'],
                'created_at': row['created_at'], 'updated_at': row['updated_at'],
                'reason': row['error'], 'run_id': row['run_id'] or None,
                'cancel_requested': bool(row['cancel_requested']), **payload}

    def get_job(self, user_id, job_id):
        with self.connection() as con:
            return self._job(con.execute('SELECT * FROM research_jobs WHERE id=? AND user_id=?',
                                        (str(job_id), int(user_id))).fetchone())

    def _confirmation_manifest(self, context, start, end):
        from market_feeds import history_source_id
        from signal_engine import confirmation_history_requirement

        config = self.market_data_config()
        symbol, frame, provider = (context[key] for key in ('symbol', 'timeframe', 'provider'))
        if history_source_id(symbol, frame, provider, config) != context['source_id']:
            raise ValueError('research_confirmation_source_mismatch')
        manifests = {}
        required = confirmation_history_requirement(frame)
        cache = {}
        for target, choices in RESEARCH_CONFIRMATION_SOURCES[frame].items():
            duration = TIMEFRAME_SECONDS[target]
            first = max(1, start // duration * duration - required * duration)
            last_close = end // duration * duration
            ideal = (last_close - first) // duration
            best = None
            for archive_frame in choices:
                seconds = TIMEFRAME_SECONDS[archive_frame]
                source = {**source_context(context), 'timeframe': archive_frame,
                          'source_id': history_source_id(symbol, archive_frame, provider, config)}
                until = end - seconds + 1
                if until <= first:
                    continue
                key = (archive_frame, first, until)
                if key not in cache:
                    cache[key] = self.archive.read(source, start=first, end=until)
                rows = cache[key]
                confirmed = confirmation_input_rows(context, target, source, rows, as_of=end)
                if (len(confirmed) < required
                        or end-(confirmed[-1]['time']+duration) >= duration):
                    continue
                length = usable = 0
                prior = None
                for bar in confirmed:
                    length = length+1 if prior is not None and bar['time']-prior == duration else 1
                    prior = bar['time']
                    if length >= required:
                        usable += 1
                if not usable:
                    continue
                rank = (usable, len(confirmed))
                if best is None or rank > best[0]:
                    best = (rank, source, until, rows)
                if len(confirmed) >= ideal and usable == len(confirmed)-required+1:
                    break
            if best is None:
                raise ValueError('research_native_confirmation_history_required')
            _, source, until, rows = best
            manifests[target] = {'context': source, 'start': first, 'end': until,
                                 'fingerprint': data_fingerprint(rows)}
        return manifests

    def _load_confirmation_manifest(self, context, manifest, *, changed):
        frames = RESEARCH_CONFIRMATION_SOURCES.get(context['timeframe'])
        if not frames:
            return {}
        if not isinstance(manifest, dict) or set(manifest) != set(frames):
            raise ValueError('research_native_confirmation_history_required')
        inputs = {}
        for target, source in manifest.items():
            candles = self.archive.read(source['context'], start=source['start'], end=source['end'])
            if data_fingerprint(candles) != source['fingerprint']:
                raise ValueError(changed)
            inputs[target] = (source['context'], candles)
        return inputs

    def _payload(self, payload):
        if not isinstance(payload, dict):
            raise ValueError('invalid_research_payload')
        context = research_context(payload.get('context'))
        # Reject noncanonical spellings rather than silently matching a different cohort.
        if any(payload['context'].get(key) != value for key, value in context.items()):
            raise ValueError('context_not_canonical')
        separate_confirmations = context['timeframe'] in RESEARCH_CONFIRMATION_SOURCES
        if separate_confirmations and self.market_data_config is None:
            raise ValueError('research_native_confirmation_history_required')
        cost = payload.get('round_trip_cost_bps')
        if isinstance(cost, bool) or cost is None:
            raise ValueError('explicit_research_cost_required')
        cost = float(cost)
        if not math.isfinite(cost) or not 0 <= cost <= 600:
            raise ValueError('invalid_research_cost')
        direction = payload.get('direction_ml', False)
        if type(direction) is not bool:
            raise ValueError('invalid_direction_replay_flag')
        maximum = maximum_research_bars(context['timeframe'])
        limit = payload.get('max_bars', maximum)
        if type(limit) is not int or not MIN_BARS <= limit <= maximum:
            raise ValueError('invalid_research_bar_limit')
        bounds = {}
        for key in ('start', 'end'):
            value = payload.get(key)
            if value is not None:
                if isinstance(value, bool) or float(value) != int(value) or int(value) <= 0:
                    raise ValueError('invalid_research_range')
                bounds[key] = int(value)
        rows = self.archive.read(context, **bounds)
        rows = rows[-limit:]
        if len(rows) < MIN_BARS:
            raise ValueError('insufficient_archived_bars')
        end = rows[-1]['time'] + TIMEFRAME_SECONDS[context['timeframe']]
        if end > self.clock():
            raise ValueError('archive_not_closed_at_submission')
        result = {'context': context, 'round_trip_cost_bps': cost, 'direction_ml': direction,
                  'start': rows[0]['time'], 'end': end, 'bars': len(rows),
                  'fingerprint': data_fingerprint(rows)}
        if separate_confirmations:
            result['confirmation_manifest'] = self._confirmation_manifest(context, result['start'], end)
        return result

    def submit(self, user_id, payload):
        try:
            owner = int(user_id)
            if owner <= 0:
                raise ValueError('invalid_research_owner')
            payload = self._payload(payload)
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            return _error(_reason(exc, 'invalid_research_payload')), 400
        identifier, now = uuid.uuid4().hex, self.clock()
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            count = con.execute("SELECT COUNT(*) FROM research_jobs WHERE status IN ('QUEUED','RUNNING')").fetchone()[0]
            if count >= MAX_JOBS:
                return _error('research_queue_full'), 429
            con.execute('INSERT INTO research_jobs(id,user_id,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?)',
                        (identifier, owner, canonical_json(payload), 'QUEUED', now, now))
        self._wake.set()
        return self.get_job(owner, identifier), 202

    def cancel_job(self, user_id, job_id):
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT * FROM research_jobs WHERE id=? AND user_id=?',
                              (str(job_id), int(user_id))).fetchone()
            if row is None:
                return _error('research_job_not_found'), 404
            if row['status'] in TERMINAL:
                return self._job(row), 200
            state = 'CANCELLED' if row['status'] == 'QUEUED' else row['status']
            con.execute('UPDATE research_jobs SET cancel_requested=1,status=?,updated_at=? WHERE id=?',
                        (state, self.clock(), row['id']))
        self._wake.set()
        return self.get_job(user_id, job_id), 200

    def start(self):
        with self._start_lock:
            if self._thread and self._thread.is_alive():
                return True
            if self._stop.is_set() or not self._acquire_worker_lock():
                return False
            self._thread = threading.Thread(target=self._worker, name='trade-research-local', daemon=True)
            self._thread.start()
            return True

    def _worker(self):
        try:
            while not self._stop.is_set():
                if not self.run_once():
                    self._wake.wait(1); self._wake.clear()
        finally:
            self._release_worker_lock()

    def _cancelled(self, identifier):
        if self._stop.is_set():
            return True
        with self.connection() as con:
            row = con.execute('SELECT status,cancel_requested FROM research_jobs WHERE id=?', (identifier,)).fetchone()
        return not row or row['status'] != 'RUNNING' or bool(row['cancel_requested'])

    def _progress(self, identifier, percent):
        with self.connection() as con:
            con.execute("UPDATE research_jobs SET progress=?,updated_at=? WHERE id=? AND status='RUNNING'",
                        (max(0, min(99, int(percent))), self.clock(), identifier))

    def _atomic_json(self, name, value):
        payload = canonical_json(value).encode('utf-8')
        if len(payload) > 64 * 1024 * 1024:
            raise ValueError('research_report_too_large')
        temporary = self.artifact_dir / (name + '.' + uuid.uuid4().hex + '.tmp')
        destination = self.artifact_dir / name
        try:
            with temporary.open('xb') as handle:
                handle.write(payload); handle.flush(); os.fsync(handle.fileno())
            os.replace(temporary, destination)
        finally:
            if temporary.exists():
                temporary.unlink()
        return hashlib.sha256(payload).hexdigest()

    def run_once(self):
        if self._stop.is_set() or self._lock_file is None or not self._run_lock.acquire(blocking=False):
            return False
        row = None
        names = []
        try:
            with self.connection() as con:
                con.execute('BEGIN IMMEDIATE')
                if con.execute("SELECT 1 FROM research_jobs WHERE status='RUNNING' LIMIT 1").fetchone():
                    return False
                row = con.execute("SELECT * FROM research_jobs WHERE status='QUEUED' ORDER BY created_at,id LIMIT 1").fetchone()
                if row is None:
                    return False
                con.execute("UPDATE research_jobs SET status='RUNNING',updated_at=? WHERE id=?", (self.clock(), row['id']))
            payload = json.loads(row['payload'])
            candles = self.archive.read(payload['context'], start=payload['start'], end=payload['end'])
            if data_fingerprint(candles) != payload['fingerprint']:
                raise ValueError('archive_changed_before_training')
            if self._cancelled(row['id']):
                raise ValueError('research_cancelled')
            if self.runner is None:
                from trade_research import run_trade_research
                runner = run_trade_research
            else:
                runner = self.runner
            confirmations = self._load_confirmation_manifest(payload['context'],
                payload.get('confirmation_manifest'), changed='confirmation_archive_changed_before_training')
            inputs = {'confirmation_inputs': confirmations} if confirmations else {}
            result = runner(candles, context=payload['context'], round_trip_cost_bps=payload['round_trip_cost_bps'],
                as_of=int(self.clock()), direction_ml=payload['direction_ml'],
                progress=lambda value: self._progress(row['id'], value),
                cancelled=lambda: self._cancelled(row['id']), **inputs)
            if confirmations:
                sources = (result.get('higher_timeframes') or {}).get('sources', [])
                bound = {item['frame']: (item['context'], item['coverage']['fingerprint']) for item in sources}
                expected = {frame: (value['context'], value['fingerprint'])
                            for frame, value in payload['confirmation_manifest'].items()}
                if bound != expected:
                    raise ValueError('research_result_confirmation_mismatch')
            if not isinstance(result, dict) or result.get('context') != payload['context']:
                raise ValueError('research_result_context_mismatch')
            if ((result.get('coverage') or {}).get('fingerprint') != payload['fingerprint']
                    or (result.get('costs') or {}).get('round_trip_cost_bps') != payload['round_trip_cost_bps']):
                raise ValueError('research_result_dataset_mismatch')
            result = _public({key: value for key, value in result.items() if key in REPORT_KEYS})
            artifact = result.get('artifact')
            if not isinstance(artifact, dict) or artifact.get('context') != payload['context']:
                raise ValueError('research_artifact_context_mismatch')
            if self._cancelled(row['id']):
                raise ValueError('research_cancelled')
            run_id = uuid.uuid4().hex
            names = [run_id + '.report.json', run_id + '.artifact.json']
            report_digest = self._atomic_json(names[0], result)
            artifact_digest = self._atomic_json(names[1], artifact)
            with self.connection() as con:
                con.execute('BEGIN IMMEDIATE')
                current = con.execute('SELECT status,cancel_requested FROM research_jobs WHERE id=?', (row['id'],)).fetchone()
                if current['status'] != 'RUNNING' or current['cancel_requested'] or self._stop.is_set():
                    raise ValueError('research_cancelled')
                con.execute('INSERT INTO research_runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (run_id, row['user_id'], row['id'], canonical_json(payload['context']), payload['round_trip_cost_bps'],
                     payload['start'], payload['end'], payload['fingerprint'], names[0], report_digest,
                     names[1], artifact_digest, self.clock()))
                con.execute("UPDATE research_jobs SET status='COMPLETED',progress=100,run_id=?,updated_at=? WHERE id=?",
                            (run_id, self.clock(), row['id']))
            names = []
            return True
        except Exception as exc:
            if row is not None:
                cancelled = self._cancelled(row['id']) or str(exc) == 'research_cancelled'
                reason = 'research_cancelled' if cancelled else _reason(exc, 'research_job_failed')
                with self.connection() as con:
                    con.execute("UPDATE research_jobs SET status=?,error=?,updated_at=? WHERE id=? AND status='RUNNING'",
                        ('CANCELLED' if cancelled else 'FAILED', reason[:120], self.clock(), row['id']))
            return row is not None
        finally:
            for name in names:
                path = self.artifact_dir / name
                if path.exists():
                    path.unlink()
            self._run_lock.release()

    def _read_json(self, filename, digest):
        if Path(filename).name != filename or not filename.endswith('.json'):
            raise ValueError('invalid_artifact_path')
        path = self.artifact_dir / filename
        if path.stat().st_size > 64 * 1024 * 1024:
            raise ValueError('invalid_artifact_size')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('artifact_integrity_mismatch')
        return json.loads(data)

    def _run(self, run_id):
        with self.connection() as con:
            return con.execute('SELECT * FROM research_runs WHERE id=?', (str(run_id),)).fetchone()

    def report(self, run_id):
        row = self._run(run_id)
        if row is None:
            return None
        try:
            value = self._read_json(row['report_file'], row['report_digest'])
            return _public({'run_id': row['id'], 'created_at': row['created_at'], **value})
        except (OSError, ValueError, TypeError):
            return {'run_id': row['id'], 'reason': 'report_integrity_unavailable', 'available': False}

    def _artifact(self, row, now):
        artifact = self._read_json(row['artifact_file'], row['artifact_digest'])
        context = json.loads(row['context'])
        if artifact.get('context') != context:
            raise ValueError('artifact_context_mismatch')
        trained = float(artifact.get('trained_as_of') or 0)
        expires = float(artifact.get('expires_at') or 0)
        if (not math.isfinite(trained + expires) or now < trained
                or artifact.get('available') is True and now > expires):
            raise ValueError('artifact_stale')
        candles = self.archive.read(context, start=row['archive_start'], end=row['archive_end'])
        if data_fingerprint(candles) != row['archive_fingerprint']:
            raise ValueError('historical_archive_changed')
        if context['timeframe'] in RESEARCH_CONFIRMATION_SOURCES:
            with self.connection() as con:
                job = con.execute('SELECT payload FROM research_jobs WHERE id=?', (row['job_id'],)).fetchone()
            manifest = json.loads(job['payload']).get('confirmation_manifest') if job else None
            self._load_confirmation_manifest(context, manifest, changed='historical_confirmation_archive_changed')
        return artifact, context

    def _scorer(self):
        if self.scorer is not None:
            return self.scorer
        from trade_entry_model import score_any_trade_candidate
        return score_any_trade_candidate

    def promote(self, user_id, run_id):
        row = self._run(run_id)
        if row is None or row['user_id'] != int(user_id):
            return _error('research_run_not_found'), 404
        try:
            artifact, context = self._artifact(row, self.clock())
            if artifact.get('approved') is not True or artifact.get('available') is not True:
                raise ValueError('research_model_not_approved')
            from trade_outcome_model import FEATURE_NAMES
            probe = dict.fromkeys(FEATURE_NAMES, 0.)
            probe.update(side_sign=1., stop_atr=1., risk_pct=.01, tp1_r=1., tp2_r=2., tp3_r=3.)
            validation = self._scorer()(artifact, probe, context={**context, 'as_of': int(self.clock())})
            if not validation.get('available'):
                raise ValueError(validation.get('reason') or 'artifact_invalid')
            key = _identity(context)
            with self.connection() as con:
                con.execute('BEGIN IMMEDIATE')
                con.execute('INSERT INTO active_trade_models VALUES(?,?,?,?,?) '
                    'ON CONFLICT(context_id) DO UPDATE SET run_id=excluded.run_id,updated_by=excluded.updated_by,updated_at=excluded.updated_at',
                    (key, canonical_json(context), row['id'], int(user_id), self.clock()))
                con.execute('INSERT INTO model_activation_events(context_id,run_id,action,user_id,created_at) VALUES(?,?,?,?,?)',
                            (key, row['id'], 'PROMOTE', int(user_id), self.clock()))
            return {'ok': True, 'run_id': row['id'], 'context': context, 'mode': 'validated'}, 200
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            return _error(_reason(exc, 'artifact_unavailable')), 409

    def withdraw(self, user_id, context):
        try:
            context = research_context(context)
            key = _identity(context)
        except (ValueError, TypeError):
            return _error('invalid_research_context'), 400
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT * FROM active_trade_models WHERE context_id=?', (key,)).fetchone()
            if not row or row['updated_by'] != int(user_id):
                return _error('active_model_not_found'), 404
            con.execute('DELETE FROM active_trade_models WHERE context_id=?', (key,))
            con.execute('INSERT INTO model_activation_events(context_id,run_id,action,user_id,created_at) VALUES(?,?,?,?,?)',
                        (key, row['run_id'], 'WITHDRAW', int(user_id), self.clock()))
        return {'ok': True, 'context': context, 'mode': 'shadow'}, 200

    def score(self, candidate, candles, context, now=None):
        now = self.clock() if now is None else float(now)
        absent = {'available': False, 'approved': False, 'entry_authority':False,'active_model_present':False,'probability_profit': None,
                  'expected_net_r': None, 'mode': 'shadow', 'reason': 'no_research_model'}
        active_present=False
        try:
            cohort = research_context(context)
            if any(context.get(key) != value for key, value in cohort.items()):
                raise ValueError('context_not_canonical')
            with self.connection() as con:
                active = con.execute('SELECT run_id FROM active_trade_models WHERE context_id=?', (_identity(cohort),)).fetchone()
                active_present=bool(active)
                if active:
                    row = con.execute('SELECT * FROM research_runs WHERE id=?', (active['run_id'],)).fetchone()
                else:
                    row = con.execute('SELECT * FROM research_runs WHERE context=? ORDER BY created_at DESC,id DESC LIMIT 1',
                                      (canonical_json(cohort),)).fetchone()
            if row is None:
                return {**absent,'active_model_present':active_present,'mode':'validated' if active_present else 'shadow'}
            artifact, saved_context = self._artifact(row, now)
            if saved_context != cohort:
                raise ValueError('context_mismatch')
            cost = candidate.get('round_trip_cost_bps', (candidate.get('entry_diagnostics') or {}).get('cost_bps'))
            if isinstance(cost, bool) or cost is None or not math.isclose(float(cost), row['round_trip_cost_bps'], rel_tol=0, abs_tol=1e-10):
                raise ValueError('research_cost_context_mismatch')
            frozen = copy.deepcopy(candidate)
            if frozen.get('symbol') not in (None, cohort['symbol']):
                raise ValueError('candidate_context_mismatch')
            cutoff = int(frozen.get('decision_time', frozen.get('signal_time', int(now))))
            if cutoff > now:
                raise ValueError('candidate_decision_not_closed')
            frozen['decision_time'] = cutoff
            frozen.setdefault('signal_time',cutoff)
            frozen.setdefault('symbol',cohort['symbol'])
            frozen.setdefault('timeframe',cohort['timeframe'])
            # Features are defined at this plan's decision cutoff, not the wall
            # clock. Ignore later/forming bars before reading their OHLC, then
            # enforce the same uninterrupted prefix used by historical labels.
            # candidate_features consumes at most 200 bars; an older gap cannot
            # change those features and must not disable a valid current prefix.
            seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
            closed_candles = validate_closed_bars(
                [bar for bar in candles if bar['time'] + seconds <= cutoff],
                cohort, now=cutoff)[-200:]
            if not closed_candles or closed_candles[-1]['time'] + seconds != cutoff:
                raise ValueError('research_feature_history_stale')
            if any(b['time'] - a['time'] != seconds
                   for a, b in zip(closed_candles, closed_candles[1:])):
                raise ValueError('research_feature_history_gap')
            if self.feature_builder is None:
                from trade_outcome_model import candidate_features
                builder = candidate_features
            else:
                builder = self.feature_builder
            features = builder(frozen, closed_candles, cohort['timeframe'])
            result = self._scorer()(artifact, features, context={**cohort, 'as_of': cutoff})
            result = _public(dict(result))
            from entry_validation import plan_binding
            result.update(mode='validated' if active else 'shadow',active_model_present=bool(active),run_id=row['id'], context=cohort,
                          plan_binding=plan_binding(frozen,cohort,cost))
            result['approved'] = bool(active and artifact.get('approved') is True and result.get('approved'))
            result['entry_authority']=result['approved']
            return result
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            return {**absent,'active_model_present':active_present,'mode':'validated' if active_present else 'shadow', 'reason': _reason(exc, 'research_model_unavailable')}

    def entry_research_pair(self, candidate, candles, context, now=None):
        """Score one frozen future plan with both models; never grant entry.

        The plan's future Open is not a feature: decision_time explicitly pins
        the last fully closed input prefix. This method reads existing fits;
        it does not train, fetch market data, promote or submit an order.
        """
        from trade_entry_model import MODEL_VERSION as BASELINE_VERSION, score_trade_entry_candidate
        from entry_path_model import MODEL_VERSION as PATH_VERSION, score_entry_path_candidate
        now = self.clock() if now is None else float(now)
        absent = {'available':False, 'approved':False, 'entry_authority':False,
                  'selected':False, 'reason':'no_matching_entry_research_model'}
        output = {'baseline':dict(absent), 'challenger':dict(absent),
                  'entry_authority':False, 'automatic_promotion':False}
        try:
            if not math.isfinite(now) or now <= 0:
                raise ValueError('invalid_entry_pair_time')
            cohort = research_context(context)
            frozen = copy.deepcopy(candidate)
            if frozen.get('symbol') != cohort['symbol'] or frozen.get('timeframe') != cohort['timeframe']:
                raise ValueError('entry_pair_candidate_context_mismatch')
            cutoff = frozen.get('decision_time')
            if type(cutoff) is not int or cutoff <= 0 or cutoff > now:
                raise ValueError('entry_pair_feature_cutoff_invalid')
            costs = frozen.get('round_trip_cost_bps')
            if isinstance(costs,bool) or costs is None or not math.isfinite(float(costs)) or not 0 <= float(costs) <= 600:
                raise ValueError('entry_pair_cost_invalid')
            costs = float(costs)
            seconds = TIMEFRAME_SECONDS[cohort['timeframe']]
            # Ignore forming/future bars by their timestamp before reading OHLC.
            bars = validate_closed_bars([b for b in candles if b['time']+seconds <= cutoff],cohort,now=now)
            if (not bars or bars[-1]['time']+seconds != cutoff
                    or any(b['time']-a['time'] != seconds for a,b in zip(bars,bars[1:]))):
                raise ValueError('entry_pair_closed_history_invalid')
            from trade_outcome_model import candidate_features, ADMISSION
            features = candidate_features(frozen,bars,cohort['timeframe'])
            # Automatic fits deliberately retain their canonical price-only
            # research policy. Never relabel those artifacts as a live-policy
            # fit. The v52 Forward contract records both contexts explicitly.
            training_cohort = dict(cohort)
            with self.connection() as con:
                row = con.execute('SELECT * FROM research_runs WHERE context=? ORDER BY created_at DESC,id DESC LIMIT 1',
                                  (canonical_json(cohort),)).fetchone()
                if row is None:
                    from trade_research import research_policy_id
                    training_cohort['policy_id'] = research_policy_id(cohort['timeframe'], costs)
                    if training_cohort != cohort:
                        row = con.execute('SELECT * FROM research_runs WHERE context=? ORDER BY created_at DESC,id DESC LIMIT 1',
                                          (canonical_json(training_cohort),)).fetchone()
            if row is None:
                return output
            if (float(row['created_at']) > cutoff
                    or not math.isclose(costs,row['round_trip_cost_bps'],rel_tol=0,abs_tol=1e-10)):
                raise ValueError('entry_pair_run_time_or_cost_mismatch')
            baseline,saved = self._artifact(row,now)
            if saved != training_cohort:
                raise ValueError('entry_pair_artifact_context_mismatch')
            report = self._read_json(row['report_file'],row['report_digest'])
            if (report.get('context') != training_cohort or (report.get('costs') or {}).get('round_trip_cost_bps') != costs
                    or (report.get('coverage') or {}).get('fingerprint') != row['archive_fingerprint']):
                raise ValueError('entry_pair_report_binding_mismatch')
            if type(report.get('entry_pair_execution_delay_bars')) is not int or report['entry_pair_execution_delay_bars']!=1:
                raise ValueError('entry_pair_execution_contract_unavailable')
            baseline=report.get('entry_pair_baseline_artifact')
            challenger = report.get('entry_path_artifact')
            binding = {key:frozen[key] for key in ('symbol','timeframe','side','entry','stop','tp1','tp2','tp3')}
            feature_digest = _identity(features)
            for name,artifact,version,scorer in (
                    ('baseline',baseline,BASELINE_VERSION,score_trade_entry_candidate),
                    ('challenger',challenger,PATH_VERSION,score_entry_path_candidate)):
                if not isinstance(artifact,dict) or artifact.get('model_version') != version:
                    output[name] = {**absent,'reason':'entry_pair_model_version_unavailable'}
                    continue
                scored = scorer(artifact,features,context={**training_cohort,'as_of':cutoff,'execution_delay_bars':1})
                value = {key:copy.deepcopy(scored.get(key)) for key in
                    ('available','reason','model_version','probability_profit','expected_net_r','probability_tp1_before_sl')}
                if value['available'] is not True:
                    output[name] = {**absent,**value}
                    continue
                if name == 'baseline':
                    tp1 = next((t for t in (scored.get('target_path') or {}).get('targets',[])
                                if t.get('target')==1 and t.get('estimate_available') is True),None)
                    if tp1:
                        value['probability_tp1_before_sl'] = tp1.get('probability_hit_before_stop')
                selected = (float(value['probability_profit']) >= ADMISSION['probability_min']
                            and float(value['expected_net_r']) >= ADMISSION['expected_net_r_min'])
                if name == 'challenger':
                    from entry_path_model import ADMISSION as PATH_ADMISSION
                    selected = selected and float(value['probability_tp1_before_sl']) >= PATH_ADMISSION['tp1_probability_min']
                value.update(approved=False,entry_authority=False,selected=bool(selected),
                    artifact_digest=artifact['artifact_digest'],trained_as_of=artifact['trained_as_of'],
                    evaluation_end_time=artifact['evaluation_end_time'],published_at=row['created_at'],
                    expires_at=artifact['expires_at'],context=dict(training_cohort),decision_context=dict(cohort),cost_bps=costs,
                    feature_cutoff=cutoff,plan_binding=dict(binding),feature_digest=feature_digest,run_id=row['id'])
                from entry_model_forward import CONTEXT_BINDING_REVISION
                value['context_binding_revision'] = CONTEXT_BINDING_REVISION
                value['execution_delay_bars']=1
                output[name] = value
            return output
        except (OSError,ValueError,TypeError,KeyError,OverflowError,sqlite3.Error) as exc:
            reason = _reason(exc,'entry_pair_research_unavailable')
            return {**output,'baseline':{**absent,'reason':reason},'challenger':{**absent,'reason':reason}}

    def summary(self, symbol=None, timeframe=None):
        def matching(context):
            return (symbol is None or context['symbol'] == symbol) and (timeframe is None or context['timeframe'] == timeframe)
        datasets = self.archive.datasets(symbol=symbol, timeframe=timeframe)
        with self.connection() as con:
            runs = con.execute('SELECT * FROM research_runs ORDER BY created_at DESC,id DESC LIMIT 100').fetchall()
            jobs = con.execute("SELECT * FROM research_jobs WHERE status IN ('QUEUED','RUNNING') ORDER BY created_at,id").fetchall()
            active = con.execute('SELECT a.context,a.run_id,r.artifact_file,r.artifact_digest FROM active_trade_models a '
                                 'JOIN research_runs r ON r.id=a.run_id').fetchall()
        metadata = []
        for row in runs:
            context = json.loads(row['context'])
            if not matching(context):
                continue
            item = {'id': row['id'], 'context': context, 'created_at': row['created_at'],
                    'round_trip_cost_bps': row['round_trip_cost_bps'], 'start': row['archive_start'],
                    'end': row['archive_end'], 'fingerprint': row['archive_fingerprint']}
            try:
                artifact = self._read_json(row['artifact_file'], row['artifact_digest'])
                item.update(available=bool(artifact.get('available')), approved=bool(artifact.get('approved')),
                            reason=artifact.get('reason'), model_version=artifact.get('model_version'), expires_at=artifact.get('expires_at'))
            except (OSError, ValueError, TypeError):
                item.update(available=False, approved=False, reason='artifact_integrity_unavailable')
            metadata.append(item)
        models = []
        for row in active:
            context = json.loads(row['context'])
            if matching(context):
                run = self._run(row['run_id'])
                try:
                    artifact, _ = self._artifact(run, self.clock())
                    state = {'available': True, 'reason': artifact.get('reason'), 'expires_at': artifact.get('expires_at')}
                except (OSError, ValueError, TypeError):
                    state = {'available': False, 'reason': 'active_model_unavailable'}
                models.append({'run_id': row['run_id'], 'context': context, 'mode': 'validated', **state})
        filtered_jobs = [self._job(row) for row in jobs if matching(json.loads(row['payload'])['context'])]
        return {'datasets': datasets, 'runs': metadata, 'active_job': next((job for job in filtered_jobs if job['status'] == 'RUNNING'), None),
                'queued_jobs': filtered_jobs, 'active_models': models, 'mode_default': 'shadow',
                'limits': {'minimum_bars': MIN_BARS, 'maximum_bars': maximum_research_bars(timeframe) if timeframe else MAX_BARS,
                           'standard_maximum_bars': STANDARD_MAX_BARS, 'maximum_jobs': MAX_JOBS},
                'empirical_success_known': False}
