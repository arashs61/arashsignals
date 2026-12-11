"""Bounded, durable work for the single-process Docker deployment.

SQLite leases avoid duplicate claims. Only serialisable inputs/results are
persisted; no provider credentials or model pickle files are stored here.
"""
import json
import secrets
import threading
import time
from market_feeds import instrument


RUNNABLE_WATCH = "u.active=1 AND (u.role='admin' OR u.membership_expires_at='' OR julianday(u.membership_expires_at)>julianday('now'))"
MAX_CONSECUTIVE_WATCH_CLAIMS = 3
SHORT_COVERAGE_FRAMES = frozenset({'5', '15', '30', '45'})
COVERAGE_INTERVALS = {'m1': 8, 'short': 12, 'long': 24, 'session': 900}
OLDEST_CATALOG_TURN = 4
ENTRY_REVIEW_POLL_SECONDS = 4
ENTRY_REVIEW_PRIORITY = """CASE
    WHEN (json_extract(a.status_json,'$.reason')='agent_review_pending'
          OR json_extract(a.status_json,'$.agent_entry_review.selection_reason')='agent_review_pending')
      AND json_extract(a.status_json,'$.entry_freshness.window_ends_at')>?
    THEN 0 ELSE 1 END,"""
WATCH_CANDLE_PRIORITY = """CASE
    WHEN a.timeframe IN ('5','15','30','45')
      AND json_extract(a.status_json,'$.entry_freshness.window_ends_at')<=?
      AND json_extract(a.status_json,'$.entry_freshness.window_ends_at')+CAST(a.timeframe AS INTEGER)*60>?
    THEN 0 ELSE 1 END,"""
TRANSIENT_FEED_ERRORS = frozenset({
    'market_data_busy', 'timeout', 'connection', 'dns', 'failover_deadline',
    'provider_unavailable', 'stale_candles',
})


def transient_feed_error(status):
    if status.get('reason') in TRANSIENT_FEED_ERRORS:
        return True
    # A provider cooldown already protects the endpoint. Rate limits,
    # entitlements and structural history errors keep the slower schedule.
    attempts = list(status.get('feed_attempts', ()))
    for frame in status.get('confirmation_history', ()):
        if not (frame.get('sufficient') and frame.get('direct')):
            attempts.extend(frame.get('attempts', ()))
    return any(attempt.get('reason') in TRANSIENT_FEED_ERRORS for attempt in attempts)


def active_watch_pairs(con):
    return {(row[0], row[1]) for row in con.execute(
        f'''SELECT DISTINCT w.symbol,w.timeframe FROM analysis_watchlist w
            JOIN users u ON u.id=w.user_id WHERE {RUNNABLE_WATCH}''')}


