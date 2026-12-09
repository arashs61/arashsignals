"""Closed-bar policies for the isolated 5m/15m Forward studies."""

import math

import reversal_watch
from signal_engine import _profile
from timeframes import TIMEFRAME_SECONDS


FRAMES = ("5", "15")
HOLD_BARS = 12
WATCH_BARS = 3
ATR_BARS = 14
RETEST_TOLERANCE_ATR = .25
STOP_BUFFER_ATR = .15
MINIMUM_RISK_ATR = .50
MAXIMUM_RISK_ATR = 2.
MAXIMUM_CLOSE_DISTANCE_ATR = .85
MAXIMUM_COST_R = .35
SLICE_BARS = ATR_BARS + WATCH_BARS + 1


def _number(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def _plan(prices, side, role, context, origin, first_open, cost_bps):
    entry, stop, tp1, tp2, tp3 = prices
    if not all(_number(value) for value in prices):
        return None
    if side == "LONG":
        valid = stop < entry < tp1 <= tp2 <= tp3
    else:
        valid = side == "SHORT" and stop > entry > tp1 >= tp2 >= tp3
    if not valid or (entry * cost_bps / 10_000) > MAXIMUM_COST_R * abs(entry - stop):
        return None
    return {"symbol": context["symbol"], "timeframe": context["timeframe"],
            "data_provider": context["provider"], "source_id": context["source_id"],
            "side": side, "entry": entry, "stop": stop, "tp1": tp1, "tp2": tp2, "tp3": tp3,
            "route": role, "signal_time": origin,
            "expires_at": first_open + TIMEFRAME_SECONDS[context["timeframe"]] - 1,
            "tracking_expected_first_open": first_open, "max_hold_bars": HOLD_BARS,
            "round_trip_cost_bps": cost_bps}


def _continuation(status, context, origin, first_open, cost_bps, close):
    candidate = status.get("candidate") or {}
    if (status.get("technical_ready") is not True
            or candidate.get("entry_mode") != "CONTINUATION"
            or candidate.get("timeframe") != context["timeframe"]
            or candidate.get("symbol") != context["symbol"]
            or candidate.get("signal_time") != origin or candidate.get("entry") != close):
        return None
    prices = [candidate.get(key) for key in ("entry", "stop", "tp1", "tp2", "tp3")]
    return _plan(prices, candidate.get("side"), "continuation", context, origin, first_open, cost_bps)


def _atr(prefix):
    prior = prefix[-ATR_BARS - 1:]
    return sum(max(bar["high"] - bar["low"], abs(bar["high"] - previous["close"]),
                   abs(bar["low"] - previous["close"]))
               for previous, bar in zip(prior, prior[1:])) / ATR_BARS


def _retest(watch, bar, profile):
    level, atr, side = watch["resistance"], watch["atr"], watch["side"]
    direction = 1 if side == "LONG" else -1
    close, opening = bar["close"], bar["open"]
    extreme = bar["low"] if side == "LONG" else bar["high"]
    distance = direction * (close - level)
    tolerance = RETEST_TOLERANCE_ATR * atr
    if distance < -tolerance or direction * (extreme - level) < -2 * tolerance:
        return "invalidated", None
    candle_range = bar["high"] - bar["low"]
    if (abs(extreme - level) > tolerance or not 0 < distance <= MAXIMUM_CLOSE_DISTANCE_ATR * atr
            or not 0 < candle_range <= profile["candle_atr"] * atr
            or direction * (close - opening) < profile["body"] * candle_range):
        return "watching", None
    stop = (min(extreme, level) if side == "LONG" else max(extreme, level)) - direction * STOP_BUFFER_ATR * atr
    risk = abs(close - stop)
    if not MINIMUM_RISK_ATR * atr <= risk <= MAXIMUM_RISK_ATR * atr:
        return "invalidated", None
    targets = [close + direction * risk * ratio for ratio in profile["rr"]]
    return "confirmed_retest", [close, stop, *targets]


def decide(status, candles, *, context, origin, first_open, observed_at, cost_bps, watch=None):
    """Return both arms plus a source-bound countertrend watch for the next close."""
    frame = context["timeframe"]
    seconds = TIMEFRAME_SECONDS[frame]
    profile = _profile(seconds)
    baseline = _continuation(status, context, origin, first_open, cost_bps, candles[-1]["close"])
    reversal = None
    watch_event = "none"
    if watch:
        if not watch["bar_closed_at"] < origin <= watch["retest_deadline"]:
            watch, watch_event = None, "expired"
        else:
            watch_event, prices = _retest(watch, candles[-1], profile)
            if prices is not None:
                reversal = _plan(prices, watch["side"], "retest_reversal", context, origin, first_open, cost_bps)
                watch_event = "confirmed_retest" if reversal else "cost_or_geometry_rejected"
            if watch_event != "watching":
                watch = None
    if watch is None and watch_event not in {"confirmed_retest", "cost_or_geometry_rejected"}:
        fresh_break = reversal_watch.inspect(status, frame, observed_at)
        volatility = _atr(candles[:-1])
        candidate = status.get("candidate") or {}
        if (fresh_break and volatility > 0
                and (candidate.get("entry_evidence") or {}).get("last_close") == candles[-1]["close"]):
            watch = {**fresh_break, "atr": volatility,
                     "retest_deadline": origin + WATCH_BARS * seconds}
            watch_event = "break_observed"
    return {"baseline": baseline, "challenger": baseline or reversal}, watch, watch_event
