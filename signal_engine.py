"""Deterministic, server-side hybrid signal engine for closed market candles.

The browser may render previews, but only this module can promote a setup to a
server signal.  V11 combines the broad opportunity trigger from the old v4
strategy with the risk, data-quality, structure and execution gates from v10.9.
It uses no future bars or open-candle values.
"""

from __future__ import annotations

import math
from stop_policy import structural_stops


from timeframes import TIMEFRAME_SECONDS, confirmation_frames, normalize_timeframe

PIVOT_BREAK_IDENTITY = 'confirmed_pivot_index_v1'


def clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def js_round(value):
    """Match JavaScript/Pine positive-value rounding used by the reference logic."""
    return math.floor(float(value) + .5)


def ema(values, period):
    if not values:
        return []
    usable = int(clamp(period, 2, max(2, len(values))))
    factor = 2 / (usable + 1)
    result = [float(values[0])]
    for value in values[1:]:
        result.append(float(value) * factor + result[-1] * (1 - factor))
    return result


def sma(values, period):
    """Simple moving average with a stable warm-up for deterministic parity."""
    if not values:
        return []
    usable = int(clamp(period, 1, max(1, len(values))))
    result = []
    running = 0.0
    for index, value in enumerate(values):
        running += float(value)
        if index >= usable:
            running -= float(values[index - usable])
        result.append(running / min(index + 1, usable))
    return result


def rma(values, period):
    if not values:
        return []
    usable = int(clamp(period, 1, max(1, len(values))))
    result = [float(values[0])]
    for value in values[1:]:
        result.append((result[-1] * (usable - 1) + float(value)) / usable)
    return result


def confirmation_history_requirement(timeframe):
    """Keep data acquisition aligned with the existing HTF EMA warmup."""
    seconds = TIMEFRAME_SECONDS.get(str(timeframe).upper(), 300)
    return int(clamp(js_round(200 * 900 / seconds), 20, 200))


def closed_candles(candles, timeframe, now_timestamp):
    """Return only complete bars, sorted and stripped to validated OHLCV fields."""
    seconds = TIMEFRAME_SECONDS.get(str(timeframe).upper(), 300)
    result = []
    for raw in sorted(candles or [], key=lambda item: int(item.get("time", 0))):
        try:
            candle = {
                "time": int(raw["time"]), "open": float(raw["open"]),
                "high": float(raw["high"]), "low": float(raw["low"]),
                "close": float(raw["close"]), "volume": float(raw.get("volume") or 0),
            }
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        values = (candle["open"], candle["high"], candle["low"], candle["close"], candle["volume"])
        if not all(math.isfinite(value) for value in values):
            continue
        if candle["open"] <= 0 or candle["low"] <= 0 or candle["high"] < candle["low"]:
            continue
        if candle["time"] + seconds <= int(now_timestamp):
            result.append(candle)
    return result


def _profile(chart_seconds):
    if chart_seconds <= 60:
        return {"name": "Micro / 1m", "buffer": .10, "adx_min": 22, "adx_strong": 32, "vol": 1.10, "body": .40, "candle_atr": 2, "ema_atr": 1, "min_score": 72, "edge": 5, "votes": 4, "st_factor": 3.5, "min_sep": .08, "rr": (1.2, 2, 3)}
    if chart_seconds <= 300:
        return {"name": "Scalp 2m-5m", "buffer": .08, "adx_min": 20, "adx_strong": 30, "vol": 1.05, "body": .38, "candle_atr": 2.2, "ema_atr": 1.1, "min_score": 70, "edge": 4, "votes": 4, "st_factor": 3.2, "min_sep": .07, "rr": (1.3, 2.2, 3.5)}
    if chart_seconds <= 900:
        return {"name": "Baseline 15m", "buffer": .05, "adx_min": 18, "adx_strong": 28, "vol": 1, "body": .35, "candle_atr": 2.5, "ema_atr": 1.35, "min_score": 65, "edge": 3, "votes": 3, "st_factor": 3, "min_sep": .05, "rr": (1.5, 2.5, 4)}
    if chart_seconds <= 1800:
        return {"name": "Intraday 30m", "buffer": .05, "adx_min": 17, "adx_strong": 27, "vol": .95, "body": .33, "candle_atr": 2.8, "ema_atr": 1.5, "min_score": 63, "edge": 3, "votes": 3, "st_factor": 3, "min_sep": .04, "rr": (1.4, 2.4, 3.8)}
    if chart_seconds <= 3600:
        return {"name": "Intraday 1h", "buffer": .05, "adx_min": 16, "adx_strong": 26, "vol": .90, "body": .30, "candle_atr": 3, "ema_atr": 1.6, "min_score": 62, "edge": 2, "votes": 3, "st_factor": 3, "min_sep": .03, "rr": (1.4, 2.3, 3.6)}
    if chart_seconds < 86400:
        return {"name": "Swing 2h-12h", "buffer": .04, "adx_min": 15, "adx_strong": 25, "vol": .85, "body": .28, "candle_atr": 3.2, "ema_atr": 1.75, "min_score": 60, "edge": 2, "votes": 3, "st_factor": 3, "min_sep": .03, "rr": (1.5, 2.5, 4)}
    return {"name": "Daily", "buffer": .03, "adx_min": 15, "adx_strong": 24, "vol": .8, "body": .25, "candle_atr": 3.5, "ema_atr": 2, "min_score": 60, "edge": 2, "votes": 3, "st_factor": 3, "min_sep": .02, "rr": (1.5, 2.5, 4)}


