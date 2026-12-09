"""Source-separated, validated closed OHLCV archive and portable JSON format.

Every timestamp is a UTC Unix second at candle open. Read/export boundaries
are [start, end). Credentials, accounts and trade amounts are never archived.
"""
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import time

from market_feeds import candle_alignment, instrument
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe

SCHEMA_VERSION = 1
SOURCE_KEYS = ('symbol', 'timeframe', 'provider', 'source_id')
PRICE_KEYS = ('open', 'high', 'low', 'close', 'volume')


def source_context(context):
    if not isinstance(context, dict):
        raise ValueError('invalid_archive_context')
    result = {key: str(context.get(key, '')).strip() for key in SOURCE_KEYS}
    result['symbol'] = result['symbol'].upper()
    instrument(result['symbol'])
    result['timeframe'] = normalize_timeframe(result['timeframe'])
    result['provider'] = result['provider'].upper()
    if (not re.fullmatch(r'[A-Z][A-Z0-9_]{1,31}', result['provider'])
            or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', result['source_id'])):
        raise ValueError('invalid_archive_source')
    return result


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def data_fingerprint(candles):
    return hashlib.sha256(canonical_json(candles).encode()).hexdigest()


def validate_closed_bars(candles, context, *, now=None):
    context = source_context(context)
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    now = time.time() if now is None else float(now)
    if not math.isfinite(now):
        raise ValueError('invalid_archive_time')
    alignment = candle_alignment(context['provider'], context['symbol'], seconds)
    rows = []
    for raw in candles:
        if not isinstance(raw, dict):
            raise ValueError('invalid_archive_bar')
        for key in SOURCE_KEYS:
            if key in raw and str(raw[key]) != context[key]:
                raise ValueError('mixed_archive_source')
        try:
            stamp = float(raw['time'])
            row = {key: float(raw[key]) for key in PRICE_KEYS}
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError('invalid_archive_bar') from exc
        if (not math.isfinite(stamp) or stamp != int(stamp) or stamp <= 0
                or int(stamp) % alignment != 0
                or not all(math.isfinite(value) for value in row.values())
                or min(row[key] for key in PRICE_KEYS[:4]) <= 0 or row['volume'] < 0
                or row['low'] > min(row['open'], row['close'])
                or row['high'] < max(row['open'], row['close'])):
            raise ValueError('invalid_archive_bar')
        if stamp+seconds > now:
            raise ValueError('archive_bar_not_closed')
        row['time'] = int(stamp)
        rows.append(row)
        if len(rows) > 200_000:
            raise ValueError('archive_import_too_large')
    return rows


def coverage(candles, timeframe):
    seconds = TIMEFRAME_SECONDS[normalize_timeframe(timeframe)]
    gaps = []
    for first, second in zip(candles, candles[1:]):
        delta = second['time']-first['time']
        if delta != seconds:
            gaps.append({'after_open': first['time'], 'before_open': second['time'],
                         'missing_bars': max(0, math.ceil(delta/seconds)-1)})
    return {'bars': len(candles), 'start': candles[0]['time'] if candles else None,
            'end_exclusive': candles[-1]['time']+seconds if candles else None,
            'gap_count': len(gaps), 'missing_bars': sum(gap['missing_bars'] for gap in gaps),
            'gaps': gaps, 'fingerprint': data_fingerprint(candles)}


class TradeArchive:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=15)
        try:
            connection.execute('PRAGMA foreign_keys=ON')
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS datasets(
                    id TEXT PRIMARY KEY, context TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS bars(
                    dataset_id TEXT NOT NULL REFERENCES datasets(id), time INTEGER NOT NULL,
                    payload TEXT NOT NULL, PRIMARY KEY(dataset_id,time));
                CREATE TABLE IF NOT EXISTS corrections(
                    id INTEGER PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES datasets(id),
                    time INTEGER NOT NULL, old_hash TEXT NOT NULL, new_hash TEXT NOT NULL,
                    recorded_at REAL NOT NULL);
            ''')
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _identity(self, context):
        context = source_context(context)
        return hashlib.sha256(canonical_json(context).encode()).hexdigest(), context

    @staticmethod
    def _read(connection, identity, start=None, end=None):
        query = 'SELECT payload FROM bars WHERE dataset_id=?'
        params = [identity]
        if start is not None:
            query += ' AND time>=?'; params.append(int(start))
        if end is not None:
            query += ' AND time<?'; params.append(int(end))
        return [json.loads(row[0]) for row in connection.execute(query+' ORDER BY time', params)]

    def append(self, context, candles, *, now=None, preserve_existing=False):
        identity, context = self._identity(context)
        recorded = time.time() if now is None else float(now)
        rows = validate_closed_bars(candles, context, now=recorded)
        inserted = unchanged = corrected = 0
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('INSERT OR IGNORE INTO datasets VALUES(?,?,0,?)',
                               (identity, canonical_json(context), recorded))
            for row in rows:
                payload = canonical_json(row)
                previous = connection.execute('SELECT payload FROM bars WHERE dataset_id=? AND time=?',
                                              (identity, row['time'])).fetchone()
                if previous and (previous[0] == payload or preserve_existing):
                    unchanged += 1
                    continue
                if previous:
                    corrected += 1
                    connection.execute('INSERT INTO corrections(dataset_id,time,old_hash,new_hash,recorded_at) VALUES(?,?,?,?,?)',
                                       (identity, row['time'], hashlib.sha256(previous[0].encode()).hexdigest(),
                                        hashlib.sha256(payload.encode()).hexdigest(), recorded))
                else:
                    inserted += 1
                connection.execute('INSERT INTO bars VALUES(?,?,?) ON CONFLICT(dataset_id,time) DO UPDATE SET payload=excluded.payload',
                                   (identity, row['time'], payload))
            if inserted or corrected:
                connection.execute('UPDATE datasets SET revision=revision+1,updated_at=? WHERE id=?', (recorded, identity))
            all_rows = self._read(connection, identity)
            revision = connection.execute('SELECT revision FROM datasets WHERE id=?', (identity,)).fetchone()[0]
        return {'context': context, 'inserted': inserted, 'unchanged': unchanged, 'corrected': corrected,
                'revision': revision, **coverage(all_rows, context['timeframe'])}

    def read(self, context, *, start=None, end=None):
        identity, _ = self._identity(context)
        if start is not None and end is not None and float(start) >= float(end):
            raise ValueError('invalid_archive_range')
        with self.connection() as connection:
            return self._read(connection, identity, start, end)

    def snapshot(self, context):
        identity, context = self._identity(context)
        with self.connection() as connection:
            row = connection.execute('SELECT revision,updated_at FROM datasets WHERE id=?', (identity,)).fetchone()
            candles = self._read(connection, identity)
            corrections = connection.execute('SELECT count(*) FROM corrections WHERE dataset_id=?', (identity,)).fetchone()[0]
        return {'context': context, 'revision': row[0] if row else 0,
                'updated_at': row[1] if row else None, 'corrections': corrections,
                **coverage(candles, context['timeframe'])}

    def datasets(self, *, symbol=None, timeframe=None):
        with self.connection() as connection:
            contexts = [json.loads(row[0]) for row in connection.execute('SELECT context FROM datasets ORDER BY context')]
        # Coverage loads and fingerprints the complete candle archive. Restrict
        # metadata first so one market's status never scans unrelated histories.
        return [self.snapshot(context) for context in contexts
                if (symbol is None or context['symbol'] == symbol)
                and (timeframe is None or context['timeframe'] == timeframe)]

    def export_payload(self, context, *, start=None, end=None):
        context = source_context(context)
        candles = self.read(context, start=start, end=end)
        return {'schema_version': SCHEMA_VERSION, 'timestamp_unit': 'utc_unix_seconds',
                'timestamp_role': 'candle_open', 'range_semantics': '[start,end)',
                'context': context, 'candles': candles, 'coverage': coverage(candles, context['timeframe'])}

    def import_payload(self, payload, *, now=None, preserve_existing=False):
        if (not isinstance(payload, dict) or payload.get('schema_version') != SCHEMA_VERSION
                or payload.get('timestamp_unit') != 'utc_unix_seconds'
                or payload.get('timestamp_role') != 'candle_open'
                or not isinstance(payload.get('candles'), list)):
            raise ValueError('invalid_archive_schema')
        context = source_context(payload.get('context'))
        rows = validate_closed_bars(payload['candles'], context, now=now)
        expected = (payload.get('coverage') or {}).get('fingerprint')
        if expected and expected != data_fingerprint(rows):
            raise ValueError('archive_fingerprint_mismatch')
        return self.append(context, rows, now=now, preserve_existing=preserve_existing)
