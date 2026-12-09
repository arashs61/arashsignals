"""Persistent, bounded exact-source history collection for research cold starts.

The injected collector is trusted server code and must use one named provider.
It receives ``target_bars`` as a keyword when its signature supports it; older
two-argument collectors remain compatible and cannot claim a larger completion.
Its result is {'context': exact source_context, 'candles': closed ordered OHLCV,
'pages': actual dispatch count <= 12, 'warnings': optional named codes}.
No URLs, credentials or provider configuration are accepted from public tools.
"""
from contextlib import contextmanager
import copy
import hashlib
import inspect
import json
import os
from pathlib import Path
import sqlite3
import threading
import time

from market_history import HISTORY_ERROR_CODES
from timeframes import TIMEFRAME_SECONDS
from trade_archive import canonical_json, coverage, source_context, validate_closed_bars
from trade_model_service import MAX_BARS, maximum_research_bars

DAY = 86400
TARGET_BARS = 12000
MAX_PAGES = 12
INTERNAL_REASONS = {'history_context_invalid', 'context_not_canonical', 'history_source_mismatch',
                    'history_source_changed',
                    'history_result_invalid', 'history_pages_exceeded', 'history_order_invalid',
                    'history_has_gaps', 'history_result_too_large', 'archive_bar_not_closed',
                    'invalid_archive_bar', 'mixed_archive_source', 'worker_restart',
                    'history_collection_failed', 'history_archive_unavailable',
                    'source_history_insufficient', 'history_cancelled'}


def _identity(value):
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def _reason(exc):
    value = str(exc)
    return value if value in INTERNAL_REASONS or value in HISTORY_ERROR_CODES else 'history_collection_failed'


