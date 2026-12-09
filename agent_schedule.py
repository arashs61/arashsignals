"""Durable admission pacing for advisory AI; physical calls own the quota.

This ledger reserves a *planned* call envelope only for coordination. It never
increments request_limits, grants extra calls, retries a paid failed snapshot,
or confers entry authority. AgentRuntime still applies its global run lease,
role limits and atomic shared quotas before every HTTP dispatch.

Automatic assessments get one UTC slot every eight hours and rotate through
the least recently served watched markets. They leave twelve shared calls for
new entry/news events and recovery. Server-authorized entry or manual requests
bypass the routine timetable, but can never bypass the shared account caps.
"""
from __future__ import annotations

import hashlib
import json
import math
import secrets
import time
from typing import Literal

from request_limits import RequestLimits, effective_limit, init_tables as init_limit_tables
from timeframes import TIMEFRAME_SECONDS


Mode = Literal['automatic', 'entry', 'manual', 'conflict']
DAY_SECONDS = 86400
SLOT_SECONDS = 8 * 3600
MINIMUM_CALLS = 8
PLANNED_CALLS = 12
PRIORITY_RESERVE = 12
LEASE_SECONDS = 420
MINIMUM_START_SECONDS = 60
ONE_MINUTE_ENTRY_MINIMUM_START_SECONDS = 35
REVISION = 'utc_paced_admissions_v55'
ACTIVE = ('claimed', 'pending')


def _hash(value):
    return hashlib.sha256(str(value).encode('utf-8')).hexdigest()


