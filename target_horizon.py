"""Descriptive, source-separated past price excursions; never entry authority.

The current candidate's Entry-normalized distances are applied to disjoint past
holding windows. Those windows are not historical signals, an out-of-sample model
test, calibrated probabilities, or evidence that a target is currently reachable.
No candidate, candle, database, network service, or strategy setting is changed.
"""
import math

from timeframes import TIMEFRAME_SECONDS

REVISION = 'descriptive_horizon_v40'
MIN_WINDOWS = 8  # Collection threshold only; this does not establish validity.
SOURCE_KEYS = ('symbol', 'timeframe', 'provider', 'source_id')


def _number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('invalid_number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('invalid_number')
    return value


def _integer(value):
    value = _number(value)
    if value != int(value):
        raise ValueError('invalid_integer')
    return int(value)


def _summary(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    # Values are nonnegative; split the sum to avoid overflow in even medians.
    median = (ordered[middle] if len(ordered) % 2 else
              ordered[middle - 1] / 2 + ordered[middle] / 2) if ordered else None
    return {'n': len(values), 'minimum': min(values) if values else None,
            'median': median,
            'maximum': max(values) if values else None}


def _context(candidate, source):
    if not isinstance(source, dict):
        raise ValueError('source_unverified')
    result = {}
    for key in SOURCE_KEYS:
        value = source.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > 160:
            raise ValueError('source_unverified')
        result[key] = value
    # Do not silently normalize a mixed provider, symbol, or source identifier.
    if (candidate.get('symbol') != result['symbol']
            or candidate.get('timeframe') != result['timeframe']
            or result['timeframe'] not in TIMEFRAME_SECONDS):
        raise ValueError('source_mismatch')
    return result


def _geometry(candidate):
    prices = [_number(candidate.get(key)) for key in ('entry', 'stop', 'tp1', 'tp2', 'tp3')]
    entry, stop, a, b, c = prices
    side = candidate.get('side')
    if (min(prices) <= 0
            or not (stop < entry < a <= b <= c if side == 'LONG'
                    else stop > entry > a >= b >= c if side == 'SHORT' else False)):
        raise ValueError('invalid_geometry')
    distances = [100 * abs(price - entry) / entry for price in (stop, a, b, c)]
    if not all(math.isfinite(value) for value in distances):
        raise ValueError('invalid_geometry')
    return side, distances, dict(zip(('entry', 'stop', 'tp1', 'tp2', 'tp3'), prices))


def _bars(candles, source, seconds, as_of):
    """Validate only information closed by as_of; never inspect future OHLC."""
    if not isinstance(candles, (list, tuple)) or len(candles) > 200_000:
        raise ValueError('invalid_candles')
    by_time = {}
    excluded_open = duplicates = 0
    for raw in candles:
        if not isinstance(raw, dict):
            raise ValueError('invalid_candle')
        for key in SOURCE_KEYS:
            if key in raw and raw[key] != source[key]:
                raise ValueError('mixed_source')
        stamp = _integer(raw.get('time'))
        if stamp <= 0:
            raise ValueError('invalid_candle_time')
        if stamp + seconds > as_of:
            excluded_open += 1
            continue
        row = {key: _number(raw.get(key)) for key in ('open', 'high', 'low', 'close')}
        if (min(row.values()) <= 0 or row['low'] > min(row['open'], row['close'])
                or row['high'] < max(row['open'], row['close']) or row['low'] > row['high']):
            raise ValueError('invalid_ohlc')
        row['time'] = stamp
        if stamp in by_time:
            if by_time[stamp] != row:
                raise ValueError('conflicting_candles')
            duplicates += 1
        by_time[stamp] = row
    return by_time, excluded_open, duplicates


def _window(bars, side, distances, seconds):
    """Copy geometry as returns; stop-first excludes unknown intrabar order."""
    base = bars[0]['open']
    sign = 1 if side == 'LONG' else -1
    def move(price):
        return _number(sign * ((price - base) / base) * 100)
    excursions = [(move(bar['high' if sign == 1 else 'low']),
                   -move(bar['low' if sign == 1 else 'high'])) for bar in bars]
    mfe = max(0., max(favorable for favorable, _ in excursions))
    mae = max(0., max(adverse for _, adverse in excursions))
    hits = [None, None, None]
    ambiguous = [False, False, False]
    stop_bar = None
    for index, (favorable, adverse) in enumerate(excursions):
        stopped = adverse >= distances[0]
        touched = [favorable >= target for target in distances[1:]]
        if stopped:
            stop_bar = index + 1
            for target_index in range(3):
                ambiguous[target_index] = hits[target_index] is None and touched[target_index]
            break
        for target_index in range(3):
            if hits[target_index] is None and touched[target_index]:
                # OHLC identifies the containing interval, not an exact hit time.
                hits[target_index] = {'bar': index + 1,
                                      'elapsed_seconds_lower': index * seconds,
                                      'elapsed_seconds_upper': (index + 1) * seconds}
    return {'start': bars[0]['time'], 'end_exclusive': bars[-1]['time'] + seconds,
            'mfe_pct': mfe, 'mae_pct': mae, 'stop_bar': stop_bar,
            'hits': hits, 'ambiguous': ambiguous}


def assess(candidate, candles, *, as_of, source, max_windows=64):
    """Describe current distances against disjoint, fully past holding windows.

    ``source`` is the caller's exact market/feed identity. The function checks
    per-bar identities when supplied, but cannot prove unrecorded receipt times
    or exclude later archive corrections. It never pools different sources.
    ``as_of`` is a UTC Unix time, capped at the positive candidate.signal_time.
    Every counted window is complete before that frozen publication cutoff.
    Current distances are percentages of current Entry; historical windows each
    start at their own first open. No current ATR is assigned to old candles.
    """
    result = {'revision': REVISION, 'status': 'unavailable', 'reason': 'unverified_inputs',
              'entry_authority': False, 'probability_estimate': None,
              'statistical_validity_established': False, 'automatic_promotion': False,
              'changes_targets': False, 'sample_sufficient': False,
              'minimum_windows': MIN_WINDOWS, 'window_count': 0, 'targets': [],
              'exclusions': {}, 'limitations': [
                  'Current geometry applied to past windows; these are not historical signals.',
                  'Historical candle prices do not prove they were received before their close.',
                  'Later archive corrections cannot be detected from OHLC alone.',
                  'Window counts are descriptive observations, not calibrated probabilities.',
                  'The collection threshold does not establish statistical validity or profitability.',
                  'OHLC reveals a hit interval only; stop precedes target when order is unknown.',
                  'Price excursions ignore fees, slippage, liquidity, and actual execution.']}
    if not isinstance(candidate, dict):
        return result
    try:
        context = _context(candidate, source)
        side, distances, prices = _geometry(candidate)
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        as_of = _integer(as_of)
        if as_of <= 0:
            raise ValueError('invalid_as_of')
        max_windows = _integer(max_windows)
        if not 1 <= max_windows <= 128:
            raise ValueError('invalid_window_limit')
        hold = _integer(candidate.get('max_hold_bars', max(10, min(1200, round(72000 / seconds)))))
        if not 1 <= hold <= 5000:
            raise ValueError('invalid_holding_limit')
        signal_time = _integer(candidate.get('signal_time'))
        if signal_time <= 0:
            raise ValueError('candidate_time_unverified')
        if signal_time > as_of:
            raise ValueError('candidate_after_as_of')
        as_of = min(as_of, signal_time)
        by_time, excluded_open, duplicates = _bars(candles, context, seconds, as_of)
        result.update(source=context, side=side, as_of=as_of,
                      plan_binding={**context, 'side': side, **prices,
                                    'signal_time': signal_time,
                                    'as_of': as_of}, horizon_bars=hold,
                      horizon_seconds=hold * seconds, stop_distance_pct=distances[0],
                      target_distance_pct=distances[1:], max_windows=max_windows,
                      input_closed_bars=len(by_time),
                      exclusions={'open_or_future_bars': excluded_open, 'duplicate_bars': duplicates,
                                  'gap_windows': 0, 'incomplete_oldest_windows': 0})
        if not by_time:
            result['reason'] = 'closed_history_unavailable'
            return result
        latest = max(by_time)
        result['history_end_exclusive'] = latest + seconds
        result['history_age_seconds'] = as_of - latest - seconds
        # A stale tail must not be presented as the latest holding history.
        if as_of - latest - seconds >= seconds:
            result['reason'] = 'closed_history_stale'
            return result
        # Source schedules may have a non-UTC-zero offset. Use the latest known
        # closed open as phase, then require exact spacing at every position.
        if any((stamp - latest) % seconds for stamp in by_time):
            raise ValueError('misaligned_candles')
        oldest = min(by_time)
        windows = []
        for ordinal in range(max_windows):
            end = latest + seconds - ordinal * hold * seconds
            start = end - hold * seconds
            if start < oldest:
                result['exclusions']['incomplete_oldest_windows'] += int(end > oldest)
                break
            times = range(start, end, seconds)
            if any(stamp not in by_time for stamp in times):
                result['exclusions']['gap_windows'] += 1
                continue
            windows.append(_window([by_time[stamp] for stamp in times], side, distances, seconds))
        count = len(windows)
        result.update(window_count=count, sample_sufficient=count >= MIN_WINDOWS,
                      status='descriptive' if count >= MIN_WINDOWS else 'insufficient',
                      reason='descriptive_history_only' if count >= MIN_WINDOWS else 'insufficient_nonoverlapping_windows',
                      window_partition='backward_disjoint_from_last_closed_bar',
                      window_history_start=min(w['start'] for w in windows) if windows else None,
                      window_history_end_exclusive=max(w['end_exclusive'] for w in windows) if windows else None,
                      favorable_excursion_pct=_summary([w['mfe_pct'] for w in windows]),
                      adverse_excursion_pct=_summary([w['mae_pct'] for w in windows]),
                      windows=windows)
        for index, distance in enumerate(distances[1:]):
            hits = [w['hits'][index] for w in windows if w['hits'][index] is not None]
            hit_count = len(hits)
            ambiguous_count = sum(w['ambiguous'][index] for w in windows)
            result['targets'].append({
                'target': index + 1, 'distance_pct': distance,
                'window_count': count, 'hit_before_stop_count': hit_count,
                'not_hit_before_stop_count': count - hit_count,
                'ambiguous_stop_and_target_count': ambiguous_count,
                'hit_bar': _summary([hit['bar'] for hit in hits]),
                'hit_elapsed_seconds_lower': _summary([hit['elapsed_seconds_lower'] for hit in hits]),
                'hit_elapsed_seconds_upper': _summary([hit['elapsed_seconds_upper'] for hit in hits]),
                'relation_to_observed_favorable_range':
                    'unavailable' if not count else 'beyond_observed_maximum'
                    if distance > max(w['mfe_pct'] for w in windows) else 'within_observed_maximum'})
    except (ValueError, TypeError, KeyError, OverflowError, AttributeError) as exc:
        result.update(status='unavailable', reason=str(exc) or 'unverified_inputs',
                      sample_sufficient=False, window_count=0, targets=[])
    return result
