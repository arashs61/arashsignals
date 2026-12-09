"""Observe countertrend breaks on closed candles without granting entry authority."""

import math

from timeframes import TIMEFRAME_SECONDS, confirmation_frames


FRAMES = frozenset(("1", "5", "15", "30"))
OPPOSITE = {"LONG": "SHORT", "SHORT": "LONG"}


def mapping(value):
    return value if isinstance(value, dict) else {}


def inspect(status, frame, now):
    """Project the existing local breakout when an opposing higher trend vetoes it."""
    if (frame not in FRAMES or status.get("technical_reason") != "higher_timeframes_not_aligned"
            or status.get("technical_ready") is not False or status.get("exact") is not True
            or status.get("sources_consistent") is not True
            or status.get("confirmation_history_complete") is not True):
        return None
    candidate = mapping(status.get("candidate"))
    evidence = mapping(candidate.get("entry_evidence"))
    diagnostics = mapping(candidate.get("entry_diagnostics"))
    side = candidate.get("side")
    if side not in ("LONG", "SHORT") or evidence.get("side") != side or candidate.get("timeframe") != frame:
        return None

    last = status.get("last_closed_time")
    if type(last) is not int or last <= 0:
        return None
    seconds = TIMEFRAME_SECONDS[frame]
    closed_at = last + seconds
    if (not closed_at <= now < closed_at + seconds
            or candidate.get("signal_time") != closed_at or evidence.get("candle_close_time") != closed_at):
        return None
    boundary = evidence.get("rolling_trigger_price")
    close = evidence.get("last_close")
    if (evidence.get("rolling_break_confirmed") is not True or evidence.get("body_confirmed") is not True
            or any(type(value) not in (float, int) or not math.isfinite(value) or value <= 0
                   for value in (boundary, close))
            or (side == "LONG" and close <= boundary) or (side == "SHORT" and close >= boundary)):
        return None

    directions = diagnostics.get("higher_timeframes")
    expected = confirmation_frames(frame)
    if (not isinstance(directions, (list, tuple))
            or tuple(mapping(item).get("timeframe") for item in directions) != expected
            or any(item.get("direction") not in ("LONG", "SHORT", "NEUTRAL") for item in directions)
            or not any(item["direction"] == OPPOSITE[side] for item in directions)):
        return None
    routes = diagnostics.get("routes")
    if not isinstance(routes, list):
        return None
    continuation = next((route for route in routes if mapping(route).get("name") == "CONTINUATION"), {})
    checks = mapping(continuation.get("checks"))
    if not checks or checks.get("higher_timeframes_not_aligned") is not False:
        return None
    # A large candle or a stretched move remains visible as a risk flag.
    # The existing candidate's prices and readiness are never rewritten.
    extended = checks.get("trend_overextended") is False or checks.get("abnormal_signal_candle") is False
    return {
        "side": side,
        "state": "extended" if extended else "watch",
        "bar_closed_at": closed_at,
        "expires_at": closed_at + seconds,
        "resistance": boundary,
        "higher_timeframes": [{"timeframe": row["timeframe"], "direction": row["direction"]}
                              for row in directions],
        "entry_authority": False,
    }