def init_tables(con):
    init_limit_tables(con)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS agent_schedule_claims(
      id TEXT PRIMARY KEY,actor_hash TEXT NOT NULL,input_hash TEXT NOT NULL,
      symbol TEXT NOT NULL,timeframe TEXT NOT NULL,mode TEXT NOT NULL,
      bucket INTEGER NOT NULL,slot INTEGER NOT NULL,state TEXT NOT NULL,
      lease_token TEXT NOT NULL,lease_until REAL NOT NULL,
      planned_calls INTEGER NOT NULL,actual_calls INTEGER NOT NULL DEFAULT 0,
      run_id TEXT NOT NULL DEFAULT '',reason TEXT NOT NULL DEFAULT '',
      created_at REAL NOT NULL,updated_at REAL NOT NULL,
      UNIQUE(actor_hash,input_hash));
    CREATE INDEX IF NOT EXISTS idx_agent_schedule_active
      ON agent_schedule_claims(state,lease_until);
    CREATE INDEX IF NOT EXISTS idx_agent_schedule_slots
      ON agent_schedule_claims(actor_hash,bucket,slot,mode,state);
    CREATE INDEX IF NOT EXISTS idx_agent_schedule_fairness
      ON agent_schedule_claims(actor_hash,symbol,timeframe,mode,created_at);
    """)


def _market(symbol, timeframe):
    if (not isinstance(symbol, str) or not symbol.strip() or len(symbol) > 120
            or not isinstance(timeframe, str) or not timeframe.strip()
            or len(timeframe) > 30):
        raise ValueError('invalid schedule market')
    return symbol.strip().upper(), timeframe.strip()


def _input_hash(value):
    raw = json.dumps(value, sort_keys=True, allow_nan=False,
                     ensure_ascii=False, separators=(',', ':'))
    if not raw or len(raw.encode('utf-8')) > 180000:
        raise ValueError('invalid schedule input')
    return _hash(raw)


def _limit(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 1000000:
        raise ValueError('invalid schedule quota')
    return value


class BudgetScheduler:
    """Call claim, dispatch once, then bind the returned runtime identifier.

    A claim response with ``admitted=True`` contains a private lease ``token``
    and a bounded ``max_calls`` to pass to AgentRuntime.request. Bind pending or
    terminal runtime rows immediately; future claims reconcile those rows after
    process restarts. A known local rejection with zero dispatches may release
    the claim. A paid failure/unknown crash stays deduplicated for that input.
    ``report`` is read-only and contains no token or raw account identity.
    """
    def __init__(self, db_factory, *, clock=time.time):
        self.db, self.clock = db_factory, clock
        with self.db() as con:
            init_tables(con)

    @staticmethod
    def _has_runtime(con):
        return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_runs'").fetchone())

    def _reconcile(self, con, now):
        rows = con.execute("SELECT * FROM agent_schedule_claims WHERE state IN ('claimed','pending')").fetchall()
        has_runtime = self._has_runtime(con)
        for row in rows:
            run = con.execute('SELECT state,total_llm_calls,lease_until FROM agent_runs WHERE id=?',
                              (row['run_id'],)).fetchone() if has_runtime and row['run_id'] else None
            if run and run['state'] != 'pending':
                terminal = 'completed' if run['state'] in ('complete', 'completed') else 'error'
                con.execute('UPDATE agent_schedule_claims SET state=?,actual_calls=?,lease_until=0,reason=?,updated_at=? WHERE id=?',
                            (terminal, max(0, int(run['total_llm_calls'])), 'runtime_' + run['state'], now, row['id']))
            elif run and run['state'] == 'pending' and run['lease_until'] > now:
                # The runtime, rather than this scheduling lease, owns any
                # already-dispatched provider work and its per-role leases.
                con.execute('UPDATE agent_schedule_claims SET state=\'pending\',actual_calls=?,lease_until=?,updated_at=? WHERE id=?',
                            (max(0, int(run['total_llm_calls'])), run['lease_until'], now, row['id']))
            elif row['lease_until'] <= now:
                # Unknown dispatch after a crash is not safe to retry with a
                # fresh paid run. Keep the immutable input tombstone.
                con.execute("UPDATE agent_schedule_claims SET state='abandoned',actual_calls=?,lease_until=0,reason='schedule_lease_expired',updated_at=? WHERE id=?",
                            (max(row['actual_calls'], int(run['total_llm_calls']) if run else 0), now, row['id']))

    def _budget(self, con, actor, user_day, central_day, agent_day, now):
        bucket = int(now // DAY_SECONDS)
        account = RequestLimits.identity(actor)
        windows = [('user', 'ai_user_day', actor, user_day),
                   ('central', 'ai_central_day', 'central', central_day),
                   ('agent', 'ai_agent_day', 'agents', agent_day)]
        result = {'user_base': user_day, 'bucket': bucket,
                  'resets_at': (bucket + 1) * DAY_SECONDS,
                  'minimum_calls': MINIMUM_CALLS, 'planned_calls': PLANNED_CALLS,
                  'priority_reserve': PRIORITY_RESERVE}
        remaining = []
        for label, scope, identity, base in windows:
            cap = effective_limit(con, scope, identity, base, DAY_SECONDS, now)
            row = con.execute('SELECT count FROM request_limits WHERE scope=? AND identity=? AND bucket=?',
                              (scope, RequestLimits.identity(identity), bucket)).fetchone()
            used = max(0, int(row['count'])) if row else 0
            reserved_row = con.execute("SELECT COALESCE(SUM(MAX(planned_calls-actual_calls,0)),0) AS calls FROM agent_schedule_claims WHERE state IN ('claimed','pending') AND lease_until>?" +
                                       (' AND actor_hash=?' if label == 'user' else ''),
                                       (now, account) if label == 'user' else (now,)).fetchone()
            reserved = int(reserved_row['calls'])
            available = max(0, cap - used)
            result.update({label + '_limit': cap, label + '_used': used,
                           label + '_remaining': available,
                           label + '_reserved': reserved})
            remaining.append(max(0, available - reserved))
        result['available_calls'] = min(remaining)
        result['temporary_bonus'] = max(0, result['user_limit'] - user_day)
        result['temporary_bonus_expires_at'] = result['resets_at'] if result['temporary_bonus'] else None
        result['quota_accounting'] = 'physical_http_dispatch_only'
        return result

    @staticmethod
    def _watches(watched):
        markets = set()
        for row in watched or []:
            if isinstance(row, dict):
                markets.add(_market(row.get('symbol'), str(row.get('timeframe', ''))))
            elif isinstance(row, (list, tuple)) and len(row) == 2:
                markets.add(_market(row[0], str(row[1])))
            else:
                raise ValueError('invalid watched market')
        return sorted(markets)

    def _turn(self, con, actor_hash, watched, bucket):
        last = {(row['symbol'], row['timeframe']): row['served_at'] for row in con.execute(
            "SELECT symbol,timeframe,MAX(created_at) AS served_at FROM agent_schedule_claims WHERE actor_hash=? AND mode='automatic' AND state!='released' GROUP BY symbol,timeframe", (actor_hash,))}
        # Rotate ties deterministically by UTC date; once served, persisted
        # least-recently-served order takes precedence over the tie breaker.
        offset = bucket % len(watched)
        rotated = watched[offset:] + watched[:offset]
        return min(rotated, key=lambda market: (last.get(market, 0), rotated.index(market)))

    @staticmethod
    def _result(reason, budget, next_due_at, **extra):
        return {'state': 'holding', 'admitted': False, 'reason': reason,
                'next_due_at': next_due_at, 'budget': budget,
                'entry_authority': False, 'revision': REVISION, **extra}

    def claim(self, actor, symbol, timeframe, input_key, *, mode: Mode = 'automatic',
              watched=None, user_day=40, central_day=100, agent_day=60,
              deadline=None, priority_reason=''):
        """Atomically admit one fresh frozen snapshot without spending quota.

        ``mode='entry'`` is only for server-verified new pre-entry conditions or
        a changed critical-news event; this class never decides that eligibility.
        ``input_key`` must bind the exact evidence, configuration and context,
        including the triggering event, not merely symbol or candle time.
        """
        if mode not in ('automatic', 'entry', 'manual', 'conflict'):
            raise ValueError('invalid schedule mode')
        if priority_reason not in ('', 'entry_ready', 'critical_news', 'independent_disagreement'):
            raise ValueError('invalid priority reason')
        if priority_reason and mode not in {'entry','conflict'}:
            raise ValueError('priority event requires entry mode')
        if mode=='conflict' and priority_reason!='independent_disagreement':
            raise ValueError('conflict requires a verified independent disagreement')
        if mode=='entry' and priority_reason=='independent_disagreement':
            raise ValueError('disagreement is not entry authorization')
        symbol, timeframe = _market(symbol, timeframe)
        user_day, central_day, agent_day = map(_limit, (user_day, central_day, agent_day))
        now = self.clock()
        if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now) or now < 0:
            raise ValueError('invalid schedule clock')
        if deadline is not None and (isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or not math.isfinite(deadline)):
            raise ValueError('invalid schedule deadline')
        actor_hash = RequestLimits.identity(actor)
        digest = _input_hash({'symbol': symbol, 'timeframe': timeframe, 'input': input_key})
        identifier = _hash(actor_hash + ':' + digest)
        bucket, slot = int(now // DAY_SECONDS), int(now % DAY_SECONDS // SLOT_SECONDS)
        end = (bucket + 1) * DAY_SECONDS
        lease_until = min(now + LEASE_SECONDS, end, deadline if deadline is not None else end)
        # A confirmed 1m candle has at most one minute left at the time we
        # see it. Use a smaller admission floor for this entry event while
        # keeping the original candle deadline and the same call budget.
        minimum_start = (ONE_MINUTE_ENTRY_MINIMUM_START_SECONDS
                         if mode == 'entry' and timeframe == '1' and deadline is not None
                         else MINIMUM_START_SECONDS)
        markets = self._watches(watched) if watched is not None else [(symbol, timeframe)]
        if mode == 'automatic':
            # Routine analysis starts after the candle closes. A frame no longer
            # than the minimum start window can never take its rotation turn.
            markets = [market for market in markets
                       if TIMEFRAME_SECONDS.get(market[1], MINIMUM_START_SECONDS + 1) > MINIMUM_START_SECONDS]
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            self._reconcile(con, now)
            budget = self._budget(con, actor, user_day, central_day, agent_day, now)
            existing = con.execute('SELECT * FROM agent_schedule_claims WHERE id=?', (identifier,)).fetchone()
            if existing and existing['state'] != 'released':
                return self._result('schedule_input_already_' + existing['state'], budget,
                                    existing['lease_until'] if existing['state'] in ACTIVE else None,
                                    claim_id=identifier, run_id=existing['run_id'], input_state=existing['state'])
            if existing and existing['updated_at'] + 30 > now:
                return self._result('schedule_local_cooldown', budget, existing['updated_at'] + 30)
            if lease_until - now < minimum_start:
                return self._result('schedule_deadline_too_close', budget, end if end - now < minimum_start else None)
            if con.execute("SELECT 1 FROM agent_schedule_claims WHERE state IN ('claimed','pending') AND lease_until>? LIMIT 1", (now,)).fetchone():
                due = con.execute("SELECT MIN(lease_until) AS due FROM agent_schedule_claims WHERE state IN ('claimed','pending') AND lease_until>?", (now,)).fetchone()['due']
                return self._result('schedule_run_in_progress', budget, min(due, now + 30))
            if budget['available_calls'] < MINIMUM_CALLS:
                return self._result('schedule_shared_budget', budget, end)
            if mode == 'automatic':
                if not markets or (symbol, timeframe) not in markets:
                    return self._result('schedule_not_watched', budget, None)
                occupied = con.execute("SELECT 1 FROM agent_schedule_claims WHERE actor_hash=? AND bucket=? AND slot=? AND mode='automatic' AND state!='released' LIMIT 1",
                                       (actor_hash, bucket, slot)).fetchone()
                next_slot = min(end, bucket * DAY_SECONDS + (slot + 1) * SLOT_SECONDS)
                if occupied:
                    return self._result('schedule_routine_paced', budget, next_slot)
                if budget['available_calls'] < PLANNED_CALLS + PRIORITY_RESERVE:
                    return self._result('schedule_priority_reserve', budget, end)
                turn = self._turn(con, actor_hash, markets, bucket)
                if (symbol, timeframe) != turn:
                    return self._result('schedule_watched_market_turn', budget, now + 30,
                                        scheduled_market={'symbol': turn[0], 'timeframe': turn[1]})
            if mode=='conflict':
                if con.execute("SELECT 1 FROM agent_schedule_claims WHERE actor_hash=? AND bucket=? AND mode='conflict' AND state!='released' LIMIT 1",(actor_hash,bucket)).fetchone():
                    return self._result('schedule_conflict_daily_limit',budget,end)
                # A diagnostic disagreement cannot consume the last complete
                # entry review. Admission still spends no physical API calls.
                if budget['available_calls'] < PLANNED_CALLS+MINIMUM_CALLS:
                    return self._result('schedule_conflict_entry_reserve',budget,end)
            planned = min(PLANNED_CALLS, budget['available_calls']-(MINIMUM_CALLS if mode=='conflict' else 0))
            token = secrets.token_hex(24)
            values = (identifier, actor_hash, digest, symbol, timeframe, mode,
                      bucket, slot, 'claimed', token, lease_until, planned, 0, '',
                      priority_reason or mode, now, now)
            if existing:
                con.execute('DELETE FROM agent_schedule_claims WHERE id=? AND state=\'released\'', (identifier,))
            con.execute('INSERT INTO agent_schedule_claims VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', values)
            return {'state': 'scheduled', 'admitted': True, 'reason': 'schedule_' + (priority_reason or mode),
                    'claim_id': identifier, 'token': token, 'lease_until': lease_until,
                    'max_calls': planned, 'next_due_at': None, 'budget': budget,
                    'entry_authority': False, 'revision': REVISION}

    def bind(self, token, run_id):
        """Attach the durable runtime row; reconcile its terminal status now."""
        if not isinstance(run_id, str) or not run_id or len(run_id) > 128:
            raise ValueError('invalid runtime identifier')
        now = self.clock()
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute("SELECT id FROM agent_schedule_claims WHERE lease_token=? AND state IN ('claimed','pending') AND lease_until>?", (token, now)).fetchone()
            if not row:
                return False
            con.execute("UPDATE agent_schedule_claims SET state='pending',run_id=?,updated_at=? WHERE id=?", (run_id, now, row['id']))
            self._reconcile(con, now)
            return True

    def settle(self, token, *, state, actual_calls):
        """Finish an injected/test runtime; never alter shared quota counters.

        Production should prefer ``bind`` and reconciliation from agent_runs,
        the source of truth for physical calls. Even a zero-call terminal error
        keeps the frozen-input tombstone; ``release`` is for known non-starts.
        """
        if state not in ('complete', 'completed', 'error', 'stale') or isinstance(actual_calls, bool) or not isinstance(actual_calls, int) or not 0 <= actual_calls <= PLANNED_CALLS:
            raise ValueError('invalid schedule settlement')
        now = self.clock()
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            return bool(con.execute("UPDATE agent_schedule_claims SET state=?,actual_calls=?,lease_until=0,reason=?,updated_at=? WHERE lease_token=? AND state IN ('claimed','pending') AND lease_until>? AND planned_calls>=?",
                                    ('completed' if state in ('complete', 'completed') else 'error', actual_calls, 'runtime_' + state, now, token, now, actual_calls)).rowcount)

    def release(self, token, *, reason):
        """Release only a verified local zero-dispatch rejection, with cooldown.

        A bound runtime must exist and show zero calls and a non-running state;
        a pending/paid run cannot be cancelled by releasing this scheduler row.
        """
        if reason not in ('busy', 'limit', 'disabled', 'unavailable', 'not_started', 'stale'):
            raise ValueError('invalid local rejection')
        now = self.clock()
        with self.db() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute("SELECT * FROM agent_schedule_claims WHERE lease_token=? AND state IN ('claimed','pending')", (token,)).fetchone()
            if not row or row['actual_calls']:
                return False
            if row['run_id']:
                run = con.execute('SELECT state,total_llm_calls FROM agent_runs WHERE id=?', (row['run_id'],)).fetchone() if self._has_runtime(con) else None
                if not run or run['state'] == 'pending' or run['total_llm_calls']:
                    return False
            con.execute("UPDATE agent_schedule_claims SET state='released',lease_until=0,reason=?,updated_at=? WHERE id=?", (reason, now, row['id']))
            return True

    def report(self, actor, *, user_day=40, central_day=100, agent_day=60):
        """Read-only status; no initialization, settlement, dispatch or grant."""
        user_day, central_day, agent_day = map(_limit, (user_day, central_day, agent_day))
        now, actor_hash = self.clock(), RequestLimits.identity(actor)
        bucket = int(now // DAY_SECONDS)
        slot = int(now % DAY_SECONDS // SLOT_SECONDS)
        with self.db() as con:
            budget = self._budget(con, actor, user_day, central_day, agent_day, now)
            rows = con.execute("SELECT symbol,timeframe,mode,state,planned_calls,actual_calls,run_id,reason,created_at,updated_at,lease_until FROM agent_schedule_claims WHERE actor_hash=? AND bucket=? ORDER BY created_at DESC LIMIT 30", (actor_hash, bucket)).fetchall()
            routine = con.execute("SELECT COUNT(*) AS n FROM agent_schedule_claims WHERE actor_hash=? AND bucket=? AND mode='automatic' AND state!='released'", (actor_hash, bucket)).fetchone()['n']
            current_used = con.execute("SELECT 1 FROM agent_schedule_claims WHERE actor_hash=? AND bucket=? AND slot=? AND mode='automatic' AND state!='released' LIMIT 1", (actor_hash, bucket, slot)).fetchone()
        due = bucket * DAY_SECONDS + ((slot + 1) if current_used else slot) * SLOT_SECONDS
        reason, state = ('schedule_routine_paced', 'holding') if current_used else ('schedule_routine_due', 'scheduled')
        if budget['available_calls'] < MINIMUM_CALLS:
            reason, state, due = 'schedule_shared_budget', 'holding', budget['resets_at']
        elif budget['available_calls'] < PLANNED_CALLS + PRIORITY_RESERVE:
            reason, state, due = 'schedule_priority_reserve', 'holding', budget['resets_at']
        return {'revision': REVISION, 'state': state, 'reason': reason,
                'budget': budget, 'routine_interval_seconds': SLOT_SECONDS,
                'routine_slots_per_day': 3, 'routine_admissions_today': routine,
                'routine_slot': slot, 'routine_slot_starts_at': bucket * DAY_SECONDS + slot * SLOT_SECONDS,
                'routine_slot_ends_at': bucket * DAY_SECONDS + (slot + 1) * SLOT_SECONDS,
                'next_due_at': max(now, due), 'recent': [dict(row) for row in rows],
                'priority_modes': ['entry', 'manual', 'conflict'], 'entry_authority': False,
                'failed_input_paid_retries': False, 'quota_accounting': 'physical_http_dispatch_only'}
