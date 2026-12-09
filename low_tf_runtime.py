"""Bounded exact-market collection for research-only 5m and 15m studies."""
from contextlib import closing
import copy
from datetime import datetime, timezone
from functools import lru_cache
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sqlite3
import threading
import time

from evidence_lab import budget_receipt
from execution_costs import cost_breakdown
from market_feeds import CRYPTO_VENUES, FeedRouter, instrument
import low_tf_forward as study
from timeframes import TIMEFRAME_SECONDS, confirmation_frames


SYMBOL = 'BINANCE:ETHUSDT'
FRAMES = ('5', '15')
PROVIDER = 'KUCOIN'
SETTLEMENT_SECONDS = 20
RETRY_SECONDS = 45
MAX_ATTEMPTS = 2
TWELVE_DATA_JOB_INTERVAL = 900
BUILD = 'v12-ready86-all-symbol-forward'
SYMBOL_PATTERN = re.compile(r'[A-Z0-9_]{1,20}:[A-Z0-9._-]{3,35}')


class _MarketOptions(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_market = False
        self.symbols = []

    def handle_starttag(self, tag, attributes):
        if tag == 'select':
            self.in_market = dict(attributes).get('id') == 'market'
        if self.in_market and tag == 'option':
            symbol = dict(attributes).get('value') or ''
            if SYMBOL_PATTERN.fullmatch(symbol):
                self.symbols.append(symbol)

    def handle_endtag(self, tag):
        if tag == 'select':
            self.in_market = False


@lru_cache(maxsize=4)
def _catalog_at(path):
    try:
        parser = _MarketOptions()
        parser.feed(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError):
        return ()
    return tuple(dict.fromkeys(parser.symbols))


def catalog(core):
    """Read the same public catalog used by the dashboard market selector."""
    base = getattr(core, 'BASE', None)
    markets = _catalog_at(Path(base) / 'static' / 'dashboard.html') if base is not None else ()
    return markets or (SYMBOL,)


def connection(core):
    database = sqlite3.connect(core.DB_PATH.parent / 'low_tf_forward.db', timeout=5)
    database.row_factory = sqlite3.Row
    return database


def _venues(symbol, config):
    if symbol == SYMBOL:
        return (PROVIDER,)
    try:
        _, ticker, _, _, crypto = instrument(symbol)
    except ValueError:
        return ()
    if crypto:
        return (PROVIDER, *(venue for venue in CRYPTO_VENUES if venue != PROVIDER))
    venues = []
    if (config.get('oanda_token') and config.get('oanda_environment') == 'live'
            and re.fullmatch('[A-Z]{6}', ticker)):
        venues.append('OANDA')
    if config.get('provider') == 'twelvedata' and config.get('api_key'):
        venues.append('TWELVEDATA')
    return tuple(venues)


def _weekend(now):
    utc = datetime.fromtimestamp(now, timezone.utc)
    # Exact history still controls admission during partial trading sessions.
    return utc.weekday() == 5 or (utc.weekday() == 6 and utc.hour < 20)


class LowTimeframeRuntime:
    def __init__(self, core, *, enabled, clock=time.time, router=None):
        self.core = core
        self.enabled = enabled
        self.clock = clock
        self.router = router if router is not None else FeedRouter()
        self._markets = catalog(core)
        self._jobs = [(symbol, frame) for symbol in self._markets if symbol != SYMBOL for frame in FRAMES]
        self._cursor = 0
        self._next_twelve_data = 0
        self._progress = {}
        self._frames = {}
        self._pins = {}
        self._restored_pins = False
        self._venue_index = {}
        self._lock = threading.RLock()
        self.thread = None

    def _restore_pins(self):
        if self._restored_pins:
            return
        path = self.core.DB_PATH.parent / 'low_tf_forward.db'
        if path.is_file():
            try:
                with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)) as database:
                    rows = database.execute('''SELECT symbol,protocol_json FROM low_tf_forward_cohorts
                        WHERE last_origin > 0 ORDER BY last_origin DESC, created_at DESC LIMIT 200''')
                    for symbol, raw in rows:
                        try:
                            provider = json.loads(raw)['context']['provider']
                        except (KeyError, TypeError, ValueError):
                            continue
                        if symbol in self._markets and provider in (*CRYPTO_VENUES, 'OANDA', 'TWELVEDATA'):
                            self._pins.setdefault(symbol, provider)
            except (OSError, sqlite3.Error):
                pass
        self._restored_pins = True

    def _provider(self, symbol, config):
        options = _venues(symbol, config)
        if not options:
            return None
        pinned = self._pins.get(symbol)
        if pinned in options:
            return pinned
        return options[self._venue_index.get(symbol, 0) % len(options)]

    def state(self, symbol=SYMBOL):
        config = self.core.get_market_data_config()
        with self._lock:
            provider = self._provider(symbol, config) if symbol in self._markets else None
            reason = None
            pending_state = 'queued'
            if symbol not in self._markets:
                reason, pending_state = 'market_not_in_catalog', 'unavailable'
            elif provider is None:
                reason, pending_state = 'direct_market_source_unconfigured', 'unavailable'
            elif provider not in CRYPTO_VENUES and _weekend(self.clock()):
                reason, pending_state = 'market_session_closed', 'waiting'
            frames = {frame: {'state': pending_state, 'reason': reason, 'provider': provider}
                      for frame in FRAMES}
            if self.enabled and reason is None:
                frames.update(copy.deepcopy(self._frames.get(symbol, {})))
            return {
                'enabled': self.enabled,
                'running': bool(self.thread and self.thread.is_alive()),
                'provider': provider,
                'reason': reason,
                'entry_authority': False,
                'frames': frames,
            }

    def _set(self, symbol, frame, state, *, provider=None, origin=None, reason=None):
        with self._lock:
            self._frames.setdefault(symbol, {})[frame] = {
                'state': state, 'reason': reason, 'provider': provider, 'origin': origin,
                'checked_at': self.clock(),
            }

    def _series(self, symbol, provider, frame, config, now, minimum_closed):
        raw = self.router.load(symbol, frame, config, minimum_closed=minimum_closed)
        source_id = self.core.history_source_id(symbol, frame, provider, config)
        if (raw.get('provider_key') != provider or raw.get('usable_for_signal') is not True
                or raw.get('history_source_id') != source_id):
            reason = 'exact_spot_source_unavailable' if provider in CRYPTO_VENUES else 'exact_market_source_unavailable'
            raise ValueError(reason)
        candles = self.core.closed_candles(raw.get('candles') or [], frame, now)
        return candles, source_id, raw

    def _observe(self, symbol, provider, frame, origin, config):
        core = self.core
        now = self.clock()
        mid_frame, high_frame = confirmation_frames(frame)
        required = core.confirmation_history_requirement(frame)
        chart_required = max(60, core.technical_window_bars(frame))
        with self.router.closed_history(), self.router.pin(provider):
            chart, source_id, raw = self._series(symbol, provider, frame, config, now, chart_required)
            if (len(chart) < chart_required
                    or int(chart[-1]['time']) != origin - TIMEFRAME_SECONDS[frame]
                    or raw.get('requested_at', 0) < origin + SETTLEMENT_SECONDS):
                raise ValueError('waiting_for_exact_closed_candle')
            chart = chart[-chart_required:]
            mid, _, _ = self._series(symbol, provider, mid_frame, config, now, required)
            high, _, _ = self._series(symbol, provider, high_frame, config, now, required)
        if len(mid) < required or len(high) < required:
            raise ValueError('confirmation_history_unavailable')
        profile = core.EXECUTION_SETTINGS.read()
        if core.EXECUTION_SETTINGS.state() == 'invalid':
            raise ValueError('invalid_execution_profile')
        cost = cost_breakdown(None, {'symbol': symbol, 'timeframe': frame,
                                     'provider': provider, 'source_id': source_id},
                              profile, fallback_bps=core.configured_engine_cost_bps(), now=now)
        cost_bps = budget_receipt(cost, profile)['model_budget_bps']
        technical = core.analyze_server_signal(
            chart, mid[-1000:], high[-1000:], frame, symbol, data_exact=True,
            providers=(provider, provider, provider), mid_frame=mid_frame, high_frame=high_frame,
            model_version=core.SIGNAL_MODEL_VERSION, round_trip_cost_bps=cost_bps,
        )
        finished = self.clock()
        if finished >= origin + TIMEFRAME_SECONDS[frame]:
            raise ValueError('origin_window_expired')
        if core.history_source_id(symbol, frame, provider, core.get_market_data_config()) != source_id:
            raise ValueError('source_changed_during_collection')
        status = {
            'last_closed_time': int(chart[-1]['time']), 'evaluated_at': now,
            'exact': True, 'sources_consistent': True,
            'confirmation_history_complete': True, 'provider_key': provider, 'source_id': source_id,
            'technical_ready': bool(technical.get('ready')), 'technical_reason': technical.get('reason'),
            'candidate': technical.get('candidate'),
        }
        with closing(connection(core)) as database, database:
            study.init_tables(database)
            return study.observe(database, symbol=symbol, frame=frame, status=status,
                                 candles=chart, now=finished, cost_bps=cost_bps)

    def _try(self, symbol, frame, config):
        now = self.clock()
        provider = self._provider(symbol, config)
        if provider is None or (provider not in CRYPTO_VENUES and _weekend(now)):
            return False
        if provider == 'TWELVEDATA' and now < self._next_twelve_data:
            return False
        seconds = TIMEFRAME_SECONDS[frame]
        origin = int(now) // seconds * seconds
        if now < origin + SETTLEMENT_SECONDS:
            return False
        key = symbol, frame
        previous = self._progress.get(key)
        if previous is not None and previous['origin'] == origin:
            if (previous['done'] or previous['attempts'] >= MAX_ATTEMPTS
                    or now < previous['last_attempt'] + RETRY_SECONDS):
                return False
        else:
            previous = {'origin': origin, 'attempts': 0, 'done': False}
            self._progress[key] = previous
        previous.update(attempts=previous['attempts'] + 1, last_attempt=now)
        if provider == 'TWELVEDATA':
            self._next_twelve_data = now + TWELVE_DATA_JOB_INTERVAL
        try:
            receipt = self._observe(symbol, provider, frame, origin, config)
        except ValueError as exc:
            code = str(exc)
            if code in {'exact_spot_source_unavailable', 'exact_market_source_unavailable'}:
                with self._lock:
                    if self._pins.get(symbol) not in _venues(symbol, config):
                        self._venue_index[symbol] = self._venue_index.get(symbol, 0) + 1
            elif code not in {'waiting_for_exact_closed_candle', 'confirmation_history_unavailable',
                              'invalid_execution_profile', 'origin_window_expired',
                              'source_changed_during_collection'}:
                code = 'forward_observation_unavailable'
            self._set(symbol, frame, 'waiting', provider=provider, origin=origin, reason=code)
        except (OSError, TypeError, KeyError, sqlite3.Error):
            self._set(symbol, frame, 'waiting', provider=provider, origin=origin,
                      reason='forward_observation_unavailable')
        else:
            previous['done'] = receipt.get('state') != 'waiting'
            if previous['done']:
                with self._lock:
                    self._pins[symbol] = provider
            self._set(symbol, frame, 'collecting' if previous['done'] else 'waiting',
                      provider=provider, origin=origin, reason=receipt.get('reason'))
        return True

    def tick(self):
        if not self.enabled:
            return
        with self._lock:
            self._restore_pins()
        config = self.core.get_market_data_config()
        if SYMBOL in self._markets:
            # Preserve the deployed cadence and fixed venue of the original study.
            for frame in FRAMES:
                self._try(SYMBOL, frame, config)
        for _ in self._jobs:
            symbol, frame = self._jobs[self._cursor]
            self._cursor = (self._cursor + 1) % len(self._jobs)
            if self._try(symbol, frame, config):
                break

    def _worker(self):
        while not self.core.TRACKER_STOP.is_set():
            try:
                self.tick()
            except Exception:
                # Optional research failures never stop the application or expose providers' credentials.
                for symbol in self._markets:
                    for frame in FRAMES:
                        self._set(symbol, frame, 'waiting', reason='forward_worker_unavailable')
            self.core.TRACKER_STOP.wait(15)

    def start(self):
        with self._lock:
            if self.enabled and not (self.thread and self.thread.is_alive()):
                self.thread = threading.Thread(target=self._worker, name='arash-low-tf-forward', daemon=True)
                self.thread.start()
        return self.thread

