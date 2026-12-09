"""A bounded single-target Forward collector, independent of live publication."""
from contextlib import closing
import copy
import sqlite3
import threading
import time

from evidence_lab import budget_receipt
from execution_costs import cost_breakdown
from low_tf_runtime import SYMBOL, TWELVE_DATA_JOB_INTERVAL, _venues, _weekend, catalog
from market_feeds import CRYPTO_VENUES, FeedRouter
import single_target_forward as study
from timeframes import SIGNAL_TIMEFRAMES, TIMEFRAME_SECONDS


POLL_SECONDS = 15
FAILED_JOB_RETRY = 60
OFFSET_JOB_RETRY_CAP = 900
STATES = {
    'single_target_waiting_for_close', 'single_target_history_gap',
    'single_target_history_unavailable', 'single_target_feed_unavailable',
    'single_target_source_changed', 'single_target_cost_invalid',
    study.SESSION_CALENDAR_REQUIRED,
}


class SingleTargetRuntime:
    def __init__(self, core, *, enabled, clock=time.time, router=None):
        self.core, self.enabled, self.clock = core, enabled, clock
        self.router = router if router is not None else FeedRouter(clock=clock)
        self.markets = catalog(core)
        self._priority = [(SYMBOL, frame) for frame in SIGNAL_TIMEFRAMES] if SYMBOL in self.markets else []
        self._rotation = [(symbol, frame) for frame in SIGNAL_TIMEFRAMES
                          for symbol in self.markets if symbol != SYMBOL]
        self._priority_cursor = self._rotation_cursor = 0
        self._prefer_priority = True
        self._due, self._state = {}, {}
        self._pins, self._venue_index = {}, {}
        self._loaded_pins = False
        self._next_twelve_data = 0
        self._guard = threading.RLock()
        self.thread = None

    def _restore(self):
        if self._loaded_pins:
            return
        path = self.core.DB_PATH.parent / 'single_target_forward.db'
        if path.is_file():
            with closing(study.connection(self.core)) as con, con:
                study.init_tables(con)
                for row in con.execute('''SELECT symbol,provider FROM single_target_cohorts
                        WHERE last_origin>0 ORDER BY last_origin DESC LIMIT 250'''):
                    self._pins.setdefault(row['symbol'], row['provider'])
        self._loaded_pins = True

    def _provider(self, symbol, config):
        choices = _venues(symbol, config)
        if not choices:
            return None
        pin = self._pins.get(symbol)
        if pin in choices:
            return pin
        return choices[self._venue_index.get(symbol, 0) % len(choices)]

    def state(self, symbol):
        config = self.core.get_market_data_config()
        now = self.clock()
        with self._guard:
            provider = self._provider(symbol, config)
            frame_state = {}
            for frame in SIGNAL_TIMEFRAMES:
                if not provider:
                    result = {'state': 'unavailable', 'reason': 'direct_market_source_unconfigured'}
                elif study.needs_session_calendar(symbol, provider, frame):
                    result = {'state': 'unavailable', 'reason': study.SESSION_CALENDAR_REQUIRED}
                elif provider not in CRYPTO_VENUES and _weekend(now):
                    result = {'state': 'waiting', 'reason': 'market_session_closed'}
                else:
                    result = copy.deepcopy(self._state.get((symbol, frame), {'state': 'queued'}))
                frame_state[frame] = {'provider': provider, **result}
        return {'enabled': self.enabled, 'running': bool(self.thread and self.thread.is_alive()),
                'frames': frame_state, 'research_only': True, 'entry_authority': False}

    def _observation(self, symbol, frame, provider, config):
        checked_at = self.clock()
        with self.router.closed_history(), self.router.pin(provider):
            raw = self.router.load(symbol, frame, config, minimum_closed=study.DECISION_BARS)
        source = self.core.history_source_id(symbol, frame, provider, config)
        if (raw.get('provider_key') != provider or raw.get('usable_for_signal') is not True
                or raw.get('history_source_id') != source):
            raise ValueError('single_target_feed_unavailable')
        now = self.clock()
        frame_seconds = TIMEFRAME_SECONDS[frame]
        candles = self.core.closed_candles(raw.get('candles') or [], frame, now)
        if len(candles) < study.DECISION_BARS:
            raise ValueError('single_target_history_unavailable')
        origin = candles[-1]['time'] + frame_seconds
        # Never accept the close of a bar from a request that began while that bar was forming.
        if raw.get('requested_at', 0) < origin + study.SETTLEMENT_SECONDS:
            raise ValueError('single_target_waiting_for_close')
        if self.core.history_source_id(symbol, frame, provider, self.core.get_market_data_config()) != source:
            raise ValueError('single_target_source_changed')
        profile = self.core.EXECUTION_SETTINGS.read()
        if self.core.EXECUTION_SETTINGS.state() == 'invalid':
            raise ValueError('single_target_cost_invalid')
        context = {'symbol': symbol, 'timeframe': frame, 'provider': provider, 'source_id': source}
        costs = cost_breakdown(None, context, profile, fallback_bps=self.core.configured_engine_cost_bps(), now=checked_at)
        cost = budget_receipt(costs, profile)['model_budget_bps']
        with closing(study.connection(self.core)) as con, con:
            study.init_tables(con)
            return study.observe(con, context=context, candles=candles, now=now, cost_bps=cost)

    def _try(self, key, config, now):
        if now < self._due.get(key, 0):
            return False
        symbol, frame = key
        seconds = TIMEFRAME_SECONDS[frame]
        provider = self._provider(symbol, config)
        if provider is None or (provider not in CRYPTO_VENUES and _weekend(now)):
            return False
        if study.needs_session_calendar(symbol, provider, frame):
            # Skip unsupported new opportunities, but let any frozen Ready87
            # pairs settle on their original feed if the full path exists.
            pending = None
            if (self.core.DB_PATH.parent / 'single_target_forward.db').is_file():
                source = self.core.history_source_id(symbol, frame, provider, config)
                context = {'symbol': symbol, 'timeframe': frame, 'provider': provider, 'source_id': source}
                with closing(study.connection(self.core)) as con:
                    pending = study.oldest_pending_open(con, context)
            if pending is None:
                self._due[key] = now + OFFSET_JOB_RETRY_CAP
                return False
        if provider == 'TWELVEDATA':
            if now < self._next_twelve_data:
                return False
            self._next_twelve_data = now + TWELVE_DATA_JOB_INTERVAL
        if provider in CRYPTO_VENUES and now % seconds < study.SETTLEMENT_SECONDS:
            self._due[key] = int(now) // seconds * seconds + study.SETTLEMENT_SECONDS
            return False
        try:
            record = self._observation(symbol, frame, provider, config)
        except Exception as exc:
            # Do not log credential-bearing request exceptions or affect the live feed.
            raw_reason = str(exc) if type(exc) is ValueError else ''
            reason = raw_reason if raw_reason in STATES else 'single_target_observation_error'
            record = {'state': 'waiting', 'reason': reason}
            if reason == 'single_target_feed_unavailable':
                with self._guard:
                    if self._pins.get(symbol) not in _venues(symbol, config):
                        self._venue_index[symbol] = self._venue_index.get(symbol, 0) + 1
        finished = self.clock()
        done = record['state'] != 'waiting'
        if done:
            self._due[key] = record['origin'] + seconds + study.SETTLEMENT_SECONDS
        else:
            # An unsupported source has a cheap bounded retry. Offset venue bars
            # may close off the epoch grid, so keep a bounded confirmation poll.
            self._due[key] = finished + max(FAILED_JOB_RETRY, min(OFFSET_JOB_RETRY_CAP, seconds / 10))
        with self._guard:
            if done:
                self._pins[symbol] = provider
            self._state[key] = {
                'state': 'collecting' if done else 'waiting', 'provider': provider,
                'reason': record.get('reason'), 'origin': record.get('origin'), 'checked_at': finished,
            }
        return True

    def _scan(self, jobs, cursor_name, config, now):
        cursor = getattr(self, cursor_name)
        for _ in jobs:
            key = jobs[cursor]
            cursor = (cursor + 1) % len(jobs)
            if self._try(key, config, now):
                setattr(self, cursor_name, cursor)
                return True
        return False

    def tick(self):
        if not self.enabled:
            return False
        with self._guard:
            self._restore()
        config, now = self.core.get_market_data_config(), self.clock()
        priority = (self._priority, '_priority_cursor')
        rotation = (self._rotation, '_rotation_cursor')
        queues = (priority, rotation) if self._prefer_priority else (rotation, priority)
        for jobs, cursor in queues:
            if self._scan(jobs, cursor, config, now):
                self._prefer_priority = cursor == '_rotation_cursor'
                return True
        return False

    def _worker(self):
        while not self.core.TRACKER_STOP.is_set():
            try:
                self.tick()
            except (OSError, ValueError, sqlite3.Error):
                # Transient configuration or storage errors are retried next tick.
                pass
            self.core.TRACKER_STOP.wait(POLL_SECONDS)

    def start(self):
        with self._guard:
            if self.enabled and not (self.thread and self.thread.is_alive()):
                self.thread = threading.Thread(target=self._worker, name='arash-single-target-forward', daemon=True)
                self.thread.start()
        return self.thread

