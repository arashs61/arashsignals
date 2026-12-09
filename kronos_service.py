"""Closed-candle Kronos spool. Web code never imports Torch or fetches weights."""
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import time
from timeframes import TIMEFRAME_SECONDS, SIGNAL_TIMEFRAMES, normalize_timeframe

REVISION = 'kronos_base_forward_ohlc_projection_v1'
UPSTREAM_COMMIT = '67b630e67f6a18c9e9be918d9b4337c960db1e9a'
MODEL_REVISION = '2b554741eca47781b64468546e77fef3e85130e6'
TOKENIZER_REVISION = '0e0117387f39004a9016484a186a908917e22426'
CONTEXT_BARS, HORIZON_BARS, SAMPLE_COUNT = 256, 6, 4
LEASE_SECONDS = 90
MAX_QUEUED = 8
MAX_ROWS = 256

def study_identity():
    identity={'model_sha256':'abff193acab6db1a0368e9773e75799d11403b6d054ee6d5f0a11aeabc5f4b83',
        'tokenizer_sha256':'59d85f6af76a2c3b8240ea06cb21db4213b4eeca053f246b23e29cf832fc6bee'}
    config={'revision':REVISION,'model_revision':MODEL_REVISION,'tokenizer_revision':TOKENIZER_REVISION,
        **identity,'context_bars':CONTEXT_BARS,'horizon_bars':HORIZON_BARS,'paths':SAMPLE_COUNT,
        'seeds':[4600256+i for i in range(SAMPLE_COUNT)],'temperature':1.,'top_p':.9,'top_k':0,
        'worker_sha256':hashlib.sha256((Path(__file__).parent/'kronos_worker.py').read_bytes()).hexdigest(),
        'service_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    identity['config_digest']=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return identity


def _number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('invalid_candles')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('invalid_candles')
    return value


def prepare_request(candles, symbol, timeframe, provider, source_id, cost_bps=10, now=None):
    now = time.time() if now is None else float(now)
    if not math.isfinite(now) or now <= 0:
        raise ValueError('invalid_context')
    frame = normalize_timeframe(timeframe)
    if frame not in SIGNAL_TIMEFRAMES:
        raise ValueError('unsupported_timeframe')
    seconds = TIMEFRAME_SECONDS[frame]
    if not isinstance(symbol, str) or not re.fullmatch(r'[A-Za-z0-9:._/^=\-]{2,80}', symbol):
        raise ValueError('invalid_context')
    if not isinstance(provider, str) or not re.fullmatch(r'[A-Za-z0-9_\-]{2,32}', provider):
        raise ValueError('invalid_context')
    if not isinstance(source_id, str) or not re.fullmatch(r'[a-fA-F0-9]{64}', source_id):
        raise ValueError('invalid_context')
    costs = _number(cost_bps)
    if costs < 0 or costs > 500:
        raise ValueError('invalid_cost')
    if not isinstance(candles, (list, tuple)) or len(candles) < CONTEXT_BARS:
        raise ValueError('insufficient_history')
    clean = []
    for bar in candles[-CONTEXT_BARS:]:
        if not isinstance(bar, dict):
            raise ValueError('invalid_candles')
        stamp = _number(bar.get('time'))
        prices = [_number(bar.get(k)) for k in ('open', 'high', 'low', 'close')]
        volume = _number(bar.get('volume', 0))
        if stamp <= 0 or int(stamp) != stamp or volume < 0 or min(prices) <= 0:
            raise ValueError('invalid_candles')
        o, h, l, c = prices
        if not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError('invalid_candles')
        clean.append(dict(time=int(stamp), open=o, high=h, low=l, close=c, volume=volume))
    if any(b['time'] - a['time'] != seconds for a, b in zip(clean, clean[1:])):
        raise ValueError('non_contiguous_history')
    last = clean[-1]['time']
    if last + seconds > now:
        raise ValueError('incomplete_candle')
    if now >= last + 2 * seconds:
        raise ValueError('stale_market_data')
    return dict(revision=REVISION, model_version='Kronos-base', model_revision=MODEL_REVISION,
                tokenizer_revision=TOKENIZER_REVISION, symbol=symbol.upper(), timeframe=frame,
                provider=provider.lower(), source_id=source_id.lower(), as_of_bar=last,
                seconds=seconds, cost_bps=costs, context_bars=CONTEXT_BARS,
                horizon_bars=HORIZON_BARS, sample_count=SAMPLE_COUNT, seed=4600256,
                candles=clean)


def fingerprint(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


@contextmanager
def _db(data_dir):
    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / 'kronos_forecasts.db', timeout=.25)
    con.row_factory = sqlite3.Row
    try:
        con.execute('PRAGMA busy_timeout=250')
        con.executescript('''
          CREATE TABLE IF NOT EXISTS kronos_jobs (
            id TEXT PRIMARY KEY, context TEXT NOT NULL, payload TEXT NOT NULL,
            state TEXT NOT NULL, result TEXT NOT NULL DEFAULT '{}', reason TEXT NOT NULL DEFAULT '',
            created REAL NOT NULL, updated REAL NOT NULL, valid_until REAL NOT NULL,
            lease_until REAL NOT NULL DEFAULT 0);
          CREATE INDEX IF NOT EXISTS kronos_queue ON kronos_jobs(state,created);
          CREATE TABLE IF NOT EXISTS kronos_worker (
            id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL, updated REAL NOT NULL);
        ''')
        yield con
        con.commit()
    finally:
        con.close()


def worker_heartbeat(data_dir, state='idle', now=None):
    now = time.time() if now is None else float(now)
    if state not in {'idle', 'running', 'starting', 'failed'}:
        state = 'failed'
    with _db(data_dir) as con:
        con.execute('INSERT INTO kronos_worker VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,updated=excluded.updated', (state, now))


def _envelope(payload=None, **extra):
    value = {'revision': REVISION, 'model_version': 'Kronos-base', 'model_revision': MODEL_REVISION,
             'tokenizer_revision': TOKENIZER_REVISION, 'available': False,
             'entry_authority': False, 'validated_for_entry': False, 'guaranteed': False,
             'range_kind': 'uncalibrated_sample_range', 'sample_count': SAMPLE_COUNT,
             'role': 'complementary_closed_candle_forecast', 'paid_api_calls': 0}
    if payload:
        value.update({k: payload[k] for k in ('symbol', 'timeframe', 'provider', 'source_id', 'as_of_bar', 'context_bars', 'cost_bps')})
    value.update(study_identity())
    value.update(extra)
    return value


def _validate_result(result, payload):
    if not isinstance(result, dict) or result.get('model_revision') != MODEL_REVISION or result.get('tokenizer_revision') != TOKENIZER_REVISION:
        raise ValueError('invalid_model_result')
    horizons = result.get('horizons')
    if not isinstance(horizons, list) or len(horizons) != 2:
        raise ValueError('invalid_model_result')
    clean = []
    last_close = payload['candles'][-1]['close']
    for h, expected in zip(horizons, (3, 6)):
        if not isinstance(h, dict) or h.get('horizon_bars') != expected:
            raise ValueError('invalid_model_result')
        row = {k: _number(h.get(k)) for k in ('point_price', 'low', 'high', 'return_pct', 'up_path_fraction')}
        if min(row[k] for k in ('point_price', 'low', 'high')) <= 0 or not row['low'] <= row['point_price'] <= row['high'] or not 0 <= row['up_path_fraction'] <= 1:
            raise ValueError('invalid_model_result')
        expected_return = 100 * (row['point_price'] / last_close - 1)
        if abs(expected_return - row['return_pct']) > 1e-6:
            raise ValueError('invalid_model_result')
        row['horizon_bars'] = expected
        row['horizon_seconds'] = expected * payload['seconds']
        clean.append(row)
    elapsed = _number(result.get('runtime_seconds'))
    if elapsed < 0 or elapsed > LEASE_SECONDS:
        raise ValueError('invalid_model_result')
    return {'horizons': clean, 'runtime_seconds': elapsed}


class KronosService:
    def __init__(self, data_dir, enabled=None):
        self.data_dir = Path(data_dir)
        self.enabled = enabled

    def request(self, candles, symbol, timeframe, provider, source_id, cost_bps=10, *, exact=True, now=None):
        enabled = self.enabled if self.enabled is not None else os.getenv('ARASH_KRONOS_ENABLED', '0') == '1'
        if not enabled:
            return _envelope(state='disabled', reason='kronos_disabled')
        if exact is not True:
            return _envelope(state='unavailable', reason='untrusted_data')
        now = time.time() if now is None else float(now)
        try:
            payload = prepare_request(candles, symbol, timeframe, provider, source_id, cost_bps, now)
        except (ValueError, TypeError, KeyError, OverflowError) as error:
            reason = str(error) if str(error) in {'unsupported_timeframe', 'invalid_context', 'invalid_cost', 'insufficient_history', 'invalid_candles', 'non_contiguous_history', 'incomplete_candle', 'stale_market_data'} else 'invalid_candles'
            return _envelope(state='unavailable', reason=reason)
        key = fingerprint(payload)
        context = fingerprint({k: payload[k] for k in ('revision', 'symbol', 'timeframe', 'provider', 'source_id', 'cost_bps')})
        try:
            with _db(self.data_dir) as con:
                con.execute('BEGIN IMMEDIATE')
                con.execute("UPDATE kronos_jobs SET state='expired',reason='forecast_expired',updated=? WHERE state IN ('pending','running','complete') AND valid_until<=?", (now, now))
                con.execute("UPDATE kronos_jobs SET state='failed',reason='worker_timeout',updated=? WHERE state='running' AND lease_until<=?", (now, now))
                row = con.execute('SELECT * FROM kronos_jobs WHERE id=?', (key,)).fetchone()
                heartbeat = con.execute('SELECT * FROM kronos_worker WHERE id=1').fetchone()
                healthy = bool(heartbeat and now - heartbeat['updated'] < 120 and heartbeat['state'] != 'failed')
                if row is None:
                    con.execute("UPDATE kronos_jobs SET state='expired',reason='superseded_context',updated=? WHERE context=? AND state='pending'", (now, context))
                    count = con.execute("SELECT COUNT(*) FROM kronos_jobs WHERE state IN ('pending','running')").fetchone()[0]
                    if count >= MAX_QUEUED:
                        return _envelope(payload, state='unavailable', reason='queue_busy')
                    con.execute("INSERT INTO kronos_jobs(id,context,payload,state,created,updated,valid_until) VALUES(?,?,?,'pending',?,?,?)", (key, context, json.dumps(payload, allow_nan=False), now, now, payload['as_of_bar'] + payload['seconds'] * 2))
                    con.execute('DELETE FROM kronos_jobs WHERE id IN (SELECT id FROM kronos_jobs WHERE state NOT IN (\'pending\',\'running\') ORDER BY updated DESC LIMIT -1 OFFSET ?)', (MAX_ROWS,))
                    return _envelope(payload, job_id=key, state='pending' if healthy else 'unavailable', reason='queued' if healthy else 'worker_unavailable')
                state = row['state']
                if state == 'complete':
                    result = _validate_result(json.loads(row['result']), payload)
                    return _envelope(payload, state=state, available=True, reason='forecast_complete', job_id=key, **result)
                return _envelope(payload, state=state if healthy or state in {'expired', 'failed'} else 'unavailable', reason=row['reason'] or ('queued' if healthy else 'worker_unavailable'), job_id=key)
        except (OSError, sqlite3.Error, ValueError, TypeError):
            return _envelope(payload, state='unavailable', reason='forecast_storage_unavailable')


def claim_job(data_dir, now=None):
    now = time.time() if now is None else float(now)
    with _db(data_dir) as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute("UPDATE kronos_jobs SET state='expired',reason='forecast_expired',updated=? WHERE state IN ('pending','running') AND valid_until<=?", (now, now))
        con.execute("UPDATE kronos_jobs SET state='failed',reason='worker_timeout',updated=? WHERE state='running' AND lease_until<=?", (now, now))
        if con.execute("SELECT 1 FROM kronos_jobs WHERE state='running' LIMIT 1").fetchone():
            return None
        row = con.execute("SELECT id,payload FROM kronos_jobs WHERE state='pending' ORDER BY created DESC LIMIT 1").fetchone()
        if row is None:
            return None
        con.execute("UPDATE kronos_jobs SET state='running',lease_until=?,updated=? WHERE id=?", (now + LEASE_SECONDS, now, row['id']))
        return {'id': row['id'], 'payload': json.loads(row['payload'])}


def complete_job(data_dir, job_id, result, now=None):
    now = time.time() if now is None else float(now)
    with _db(data_dir) as con:
        con.execute('BEGIN IMMEDIATE')
        row = con.execute('SELECT * FROM kronos_jobs WHERE id=?', (job_id,)).fetchone()
        if not row or row['state'] != 'running' or row['valid_until'] <= now or row['lease_until'] <= now:
            return False
        payload = json.loads(row['payload'])
        clean = _validate_result(result, payload)
        con.execute("UPDATE kronos_jobs SET state='complete',reason='forecast_complete',result=?,updated=?,lease_until=0 WHERE id=?", (json.dumps(clean | {'model_revision': MODEL_REVISION, 'tokenizer_revision': TOKENIZER_REVISION}, allow_nan=False), now, job_id))
        return True


def fail_job(data_dir, job_id, reason, now=None):
    now = time.time() if now is None else float(now)
    reason = reason if reason in {'model_files_unavailable', 'model_integrity_failed', 'inference_failed', 'invalid_model_result', 'invalid_candles', 'worker_timeout'} else 'inference_failed'
    with _db(data_dir) as con:
        con.execute("UPDATE kronos_jobs SET state='failed',reason=?,updated=?,lease_until=0 WHERE id=? AND state='running'", (reason, now, job_id))
