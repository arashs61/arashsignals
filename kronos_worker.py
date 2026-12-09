"""Isolated, local-only Kronos CPU worker. Importing this file imports no Torch.

Only a pinned vendor module and locally verified JSON/safetensors are loaded.
The model generates four independent paths, never calibrated probabilities or
entry authority. No Hugging Face download helper or pickle loader is invoked.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import importlib
import inspect
import json
import math
import os
from pathlib import Path
import random
import signal
import sqlite3
import sys
import threading
import time

from kronos_service import (CONTEXT_BARS, HORIZON_BARS, MODEL_REVISION, SAMPLE_COUNT,
    TOKENIZER_REVISION, UPSTREAM_COMMIT, claim_job, complete_job, fail_job,
    fingerprint, prepare_request, worker_heartbeat)

FILES = ('model/config.json', 'model/model.safetensors',
         'tokenizer/config.json', 'tokenizer/model.safetensors')
SEED = 4600256
MAX_RUNTIME_SECONDS = 80
_PREDICTORS = {}


class WorkerError(ValueError):
    pass


def _json(path, maximum=65536):
    if path.stat().st_size > maximum:
        raise WorkerError('model_integrity_failed')
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, UnicodeError) as exc:
        raise WorkerError('model_integrity_failed') from exc
    if not isinstance(value, dict):
        raise WorkerError('model_integrity_failed')
    return value


def verify_model_files(model_root):
    """Verify the root's pinned manifest before importing model code or Torch."""
    root = Path(model_root).resolve()
    try:
        manifest_path = root / 'manifest.json'
        if not manifest_path.is_file():
            raise WorkerError('model_files_unavailable')
        manifest = _json(manifest_path)
        if (manifest.get('upstream_commit') != UPSTREAM_COMMIT
                or manifest.get('model_revision') != MODEL_REVISION
                or manifest.get('tokenizer_revision') != TOKENIZER_REVISION
                or not isinstance(manifest.get('files'), dict)
                or set(manifest['files']) != set(FILES)):
            raise WorkerError('model_integrity_failed')
        for name in FILES:
            path = (root / name).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise WorkerError('model_files_unavailable')
            if path.stat().st_size <= 0 or path.stat().st_size > 512 * 1024 * 1024:
                raise WorkerError('model_integrity_failed')
            expected = manifest['files'][name]
            if (not isinstance(expected, str) or len(expected) != 64
                    or any(c not in '0123456789abcdef' for c in expected)):
                raise WorkerError('model_integrity_failed')
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                while block := stream.read(1024 * 1024):
                    digest.update(block)
            if digest.hexdigest() != expected:
                raise WorkerError('model_integrity_failed')
        identity = hashlib.sha256(json.dumps(manifest, sort_keys=True,
            separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        return root, identity
    except WorkerError:
        raise
    except OSError as exc:
        raise WorkerError('model_files_unavailable') from exc


def _configuration(path, model_class):
    config = _json(path)
    expected = {'Kronos': {'attn_dropout_p': 0.0, 'd_model': 832, 'ff_dim': 2048, 'ffn_dropout_p': 0.2, 'learn_te': True, 'n_heads': 16, 'n_layers': 12, 'resid_dropout_p': 0.2, 's1_bits': 10, 's2_bits': 10, 'token_dropout_p': 0.0}, 'KronosTokenizer': {'attn_dropout_p': 0.0, 'beta': 0.05, 'd_in': 6, 'd_model': 256, 'ff_dim': 512, 'ffn_dropout_p': 0.0, 'gamma': 1.1, 'gamma0': 1.0, 'group_size': 4, 'n_dec_layers': 4, 'n_enc_layers': 4, 'n_heads': 4, 'resid_dropout_p': 0.0, 's1_bits': 10, 's2_bits': 10, 'zeta': 0.05}}
    if config != expected.get(model_class.__name__):
        raise WorkerError('model_integrity_failed')
    parameters = inspect.signature(model_class.__init__).parameters
    names = {name for name in parameters if name != 'self'}
    if set(config) != names:
        raise WorkerError('model_integrity_failed')
    for name, value in config.items():
        if name == 'learn_te':
            if type(value) is not bool:
                raise WorkerError('model_integrity_failed')
        elif name in {'d_in', 'd_model', 'n_heads', 'ff_dim', 'n_enc_layers',
                      'n_dec_layers', 's1_bits', 's2_bits', 'group_size', 'n_layers'}:
            limit = 4096 if name == 'ff_dim' else 1024 if name == 'd_model' else 16
            if type(value) is not int or not 1 <= value <= limit:
                raise WorkerError('model_integrity_failed')
        elif isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise WorkerError('model_integrity_failed')
        elif name.endswith('_p') and not 0 <= value <= 1:
            raise WorkerError('model_integrity_failed')
    if 'd_in' in config and config['d_in'] != 6:
        raise WorkerError('model_integrity_failed')
    if config['d_model'] % config['n_heads']:
        raise WorkerError('model_integrity_failed')
    return config


class _LocalPredictor:
    def __init__(self, torch, predictor):
        self.torch, self.predictor = torch, predictor

    def set_seed(self, seed):
        self.torch.manual_seed(seed)

    def predict(self, **kwargs):
        with self.torch.inference_mode():
            return self.predictor.predict(**kwargs)


def _load_predictor(model_root):
    root, identity = verify_model_files(model_root)
    key = (str(root), identity)
    if key in _PREDICTORS:
        return _PREDICTORS[key]
    # Dependencies exist only in the isolated worker environment. They are not
    # installed, imported or updated by an HTTP request or web-process startup.
    os.environ.setdefault('OMP_NUM_THREADS', '2')
    os.environ.setdefault('MKL_NUM_THREADS', '2')
    os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')
    import torch
    from safetensors.torch import load_file
    torch.set_num_threads(2)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass  # Already fixed during a previous local model load in this worker.
    vendor = Path(__file__).resolve().parent / 'vendor' / 'kronos'
    if str(vendor) not in sys.path:
        sys.path.insert(0, str(vendor))
    module = importlib.import_module('model')
    if not Path(module.__file__).resolve().is_relative_to(vendor.resolve()):
        raise WorkerError('model_integrity_failed')
    tokenizer = module.KronosTokenizer(**_configuration(root / 'tokenizer/config.json', module.KronosTokenizer))
    model = module.Kronos(**_configuration(root / 'model/config.json', module.Kronos))
    for instance, name in ((tokenizer, 'tokenizer'), (model, 'model')):
        # Safetensors contains tensors, not a Python object graph. Strict keys
        # and shapes must match the pinned architecture before any inference.
        instance.load_state_dict(load_file(str(root / name / 'model.safetensors'), device='cpu'), strict=True)
        instance.eval()
        instance.requires_grad_(False)
    predictor = _LocalPredictor(torch, module.KronosPredictor(model, tokenizer,
        device='cpu', max_context=CONTEXT_BARS))
    _PREDICTORS.clear()  # One pinned model at a time; no unbounded tensor cache.
    _PREDICTORS[key] = predictor
    return predictor


def _validate_payload(payload, now=None):
    if not isinstance(payload, dict):
        raise WorkerError('invalid_candles')
    try:
        cutoff = payload['as_of_bar'] + payload['seconds']
        prepared = prepare_request(payload['candles'], payload['symbol'], payload['timeframe'],
            payload['provider'], payload['source_id'], payload['cost_bps'], now=cutoff)
        if prepared != payload or payload.get('seed') != SEED:
            raise WorkerError('invalid_candles')
        if now is not None and not cutoff <= now < cutoff + payload['seconds']:
            raise WorkerError('invalid_candles')
        return prepared
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        if isinstance(exc, WorkerError):
            raise
        raise WorkerError('invalid_candles') from exc


def infer(payload, model_root, predictor=None):
    """Forecast four separately seeded paths from one frozen 256-bar prefix.

    Injected test predictors implement set_seed(seed) and the upstream predict
    keyword protocol. Repeated calls use seeds 4600256 through 4600259. Historical
    evaluation is permitted here; the live queue independently checks freshness.
    The returned sample range has no calibrated or nominal coverage claim.
    """
    started = time.monotonic()
    payload = _validate_payload(payload)
    import numpy as np
    import pandas as pd
    predictor = predictor if predictor is not None else _load_predictor(model_root)
    if not callable(getattr(predictor, 'set_seed', None)) or not callable(getattr(predictor, 'predict', None)):
        raise WorkerError('inference_failed')
    bars = payload['candles']
    # No real turnover amount is present. Explicit zero denotes missing amount
    # and prevents upstream's default volume * mean(OHLC) estimate being used.
    data = pd.DataFrame([{key: row[key] for key in ('open', 'high', 'low', 'close', 'volume')}
                         for row in bars])
    data['amount'] = 0.
    x_time = pd.Series(pd.to_datetime([row['time'] for row in bars], unit='s', utc=True))
    future_times = [payload['as_of_bar'] + (i + 1) * payload['seconds'] for i in range(HORIZON_BARS)]
    y_time = pd.Series(pd.to_datetime(future_times, unit='s', utc=True))
    columns = ('open', 'high', 'low', 'close', 'volume')
    paths = []
    for index in range(SAMPLE_COUNT):
        if time.monotonic() - started >= MAX_RUNTIME_SECONDS:
            raise WorkerError('worker_timeout')
        seed = (payload['seed'] + index) % (2 ** 32)
        random.seed(seed)
        np.random.seed(seed)
        predictor.set_seed(seed)
        output = predictor.predict(df=data.copy(deep=True), x_timestamp=x_time.copy(),
            y_timestamp=y_time.copy(), pred_len=HORIZON_BARS, T=1., top_k=0,
            top_p=.9, sample_count=1, verbose=False)
        if (not isinstance(output, pd.DataFrame) or len(output) != HORIZON_BARS
                or not set(columns).issubset(output.columns)
                or not pd.DatetimeIndex(output.index).equals(pd.DatetimeIndex(y_time))):
            raise WorkerError('invalid_model_result')
        values = output.loc[:, list(columns)].to_numpy(dtype=float, copy=True)
        if (values.shape != (HORIZON_BARS, len(columns))
                or not np.isfinite(values).all() or (values[:, :4] <= 0).any()
                or (values[:, 4] < 0).any()
                or (values[:, 2] > values[:, 1]).any()):
            raise WorkerError('invalid_model_result')
        # The decoder predicts each OHLC field separately. Expand only the
        # forecast range to include the predicted open and close.
        values[:, 1] = np.maximum(values[:, 1], np.maximum(values[:, 0], values[:, 3]))
        values[:, 2] = np.minimum(values[:, 2], np.minimum(values[:, 0], values[:, 3]))
        paths.append(values)
    paths = np.asarray(paths)
    means = paths.mean(axis=0)
    last_close = bars[-1]['close']
    horizons = []
    for horizon in (3, 6):
        closes = paths[:, horizon - 1, 3]
        point = float(closes.mean())
        horizons.append({'horizon_bars': horizon, 'horizon_seconds': horizon * payload['seconds'],
            'point_price': point, 'low': float(closes.min()), 'high': float(closes.max()),
            'return_pct': 100 * (point / last_close - 1),
            'up_path_fraction': float((closes > last_close).mean())})
    runtime = time.monotonic() - started
    if runtime >= MAX_RUNTIME_SECONDS:
        raise WorkerError('worker_timeout')
    return {'model_revision': MODEL_REVISION, 'tokenizer_revision': TOKENIZER_REVISION,
        'horizons': horizons, 'forecast_candles': [dict(time=stamp,
            **{key: float(means[i, j]) for j, key in enumerate(columns)}) for i, stamp in enumerate(future_times)],
        'sample_count': SAMPLE_COUNT, 'range_kind': 'uncalibrated_sample_range',
        'range_calibrated': False, 'entry_authority': False, 'validated_for_entry': False,
        'amount_source': 'missing_zero_not_estimated', 'runtime_seconds': runtime}


@contextmanager
def _deadline():
    usable = hasattr(signal, 'setitimer') and threading.current_thread() is threading.main_thread()
    if not usable:
        yield
        return
    previous = signal.getsignal(signal.SIGALRM)
    def timeout(*_):
        raise WorkerError('worker_timeout')
    signal.signal(signal.SIGALRM, timeout)
    signal.setitimer(signal.ITIMER_REAL, MAX_RUNTIME_SECONDS)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _sqlite_busy(error):
    return (isinstance(error, sqlite3.OperationalError)
            and (getattr(error, 'sqlite_errorcode', 0) & 0xFF) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED})


def _queue_write(write, *args, clock):
    for attempt in range(3):
        try:
            return write(*args, now=clock())
        except sqlite3.OperationalError as exc:
            if attempt == 2 or not _sqlite_busy(exc):
                raise
            time.sleep(.2)


def run_once(data_dir, model_root, *, predictor=None, clock=time.time):
    _queue_write(worker_heartbeat, data_dir, 'idle', clock=clock)
    job = _queue_write(claim_job, data_dir, clock=clock)
    if job is None:
        return False
    try:
        _queue_write(worker_heartbeat, data_dir, 'running', clock=clock)
        payload = _validate_payload(job['payload'], now=clock())
        if job['id'] != fingerprint(payload):
            raise WorkerError('invalid_candles')
        with _deadline():
            result = infer(payload, model_root, predictor=predictor)
        _queue_write(complete_job, data_dir, job['id'], result, clock=clock)
    except Exception as exc:
        if _sqlite_busy(exc):
            raise
        reason = str(exc) if isinstance(exc, WorkerError) else 'inference_failed'
        _queue_write(fail_job, data_dir, job['id'], reason, clock=clock)
    finally:
        _queue_write(worker_heartbeat, data_dir, 'idle', clock=clock)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description='Local-only bounded Kronos CPU worker')
    parser.add_argument('--data-dir', required=True)
    parser.add_argument('--model-root', required=True)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args(argv)
    starting = True
    last_busy = -60.
    while True:
        try:
            if starting:
                _queue_write(worker_heartbeat, args.data_dir, 'starting', clock=time.time)
                starting = False
            worked = run_once(args.data_dir, args.model_root)
        except sqlite3.OperationalError as exc:
            if not _sqlite_busy(exc):
                raise
            now = time.monotonic()
            if now - last_busy >= 60.:
                print('Kronos queue busy; retrying.', file=sys.stderr)
                last_busy = now
            if args.once:
                return 1
            worked = False
        if args.once:
            return 0
        if not worked:
            time.sleep(2)


if __name__ == '__main__':
    raise SystemExit(main())