class LearningHistory:
    def __init__(self, data_dir, trade_models, collector, *, clock=None,
                 target_bars=TARGET_BARS, on_complete=None, auto_start=True):
        if type(target_bars) is not int or not 260 <= target_bars <= MAX_BARS:
            raise ValueError('invalid_history_target')
        if not callable(collector):
            raise ValueError('history_collector_required')
        self.data_dir = Path(data_dir)
        self.path = self.data_dir/'learning_history.db'
        self.models, self.collector = trade_models, collector
        self.clock = clock or time.time
        self.target_bars, self.on_complete, self.auto_start = target_bars, on_complete, auto_start
        self._stop, self._wake = threading.Event(), threading.Event()
        self._run_lock, self._start_lock = threading.Lock(), threading.Lock()
        self._thread, self._lock_file = None, None
        with self.connection() as con:
            con.executescript('''
              CREATE TABLE IF NOT EXISTS learning_history_jobs(
                id TEXT PRIMARY KEY,source_key TEXT NOT NULL,market_key TEXT NOT NULL,
                context_json TEXT NOT NULL,actor_id INTEGER NOT NULL,day INTEGER NOT NULL,
                state TEXT NOT NULL,progress INTEGER NOT NULL DEFAULT 0,
                reason TEXT NOT NULL DEFAULT '',result_json TEXT NOT NULL DEFAULT '{}',
                created_at REAL NOT NULL,updated_at REAL NOT NULL,
                target_bars INTEGER NOT NULL DEFAULT 12000,
                UNIQUE(market_key,day));
              CREATE TABLE IF NOT EXISTS learning_history_dispatches(
                market_key TEXT NOT NULL,day INTEGER NOT NULL,job_id TEXT NOT NULL,
                dispatched_at REAL NOT NULL,PRIMARY KEY(market_key,day));
            ''')
            columns = {row['name'] for row in con.execute('PRAGMA table_info(learning_history_jobs)')}
            if 'target_bars' not in columns:
                con.execute('ALTER TABLE learning_history_jobs ADD COLUMN target_bars INTEGER NOT NULL DEFAULT 12000')
        self._acquire_worker_lock()

    @contextmanager
    def connection(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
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
        handle = (self.data_dir/'learning_history.worker.lock').open('a+b')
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
        # A fresh OS lease proves no other collector can still own RUNNING
        # jobs. Recover both constructor startup and a standby worker takeover.
        with self.connection() as con:
            # Migrate pre-dispatch-ledger attempts conservatively using their
            # last recorded activity day. New jobs always have an exact claim.
            con.execute("INSERT OR IGNORE INTO learning_history_dispatches SELECT j.market_key,CAST(j.updated_at/86400 AS INTEGER),j.id,j.updated_at FROM learning_history_jobs j WHERE j.state IN ('running','complete','partial','failed','interrupted') AND NOT EXISTS(SELECT 1 FROM learning_history_dispatches d WHERE d.job_id=j.id)")
            con.execute("UPDATE learning_history_jobs SET state='interrupted',reason='worker_restart',updated_at=? WHERE state='running'",
                        (self.clock(),))
        return True

    def _release_worker_lock(self):
        handle, self._lock_file = self._lock_file, None
        if handle is None:
            return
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

    @staticmethod
    def _context(context):
        canonical = source_context(context)
        if any(context.get(key) != value for key, value in canonical.items()):
            raise ValueError('context_not_canonical')
        return canonical

    def _target(self, target_bars, context=None):
        value = self.target_bars if target_bars is None else target_bars
        maximum=maximum_research_bars(context['timeframe']) if context else MAX_BARS
        if type(value) is not int or not 260 <= value <= maximum:
            raise ValueError('invalid_history_target')
        return value

    def _archive_evidence(self, context, target_bars=None):
        target_bars = self._target(target_bars,context)
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        rows = self.models.archive.read(context, end=int(self.clock())//seconds*seconds)
        # Earlier gaps do not invalidate a contiguous recent training segment.
        start = 0
        for index in range(1, len(rows)):
            if rows[index]['time']-rows[index-1]['time'] != seconds:
                start = index
        rows = rows[start:][-target_bars:]
        return coverage(rows, context['timeframe'])

    def _archive_revision(self, context):
        """Read the archive generation cheaply so a shared coverage cache stays exact."""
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

    def _base(self, context, target_bars=None):
        return {'context': context, 'target_bars': self._target(target_bars,context),
                'maximum_target_bars': maximum_research_bars(context['timeframe']), 'maximum_pages': MAX_PAGES,
                'source_relabelled': False, 'entry_authority': False, 'mode': 'research_history'}

    def _public(self, row, *, reused=False, target_bars=None, archive=None):
        context = json.loads(row['context_json'])
        result = json.loads(row['result_json'])
        requested = self._target(target_bars,context)
        archived = archive if archive is not None else self._archive_evidence(context,requested)
        ready = archived['bars'] >= requested
        expanded = row['state'] == 'complete' and not ready
        return {**self._base(context,requested), 'id': row['id'],
                'state': 'partial' if expanded else row['state'], 'job_state':row['state'],
                'job_target_bars':row['target_bars'], 'progress': row['progress'],
                'reason':'history_target_expansion_required' if expanded else row['reason'], 'result': result,
                'created_at': row['created_at'], 'updated_at': row['updated_at'],
                'reused': reused, 'ready_for_training': ready,
                'retry_after': result.get('retry_after') or ((row['day']+1)*DAY
                    if row['state'] in {'failed','partial','interrupted','deferred'} else None)}

    def status(self, context, target_bars=None, *, archive=None, archive_revision=None):
        try:
            context = self._context(context)
            target_bars = self._target(target_bars,context)
            evidence = None
            if (isinstance(archive,dict) and type(archive_revision) is int
                    and archive_revision >= 0 and type(archive.get('bars')) is int
                    and archive['bars'] >= target_bars and archive.get('gap_count') == 0
                    and isinstance(archive.get('fingerprint'),str)
                    and len(archive['fingerprint']) == 64
                    and all(char in '0123456789abcdef' for char in archive['fingerprint'])):
                seconds = TIMEFRAME_SECONDS[context['timeframe']]
                try:
                    archive_end = int(archive.get('end_exclusive'))
                except (TypeError, ValueError, OverflowError):
                    archive_end = -1
                closed_boundary = int(self.clock())//seconds*seconds
                if (archive_end >= 0 and archive_end <= closed_boundary
                        and self._archive_revision(context) == archive_revision):
                    evidence = archive
            if evidence is None:
                evidence = self._archive_evidence(context,target_bars)
            if evidence['bars'] >= target_bars:
                return {**self._base(context,target_bars), 'state': 'complete', 'progress': 100,
                        'reason': 'exact_history_available', 'result': evidence,
                        'ready_for_training': True, 'reused': True}
            with self.connection() as con:
                row = con.execute('SELECT * FROM learning_history_jobs WHERE source_key=? ORDER BY created_at DESC,id DESC LIMIT 1',
                                  (_identity(context),)).fetchone()
            if row:
                return {**self._public(row, reused=True,target_bars=target_bars,archive=evidence), 'archive': evidence}
            return {**self._base(context,target_bars), 'state': 'not_requested', 'progress': 0,
                    'reason': 'exact_history_required', 'archive': evidence, 'ready_for_training': False}
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            return {'state': 'blocked', 'reason': 'invalid_history_target' if str(exc)=='invalid_history_target' else 'history_context_invalid', 'entry_authority': False}
        except (OSError, sqlite3.Error):
            return {'state': 'failed', 'reason': 'history_archive_unavailable', 'entry_authority': False}

    def request(self, actor, context, target_bars=None):
        if type(actor) is not int or actor <= 0:
            return {'state': 'blocked', 'reason': 'invalid_history_owner', 'entry_authority': False}
        try:
            context = self._context(context)
            target_bars = self._target(target_bars,context)
            current = self.status(context,target_bars=target_bars)
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            return {'state': 'blocked', 'reason': 'invalid_history_target' if str(exc)=='invalid_history_target' else 'history_context_invalid', 'entry_authority': False}
        if current['state'] == 'complete':
            return current
        if current['state'] in {'blocked', 'failed'} and current['reason'] == 'history_archive_unavailable':
            return current
        now, day = self.clock(), int(self.clock())//DAY
        source, market = _identity(context), _identity([context['symbol'],context['timeframe']])
        identifier = _identity([source, day, target_bars])
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            running = con.execute("SELECT * FROM learning_history_jobs WHERE source_key=? AND state IN ('queued','running') ORDER BY created_at LIMIT 1", (source,)).fetchone()
            if running:
                result = self._public(running, reused=True,target_bars=target_bars)
            else:
                dispatched = con.execute('SELECT j.* FROM learning_history_dispatches d JOIN learning_history_jobs j ON j.id=d.job_id WHERE d.market_key=? AND d.day=?',
                                         (market,day)).fetchone()
                if dispatched:
                    if dispatched['source_key'] == source:
                        result = {**self._public(dispatched,reused=True,target_bars=target_bars), 'retry_after':(day+1)*DAY}
                    else:
                        result = {**self._base(context,target_bars), 'state':'deferred', 'reason':'daily_history_quota',
                                  'retry_after':(day+1)*DAY, 'ready_for_training':False}
                    return result
                prior = con.execute('SELECT * FROM learning_history_jobs WHERE market_key=? AND day=?', (market,day)).fetchone()
                if prior:
                    if prior['source_key'] == source:
                        result = self._public(prior, reused=True,target_bars=target_bars)
                    else:
                        return {**self._base(context,target_bars), 'state': 'deferred', 'reason': 'daily_history_quota',
                                'retry_after': (day+1)*DAY, 'ready_for_training': False}
                else:
                    con.execute('INSERT INTO learning_history_jobs(id,source_key,market_key,context_json,actor_id,day,state,created_at,updated_at,target_bars) VALUES(?,?,?,?,?,?,?,?,?,?)',
                                (identifier,source,market,canonical_json(context),actor,day,'queued',now,now,target_bars))
                    result = self._public(con.execute('SELECT * FROM learning_history_jobs WHERE id=?', (identifier,)).fetchone(),target_bars=target_bars)
        self._wake.set()
        if self.auto_start:
            self.start()
        return result

    def _progress(self, identifier, value):
        if isinstance(value, bool):
            return
        try:
            value = max(0, min(99, int(value)))
        except (ValueError, TypeError, OverflowError):
            return
        with self.connection() as con:
            con.execute("UPDATE learning_history_jobs SET progress=?,updated_at=? WHERE id=? AND state='running'",
                        (value,self.clock(),identifier))

    def run_once(self):
        if self._stop.is_set() or self._lock_file is None or not self._run_lock.acquire(blocking=False):
            return False
        row = None
        try:
            with self.connection() as con:
                con.execute('BEGIN IMMEDIATE')
                if con.execute("SELECT 1 FROM learning_history_jobs WHERE state='running' LIMIT 1").fetchone():
                    return False
                row = con.execute("SELECT * FROM learning_history_jobs WHERE state='queued' ORDER BY created_at,id LIMIT 1").fetchone()
                if row is None:
                    return False
                dispatch_day = int(self.clock())//DAY
                existing = con.execute('SELECT 1 FROM learning_history_dispatches WHERE market_key=? AND day=?',
                                       (row['market_key'],dispatch_day)).fetchone()
                if existing:
                    con.execute("UPDATE learning_history_jobs SET state='deferred',reason='daily_history_quota',result_json=?,updated_at=? WHERE id=?",
                                (canonical_json({'retry_after':(dispatch_day+1)*DAY}),self.clock(),row['id']))
                    return True
                # Claim the actual dispatch day atomically, not the queue day.
                # It remains durable after errors, shutdown or process death.
                con.execute('INSERT INTO learning_history_dispatches VALUES(?,?,?,?)',
                            (row['market_key'],dispatch_day,row['id'],self.clock()))
                con.execute("UPDATE learning_history_jobs SET state='running',progress=1,updated_at=? WHERE id=?",
                            (self.clock(),row['id']))
            context = json.loads(row['context_json'])
            target = self._target(row['target_bars'],context)
            progress = lambda value:self._progress(row['id'], value)
            try:
                inspect.signature(self.collector).bind(context,progress,target_bars=target)
                accepts_target = True
            except (TypeError,ValueError):
                accepts_target = False
            payload = (self.collector(copy.deepcopy(context),progress,target_bars=target) if accepts_target
                       else self.collector(copy.deepcopy(context),progress))
            if not isinstance(payload, dict) or payload.get('context') != context or not isinstance(payload.get('candles'), list):
                raise ValueError('history_source_mismatch')
            pages = payload.get('pages')
            if type(pages) is not int or not 0 <= pages <= MAX_PAGES:
                raise ValueError('history_pages_exceeded')
            raw = payload['candles']
            if len(raw) > target:
                raise ValueError('history_result_too_large')
            candles = validate_closed_bars(raw, context, now=self.clock())
            times = [bar['time'] for bar in candles]
            if times != sorted(set(times)):
                raise ValueError('history_order_invalid')
            if coverage(candles, context['timeframe'])['gap_count']:
                raise ValueError('history_has_gaps')
            if self._stop.is_set():
                raise ValueError('history_cancelled')
            # Existing provenance and correction records are retained by the
            # archive service; only this exact four-field source is appended.
            self.models.collect(context, candles, now=self.clock())
            evidence = self._archive_evidence(context,target)
            complete = evidence['bars'] >= target
            result = {**evidence, 'pages': pages, 'collected_bars': len(candles),
                      'target_bars':target,
                      'warnings': [warning for warning in (payload.get('warnings') or [])
                                   if isinstance(warning,str) and warning in HISTORY_ERROR_CODES][:12]}
            state, reason = ('complete','exact_history_collected') if complete else ('partial','source_history_insufficient')
            with self.connection() as con:
                con.execute("UPDATE learning_history_jobs SET state=?,reason=?,progress=100,result_json=?,updated_at=? WHERE id=? AND state='running'",
                            (state,reason,canonical_json(result),self.clock(),row['id']))
            if complete and self.on_complete is not None:
                try:
                    self.on_complete(int(row['actor_id']),copy.deepcopy(context),copy.deepcopy(result))
                except Exception:
                    # Collection is durable even if a downstream train enqueue
                    # fails; a later status/observe call can enqueue it safely.
                    with self.connection() as con:
                        con.execute('UPDATE learning_history_jobs SET reason=? WHERE id=?',
                                    ('exact_history_collected_training_callback_failed',row['id']))
            return True
        except Exception as exc:
            if row is not None:
                with self.connection() as con:
                    con.execute("UPDATE learning_history_jobs SET state='failed',reason=?,updated_at=? WHERE id=? AND state='running'",
                                (_reason(exc),self.clock(),row['id']))
            return row is not None
        finally:
            self._run_lock.release()

    def start(self):
        with self._start_lock:
            if self._thread and self._thread.is_alive():
                return True
            if self._stop.is_set() or not self._acquire_worker_lock():
                return False
            self._thread = threading.Thread(target=self._worker, name='learning-history-local', daemon=True)
            self._thread.start()
            return True

    def _worker(self):
        try:
            while not self._stop.is_set():
                if not self.run_once():
                    self._wake.wait(1); self._wake.clear()
        finally:
            self._release_worker_lock()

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
