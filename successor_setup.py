"""Causal same-side successor veto; never entry authority or a price adjustment.

The caller selects the latest filled predecessor in the same publication cohort,
market and timeframe, including across provider changes. A receipt is frozen at
the original closed-bar calculation and checked again at insertion. Bar indices
are deliberately excluded: moving history windows cannot renew a setup.
"""
import hashlib
import json
import math

from signal_engine import _profile, ema, js_round, rma
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe
from trade_tracker import parse_utc_timestamp

REVISION = 'closed_trigger_successor_v58'
ACTIVE = {'PENDING_ENTRY', 'OPEN', 'PARTIAL'}
TERMINAL = {'STOPPED', 'TARGET_COMPLETE', 'TIME_EXIT'}
PRICES = ('entry', 'stop', 'tp1', 'tp2', 'tp3')


def _number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('invalid_number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('invalid_number')
    return value


def _stamp(value):
    if isinstance(value, str) and not value.replace('.', '', 1).isdigit():
        value = parse_utc_timestamp(value)
    number = _number(value)
    if number <= 0 or number != int(number):
        raise ValueError('invalid_timestamp')
    return int(number)


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def _binding(candidate, source):
    source = source or candidate.get('successor_source') or {}
    symbol = str(candidate.get('source_symbol') or candidate['symbol']).upper()
    frame = normalize_timeframe(candidate['timeframe'])
    provider = str(source.get('provider') or source.get('data_provider') or '').upper()
    source_id = str(source.get('source_id') or '')
    if (not provider or str(source.get('symbol') or '').upper() != symbol
            or normalize_timeframe(source.get('timeframe')) != frame
            or (candidate.get('data_provider') and str(candidate['data_provider']).upper() != provider)
            or (candidate.get('source_id') and candidate['source_id'] != source_id)):
        raise ValueError('source_mismatch')
    side = candidate['side']
    if side not in {'LONG', 'SHORT'}:
        raise ValueError('invalid_side')
    prices = {key: _number(candidate[key]) for key in PRICES}
    if min(prices.values()) <= 0:
        raise ValueError('invalid_prices')
    e, s, a, b, c = (prices[key] for key in PRICES)
    if not (s < e < a <= b <= c if side == 'LONG' else s > e > a >= b >= c):
        raise ValueError('invalid_geometry')
    return {'symbol': symbol, 'timeframe': frame, 'side': side,
            'signal_time': _stamp(candidate['signal_time']),
            'entry_mode': str(candidate.get('entry_mode') or 'FULL'),
            'provider': provider, 'source_id': source_id, **prices,
            'input_digest': str(candidate.get('input_digest') or ''),
            'technical_ready': candidate.get('preview_complete') is True,
            'data_exact': candidate.get('data_exact') is True}


def _closed_rows(candles, binding, as_of):
    seconds = TIMEFRAME_SECONDS[binding['timeframe']]
    cutoff = binding['signal_time']
    if as_of is not None and _number(as_of) < cutoff:
        raise ValueError('decision_not_closed')
    rows = []
    for raw in candles or []:
        row = {'time': _stamp(raw['time']),
               **{key: _number(raw[key]) for key in ('open', 'high', 'low', 'close')},
               'volume': _number(raw.get('volume') or 0)}
        if (row['time'] + seconds > cutoff or min(row[k] for k in ('open', 'high', 'low', 'close')) <= 0
                or row['low'] > min(row['open'], row['close'])
                or row['high'] < max(row['open'], row['close'])
                or row['volume'] < 0 or (rows and row['time'] <= rows[-1]['time'])):
            raise ValueError('invalid_closed_history')
        rows.append(row)
    if (not rows or rows[-1]['time'] + seconds != cutoff
            or not math.isclose(rows[-1]['close'], binding['entry'], rel_tol=1e-10, abs_tol=1e-10)):
        raise ValueError('history_endpoint_mismatch')
    return rows


def _scale(base, seconds, minimum, maximum):
    return max(minimum, min(maximum, js_round(base * 900 / seconds)))


def _continuation_trigger(rows, evidence, side, seconds):
    """Exactly the existing EMA/ATR retest and rolling-break formulas."""
    if len(rows) < 60:
        raise ValueError('continuation_history_incomplete')
    closes = [r['close'] for r in rows]
    fast_len = min(_scale(21, seconds, 2, 600), len(rows))
    atr_len = min(_scale(14, seconds, 3, 210), len(rows))
    fast = ema(closes, fast_len)
    lead = ema(closes, max(2, js_round(fast_len * .55)))
    ranges = [r['high'] - r['low'] if i == 0 else max(
        r['high'] - r['low'], abs(r['high'] - closes[i - 1]), abs(r['low'] - closes[i - 1]))
        for i, r in enumerate(rows)]
    atr = rma(ranges, atr_len)
    lookback = _scale(8, seconds, 3, 12)
    if evidence.get('rolling_lookback_bars') != lookback:
        raise ValueError('continuation_evidence_mismatch')
    is_long = side == 'LONG'
    retests = [i for i in range(max(1, len(rows) - lookback), len(rows))
               if (rows[i]['low'] <= fast[i] + atr[i] * .35 and closes[i] >= lead[i]
                   if is_long else rows[i]['high'] >= fast[i] - atr[i] * .35 and closes[i] <= lead[i])]
    momentum = (closes[-1] > closes[-2] and closes[-1] > lead[-1] and lead[-1] > lead[-2]
                if is_long else closes[-1] < closes[-2] and closes[-1] < lead[-1] and lead[-1] < lead[-2])
    last = rows[-1]
    bar_range = max(last['high'] - last['low'], 1e-9)
    profile = _profile(seconds)
    body = (last['close'] > last['open'] and abs(last['close'] - last['open']) / bar_range >= profile['body']
            and (last['close'] - last['low']) / bar_range >= .60 if is_long else
            last['close'] < last['open'] and abs(last['close'] - last['open']) / bar_range >= profile['body']
            and (last['close'] - last['low']) / bar_range <= .40)
    previous = rows[-(lookback + 1):-1]
    latest_atr = max(atr[-1], 1e-9)
    threshold = (max(r['high'] for r in previous) + latest_atr * profile['buffer'] * .50 if is_long else
                 min(r['low'] for r in previous) - latest_atr * profile['buffer'] * .50)
    rolling = bool(body and (closes[-1] > threshold if is_long else closes[-1] < threshold))
    if (evidence.get('rolling_break_confirmed') is not rolling
            or evidence.get('retest_found') is not bool(retests)
            or evidence.get('momentum_confirmed') is not bool(momentum)
            or not math.isclose(_number(evidence['rolling_trigger_price']), threshold, rel_tol=1e-10, abs_tol=1e-10)):
        raise ValueError('continuation_evidence_mismatch')
    if rolling:
        return 'rolling_break', rows[-1]['time']
    if retests and momentum:
        return 'ema_retest', rows[retests[-1]]['time']
    raise ValueError('continuation_trigger_missing')


def _trigger(candidate, rows, binding):
    evidence = candidate.get('entry_evidence') or {}
    if (evidence.get('side') != binding['side'] or str(evidence.get('timeframe')) != binding['timeframe']
            or _stamp(evidence.get('candle_close_time')) != binding['signal_time']
            or not math.isclose(_number(evidence.get('last_close')), binding['entry'], rel_tol=1e-10, abs_tol=1e-10)):
        raise ValueError('trigger_endpoint_mismatch')
    mode, side = binding['entry_mode'], binding['side']
    seconds = TIMEFRAME_SECONDS[binding['timeframe']]
    if mode == 'CONTINUATION':
        return _continuation_trigger(rows, evidence, side, seconds)
    if mode == 'FULL':
        if evidence.get('structure_active') is not True:
            raise ValueError('structure_not_active')
        stop = (candidate.get('entry_diagnostics') or {}).get('stop_policy') or {}
        reference = stop.get('external_reference') or stop.get('structure_reference') or {}
        if reference.get('kind') == 'recent_break_or_retest':
            return 'structure_break_or_retest', _stamp(reference.get('event_open_time'))
        if stop.get('reference_kind') == 'recent_break_or_retest':
            return 'structure_break_or_retest', _stamp(stop.get('reference_event_open_time'))
        raise ValueError('structure_event_missing')
    if mode == 'HYBRID_V4':
        legacy = candidate.get('legacy_v4') or {}
        prefix = 'long' if side == 'LONG' else 'short'
        age = legacy.get(prefix + '_cross_age')
        if (legacy.get(prefix + '_cross_recent') is not True or isinstance(age, bool)
                or not isinstance(age, int) or not 0 <= age <= 2 or len(rows) <= age):
            raise ValueError('hybrid_cross_missing')
        return 'supertrend_cross', rows[-1 - age]['time']
    if mode == 'EARLY':
        if evidence.get('pivot_fresh') is not True:
            raise ValueError('early_pivot_not_fresh')
        left, right = _scale(3, seconds, 2, 12), _scale(3, seconds, 2, 4)
        key = 'high' if side == 'LONG' else 'low'
        choose = max if side == 'LONG' else min
        pivots = [i for i in range(left, len(rows) - right)
                  if rows[i][key] == choose(r[key] for r in rows[i-left:i+right+1])]
        if not pivots or not math.isclose(rows[pivots[-1]][key], _number(evidence.get('pivot_price')),
                                          rel_tol=1e-10, abs_tol=1e-10):
            raise ValueError('early_pivot_missing')
        # A pivot is only known after its right-hand confirmation candle closes.
        return 'early_pivot_confirmation', rows[pivots[-1] + right]['time']
    raise ValueError('unknown_entry_mode')


def derive_setup_proof(candidate, candles, *, source=None, as_of=None):
    """Freeze a source-bound closed trigger; an unavailable receipt grants nothing."""
    proof = {'revision': REVISION, 'verified': False, 'technical_ready': False,
             'reason': 'successor_trigger_unverified', 'entry_authority': False}
    try:
        binding = _binding(candidate, source)
        proof.update(binding=binding, technical_ready=binding['technical_ready'] and binding['data_exact'])
        rows = _closed_rows(candles, binding, as_of)
        kind, event = _trigger(candidate, rows, binding)
        if not binding['data_exact'] or event not in {r['time'] for r in rows}:
            raise ValueError('trigger_not_in_exact_closed_history')
        proof.update(verified=True, reason='closed_setup_trigger', kind=kind,
                     event_open_time=event, available_at=event + TIMEFRAME_SECONDS[binding['timeframe']],
                     last_closed_open_time=rows[-1]['time'], history_digest=_hash(rows))
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError) as exc:
        proof['detail'] = str(exc)[:100]
    proof['digest'] = _hash(proof)
    return proof