def init_tables(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS analysis_watchlist(
      user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      symbol TEXT NOT NULL,timeframe TEXT NOT NULL,pinned INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY(user_id,symbol,timeframe));
    CREATE TABLE IF NOT EXISTS analysis_snapshots(
      symbol TEXT NOT NULL,timeframe TEXT NOT NULL,context_key TEXT NOT NULL DEFAULT '',
      status_json TEXT NOT NULL DEFAULT '{}',checked_at REAL NOT NULL DEFAULT 0,
      due_at REAL NOT NULL DEFAULT 0,lease_until REAL NOT NULL DEFAULT 0,
      PRIMARY KEY(symbol,timeframe));
    CREATE TABLE IF NOT EXISTS background_jobs(
      id TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      status TEXT NOT NULL,payload_json TEXT NOT NULL,result_json TEXT NOT NULL DEFAULT '{}',
      progress INTEGER NOT NULL DEFAULT 0,created_at REAL NOT NULL,updated_at REAL NOT NULL,
      lease_until REAL NOT NULL DEFAULT 0);
    CREATE INDEX IF NOT EXISTS idx_background_jobs_user ON background_jobs(user_id,created_at DESC);
    CREATE TABLE IF NOT EXISTS engine_attempt_audit(
      id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, timeframe TEXT NOT NULL, market_type TEXT NOT NULL,
      provider TEXT NOT NULL, started_at REAL NOT NULL, completed_at REAL NOT NULL, closed_open INTEGER,
      lane TEXT NOT NULL, queue_ms INTEGER, stage_json TEXT NOT NULL, technical_ready INTEGER,
      technical_reason TEXT NOT NULL, reason TEXT NOT NULL, blocker_before_expiry TEXT NOT NULL,
      entry_expired INTEGER NOT NULL, ai_state TEXT NOT NULL, ai_attempted INTEGER NOT NULL,
      native_disposition TEXT NOT NULL, shadow_disposition TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_engine_attempt_market
        ON engine_attempt_audit(symbol,timeframe,completed_at);
    CREATE INDEX IF NOT EXISTS idx_engine_attempt_age ON engine_attempt_audit(completed_at);
    """)


class AnalysisScheduler:
    def __init__(self, db, analyze, context, seconds, clock=time.time, observe=None, extra_watch=None,
                 coverage=None, preflight=None, deadline_coverage=False):
        self.db, self.analyze, self.context, self.seconds, self.clock = db, analyze, context, seconds, clock
        self.observe, self.extra_watch = observe, extra_watch
        self.coverage, self.preflight = coverage, preflight
        self.deadline_coverage = bool(deadline_coverage and coverage and preflight)
        self.catalog_threads = {}
        self.catalog_next = dict.fromkeys(COVERAGE_INTERVALS, 0.)
        self.catalog_claims = dict.fromkeys(COVERAGE_INTERVALS, 0)
        self.coverage_next = {True: 0., False: 0.}
        self.watch_claims = {True: 0, False: 0}
        self.session_coverage_next = 0.
        self.session_coverage_lane = None
        self.stop = threading.Event(); self.wake = threading.Event(); self.thread = None
        self.one_minute_thread = None
        self.guard = threading.Lock()
        self.last_success = 0.; self.last_error = ''
        self.audit_pruned_at = 0.

    def _audit(self, con, row, status, now, completed, lane):
        symbol = row['symbol']
        try:
            market = 'spot' if instrument(symbol)[4] else 'provider_instrument'
        except ValueError:
            market = 'unknown'
        actual_due = row.get('due_at')
        queue_ms = round(max(0, now - actual_due) * 1000) if actual_due else None
        freshness = status.get('entry_freshness') or {}
        review = status.get('ai_review') or {}
        disposition = status.get('publication') or {}
        technical = status.get('technical_ready')
        con.execute("""INSERT INTO engine_attempt_audit(
            symbol,timeframe,market_type,provider,started_at,completed_at,closed_open,lane,queue_ms,stage_json,
            technical_ready,technical_reason,reason,blocker_before_expiry,entry_expired,ai_state,ai_attempted,
            native_disposition,shadow_disposition) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (symbol, row['timeframe'], market, status.get('provider_key') or '', now, completed,
            status.get('last_closed_time'), lane, queue_ms, json.dumps(status.get('stage_latency_ms') or {}),
            None if technical is None else int(bool(technical)), str(status.get('technical_reason') or '')[:80],
            str(status.get('reason') or status.get('state') or '')[:80],
            str(freshness.get('blocker_before_expiry') or '')[:80], int(freshness.get('expired') is True),
            str(review.get('state') or 'not_reached')[:32], int(review.get('attempted') is True),
            (disposition.get('native') or {}).get('disposition', 'not_recorded'),
            (disposition.get('shadow') or {}).get('disposition', 'not_recorded')))
        if completed - self.audit_pruned_at >= 3600:
            con.execute('DELETE FROM engine_attempt_audit WHERE completed_at<?', (completed - 14 * 86400,))
            self.audit_pruned_at = completed

    def _confirmation_due(self, status, completed, due):
        candidate = status.get('candidate') or {}
        diagnostics = candidate.get('entry_diagnostics') or {}
        for frame in diagnostics.get('higher_timeframes') or ():
            seconds = self.seconds.get(frame.get('timeframe'))
            last_open = frame.get('last_candle_time')
            if frame.get('available') is True and seconds and type(last_open) is int and last_open > 0:
                boundary = last_open + 2 * seconds + 2
                due = min(due, boundary if boundary > completed else completed + 60)
        return due

    def start(self):
        with self.guard:
            general_running = bool(self.thread and self.thread.is_alive())
            minute_running = bool(self.one_minute_thread and self.one_minute_thread.is_alive())
            catalog_running = any(thread.is_alive() for thread in self.catalog_threads.values())
            if not (general_running or minute_running or catalog_running):
                self.stop.clear()
            if self.stop.is_set():
                return
            watch_lane = 'watch' if self.deadline_coverage else None
            if not general_running:
                self.thread = self._start_runner('arash-analysis', one_minute=False, coverage_lane=watch_lane)
            if '1' in self.seconds and not minute_running:
                self.one_minute_thread = self._start_runner('arash-analysis-1m', one_minute=True, coverage_lane=watch_lane)
            if self.deadline_coverage:
                for lane in COVERAGE_INTERVALS:
                    thread = self.catalog_threads.get(lane)
                    if thread is None or not thread.is_alive():
                        self.catalog_threads[lane] = self._start_runner('arash-coverage-' + lane, coverage_lane=lane)

    def _start_runner(self, name, **options):
        thread = threading.Thread(target=self.run, kwargs=options, name=name, daemon=True)
        thread.start()
        return thread

    def request(self, user_id, symbol, timeframe):
        now, context = self.clock(), self.context()
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            # Keep the last viewed market running when the browser closes;
            # explicit pins survive switching charts.
            con.execute('DELETE FROM analysis_watchlist WHERE user_id=? AND pinned=0 AND NOT(symbol=? AND timeframe=?)', (user_id,symbol,timeframe))
            pairs = active_watch_pairs(con)
            if (symbol,timeframe) not in pairs and len(pairs) >= 32:
                con.rollback()
                return {'state':'analysis_capacity','reason':'analysis_capacity','exact':False}
            con.execute('INSERT OR IGNORE INTO analysis_watchlist(user_id,symbol,timeframe) VALUES(?,?,?)',(user_id,symbol,timeframe))
            con.execute('INSERT OR IGNORE INTO analysis_snapshots(symbol,timeframe) VALUES(?,?)',(symbol,timeframe))
            row = dict(con.execute('SELECT * FROM analysis_snapshots WHERE symbol=? AND timeframe=?',(symbol,timeframe)).fetchone())
            prior = json.loads(row['status_json']) if row['checked_at'] else {}
            preflight_only = prior.get('analysis_scope') == 'technical_preflight'
            if row['context_key'] != context or preflight_only:
                con.execute('UPDATE analysis_snapshots SET due_at=0 WHERE symbol=? AND timeframe=?',(symbol,timeframe))
            same = row['context_key'] == context
        self.wake.set()
        status = prior if same else {}
        age = now-row['checked_at'] if row['checked_at'] else None
        if not same or preflight_only or age is None or age > self.seconds[timeframe]*3:
            status = {'state':'analysis_queued','reason':'analysis_queued','exact':False}
        status.update(snapshot_age_seconds=round(age,1) if age is not None else None,
                      processing=not same or preflight_only or row['due_at']<=now or row['lease_until']>now,
                      background_analysis=True)
        return status

    @staticmethod
    def _coverage_lane(frame, session):
        if session:
            return 'session'
        if frame == '1':
            return 'm1'
        return 'short' if frame in SHORT_COVERAGE_FRAMES else 'long'

    def _claim_coverage(self, con, eligible, now, one_minute, extra_markets, coverage_lane=None):
        def available(frame, session):
            if coverage_lane is not None:
                if self._coverage_lane(frame, session) != coverage_lane or now < self.catalog_next[coverage_lane]:
                    return False
            elif now < self.coverage_next[frame == '1']:
                return False
            return not session or (now >= self.session_coverage_next and (
                self.session_coverage_lane in (None, frame == '1') or now >= self.session_coverage_next + 900))

        candidates = [(symbol, frame, session) for symbol, frame, session in eligible
                      if (one_minute is None or (frame == '1') == one_minute)
                      and (symbol, frame) not in extra_markets and available(frame, session)]
        if not candidates:
            return None
        # Most claims favour a market that has missed more candle windows.
        # Reserve one of every four claims for the oldest check in the lane.
        priority = ''
        priority_params = ()
        if self.deadline_coverage and coverage_lane is not None:
            priority = ENTRY_REVIEW_PRIORITY
            priority_params = (now,)
        if coverage_lane in {'short', 'long'} and self.catalog_claims[coverage_lane] % OLDEST_CATALOG_TURN != OLDEST_CATALOG_TURN - 1:
            priority += '(?-COALESCE(a.checked_at,0))*1.0/c.seconds DESC,'
            priority_params += (now,)
        values = ','.join('(?,?,?,?,?)' for _ in candidates)
        params = [value for rank, row in enumerate(candidates)
                  for value in (*row, self.seconds[row[1]], rank)]
        picked = con.execute(f'''WITH coverage(symbol,timeframe,session,seconds,rank) AS (VALUES {values})
            SELECT c.symbol,c.timeframe,c.session FROM coverage c
            LEFT JOIN analysis_snapshots a USING(symbol,timeframe)
            WHERE COALESCE(a.due_at,0)<=? AND COALESCE(a.lease_until,0)<=?
              AND NOT EXISTS(SELECT 1 FROM analysis_watchlist w JOIN users u ON u.id=w.user_id
                  WHERE w.symbol=c.symbol AND w.timeframe=c.timeframe AND {RUNNABLE_WATCH})
            ORDER BY {priority}COALESCE(a.checked_at,0),COALESCE(a.due_at,0),c.rank LIMIT 1''',
            (*params, now, now, *priority_params)).fetchone()
        if picked is None:
            return None
        symbol, frame, session = picked
        if coverage_lane is None:
            self.coverage_next[frame == '1'] = now + (12 if frame == '1' else 24)
        else:
            self.catalog_next[coverage_lane] = now + COVERAGE_INTERVALS[coverage_lane]
            self.catalog_claims[coverage_lane] += 1
        if session:
            self.session_coverage_next = now + COVERAGE_INTERVALS['session']
            self.session_coverage_lane = frame != '1'
        con.execute('INSERT OR IGNORE INTO analysis_snapshots(symbol,timeframe) VALUES(?,?)', (symbol,frame))
        return con.execute('SELECT * FROM analysis_snapshots WHERE symbol=? AND timeframe=?', (symbol,frame)).fetchone()

    def run_once(self, *, one_minute=None, coverage_lane=None):
        """Process a due frame; background runners claim separate frame groups."""
        now = self.clock()
        lease_until = now + 600
        if coverage_lane in COVERAGE_INTERVALS and now < self.catalog_next[coverage_lane]:
            return False
        groups = (False, True) if one_minute is None else (one_minute,)
        if coverage_lane is None:
            catalog_due = any(now >= self.coverage_next[group] for group in groups)
        else:
            catalog_due = coverage_lane != 'watch' and now >= self.catalog_next[coverage_lane]
        eligible = self.coverage() if self.coverage and self.preflight and catalog_due else ()
        if coverage_lane in COVERAGE_INTERVALS and not eligible:
            return False
        extra = self.extra_watch() if self.extra_watch else []
        markets = sorted({(item['symbol'], item['timeframe']) for item in extra
                          if one_minute is None or (item['timeframe'] == '1') == one_minute})
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            if coverage_lane in COVERAGE_INTERVALS:
                row = None
                broad = self._claim_coverage(con, eligible, now, one_minute, set(markets), coverage_lane)
            else:
                for symbol, frame in markets:
                    con.execute('INSERT OR IGNORE INTO analysis_snapshots(symbol,timeframe) VALUES(?,?)', (symbol,frame))
                additional = ''.join(' OR (a.symbol=? AND a.timeframe=?)' for _ in markets)
                extra_args = [value for market in markets for value in market]
                priority = ENTRY_REVIEW_PRIORITY if self.deadline_coverage else ''
                priority_params = (now,) if priority else ()
                if self.deadline_coverage and coverage_lane == 'watch' and one_minute is not True:
                    priority += WATCH_CANDLE_PRIORITY
                    priority_params += (now, now)
                row = con.execute(f"""SELECT a.* FROM analysis_snapshots a WHERE a.due_at<=? AND a.lease_until<=?
                    AND (? IS NULL OR (a.timeframe='1')=?)
                    AND (EXISTS(SELECT 1 FROM analysis_watchlist w JOIN users u ON u.id=w.user_id
                     WHERE w.symbol=a.symbol AND w.timeframe=a.timeframe AND {RUNNABLE_WATCH})"""
                    + additional + f') ORDER BY {priority}a.due_at,a.checked_at LIMIT 1',
                    (now,now,one_minute,one_minute,*extra_args,*priority_params)).fetchone()
                broad = None
                if coverage_lane is None and (row is None or
                        self.watch_claims[row['timeframe'] == '1'] >= MAX_CONSECUTIVE_WATCH_CLAIMS):
                    lane = row['timeframe'] == '1' if row is not None else one_minute
                    broad = self._claim_coverage(con, eligible, now, lane, set(markets))
            from_coverage = broad is not None
            if broad is not None:
                row = broad
            if not row: return False
            row = dict(row)
            lane = row['timeframe'] == '1'
            if coverage_lane is None:
                self.watch_claims[lane] = (0 if from_coverage else
                    min(self.watch_claims[lane] + 1, MAX_CONSECUTIVE_WATCH_CLAIMS))
            con.execute('UPDATE analysis_snapshots SET lease_until=? WHERE symbol=? AND timeframe=?',(lease_until,row['symbol'],row['timeframe']))
        try:
            context = self.context()
            if not isinstance(context, str):
                raise TypeError('invalid_analysis_context')
        except Exception as exc:
            self.last_error = type(exc).__name__
            with self.db() as con:
                con.execute("""UPDATE analysis_snapshots SET due_at=?,lease_until=0
                    WHERE symbol=? AND timeframe=? AND lease_until=?""",
                    (self.clock()+5,row['symbol'],row['timeframe'],lease_until))
            return True
        signal = None
        seconds = self.seconds[row['timeframe']]
        screened = from_coverage
        try:
            if from_coverage:
                status = self.preflight(row['symbol'], row['timeframe'])
                if status.get('technical_ready') is True:
                    anchor = int(status.get('last_closed_time') or 0)
                    if coverage_lane is None or (anchor and anchor + seconds <= self.clock() < anchor + 2 * seconds):
                        screened = False
                    else:
                        status = {**status, 'state':'stale_market_data', 'technical_ready':False,
                                  'reason':'last_closed_candle_is_too_old', 'exact':False}
            if not screened:
                signal, status = self.analyze(row['symbol'],row['timeframe'])
            if not isinstance(status, dict):
                raise TypeError('invalid_analysis_status')
            anchor = int(status.get('last_closed_time') or 0)
            status_json = json.dumps(status,ensure_ascii=False,allow_nan=False)
            self.last_success = self.clock(); self.last_error = ''
        except Exception as exc:
            signal = None
            anchor = 0
            status = {'state':'analysis_failed','reason':'analysis_failed','exact':False}
            if screened:
                status.update(analysis_scope='technical_preflight',entry_authority=False)
            status_json = json.dumps(status)
            self.last_error = type(exc).__name__
        completed = self.clock()
        if not screened and self.observe and completed < lease_until:
            try:
                self.observe(row['symbol'],row['timeframe'],status,signal,completed,context)
                status_json = json.dumps(status,ensure_ascii=False,allow_nan=False)
            except Exception as exc:
                status = {**json.loads(status_json), 'prospective_observation_error': type(exc).__name__}
                status_json = json.dumps(status,ensure_ascii=False,allow_nan=False)
                self.last_error = 'prospective_observation_' + type(exc).__name__
        review_window_end = (status.get('entry_freshness') or {}).get('window_ends_at')
        if review_window_end is None and anchor:
            review_window_end = anchor + 2 * seconds
        anchor = anchor or int(completed//seconds*seconds)
        due = max(completed+2, anchor+2*seconds+2)
        wait_for_candle = (self.deadline_coverage and status.get('state') == 'no_setup'
                           and status.get('technical_ready') is False and status.get('exact') is True
                           and anchor + seconds <= completed < anchor + 2 * seconds)
        if wait_for_candle:
            due = self._confirmation_due(status, completed, due)
        elif status.get('news') is not None:
            due = min(due, completed+60)
        if status.get('state') not in {'ready','no_setup'} or status.get('reason')=='higher_timeframes_incomplete':
            due = completed+60
        fast_market = coverage_lane in {'m1', 'short'} or (
            coverage_lane == 'watch' and row['timeframe'] in SHORT_COVERAGE_FRAMES | {'1'}
        )
        if screened and status.get('state') != 'no_setup':
            due = max(due, completed+300)
        if self.deadline_coverage and fast_market and (
                status.get('state') == 'stale_market_data' or transient_feed_error(status)):
            due = completed + min(seconds // 2, 60)
        review_pending = (
            status.get('reason') == 'agent_review_pending'
            or (status.get('agent_entry_review') or {}).get('selection_reason') == 'agent_review_pending'
        )
        if (self.deadline_coverage and review_pending and review_window_end is not None
                and completed + ENTRY_REVIEW_POLL_SECONDS < review_window_end):
            due = min(due, completed + ENTRY_REVIEW_POLL_SECONDS)
        if review_window_end is not None and completed + 2 < review_window_end:
            if status.get('reason') in {'direction_model_pending', 'direction_queue_busy', 'ai_decision_busy'}:
                due = min(due, completed + ENTRY_REVIEW_POLL_SECONDS)
            retry_at = status.get('ai_review_retry_at')
            if type(retry_at) in (float, int) and completed <= retry_at < review_window_end:
                due = min(due, retry_at)
        with self.db() as con:
            if screened and con.execute(f'''SELECT 1 FROM analysis_watchlist w JOIN users u ON u.id=w.user_id
                                        WHERE w.symbol=? AND w.timeframe=? AND {RUNNABLE_WATCH} LIMIT 1''',
                                        (row['symbol'],row['timeframe'])).fetchone():
                # A viewer may have requested this market while preflight held its lease.
                due = completed
            recorded = con.execute("""UPDATE analysis_snapshots SET context_key=?,status_json=?,checked_at=?,due_at=?,lease_until=0
                WHERE symbol=? AND timeframe=? AND lease_until=?""",
                (context,status_json,completed,due,row['symbol'],row['timeframe'],lease_until)).rowcount
            if recorded:
                self._audit(con, row, status, now, completed, 'preflight' if screened else
                            'catalog_entry' if from_coverage else 'watch_entry')
            con.execute("""DELETE FROM analysis_snapshots WHERE checked_at<? AND lease_until<=?
                AND NOT EXISTS(SELECT 1 FROM analysis_watchlist w WHERE w.symbol=analysis_snapshots.symbol AND w.timeframe=analysis_snapshots.timeframe)""",
                (completed-86400,completed))
        return True

    def run(self, *, one_minute=None, coverage_lane=None):
        while not self.stop.is_set():
            try:
                if self.run_once(one_minute=one_minute, coverage_lane=coverage_lane): continue
            except Exception as exc:
                self.last_error = type(exc).__name__
            self.wake.wait(2); self.wake.clear()


class BacktestJobs:
    def __init__(self, db, execute, clock=time.time):
        self.db, self.execute, self.clock = db, execute, clock
        self.thread = None; self.guard = threading.Lock(); self.stop = threading.Event(); self.wake = threading.Event()

    def start(self):
        with self.guard:
            if not self.thread or not self.thread.is_alive():
                self.stop.clear()
                self.thread = threading.Thread(target=self.run,name='arash-backtest',daemon=True)
                self.thread.start()

    def submit(self, user_id, payload):
        now = self.clock(); identifier = secrets.token_urlsafe(24)
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute("UPDATE background_jobs SET status='FAILED',result_json=? WHERE status IN ('RUNNING','CANCEL_REQUESTED') AND lease_until<?",
                        (json.dumps({'error':'backtest_interrupted'}),now))
            existing = con.execute("SELECT * FROM background_jobs WHERE status IN ('QUEUED','RUNNING','CANCEL_REQUESTED') LIMIT 1").fetchone()
            if existing:
                if existing['user_id']==user_id and json.loads(existing['payload_json'])==payload:
                    return {'job_id':existing['id'],'status':existing['status'],'progress':existing['progress']},202
                return {'error':'backtest_busy'},409
            con.execute('INSERT INTO background_jobs(id,user_id,status,payload_json,created_at,updated_at) VALUES(?,?,?,?,?,?)',
                        (identifier,user_id,'QUEUED',json.dumps(payload),now,now))
            con.execute("DELETE FROM background_jobs WHERE status IN ('FAILED','CANCELLED','SUCCEEDED') AND created_at<?",(now-7*86400,))
        self.wake.set()
        return {'job_id':identifier,'status':'QUEUED','progress':0},202

    def get(self, user_id, identifier):
        with self.db() as con:
            row = con.execute('SELECT * FROM background_jobs WHERE id=? AND user_id=?',(identifier,user_id)).fetchone()
        if not row: return None
        return {'job_id':row['id'],'status':row['status'],'progress':row['progress'],'request':json.loads(row['payload_json']),**json.loads(row['result_json'])}

    def cancel(self, user_id, identifier):
        with self.db() as con:
            con.execute("UPDATE background_jobs SET status=CASE WHEN status='QUEUED' THEN 'CANCELLED' ELSE 'CANCEL_REQUESTED' END,updated_at=? WHERE id=? AND user_id=? AND status IN ('QUEUED','RUNNING')",(self.clock(),identifier,user_id))
        return self.get(user_id,identifier)

    def run_once(self):
        now = self.clock()
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute("UPDATE background_jobs SET status='FAILED',result_json=?,updated_at=?,lease_until=0 WHERE status IN ('RUNNING','CANCEL_REQUESTED') AND lease_until<?", (json.dumps({'error':'backtest_interrupted'}),now,now))
            row = con.execute("SELECT * FROM background_jobs WHERE status='QUEUED' ORDER BY created_at LIMIT 1").fetchone()
            if not row: return False
            row = dict(row)
            con.execute("UPDATE background_jobs SET status='RUNNING',lease_until=?,updated_at=? WHERE id=?",(now+1800,now,row['id']))
        def progress(value):
            with self.db() as con:
                con.execute('UPDATE background_jobs SET progress=?,updated_at=?,lease_until=? WHERE id=?',(max(0,min(99,int(value))),self.clock(),self.clock()+1800,row['id']))
        def cancelled():
            state = self.get(row['user_id'],row['id'])
            return self.stop.is_set() or state is None or state['status']=='CANCEL_REQUESTED'
        try:
            result = self.execute(row['user_id'],json.loads(row['payload_json']),progress,cancelled)
            state = 'CANCELLED' if cancelled() else 'FAILED' if result.get('error') else 'SUCCEEDED'
        except Exception:
            result, state = {'error':'backtest_failed'},'FAILED'
        if state=='CANCELLED': result={'error':'backtest_cancelled'}
        with self.db() as con:
            con.execute('UPDATE background_jobs SET status=?,result_json=?,progress=?,updated_at=?,lease_until=0 WHERE id=?',
                (state,json.dumps(result,ensure_ascii=False,allow_nan=False),100 if state=='SUCCEEDED' else 0,self.clock(),row['id']))
        return True

    def run(self):
        while not self.stop.is_set():
            try:
                if self.run_once(): continue
            except Exception:
                pass
            self.wake.wait(2); self.wake.clear()
