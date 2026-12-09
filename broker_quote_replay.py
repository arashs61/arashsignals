"""Replay frozen plans on a private cTrader quote archive, with no trading authority."""
from __future__ import annotations

from contextlib import closing
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
from statistics import median
import time

from timeframes import TIMEFRAME_SECONDS, normalize_timeframe
from tools.ctrader.summarize_capture import read_capture, spread_bps
from trade_tracker import TARGET_WEIGHTS


REVISION = 'ctrader_quote_replay_v1'
MAX_CSV_BYTES = 4 * 1024 * 1024
MAX_QUOTES_PER_UPLOAD = 20000
MAX_REPLAY_QUOTES = 100000
MAX_CAPTURE_SECONDS = 4 * 3600 + 120
QUOTE_FRESH_SECONDS = 30
EVIDENCE_SAMPLES = 1000
DEFAULT_QUOTE_GAP_SECONDS = 15
SCHEMA = '''
CREATE TABLE IF NOT EXISTS broker_quote_contexts (
    context_id TEXT PRIMARY KEY,
    market_symbol TEXT NOT NULL,
    broker TEXT NOT NULL,
    broker_symbol TEXT NOT NULL,
    environment TEXT NOT NULL CHECK(environment IN ('demo', 'live')),
    account_context TEXT NOT NULL,
    UNIQUE(market_symbol, broker, broker_symbol, environment, account_context)
);
CREATE INDEX IF NOT EXISTS broker_quote_contexts_market ON broker_quote_contexts(market_symbol);
CREATE TABLE IF NOT EXISTS broker_quote_samples (
    context_id TEXT NOT NULL REFERENCES broker_quote_contexts(context_id),
    stamp_us INTEGER NOT NULL,
    archived_us INTEGER NOT NULL,
    bid REAL NOT NULL CHECK(bid > 0),
    ask REAL NOT NULL CHECK(ask >= bid),
    PRIMARY KEY(context_id, stamp_us)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS broker_quote_imports (
    context_id TEXT NOT NULL REFERENCES broker_quote_contexts(context_id),
    sha256 TEXT NOT NULL,
    archived_us INTEGER NOT NULL,
    first_us INTEGER NOT NULL,
    last_us INTEGER NOT NULL CHECK(last_us >= first_us),
    samples INTEGER NOT NULL CHECK(samples > 0),
    PRIMARY KEY(context_id, sha256)
) WITHOUT ROWID;
'''