def _verified_proof(proof, binding):
    try:
        if not isinstance(proof, dict):
            return False
        payload = {k: v for k, v in proof.items() if k != 'digest'}
        seconds = TIMEFRAME_SECONDS[binding['timeframe']]
        event = _stamp(proof.get('event_open_time'))
        return (proof.get('revision') == REVISION and proof.get('digest') == _hash(payload)
                and proof.get('verified') is True and proof.get('binding') == binding
                and proof.get('entry_authority') is False and bool(proof.get('kind'))
                and proof.get('last_closed_open_time') == binding['signal_time'] - seconds
                and event <= proof['last_closed_open_time']
                and proof.get('available_at') == event + seconds <= binding['signal_time']
                and proof.get('technical_ready') is (binding['technical_ready'] and binding['data_exact']))
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def assess_successor(candidate, predecessor, candles=None, *, source=None, as_of=None, proof=None):
    """Veto reused same-side setups; the caller still applies every original gate.

    ``predecessor`` is None or ``{'signal': row, 'tracking': row}``. The database
    caller must select the latest FILLED predecessor of this native/shadow cohort
    across all providers; canceled/unfilled observations do not reset lineage.
    A frozen receipt lives at ``candidate.ai_payload.setup_trigger``.
    """
    result = {'revision': REVISION, 'approved': False, 'allowed': False, 'required': False,
              'reason': 'successor_predecessor_unverified', 'entry_authority': False}
    if proof is None:
        proof = (derive_setup_proof(candidate, candles, source=source, as_of=as_of) if candles is not None else
                 (candidate.get('ai_payload') or {}).get('setup_trigger'))
    result['proof'] = proof
    if predecessor is None:
        result.update(approved=True, allowed=True, reason='successor_first_plan')
        return result
    try:
        previous, tracking = predecessor['signal'], predecessor['tracking']
        result['predecessor_id'] = previous.get('id')
        status = tracking.get('status') or tracking.get('tracking_status')
        if status in ACTIVE:
            result['reason'] = 'successor_predecessor_active'
            return result
        symbol = str(candidate.get('source_symbol') or candidate['symbol']).upper()
        frame = normalize_timeframe(candidate['timeframe'])
        if (str(previous.get('source_symbol') or previous.get('symbol')).upper() != symbol
                or normalize_timeframe(previous.get('timeframe')) != frame
                or status not in TERMINAL or _number(tracking.get('entry_fill')) <= 0
                or previous.get('side') not in {'LONG', 'SHORT'} or candidate.get('side') not in {'LONG', 'SHORT'}):
            return result
        closed = _stamp(tracking.get('closed_at'))
        if closed >= _stamp(candidate['signal_time']):
            return result
        result['predecessor_terminal_open_time'] = closed
        if previous['side'] != candidate['side']:
            result.update(approved=True, allowed=True, reason='successor_opposite_direction')
            return result
        result['required'] = True
        try:
            binding = _binding(candidate, source)
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            result['reason'] = 'successor_source_unverified'
            return result
        if not _verified_proof(proof, binding):
            result['reason'] = 'successor_trigger_unverified'
        elif proof.get('technical_ready') is not True:
            result['reason'] = 'successor_technical_setup_unconfirmed'
        elif proof['event_open_time'] <= closed:
            result['reason'] = 'successor_setup_not_after_exit'
        else:
            result.update(approved=True, allowed=True, reason='successor_setup_fresh')
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        pass
    return result