def _current_stop_reference(side, candles, lookback_bars, *, broken_level=None,
                            broken_pivot_index=None, structure_event_index=None, pivots=()):
    """Select by recent structural evidence, never by distance to the ATR cap.

    A recent break/retest may validate a much older pivot. Its event age and
    original pivot age remain separate. Fallback pivots must themselves lie
    inside the same closed-bar window as the local invalidation extrema.
    """
    current=len(candles)-1
    entry=float(candles[-1]['close'])
    rejected=[]

    def evidence(kind, price, pivot_index, event_index):
        def stamp(index):
            return candles[index].get('time') if isinstance(index,int) and 0<=index<=current else None
        return {'kind':kind,'price':price,'pivot_index':pivot_index,
                'pivot_open_time':stamp(pivot_index),
                'pivot_age_bars':current-pivot_index if isinstance(pivot_index,int) else None,
                'event_index':event_index,'event_open_time':stamp(event_index),
                'event_age_bars':current-event_index if isinstance(event_index,int) else None}

    def check(item):
        price=item['price'];age=item['event_age_bars']
        if not isinstance(price,(float,int)) or not math.isfinite(price) or price<=0:
            reason='invalid_reference_price'
        elif not (price<entry if side=='LONG' else price>entry):
            reason='reference_wrong_side'
        elif age is None or age<0:
            reason='reference_event_unavailable'
        elif age>=lookback_bars:
            reason='stale_reference'
        else:
            return True
        rejected.append({**item,'reason':reason})
        return False

    if broken_level is not None:
        item=evidence('recent_break_or_retest',broken_level,broken_pivot_index,structure_event_index)
        if check(item):
            return broken_level,{**item,'rejected_references':rejected}
    for pivot in reversed(pivots):
        item=evidence('confirmed_pivot',pivot['price'],pivot['index'],pivot['index'])
        if check(item):
            return pivot['price'],{**item,'rejected_references':rejected}
    return None,{'kind':'local_extreme','price':None,'rejected_references':rejected}


def _admission_thresholds(score_floor, edge_required, votes_required, relaxation):
    """Reduce the margin above a neutral score and above one quality vote."""
    if not relaxation:
        return score_floor, edge_required, votes_required
    strictness = 1 - relaxation
    return (50 + (score_floor - 50) * strictness, edge_required * strictness,
            1 + (votes_required - 1) * strictness)