@dataclass(frozen=True)
class QuoteContext:
    market_symbol: str
    broker: str
    broker_symbol: str
    environment: str
    account_context: str

    @property
    def context_id(self):
        fields = (self.market_symbol, self.broker, self.broker_symbol, self.environment, self.account_context)
        return hashlib.sha256(json.dumps(fields, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()

    def public(self):
        return {
            'market_symbol': self.market_symbol,
            'broker': self.broker,
            'broker_symbol': self.broker_symbol,
            'environment': self.environment,
            'account_context': self.account_context,
            'context_id': self.context_id,
        }


@dataclass(frozen=True)
class ReplayPlan:
    direction: int
    entry: float
    stop: float
    targets: tuple
    weights: tuple
    published_us: int
    expiry_us: int
    expected_open_us: int | None
    hold_us: int


def _market_symbol(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9:._/ -]{2,80}', value.strip()):
        raise ValueError('invalid_broker_quote_market_symbol')
    return value.strip().upper()


def _context(value):
    if not isinstance(value, dict):
        raise ValueError('invalid_broker_quote_context')
    broker = value.get('broker')
    symbol = value.get('broker_symbol')
    account = value.get('account_context')
    environment = value.get('environment')
    # The broker symbol must match the cBot export exactly, including any broker suffix.
    if not isinstance(broker, str) or not 1 <= len(broker) <= 80 or broker != broker.strip() or not broker.isprintable():
        raise ValueError('invalid_broker_quote_context')
    if not isinstance(symbol, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9:._/ +\-]{0,79}', symbol):
        raise ValueError('invalid_broker_quote_context')
    if not isinstance(account, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,47}', account):
        raise ValueError('invalid_broker_quote_account_context')
    if environment not in ('demo', 'live'):
        raise ValueError('invalid_broker_quote_context')
    return QuoteContext(_market_symbol(value.get('market_symbol')), broker, symbol, environment, account)


def _number(value, code):
    if isinstance(value, bool):
        raise ValueError(code)
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(code) from exc
    if not math.isfinite(result):
        raise ValueError(code)
    return result


def _time_us(value, code, *, allow_iso=False):
    if isinstance(value, str) and allow_iso:
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d{1,6})?', value):
                    raise ValueError(code)
                parsed = parsed.replace(tzinfo=timezone.utc)
            if parsed.utcoffset() != timedelta(0):
                raise ValueError(code)
            value = parsed.timestamp()
        except (ValueError, OverflowError, OSError) as exc:
            raise ValueError(code) from exc
    seconds = _number(value, code)
    if not 0 < seconds < 10_000_000_000:
        raise ValueError(code)
    return round(seconds * 1_000_000)


def _iso(stamp_us):
    return datetime.fromtimestamp(stamp_us / 1_000_000, timezone.utc).isoformat()


def _as_of(value):
    return _time_us(time.time() if value is None else value, 'invalid_broker_quote_time')


def _spread_summary(rows):
    spreads = sorted(spread_bps(bid, ask) for _, bid, ask in rows)
    return {
        'quote_spread_median_bps': round(median(spreads), 4),
        'quote_spread_p90_bps': round(spreads[math.ceil(len(spreads) * .90) - 1], 4),
        'quote_spread_max_bps': round(spreads[-1], 4),
    }


def _evidence_metadata(context):
    return {
        'revision': REVISION,
        'context': context.public(),
        'source': 'ctrader_read_only_quote_csv',
        'account_mapping': 'operator_declared',
        'actual_execution_observed': False,
        'entry_authority': False,
    }


def _empty_evidence(context):
    return {**_evidence_metadata(context), 'available': False, 'fresh': False,
            'reason': 'no_broker_quote_evidence', 'samples': 0}


def _plan(signal, context, target_count):
    if not isinstance(signal, dict):
        raise ValueError('invalid_broker_replay_plan')
    side = signal.get('side')
    if (side not in ('LONG', 'SHORT')
            or _market_symbol(signal.get('source_symbol') or signal.get('symbol')) != context.market_symbol):
        raise ValueError('broker_replay_plan_context_mismatch')
    try:
        seconds = TIMEFRAME_SECONDS[normalize_timeframe(signal.get('timeframe'))]
    except (ValueError, KeyError) as exc:
        raise ValueError('invalid_broker_replay_timeframe') from exc
    max_hold_bars = _number(signal.get('max_hold_bars'), 'invalid_broker_replay_horizon')
    if not 1 <= max_hold_bars <= 5000 or not max_hold_bars.is_integer():
        raise ValueError('invalid_broker_replay_horizon')
    time_code = 'invalid_broker_replay_plan_time'
    signal_us = _time_us(signal.get('signal_time'), time_code)
    expiry_us = _time_us(signal.get('expires_at'), time_code, allow_iso=True)
    expected_open_us = None
    if signal.get('tracking_expected_first_open') not in (None, '', 0):
        expected_open_us = _time_us(signal['tracking_expected_first_open'], time_code, allow_iso=True)
        if not signal_us <= expected_open_us <= expiry_us:
            raise ValueError(time_code)
    if expiry_us < signal_us or (expiry_us == signal_us and expected_open_us is None):
        raise ValueError(time_code)
    publication_us = signal_us
    for key in ('created_at', 'observed_at'):
        if signal.get(key) not in (None, ''):
            publication_us = max(publication_us, _time_us(signal[key], time_code, allow_iso=True))
    prices = [_number(signal.get(key), 'invalid_broker_replay_geometry') for key in ('entry', 'stop')]
    target_values = [signal.get(key) for key in ('tp1', 'tp2', 'tp3')]
    if target_count is None:
        target_count = sum(value is not None for value in target_values)
    if type(target_count) is not int or not 1 <= target_count <= 3:
        raise ValueError('invalid_broker_replay_geometry')
    targets = tuple(_number(value, 'invalid_broker_replay_geometry') for value in target_values[:target_count])
    entry, stop = prices
    direction = 1 if side == 'LONG' else -1
    if (any(not 0 < value <= 1_000_000_000_000 for value in (*prices, *targets))
            or direction * (entry - stop) < 1e-18 or direction * (targets[0] - entry) <= 0
            or any(direction * (after - before) < 0 for before, after in zip(targets, targets[1:]))):
        raise ValueError('invalid_broker_replay_geometry')
    scheduled_weights = TARGET_WEIGHTS[:target_count]
    weights = tuple(value / sum(scheduled_weights) for value in scheduled_weights)
    return ReplayPlan(direction, entry, stop, targets, weights, publication_us, expiry_us,
                      expected_open_us, int(max_hold_bars) * seconds * 1_000_000)


class BrokerQuoteArchive:
    def __init__(self, database_path):
        self.path = Path(database_path)

    def _connect(self):
        con = sqlite3.connect(self.path, timeout=5)
        con.execute('PRAGMA foreign_keys=ON')
        return con

    @staticmethod
    def _initialized(con):
        return con.execute('''
            SELECT 1 FROM sqlite_master WHERE type='table' AND name='broker_quote_samples'
        ''').fetchone() is not None

    def ingest_csv(self, payload, context, *, now=None):
        """Import an administrator-verified cBot capture into one exact context."""
        binding = _context(context)
        archived_us = _as_of(now)
        if not isinstance(payload, bytes) or not payload:
            raise ValueError('invalid_broker_quote_csv')
        if len(payload) > MAX_CSV_BYTES:
            raise ValueError('broker_quote_csv_too_large')
        try:
            identity, quotes = read_capture(payload, max_bytes=MAX_CSV_BYTES, max_samples=MAX_QUOTES_PER_UPLOAD)
        except (ValueError, csv.Error) as exc:
            raise ValueError('invalid_broker_quote_csv') from exc
        if identity != (binding.broker, binding.broker_symbol, binding.environment):
            raise ValueError('broker_quote_csv_context_mismatch')
        rows = [(round(stamp.timestamp() * 1_000_000), bid, ask) for stamp, bid, ask in quotes]
        first, last = rows[0][0], rows[-1][0]
        if (first <= 0 or last - first > MAX_CAPTURE_SECONDS * 1_000_000
                or last > archived_us + 5_000_000 or any(ask > 1e12 for _, _, ask in rows)
                or any(after[0] <= before[0] for before, after in zip(rows, rows[1:]))):
            raise ValueError('invalid_broker_quote_capture_time_or_price')
        receipt = hashlib.sha256(payload).hexdigest()
        binding_id = binding.context_id

        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as con, con:
            con.executescript('BEGIN IMMEDIATE;\n' + SCHEMA + '\nCOMMIT;')
            con.execute('BEGIN IMMEDIATE')
            imported = con.execute('''
                SELECT archived_us FROM broker_quote_imports WHERE context_id=? AND sha256=?
            ''', (binding_id, receipt)).fetchone()
            inserted = 0
            if imported:
                archived_us = imported[0]
            else:
                con.execute('''
                    INSERT INTO broker_quote_contexts VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING
                ''', (binding_id, binding.market_symbol, binding.broker, binding.broker_symbol,
                      binding.environment, binding.account_context))
                for start in range(0, len(rows), 500):
                    chunk = rows[start:start + 500]
                    placeholders = ','.join('?' for _ in chunk)
                    existing = {stamp: (bid, ask) for stamp, bid, ask in con.execute(
                        f'''SELECT stamp_us, bid, ask FROM broker_quote_samples
                            WHERE context_id=? AND stamp_us IN ({placeholders})''',
                        (binding_id, *(stamp for stamp, _, _ in chunk)))}
                    pending = []
                    for stamp, bid, ask in chunk:
                        if stamp not in existing:
                            pending.append((binding_id, stamp, archived_us, bid, ask))
                        elif existing[stamp] != (bid, ask):
                            raise ValueError('broker_quote_conflicting_sample')
                    con.executemany('INSERT INTO broker_quote_samples VALUES (?, ?, ?, ?, ?)', pending)
                    inserted += len(pending)
                con.execute('INSERT INTO broker_quote_imports VALUES (?, ?, ?, ?, ?, ?)',
                            (binding_id, receipt, archived_us, first, last, len(rows)))
        gaps = [(after[0] - before[0]) / 1_000_000 for before, after in zip(rows, rows[1:])]
        return {
            **_evidence_metadata(binding),
            'sha256': receipt,
            'samples': len(rows),
            'inserted_samples': inserted,
            'duplicate_capture': imported is not None,
            'first_utc': _iso(first),
            'last_utc': _iso(last),
            'archived_utc': _iso(archived_us),
            'maximum_sample_gap_seconds': max(gaps, default=None),
            **_spread_summary(rows),
        }

    def _evidence(self, con, context, cutoff):
        result = _evidence_metadata(context)
        rows = con.execute('''
            SELECT stamp_us, bid, ask FROM broker_quote_samples
            WHERE context_id=? AND stamp_us<=? AND archived_us<=?
            ORDER BY stamp_us DESC LIMIT ?
        ''', (context.context_id, cutoff, cutoff, EVIDENCE_SAMPLES)).fetchall()
        if not rows:
            return _empty_evidence(context)
        last, bid, ask = rows[0]
        age = (cutoff - last) / 1_000_000
        fresh = age <= QUOTE_FRESH_SECONDS
        return {
            **result,
            'available': True,
            'fresh': fresh,
            'reason': 'fresh_broker_quote_sample' if fresh else 'historical_broker_quote_only',
            'samples': len(rows),
            'first_utc': _iso(rows[-1][0]),
            'last_utc': _iso(last),
            'latest_age_seconds': age,
            'latest_spread_bps': round(spread_bps(bid, ask), 4),
            **_spread_summary(rows),
        }

    def evidence(self, context, *, as_of=None):
        binding = _context(context)
        cutoff = _as_of(as_of)
        if not self.path.exists():
            return _empty_evidence(binding)
        with closing(self._connect()) as con:
            return self._evidence(con, binding, cutoff) if self._initialized(con) else _empty_evidence(binding)

    def contexts(self, market_symbol, *, as_of=None, limit=12):
        market = _market_symbol(market_symbol)
        cutoff = _as_of(as_of)
        if type(limit) is not int or not 1 <= limit <= 30:
            raise ValueError('invalid_broker_quote_context_limit')
        if not self.path.exists():
            return []
        with closing(self._connect()) as con:
            if not self._initialized(con):
                return []
            contexts = con.execute('''
                SELECT c.market_symbol, c.broker, c.broker_symbol, c.environment, c.account_context
                FROM broker_quote_contexts c
                WHERE c.market_symbol=? AND EXISTS (
                    SELECT 1 FROM broker_quote_samples q WHERE q.context_id=c.context_id
                      AND q.stamp_us<=? AND q.archived_us<=?
                )
                ORDER BY (
                    SELECT q.stamp_us FROM broker_quote_samples q WHERE q.context_id=c.context_id
                      AND q.stamp_us<=? AND q.archived_us<=? ORDER BY q.stamp_us DESC LIMIT 1
                ) DESC, c.context_id LIMIT ?
            ''', (market, cutoff, cutoff, cutoff, cutoff, limit)).fetchall()
            return [self._evidence(con, QuoteContext(*row), cutoff) for row in contexts]

    def replay(self, signal, context, *, as_of=None, max_quote_gap_seconds=DEFAULT_QUOTE_GAP_SECONDS,
               extra_round_trip_bps=None, target_count=None):
        """Evaluate historical quote samples. Extra cost excludes spread, which is already in the prices."""
        binding = _context(context)
        cutoff = _as_of(as_of)
        gap = _number(max_quote_gap_seconds, 'invalid_broker_quote_gap')
        if not 1 <= gap <= 60:
            raise ValueError('invalid_broker_quote_gap')
        gap_us = round(gap * 1_000_000)
        cost = None
        if extra_round_trip_bps is not None:
            cost = _number(extra_round_trip_bps, 'invalid_broker_replay_cost')
            if not 0 <= cost <= 1000:
                raise ValueError('invalid_broker_replay_cost')
        plan = _plan(signal, binding, target_count)
        anchor = max(plan.published_us, plan.expected_open_us or plan.published_us)
        entry_deadline = plan.expiry_us
        if plan.expected_open_us == plan.expiry_us:
            # A frozen next-open entry expires at that open. Use the first
            # sampled quote at the boundary or within the fixed quote tolerance.
            entry_deadline += gap_us
        elif plan.expected_open_us is not None:
            entry_deadline = min(entry_deadline, plan.expected_open_us + gap_us)
        result = {
            **_evidence_metadata(binding),
            'research_only': True,
            'available': False,
            'status': 'UNKNOWN',
            'reason': 'no_broker_quote_coverage',
            'basis': 'sampled_bid_ask_replay',
            'spread_included': True,
            'allowed_quote_gap_seconds': gap,
            'maximum_quote_gap_seconds_seen': None,
            'events': [],
            'samples_used': 0,
            'target_stage': 0,
            'tp1_before_stop': None,
            'entry_price': None,
            'exit_price': None,
            'expected_entry_utc': _iso(plan.expected_open_us) if plan.expected_open_us is not None else None,
            'entry_quote_delay_seconds': None,
            'entry_spread_bps': None,
            'exit_spread_bps': None,
            'price_path_r_after_spread': None,
            'extra_round_trip_bps_assumption': cost,
            'net_r': None,
        }
        if plan.published_us >= entry_deadline:
            if plan.expected_open_us is not None:
                return {**result, 'reason': 'scheduled_open_before_publication'}
            return {**result, 'status': 'INVALIDATED', 'reason': 'entry_window_ended_before_publication'}
        first_possible = anchor if anchor > plan.published_us else anchor + 1
        if cutoff < first_possible or not self.path.exists():
            return result
        # Imported captures can be used for retrospective replay. Their original quote
        # event time constrains the simulated path, while evidence() also requires the
        # upload to have existed as of its cutoff before describing data as available.
        end = min(cutoff, entry_deadline + plan.hold_us + gap_us)
        with closing(self._connect()) as con:
            if not self._initialized(con):
                return result
            rows = con.execute('''
                SELECT stamp_us, bid, ask FROM broker_quote_samples
                WHERE context_id=? AND stamp_us>=? AND stamp_us<=?
                ORDER BY stamp_us LIMIT ?
            ''', (binding.context_id, first_possible, end, MAX_REPLAY_QUOTES + 1))
            return _replay_rows(rows, plan, result, cutoff, gap_us, cost, anchor, entry_deadline)


def _replay_rows(rows, plan, result, cutoff, gap_us, cost, anchor, entry_deadline):
    direction, stop, targets, weights = plan.direction, plan.stop, plan.targets, plan.weights
    planned_risk = abs(plan.entry - stop)
    previous = anchor
    stage = 0
    realized = 0.0
    entry_fill = deadline = None

    def record(event, stamp, price):
        result['events'].append({'event': event, 'time': stamp / 1_000_000, 'price': price})

    def finish(status, reason, stamp, price, spread):
        remainder = sum(weights[stage:])
        gross = realized + remainder * direction * (price - entry_fill) / planned_risk
        result.update(available=True, status=status, reason=reason, exit_price=price,
                      exit_spread_bps=spread, target_stage=stage, tp1_before_stop=stage > 0,
                      price_path_r_after_spread=gross,
                      net_r=gross - entry_fill * cost / 10000 / planned_risk if cost is not None else None)
        if status != 'TARGET_COMPLETE':
            record(status, stamp, price)
        return result

    for count, (stamp, bid, ask) in enumerate(rows, 1):
        if count > MAX_REPLAY_QUOTES:
            return {**result, 'reason': 'broker_replay_sample_limit'}
        elapsed = stamp - previous
        observed_gap = elapsed / 1_000_000
        result['maximum_quote_gap_seconds_seen'] = max(result['maximum_quote_gap_seconds_seen'] or 0, observed_gap)
        if elapsed > gap_us:
            return {**result, 'reason': 'broker_quote_gap'}
        previous = stamp
        result['samples_used'] = count
        opening = ask if direction == 1 else bid
        closing_price = bid if direction == 1 else ask
        spread = round(spread_bps(bid, ask), 4)
        if entry_fill is None:
            if stamp > entry_deadline:
                if plan.expected_open_us is not None:
                    return {**result, 'reason': 'scheduled_broker_quote_unavailable'}
                return {**result, 'available': True, 'status': 'EXPIRED', 'reason': 'broker_entry_window_ended'}
            if (direction * (opening - targets[0]) >= 0 or direction * (closing_price - stop) <= 0):
                return {**result, 'available': True, 'status': 'INVALIDATED',
                        'reason': 'first_broker_quote_outside_entry_zone'}
            entry_fill = opening
            deadline = (plan.expected_open_us or stamp) + plan.hold_us
            result.update(entry_price=entry_fill, entry_spread_bps=spread)
            if plan.expected_open_us is not None:
                result['entry_quote_delay_seconds'] = (stamp - plan.expected_open_us) / 1_000_000
            record('ENTRY', stamp, entry_fill)
        if stamp >= deadline:
            return finish('TIME_EXIT', 'broker_quote_at_holding_deadline', stamp, closing_price, spread)
        if direction * (closing_price - stop) <= 0:
            return finish('STOPPED', 'broker_stop_quote', stamp, closing_price, spread)
        while stage < len(targets) and direction * (closing_price - targets[stage]) >= 0:
            target = targets[stage]
            realized += weights[stage] * direction * (target - entry_fill) / planned_risk
            stage += 1
            result.update(target_stage=stage, tp1_before_stop=True)
            record(f'TP{stage}', stamp, target)
        if stage == len(targets):
            return finish('TARGET_COMPLETE', 'broker_target_quotes', stamp, targets[-1], spread)

    if not result['samples_used']:
        return result
    if cutoff - previous > gap_us:
        return {**result, 'reason': 'broker_quote_coverage_ended'}
    if cutoff >= deadline:
        return {**result, 'reason': 'broker_time_exit_quote_pending'}
    return {**result, 'available': True, 'status': 'PARTIAL' if stage else 'OPEN', 'reason': 'broker_replay_in_progress'}
