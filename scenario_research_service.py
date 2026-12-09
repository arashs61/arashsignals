"""One bounded in-process scenario worker with user-scoped cached job reports."""
from __future__ import annotations

import copy
from collections import OrderedDict
import queue
import threading
import time
import uuid

from scenario_research import MAX_SNAPSHOT_AGE, freeze_input, run_scenario
from timeframes import normalize_timeframe

RETENTION_SECONDS = 900
MAX_SNAPSHOTS = 32
MAX_RESULTS = 64
MAX_QUEUE = 8


class ScenarioResearchService:
    def __init__(self):
        self._lock = threading.RLock()
        self._snapshots = OrderedDict()
        self._contexts = OrderedDict()
        self._jobs = OrderedDict()
        self._queue = queue.Queue(maxsize=MAX_QUEUE)
        self._worker = None

    @staticmethod
    def _user(user_id):
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise ValueError('invalid_user')
        return user_id

    def _prune(self, now):
        for key, item in list(self._snapshots.items()):
            if now > max(item['evaluated_at'] + RETENTION_SECONDS, item['expires_at']):
                del self._snapshots[key]
        for key, job in list(self._jobs.items()):
            if job['state'] not in {'queued', 'running'} and now - job['created_at'] > RETENTION_SECONDS:
                del self._jobs[key]

    def remember_input(self, status, symbol, timeframe, candles, *, now=None):
        moment = time.time() if now is None else float(now)
        try:
            market = (str(symbol).upper(), normalize_timeframe(timeframe))
        except (ValueError, TypeError):
            market = None
        try:
            snapshot = freeze_input(status, symbol, timeframe, candles, now=moment)
        except (ValueError, TypeError, KeyError, OverflowError, AttributeError):
            if market:
                with self._lock:
                    self._contexts[market] = None
                    self._contexts.move_to_end(market)
                    while len(self._contexts) > MAX_SNAPSHOTS:
                        self._contexts.popitem(last=False)
            return {'available': False, 'context_id': None, 'plan_binding': None,
                'reason': 'fresh_exact_candidate_input_unavailable'}
        with self._lock:
            self._prune(moment)
            self._snapshots[snapshot['context_id']] = snapshot
            self._snapshots.move_to_end(snapshot['context_id'])
            self._contexts[market] = snapshot['context_id']
            self._contexts.move_to_end(market)
            while len(self._contexts) > MAX_SNAPSHOTS:
                self._contexts.popitem(last=False)
            while len(self._snapshots) > MAX_SNAPSHOTS:
                self._snapshots.popitem(last=False)
        return {'available': True, 'context_id': snapshot['context_id'],
            'plan_binding': copy.deepcopy(snapshot['binding']),
            'expires_at': snapshot['expires_at'],
            'reason': 'fresh_analysis_scenario_available'}

    def submit(self, user_id, context_id, *, expected_context_id, now=None):
        owner = self._user(user_id)
        moment = time.time() if now is None else float(now)
        if not context_id or context_id != expected_context_id:
            raise ValueError('context_mismatch')
        with self._lock:
            self._prune(moment)
            snapshot = self._snapshots.get(context_id)
            if snapshot is None or moment >= snapshot['expires_at'] or snapshot['evaluated_at'] > moment + 5:
                raise ValueError('context_stale')
            market = (snapshot['binding']['symbol'], snapshot['binding']['timeframe'])
            if self._contexts.get(market) != context_id:
                raise ValueError('context_mismatch')
            for job in self._jobs.values():
                if job['user_id'] == owner:
                    if job['context_id'] == context_id:
                        return self._public(job, expected_context_id)
                    if job['state'] in {'queued', 'running'}:
                        raise ValueError('user_job_active')
            while len(self._jobs) >= MAX_RESULTS:
                removable = next((key for key, value in self._jobs.items() if value['state'] not in {'queued', 'running'}), None)
                if removable is None:
                    raise ValueError('queue_full')
                del self._jobs[removable]
            if self._queue.full():
                raise ValueError('queue_full')
            job_id = uuid.uuid4().hex
            job = {'job_id': job_id, 'user_id': owner, 'context_id': context_id,
                'state': 'queued', 'created_at': moment, 'result': None, 'reason': None}
            self._jobs[job_id] = job
            self._queue.put_nowait((job_id, copy.deepcopy(snapshot)))
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._work, name='scenario-research', daemon=True)
                self._worker.start()
            return self._public(job, expected_context_id)

    def current_context(self, symbol, timeframe, *, now=None):
        """Read a frozen descriptor; never trigger analysis or data retrieval."""
        moment = time.time() if now is None else float(now)
        try:
            frame = normalize_timeframe(timeframe)
        except (ValueError, TypeError):
            return {'available': False, 'context_id': None, 'plan_binding': None, 'reason': 'invalid_context'}
        with self._lock:
            snapshot = self._snapshots.get(self._contexts.get((str(symbol).upper(), frame)))
            if snapshot is not None and snapshot['evaluated_at'] <= moment + 5 and moment < snapshot['expires_at']:
                return {'available': True, 'context_id': snapshot['context_id'],
                    'plan_binding': copy.deepcopy(snapshot['binding']),
                    'expires_at': snapshot['expires_at'], 'reason': 'fresh_analysis_scenario_available'}
        return {'available': False, 'context_id': None, 'plan_binding': None, 'reason': 'fresh_analysis_context_unavailable'}

    @staticmethod
    def _public(job, expected_context_id):
        return copy.deepcopy({key: value for key, value in job.items() if key != 'user_id'} | {
            'context_matches': expected_context_id is None or job['context_id'] == expected_context_id,
            'entry_authority': False})

    def report(self, user_id, job_id, *, expected_context_id=None, now=None):
        owner = self._user(user_id)
        moment = time.time() if now is None else float(now)
        with self._lock:
            job = self._jobs.get(job_id)
            if (job is None or job['user_id'] != owner or moment - job['created_at'] > RETENTION_SECONDS):
                raise ValueError('job_not_found')
            return self._public(job, expected_context_id)

    def _work(self):
        while True:
            # Exit an idle worker, allowing a later submit to start it lazily.
            # The lock makes empty-exit and submit/start atomic.
            with self._lock:
                try:
                    job_id, snapshot = self._queue.get_nowait()
                except queue.Empty:
                    self._worker = None
                    return
                job = self._jobs.get(job_id)
                if job is None:
                    self._queue.task_done()
                    continue
                job['state'] = 'running'
            try:
                result = run_scenario(snapshot)
                with self._lock:
                    job.update(state='complete', result=result)
            except Exception:
                # No raw inputs or stack traces in the account-facing report.
                with self._lock:
                    job.update(state='failed', reason='scenario_evaluation_failed')
            finally:
                self._queue.task_done()