def analyze(candles, mid_candles, high_candles, timeframe, symbol, *, data_exact=True,
            providers=(), mid_frame="", high_frame="", model_version="v12.0.0 XGBoost Regime Ensemble",
            round_trip_cost_bps=10.0, entry_relaxation=0.0):
    """Analyze already-closed candles and return a candidate plus its eligibility."""
    if type(entry_relaxation) not in (int, float) or not 0 <= entry_relaxation <= .5:
        raise ValueError('invalid_entry_relaxation')
    timeframe = normalize_timeframe(timeframe)
    chart_seconds = TIMEFRAME_SECONDS.get(timeframe, 300)
    if len(candles) < 60:
        return {"ready": False, "reason": "not_enough_candles", "candidate": None}
    if timeframe == '1' and len(candles) < 3000:
        return {"ready": False, "reason": "insufficient_technical_history", "candidate": None,
                "required_candles": 3000, "received_candles": len(candles)}
    profile = _profile(chart_seconds)
    round_trip_cost_bps = float(round_trip_cost_bps)
    if not math.isfinite(round_trip_cost_bps) or round_trip_cost_bps < 0:
        raise ValueError('invalid_round_trip_cost')

    def scale_len(base, minimum, maximum):
        return int(clamp(js_round(base * 900 / chart_seconds), minimum, maximum))

    closes = [float(item["close"]) for item in candles]
    highs = [float(item["high"]) for item in candles]
    lows = [float(item["low"]) for item in candles]
    fast_len = min(scale_len(21, 2, 600), len(candles))
    slow_len = min(scale_len(200, 20, 3000), len(candles))
    atr_len = min(scale_len(14, 3, 210), len(candles))
    di_len = min(scale_len(14, 3, 210), len(candles))
    adx_smooth = min(scale_len(14, 3, 210), len(candles))
    vol_len = min(scale_len(20, 5, 300), len(candles))
    regime_len = min(scale_len(20, 5, 300), len(candles) - 1)
    fast_series, slow_series = ema(closes, fast_len), ema(closes, slow_len)
    lead_len = max(2, js_round(fast_len * .55))
    lead_series = ema(closes, lead_len)
    true_ranges = [
        item["high"] - item["low"] if index == 0 else max(
            item["high"] - item["low"], abs(item["high"] - closes[index - 1]),
            abs(item["low"] - closes[index - 1]))
        for index, item in enumerate(candles)
    ]
    atr_series = rma(true_ranges, atr_len)
    atr = max(atr_series[-1], 1e-9)
    plus_dm, minus_dm = [0.0], [0.0]
    for index in range(1, len(candles)):
        up = max(highs[index] - highs[index - 1], 0)
        down = max(lows[index - 1] - lows[index], 0)
        plus_dm.append(up if up > down else 0)
        minus_dm.append(down if down > up else 0)
    tr_di, plus_rma, minus_rma = rma(true_ranges, di_len), rma(plus_dm, di_len), rma(minus_dm, di_len)
    pdi_series = [100 * plus_rma[i] / max(tr_di[i], 1e-9) for i in range(len(candles))]
    mdi_series = [100 * minus_rma[i] / max(tr_di[i], 1e-9) for i in range(len(candles))]
    dx = [100 * abs(pdi_series[i] - mdi_series[i]) / max(pdi_series[i] + mdi_series[i], 1e-9) for i in range(len(candles))]
    adx, pdi, mdi = rma(dx, adx_smooth)[-1], pdi_series[-1], mdi_series[-1]

    def supertrend_state(factor):
        final_upper = final_lower = trend_line = 0.0
        direction = 1
        lines, directions = [], []
        for index, bar in enumerate(candles):
            middle = (bar["high"] + bar["low"]) / 2
            basic_upper = middle + factor * atr_series[index]
            basic_lower = middle - factor * atr_series[index]
            if index == 0:
                final_upper, final_lower, trend_line = basic_upper, basic_lower, basic_upper
                lines.append(trend_line)
                directions.append(direction)
                continue
            previous_upper, previous_lower, previous_trend = final_upper, final_lower, trend_line
            final_upper = basic_upper if basic_upper < previous_upper or closes[index - 1] > previous_upper else previous_upper
            final_lower = basic_lower if basic_lower > previous_lower or closes[index - 1] < previous_lower else previous_lower
            if previous_trend == previous_upper:
                trend_line = final_lower if bar["close"] > final_upper else final_upper
            else:
                trend_line = final_upper if bar["close"] < final_lower else final_lower
            direction = -1 if trend_line == final_lower else 1
            lines.append(trend_line)
            directions.append(direction)
        return direction, lines, directions

    entry, fast, slow, last = closes[-1], fast_series[-1], slow_series[-1], candles[-1]
    bar_range = max(last["high"] - last["low"], 1e-9)
    body_ratio = abs(last["close"] - last["open"]) / bar_range
    close_location = (last["close"] - last["low"]) / bar_range
    bull_body = last["close"] > last["open"] and body_ratio >= profile["body"] and close_location >= .60
    bear_body = last["close"] < last["open"] and body_ratio >= profile["body"] and close_location <= .40
    volume_window = candles[-min(vol_len, len(candles)):]
    has_volume = any(float(item.get("volume") or 0) > 0 for item in volume_window)
    average_volume = sum(float(item.get("volume") or 0) for item in volume_window) / len(volume_window)
    volume_pass = not has_volume or float(last.get("volume") or 0) >= average_volume * profile["vol"]
    normal_candle = bar_range <= atr * profile["candle_atr"]
    near_ema = abs(entry - fast) <= atr * profile["ema_atr"]
    lead = lead_series[-1]
    near_lead_ema = abs(entry - lead) <= atr * profile["ema_atr"] * 1.15
    ema_separation_ok = abs(fast - slow) / atr >= profile["min_sep"]
    trend_long = entry > fast > slow and fast > fast_series[-2] and ema_separation_ok
    trend_short = entry < fast < slow and fast < fast_series[-2] and ema_separation_ok
    momentum_long = entry > fast and fast > fast_series[-2]
    momentum_short = entry < fast and fast < fast_series[-2]
    efficiency_lookback = min(regime_len, len(closes) - 1)
    net_move = abs(entry - closes[-(efficiency_lookback + 1)])
    path_move = sum(abs(closes[index] - closes[index - 1]) for index in range(len(closes) - efficiency_lookback, len(closes)))
    trend_efficiency = net_move / path_move if path_move > 0 else 0
    efficiency_min = .28 if chart_seconds <= 300 else .24 if chart_seconds < 900 else 0 if chart_seconds == 900 else .18 if chart_seconds <= 3600 else .15 if chart_seconds < 86400 else .12
    regime_pass = trend_efficiency >= efficiency_min
    pivot_left, pivot_right = scale_len(3, 2, 12), scale_len(3, 2, 4)
    # Keep a confirmed structural break alive for roughly three hours.  The old
    # five-bar baseline expired too quickly on 15m+ charts and rejected valid
    # continuation entries after the first impulsive candle.
    pullback_bars, hold_bars = scale_len(12, 3, 180), scale_len(12, 4, 180)
    pivot_high_by_index, pivot_low_by_index = {}, {}
    for index in range(pivot_left, len(candles) - pivot_right):
        high_window = highs[index - pivot_left:index + pivot_right + 1]
        low_window = lows[index - pivot_left:index + pivot_right + 1]
        if highs[index] == max(high_window):
            pivot_high_by_index[index] = highs[index]
        if lows[index] == min(low_window):
            pivot_low_by_index[index] = lows[index]
    pivot_highs, pivot_lows = [], []
    last_ph = last_pl = None
    # A confirmed pivot can be consumed once. Another pivot at the same
    # exchange tick still carries new structural evidence.
    used_long_break_pivot = used_short_break_pivot = None
    broken_long_level = broken_short_level = None
    broken_long_pivot_index = broken_short_pivot_index = None
    long_break_bar = short_break_bar = None
    last_long_structure_bar = last_short_structure_bar = None
    long_structure_active = short_structure_active = False
    for bar_index in range(len(candles)):
        confirmed_pivot_index = bar_index - pivot_right
        if confirmed_pivot_index in pivot_high_by_index:
            last_ph = {"price": pivot_high_by_index[confirmed_pivot_index], "index": confirmed_pivot_index}
            pivot_highs.append(last_ph)
        if confirmed_pivot_index in pivot_low_by_index:
            last_pl = {"price": pivot_low_by_index[confirmed_pivot_index], "index": confirmed_pivot_index}
            pivot_lows.append(last_pl)
        current_atr = max(atr_series[bar_index] or 0, 1e-9)
        previous_atr = max(atr_series[bar_index - 1] if bar_index else current_atr, 1e-9)
        previous_close = closes[bar_index - 1] if bar_index else closes[0]
        long_break = bool(bar_index > 0 and last_ph and last_ph["index"] != used_long_break_pivot and closes[bar_index] > last_ph["price"] + current_atr * profile["buffer"] and previous_close <= last_ph["price"] + previous_atr * profile["buffer"])
        short_break = bool(bar_index > 0 and last_pl and last_pl["index"] != used_short_break_pivot and closes[bar_index] < last_pl["price"] - current_atr * profile["buffer"] and previous_close >= last_pl["price"] - previous_atr * profile["buffer"])
        if long_break:
            used_long_break_pivot, broken_long_level, long_break_bar = last_ph["index"], last_ph["price"], bar_index
            broken_long_pivot_index = last_ph['index']
            broken_short_pivot_index = None
            broken_short_level = short_break_bar = last_short_structure_bar = None
        if short_break:
            used_short_break_pivot, broken_short_level, short_break_bar = last_pl["index"], last_pl["price"], bar_index
            broken_short_pivot_index = last_pl['index']
            broken_long_pivot_index = None
            broken_long_level = long_break_bar = last_long_structure_bar = None
        current_range = max(highs[bar_index] - lows[bar_index], 1e-9)
        ratio = abs(closes[bar_index] - candles[bar_index]["open"]) / current_range
        location = (closes[bar_index] - lows[bar_index]) / current_range
        bullish = closes[bar_index] > candles[bar_index]["open"] and ratio >= profile["body"] and location >= .60
        bearish = closes[bar_index] < candles[bar_index]["open"] and ratio >= profile["body"] and location <= .40
        long_age = None if long_break_bar is None else bar_index - long_break_bar
        short_age = None if short_break_bar is None else bar_index - short_break_bar
        long_pullback = bool(long_age is not None and 0 < long_age <= pullback_bars and broken_long_level is not None and lows[bar_index] <= broken_long_level + current_atr * .25 and lows[bar_index] >= broken_long_level - current_atr * .35 and closes[bar_index] > broken_long_level and bullish)
        short_pullback = bool(short_age is not None and 0 < short_age <= pullback_bars and broken_short_level is not None and highs[bar_index] >= broken_short_level - current_atr * .25 and highs[bar_index] <= broken_short_level + current_atr * .35 and closes[bar_index] < broken_short_level and bearish)
        if broken_long_level is not None and (closes[bar_index] < broken_long_level - current_atr * .35 or long_age > pullback_bars):
            broken_long_level = long_break_bar = last_long_structure_bar = None
            broken_long_pivot_index = None
        if broken_short_level is not None and (closes[bar_index] > broken_short_level + current_atr * .35 or short_age > pullback_bars):
            broken_short_level = short_break_bar = last_short_structure_bar = None
            broken_short_pivot_index = None
        long_trigger, short_trigger = long_break or long_pullback, short_break or short_pullback
        if long_trigger:
            last_long_structure_bar, last_short_structure_bar = bar_index, None
        if short_trigger:
            last_short_structure_bar, last_long_structure_bar = bar_index, None
        long_structure_age = 100000 if last_long_structure_bar is None else bar_index - last_long_structure_bar
        short_structure_age = 100000 if last_short_structure_bar is None else bar_index - last_short_structure_bar
        long_structure_active = bool(long_trigger or (0 < long_structure_age <= hold_bars and broken_long_level is not None and closes[bar_index] >= broken_long_level - current_atr * .35))
        short_structure_active = bool(short_trigger or (0 < short_structure_age <= hold_bars and broken_short_level is not None and closes[bar_index] <= broken_short_level + current_atr * .35))

    st_direction, st_lines, _st_directions = supertrend_state(profile["st_factor"])
    st_long, st_short = st_direction < 0, st_direction > 0
    adx_long, adx_short = adx >= profile["adx_min"] and pdi > mdi, adx >= profile["adx_min"] and mdi > pdi
    htf_ema_len = confirmation_history_requirement(timeframe)

    def htf_state(dataset):
        if not dataset or len(dataset) < htf_ema_len:
            return {"long": False, "short": False, "available": False}
        values = [float(item["close"]) for item in dataset]
        average, price = ema(values, htf_ema_len)[-1], values[-1]
        return {"long": price > average, "short": price < average, "available": True,
                "close": price, "ema": average, "ema_period": htf_ema_len,
                "last_candle_time": int(dataset[-1]['time'])}

    mid_state, high_state = htf_state(mid_candles), htf_state(high_candles)
    mid_long, mid_short = mid_state["long"], mid_state["short"]
    high_long, high_short = high_state["long"], high_state["short"]
    mid_neutral = mid_state["available"] and not (mid_long or mid_short)
    high_neutral = high_state["available"] and not (high_long or high_short)
    allow_one_neutral = entry_relaxation == .5
    long_htf_ready = bool((mid_long and high_long) or (allow_one_neutral and (
        (mid_long and high_neutral) or (mid_neutral and high_long))))
    short_htf_ready = bool((mid_short and high_short) or (allow_one_neutral and (
        (mid_short and high_neutral) or (mid_neutral and high_short))))
    score_max = 90 + (10 if has_volume else 0)
    long_score_raw = (10 if st_long else 0) + (20 if adx_long else 0) + (5 if adx >= profile["adx_strong"] and pdi > mdi else 0) + (15 if momentum_long else 0) + (10 if has_volume and volume_pass else 0) + (10 if bull_body else 0) + (10 if fast > fast_series[-4] else 0) + (10 if mid_long else 0) + (10 if high_long else 0)
    short_score_raw = (10 if st_short else 0) + (20 if adx_short else 0) + (5 if adx >= profile["adx_strong"] and mdi > pdi else 0) + (15 if momentum_short else 0) + (10 if has_volume and volume_pass else 0) + (10 if bear_body else 0) + (10 if fast < fast_series[-4] else 0) + (10 if mid_short else 0) + (10 if high_short else 0)
    long_score = js_round(long_score_raw / score_max * 100)
    short_score = js_round(short_score_raw / score_max * 100)
    obstacle_highs, obstacle_lows = pivot_highs[-25:], pivot_lows[-25:]
    nearest_support = next((item["price"] for item in reversed(obstacle_lows) if item["price"] < entry), None)
    nearest_resistance = next((item["price"] for item in reversed(obstacle_highs) if item["price"] > entry), None)
    smart_local_lookback = max(3, pivot_right + 2)
    smart_min_atr = 1.35 if chart_seconds <= 60 else 1.25 if chart_seconds <= 300 else 1.10 if chart_seconds <= 900 else 1 if chart_seconds <= 3600 else .95 if chart_seconds < 86400 else .90
    smart_max_atr = 3.2 if chart_seconds <= 60 else 3 if chart_seconds <= 300 else 2.8 if chart_seconds <= 900 else 2.7 if chart_seconds <= 3600 else 2.8 if chart_seconds < 86400 else 3
    long_structure_stop_ref,long_reference_info = _current_stop_reference('LONG',candles,smart_local_lookback,
        broken_level=broken_long_level,broken_pivot_index=broken_long_pivot_index,
        structure_event_index=last_long_structure_bar,pivots=obstacle_lows)
    short_structure_stop_ref,short_reference_info = _current_stop_reference('SHORT',candles,smart_local_lookback,
        broken_level=broken_short_level,broken_pivot_index=broken_short_pivot_index,
        structure_event_index=last_short_structure_bar,pivots=obstacle_highs)
    long_stop_info, short_stop_info = structural_stops(entry, atr, candles,
        long_structure_stop_ref, short_structure_stop_ref, smart_min_atr, smart_max_atr, round_trip_cost_bps,
        lookback_bars=smart_local_lookback,long_reference_info=long_reference_info,
        short_reference_info=short_reference_info)
    long_stop, short_stop = long_stop_info['stop'], short_stop_info['stop']
    long_risk, short_risk = max(entry - long_stop, entry * 1e-8), max(short_stop - entry, entry * 1e-8)
    long_obstacle = next(iter(sorted(item["price"] for item in obstacle_highs if item["price"] > entry)), None)
    short_obstacle = next(iter(sorted((item["price"] for item in obstacle_lows if item["price"] < entry), reverse=True)), None)
    early_long_ref = max(entry, last_ph["price"]) if last_ph else entry
    early_short_ref = min(entry, last_pl["price"]) if last_pl else entry
    early_long_obstacle = next(iter(sorted(item["price"] for item in obstacle_highs if item["price"] > early_long_ref)), None)
    early_short_obstacle = next(iter(sorted((item["price"] for item in obstacle_lows if item["price"] < early_short_ref), reverse=True)), None)
    room_long_ok = long_obstacle is None or (long_obstacle - entry) / long_risk >= 1
    room_short_ok = short_obstacle is None or (entry - short_obstacle) / short_risk >= 1
    early_room_long_ok = early_long_obstacle is None or (early_long_obstacle - entry) / long_risk >= 1
    early_room_short_ok = early_short_obstacle is None or (entry - early_short_obstacle) / short_risk >= 1
    active_quality_count = 3 + int(has_volume)
    # The profile stores a five-point target.  Rounding upward made 3.2 become
    # four and accidentally required every available filter on volume markets.
    quality_need = max(1, min(active_quality_count, js_round(active_quality_count * profile["votes"] / 5)))
    full_score_need, full_edge_need, full_quality_need = _admission_thresholds(
        profile["min_score"], profile["edge"], quality_need, entry_relaxation)
    long_votes = int(st_long) + int(adx_long) + int(has_volume and volume_pass) + int(bull_body)
    short_votes = int(st_short) + int(adx_short) + int(has_volume and volume_pass) + int(bear_body)
    long_cost_r = entry * round_trip_cost_bps / 10000 / long_risk
    short_cost_r = entry * round_trip_cost_bps / 10000 / short_risk
    long_cost_ok, short_cost_ok = long_cost_r <= .35, short_cost_r <= .35

    # V4 opportunity branch.  The old script traded every Supertrend crossing,
    # including failed setups.  Here the crossing only opens a short, confirmed
    # opportunity window.  A real signal still needs direct data, two aligned
    # higher timeframes, acceptable cost/room, trend regime and a real stop.
    legacy_fast = sma(closes, 8)
    legacy_slow = sma(closes, 9)
    legacy_long_crosses = [False] * len(closes)
    legacy_short_crosses = [False] * len(closes)
    for index in range(1, len(closes)):
        legacy_long_crosses[index] = closes[index - 1] <= st_lines[index - 1] and closes[index] > st_lines[index]
        legacy_short_crosses[index] = closes[index - 1] >= st_lines[index - 1] and closes[index] < st_lines[index]

    def recent_age(flags, maximum_age=2):
        for age in range(maximum_age + 1):
            if flags[-1 - age]:
                return age
        return None

    legacy_long_age = recent_age(legacy_long_crosses)
    legacy_short_age = recent_age(legacy_short_crosses)
    legacy_long_recent = legacy_long_age is not None
    legacy_short_recent = legacy_short_age is not None
    legacy_long_signal_score = int(adx >= profile["adx_min"]) + int(entry > slow) + int(st_long) + int(legacy_fast[-1] >= legacy_slow[-1])
    legacy_short_signal_score = int(adx >= profile["adx_min"]) + int(entry < slow) + int(st_short) + int(legacy_fast[-1] <= legacy_slow[-1])
    legacy_long_bias = int(st_long) + int(entry > slow) + int(legacy_fast[-1] > legacy_slow[-1]) + int(pdi > mdi) + int(mid_long)
    legacy_short_bias = int(st_short) + int(entry < slow) + int(legacy_fast[-1] < legacy_slow[-1]) + int(mdi > pdi) + int(mid_short)
    # The v4 distance-to-Supertrend check becomes self-contradictory on many
    # flip bars because the line jumps to the opposite ATR band.  Keep its
    # directional/body idea, but use the stable lead-EMA distance guard here.
    legacy_lead_distance_atr = abs(entry - lead) / atr
    legacy_max_lead_distance = max(2.2, profile["ema_atr"] * 1.75)
    legacy_long_precision = bull_body and legacy_lead_distance_atr <= legacy_max_lead_distance
    legacy_short_precision = bear_body and legacy_lead_distance_atr <= legacy_max_lead_distance
    hybrid_score_need, hybrid_edge_need, hybrid_quality_need = _admission_thresholds(
        max(55, profile["min_score"] - 5), max(2, profile["edge"] - 1),
        max(1, quality_need - 1), entry_relaxation)
    hybrid_long_ready = bool(
        legacy_long_recent and legacy_long_signal_score >= 3 and legacy_long_bias >= 3
        and legacy_long_precision and long_htf_ready
        and entry > lead and lead > lead_series[-2] and entry > slow
        and normal_candle and room_long_ok and regime_pass and long_cost_ok
        and long_votes >= hybrid_quality_need and long_score >= hybrid_score_need
        and long_score - short_score >= hybrid_edge_need
    )
    hybrid_short_ready = bool(
        legacy_short_recent and legacy_short_signal_score >= 3 and legacy_short_bias >= 3
        and legacy_short_precision and short_htf_ready
        and entry < lead and lead < lead_series[-2] and entry < slow
        and normal_candle and room_short_ok and regime_pass and short_cost_ok
        and short_votes >= hybrid_quality_need and short_score >= hybrid_score_need
        and short_score - long_score >= hybrid_edge_need
    )
    long_ready = long_htf_ready and trend_long and long_structure_active and normal_candle and near_ema and room_long_ok and regime_pass and long_cost_ok and long_votes >= full_quality_need and long_score >= full_score_need and long_score - short_score >= full_edge_need
    short_ready = short_htf_ready and trend_short and short_structure_active and normal_candle and near_ema and room_short_ok and regime_pass and short_cost_ok and short_votes >= full_quality_need and short_score >= full_score_need and short_score - long_score >= full_edge_need
    fresh_long_pivot = bool(last_ph and last_ph["index"] != used_long_break_pivot)
    fresh_short_pivot = bool(last_pl and last_pl["index"] != used_short_break_pivot)
    early_approach_atr = .22 * (1 + entry_relaxation)
    early_long_approach = fresh_long_pivot and entry >= last_ph["price"] - atr * early_approach_atr and entry <= last_ph["price"] + atr * profile["buffer"]
    early_short_approach = fresh_short_pivot and entry <= last_pl["price"] + atr * early_approach_atr and entry >= last_pl["price"] - atr * profile["buffer"]
    early_trend_long = entry > lead and lead > lead_series[-2] and entry > slow
    early_trend_short = entry < lead and lead < lead_series[-2] and entry < slow
    early_score_need, early_edge_need, early_quality_need = _admission_thresholds(
        max(50, profile["min_score"] - 6), max(1, profile["edge"] - 1),
        max(1, quality_need - 1), entry_relaxation)
    early_long_ready = early_long_approach and early_trend_long and mid_long and normal_candle and near_lead_ema and early_room_long_ok and regime_pass and long_cost_ok and long_votes >= early_quality_need and long_score >= early_score_need and long_score - short_score >= early_edge_need
    early_short_ready = early_short_approach and early_trend_short and mid_short and normal_candle and near_lead_ema and early_room_short_ok and regime_pass and short_cost_ok and short_votes >= early_quality_need and short_score >= early_score_need and short_score - long_score >= early_edge_need
    # A trend can continue without printing a new classical pivot immediately.
    # Allow a separate continuation entry only after a recent EMA retest or a
    # fresh rolling breakout, with both higher timeframes still aligned.  The
    # extension guard prevents chasing an already overextended candle.
    continuation_bars = max(3, min(12, scale_len(8, 3, 12)))
    recent_start = max(1, len(candles) - continuation_bars)
    recent_long_retest = any(
        lows[index] <= fast_series[index] + atr_series[index] * .35
        and closes[index] >= lead_series[index]
        for index in range(recent_start, len(candles))
    )
    recent_short_retest = any(
        highs[index] >= fast_series[index] - atr_series[index] * .35
        and closes[index] <= lead_series[index]
        for index in range(recent_start, len(candles))
    )
    previous_high = max(highs[-(continuation_bars + 1):-1])
    previous_low = min(lows[-(continuation_bars + 1):-1])
    rolling_long_break = bull_body and entry > previous_high + atr * profile["buffer"] * .50
    rolling_short_break = bear_body and entry < previous_low - atr * profile["buffer"] * .50
    continuation_momentum_long = entry > closes[-2] and entry > lead and lead > lead_series[-2]
    continuation_momentum_short = entry < closes[-2] and entry < lead and lead < lead_series[-2]
    continuation_long_trigger = bool(rolling_long_break or (recent_long_retest and continuation_momentum_long))
    continuation_short_trigger = bool(rolling_short_break or (recent_short_retest and continuation_momentum_short))
    maximum_extension = max(1.8, profile["ema_atr"] * 1.50)
    continuation_long_extension_ok = entry >= fast and (entry - fast) / atr <= maximum_extension
    continuation_short_extension_ok = entry <= fast and (fast - entry) / atr <= maximum_extension
    continuation_score_need, continuation_edge_need, continuation_quality_need = _admission_thresholds(
        max(58, profile["min_score"] - 5), max(2, profile["edge"] - 1),
        max(2, quality_need - 1), entry_relaxation)
    continuation_long_ready = continuation_long_trigger and continuation_long_extension_ok and trend_long and long_htf_ready and normal_candle and room_long_ok and regime_pass and long_cost_ok and long_votes >= continuation_quality_need and long_score >= continuation_score_need and long_score - short_score >= continuation_edge_need
    continuation_short_ready = continuation_short_trigger and continuation_short_extension_ok and trend_short and short_htf_ready and normal_candle and room_short_ok and regime_pass and short_cost_ok and short_votes >= continuation_quality_need and short_score >= continuation_score_need and short_score - long_score >= continuation_edge_need
    # Reject an over-wide structural stop instead of moving it inside the level.
    long_ready = long_ready and long_stop_info['within_limit']
    early_long_ready = early_long_ready and long_stop_info['within_limit']
    continuation_long_ready = continuation_long_ready and long_stop_info['within_limit']
    hybrid_long_ready = hybrid_long_ready and long_stop_info['within_limit']
    short_ready = short_ready and short_stop_info['within_limit']
    early_short_ready = early_short_ready and short_stop_info['within_limit']
    continuation_short_ready = continuation_short_ready and short_stop_info['within_limit']
    hybrid_short_ready = hybrid_short_ready and short_stop_info['within_limit']
    final_long = bool(long_ready or early_long_ready or continuation_long_ready or hybrid_long_ready)
    final_short = bool(short_ready or early_short_ready or continuation_short_ready or hybrid_short_ready)
    if final_long and final_short:
        final_long = final_short = False
        ambiguity = True
    else:
        ambiguity = False
    side = "LONG" if final_long else "SHORT" if final_short else "LONG" if long_score >= short_score else "SHORT"
    is_early = (early_long_ready and not long_ready) if side == "LONG" else (early_short_ready and not short_ready)
    is_continuation = (continuation_long_ready and not long_ready and not early_long_ready) if side == "LONG" else (continuation_short_ready and not short_ready and not early_short_ready)
    is_hybrid = (hybrid_long_ready and not long_ready and not early_long_ready and not continuation_long_ready) if side == "LONG" else (hybrid_short_ready and not short_ready and not early_short_ready and not continuation_short_ready)
    entry_mode = "EARLY" if is_early else "CONTINUATION" if is_continuation else "HYBRID_V4" if is_hybrid else "FULL"
    direction = 1 if side == "LONG" else -1
    stop = long_stop if side == "LONG" else short_stop
    risk_distance = long_risk if side == "LONG" else short_risk
    score = long_score if side == "LONG" else short_score
    obstacle = (early_long_obstacle if is_early else long_obstacle) if side == "LONG" else (early_short_obstacle if is_early else short_obstacle)
    selected_room_ok = (early_room_long_ok if is_early else room_long_ok) if side == "LONG" else (early_room_short_ok if is_early else room_short_ok)
    tp1 = entry + direction * risk_distance * profile["rr"][0]
    if obstacle is not None and selected_room_ok:
        tp1 = min(tp1, obstacle) if side == "LONG" else max(tp1, obstacle)
    active_structure = long_structure_active if side == "LONG" else short_structure_active
    active_htf = long_htf_ready if side == "LONG" else short_htf_ready
    active_trend = trend_long if side == "LONG" else trend_short
    active_early_approach = early_long_approach if side == "LONG" else early_short_approach
    active_continuation = continuation_long_trigger if side == "LONG" else continuation_short_trigger
    active_continuation_extension = continuation_long_extension_ok if side == "LONG" else continuation_short_extension_ok
    active_room = (early_room_long_ok if active_early_approach else room_long_ok) if side == "LONG" else (early_room_short_ok if active_early_approach else room_short_ok)
    active_cost = long_cost_ok if side == "LONG" else short_cost_ok
    active_votes = long_votes if side == "LONG" else short_votes
    # Describe every gate of each existing route. The same predicates still
    # decide readiness above; diagnostics never grant a signal or lower a gate.
    is_long = side == "LONG"
    def branch(name, checks, ready_flag):
        return {"name": name, "ready": bool(ready_flag),
                "checks": {code: bool(passed) for code, passed in checks.items()},
                "missing": [code for code, passed in checks.items() if not passed]}
    common = {
        "structural_stop_too_wide": (long_stop_info if is_long else short_stop_info)["within_limit"],
        "abnormal_signal_candle": normal_candle,
        "ranging_market": regime_pass,
        "cost_too_high_for_stop": active_cost,
    }
    gap = long_score-short_score if is_long else short_score-long_score
    routes = [
        branch("FULL", {
            "structure_not_confirmed": active_structure,
            "higher_timeframes_not_aligned": active_htf,
            "local_trend_incomplete": active_trend,
            **common, "trend_overextended": near_ema,
            "insufficient_room": room_long_ok if is_long else room_short_ok,
            "quality_votes_insufficient": active_votes >= full_quality_need,
            "score_or_edge_insufficient": score >= full_score_need and gap >= full_edge_need,
        }, long_ready if is_long else short_ready),
        branch("EARLY", {
            "early_level_not_reached": early_long_approach if is_long else early_short_approach,
            "higher_timeframes_not_aligned": mid_long if is_long else mid_short,
            "local_trend_incomplete": early_trend_long if is_long else early_trend_short,
            **common, "trend_overextended": near_lead_ema,
            "insufficient_room": early_room_long_ok if is_long else early_room_short_ok,
            "quality_votes_insufficient": active_votes >= early_quality_need,
            "score_or_edge_insufficient": score >= early_score_need and gap >= early_edge_need,
        }, early_long_ready if is_long else early_short_ready),
        branch("CONTINUATION", {
            "structure_not_confirmed": active_continuation,
            "higher_timeframes_not_aligned": active_htf,
            "local_trend_incomplete": active_trend,
            **common, "trend_overextended": active_continuation_extension,
            "insufficient_room": room_long_ok if is_long else room_short_ok,
            "quality_votes_insufficient": active_votes >= continuation_quality_need,
            "score_or_edge_insufficient": score >= continuation_score_need and gap >= continuation_edge_need,
        }, continuation_long_ready if is_long else continuation_short_ready),
        branch("HYBRID_V4", {
            "hybrid_cross_not_recent": legacy_long_recent if is_long else legacy_short_recent,
            "higher_timeframes_not_aligned": active_htf,
            "local_trend_incomplete": early_trend_long if is_long else early_trend_short,
            **common, "trend_overextended": legacy_lead_distance_atr <= legacy_max_lead_distance,
            "signal_body_not_confirmed": bull_body if is_long else bear_body,
            "insufficient_room": room_long_ok if is_long else room_short_ok,
            "quality_votes_insufficient": active_votes >= hybrid_quality_need
                and (legacy_long_signal_score if is_long else legacy_short_signal_score) >= 3
                and (legacy_long_bias if is_long else legacy_short_bias) >= 3,
            "score_or_edge_insufficient": score >= hybrid_score_need and gap >= hybrid_edge_need,
        }, hybrid_long_ready if is_long else hybrid_short_ready),
    ]
    closest = min(routes, key=lambda row: len(row['missing']))
    def htf_detail(frame, state):
        return {**state, "timeframe": frame,
                "direction": "LONG" if state['long'] else "SHORT" if state['short'] else "NEUTRAL" if state['available'] else "UNAVAILABLE"}
    entry_diagnostics = {
        "stop_policy": long_stop_info if is_long else short_stop_info,
        "side": side, "closest_branch": closest['name'], "routes": routes,
        "higher_timeframes": [htf_detail(mid_frame, mid_state), htf_detail(high_frame, high_state)],
        "cost_bps": round_trip_cost_bps, "cost_r": long_cost_r if is_long else short_cost_r,
        "maximum_cost_r": .35, "technical_score": score, "directional_edge": gap,
    }
    if entry_relaxation:
        route_thresholds = {
            "FULL": (full_score_need, full_edge_need, full_quality_need),
            "EARLY": (early_score_need, early_edge_need, early_quality_need),
            "CONTINUATION": (continuation_score_need, continuation_edge_need, continuation_quality_need),
            "HYBRID_V4": (hybrid_score_need, hybrid_edge_need, hybrid_quality_need),
        }
        entry_diagnostics["entry_relaxation"] = {
            "fraction": entry_relaxation, "early_approach_atr": early_approach_atr,
            "htf_alignment": {
                "mode": "one_aligned_other_neutral_or_aligned" if allow_one_neutral else "both_aligned",
                "passed": active_htf, "early_mid_frame_passed": bool(mid_long if is_long else mid_short),
            },
            "thresholds": {name: {"minimum_score": score_floor, "minimum_edge": edge_required,
                                  "minimum_quality_votes": math.ceil(votes_required)}
                           for name, (score_floor, edge_required, votes_required) in route_thresholds.items()},
        }
    if ambiguity:
        setup_reason = "ambiguous_direction"
    elif not mid_state["available"] or not high_state["available"]:
        setup_reason = "higher_timeframes_incomplete"
    elif not data_exact:
        setup_reason = "untrusted_market_data"
    else:
        setup_reason = closest['missing'][0] if closest['missing'] else "ready"
    technical_ready = bool(final_long or final_short)
    ready = bool(data_exact and technical_ready and not ambiguity
                 and mid_state['available'] and high_state['available'])
    long_mode = "EARLY" if early_long_ready and not long_ready else "CONTINUATION" if continuation_long_ready and not long_ready and not early_long_ready else "HYBRID_V4" if hybrid_long_ready and not long_ready and not early_long_ready and not continuation_long_ready else "FULL"
    short_mode = "EARLY" if early_short_ready and not short_ready else "CONTINUATION" if continuation_short_ready and not short_ready and not early_short_ready else "HYBRID_V4" if hybrid_short_ready and not short_ready and not early_short_ready and not continuation_short_ready else "FULL"
    long_key_anchor = last_ph["index"] if long_mode == "EARLY" and last_ph else last["time"] if long_mode == "CONTINUATION" else last_long_structure_bar
    long_key_level = last_ph["price"] if long_mode == "EARLY" and last_ph else previous_high if long_mode == "CONTINUATION" else broken_long_level
    short_key_anchor = last_pl["index"] if short_mode == "EARLY" and last_pl else last["time"] if short_mode == "CONTINUATION" else last_short_structure_bar
    short_key_level = last_pl["price"] if short_mode == "EARLY" and last_pl else previous_low if short_mode == "CONTINUATION" else broken_short_level
    long_key = f"{long_mode}:LONG:{long_key_anchor}:{long_key_level}"
    short_key = f"{short_mode}:SHORT:{short_key_anchor}:{short_key_level}"
    candidate = {
        "symbol": str(symbol).upper(), "timeframe": timeframe, "side": side,
        "entry": entry, "stop": stop, "tp1": tp1,
        "tp2": entry + direction * risk_distance * profile["rr"][1],
        "tp3": entry + direction * risk_distance * profile["rr"][2],
        "score": int(score), "condition_score": int(score), "score_is_probability": False,
        "regime": "TREND" if regime_pass else "RANGE",
        "rationale": f"{model_version} · {entry_mode} · {profile['name']} · HTF {mid_frame or '-'}/{high_frame or '-'} · EMA {lead_len}/{fast_len}/{slow_len} · ATR {atr_len} · ADX {adx:.1f} · ER {trend_efficiency:.2f} · Q {active_votes}/{active_quality_count} · Score {long_score}/{short_score}",
        "model_version": model_version, "status": "active" if ready else "preview",
        "preview_complete": technical_ready, "entry_mode": entry_mode,
        "strategy_branch": "V4_HYBRID" if is_hybrid else entry_mode,
        "legacy_v4": {
            "long_cross_recent": legacy_long_recent, "short_cross_recent": legacy_short_recent,
            "long_cross_age": legacy_long_age, "short_cross_age": legacy_short_age,
            "long_signal_score": legacy_long_signal_score, "short_signal_score": legacy_short_signal_score,
            "long_bias": legacy_long_bias, "short_bias": legacy_short_bias,
            "long_precision": legacy_long_precision, "short_precision": legacy_short_precision,
            "lead_distance_atr": legacy_lead_distance_atr,
        },
        "setup_reason": "untrusted_market_data" if technical_ready and not data_exact else setup_reason,
        "signal_key": f"{long_key if side == 'LONG' else short_key}:{last['time']}",
        "data_exact": bool(data_exact), "data_providers": list(providers),
        "max_hold_bars": scale_len(80, 10, 1200), "anchored_at": int(last["time"]),
        "signal_time": int(last["time"] + chart_seconds),
        # Explain the actual trigger from this closed-bar calculation. These
        # are trigger conditions, not a second route that can approve a trade.
        "entry_evidence": {
            "side": side, "timeframe": timeframe,
            "candle_close_time": int(last["time"] + chart_seconds),
            "last_close": entry, "structure_active": bool(active_structure),
            "pivot_price": (last_ph["price"] if last_ph else None) if side == "LONG" else (last_pl["price"] if last_pl else None),
            "pivot_trigger_price": (last_ph["price"] + atr * profile["buffer"] if last_ph else None) if side == "LONG" else (last_pl["price"] - atr * profile["buffer"] if last_pl else None),
            "pivot_fresh": bool(fresh_long_pivot if side == "LONG" else fresh_short_pivot),
            "pivot_cross_from_previous": bool(last_ph and closes[-2] <= last_ph["price"] + atr_series[-2] * profile["buffer"]) if side == "LONG" else bool(last_pl and closes[-2] >= last_pl["price"] - atr_series[-2] * profile["buffer"]),
            "rolling_trigger_price": previous_high + atr * profile["buffer"] * .50 if side == "LONG" else previous_low - atr * profile["buffer"] * .50,
            "rolling_lookback_bars": continuation_bars,
            "rolling_break_confirmed": bool(rolling_long_break if side == "LONG" else rolling_short_break),
            "body_min_percent": profile["body"] * 100,
            "body_confirmed": bool(bull_body if side == "LONG" else bear_body),
            "retest_found": bool(recent_long_retest if side == "LONG" else recent_short_retest),
            "momentum_confirmed": bool(continuation_momentum_long if side == "LONG" else continuation_momentum_short),
        },
        "entry_diagnostics": entry_diagnostics,
        "checks": {
            "higher_timeframes": bool(active_htf), "trend": bool(active_trend),
            "structure": bool(active_structure), "continuation": bool(active_continuation),
            "hybrid_v4": bool(is_hybrid),
            "extension": bool(active_continuation_extension), "quality": int(active_votes),
            "quality_needed": int(continuation_quality_need if is_continuation else early_quality_need if is_early else quality_need),
            "room": bool(active_room), "regime": bool(regime_pass), "cost": bool(active_cost),
        },
    }
    if entry_relaxation:
        candidate["checks"]["quality_needed"] = math.ceil(route_thresholds[entry_mode][2])
    return {"ready": ready, "reason": "ready" if ready else candidate["setup_reason"],
            "candidate": candidate, "scores": {"long": int(long_score), "short": int(short_score)}}
