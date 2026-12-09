"""Identify a local reversal using only observable, closed crypto candles."""

import json
import math
import re
from statistics import median
import time
from urllib.parse import parse_qs

from market_feeds import history_source_id, instrument
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe

FRAMES = frozenset(frame for frame, seconds in TIMEFRAME_SECONDS.items() if seconds <= 14_400)
LOOKBACK = 32
BREAKOUT_BARS = 4
TARGET_R = 1.25


def _price(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def detect(candles, timeframe, *, cost_bps=10.0):
    """Return one reversal watch at this close, or None if the evidence is incomplete."""
    if timeframe not in FRAMES or len(candles) < LOOKBACK:
        return None
    if type(cost_bps) not in (int, float) or not math.isfinite(cost_bps) or not 0 <= cost_bps <= 600:
        return None
    seconds = TIMEFRAME_SECONDS[timeframe]
    bars = candles[-LOOKBACK:]
    for index, bar in enumerate(bars):
        if (type(bar.get("time")) is not int or bar["time"] <= 0
                or index and bar["time"] != bars[index - 1]["time"] + seconds
                or not all(_price(bar.get(key)) for key in ("open", "high", "low", "close"))
                or not bar["low"] <= min(bar["open"], bar["close"])
                <= max(bar["open"], bar["close"]) <= bar["high"]):
            return None

    last = bars[-1]
    # Exclude the trigger candle so a large move cannot widen its own tolerances.
    atr = median(max(bar["high"] - bar["low"], abs(bar["high"] - previous["close"]),
                     abs(bar["low"] - previous["close"]))
                 for previous, bar in zip(bars[-16:-2], bars[-15:-1]))
    candle_range = last["high"] - last["low"]
    if atr <= 0 or not 0 < candle_range <= 2.5 * atr:
        return None
    entry = last["close"]
    direction = 1 if entry > last["open"] else -1
    body = direction * (entry - last["open"])
    if body < max(.6 * atr, .45 * candle_range):
        return None

    # Treat a falling move and a rising move symmetrically in signed price.
    extreme_key, breakout_key = ("low", "high") if direction > 0 else ("high", "low")
    signed_close = direction * entry
    recent = bars[-1 - BREAKOUT_BARS:-1]
    trigger = max(direction * bar[breakout_key] for bar in recent)
    if not .05 * atr <= signed_close - trigger <= 1.25 * atr:
        return None

    # Require a preceding opposing impulse and a recent pivot. A breakout in a
    # steady trend, with no preceding adverse swing, is not a reversal.
    search_start = len(bars) - 13
    pivot_index = min(range(search_start, len(bars) - 1),
                      key=lambda index: direction * bars[index][extreme_key])
    pivot = direction * bars[pivot_index][extreme_key]
    opposing_origin = max(direction * row[breakout_key] for row in bars[:pivot_index])
    if opposing_origin - pivot < 2.5 * atr or signed_close - pivot > 4 * atr:
        return None

    stop_signed = min(direction * bar[extreme_key] for bar in bars[-3:]) - .15 * atr
    risk = signed_close - stop_signed
    if not .65 * atr <= risk <= 2.75 * atr or entry * cost_bps / 10_000 > .30 * risk:
        return None
    target_signed = signed_close + TARGET_R * risk
    # Keep one nearby target. The pre-reversal extreme must leave room for it.
    if target_signed > opposing_origin or not _price(target_signed * direction) or not _price(stop_signed * direction):
        return None

    signal_time = last["time"] + seconds
    return {
        "state": "watch",
        "side": "LONG" if direction > 0 else "SHORT",
        "entry": entry, "stop": stop_signed * direction, "tp1": target_signed * direction,
        "trigger": trigger * direction,
        "signal_time": signal_time, "expires_at": signal_time + seconds,
        "entry_authority": False,
        "reason": "confirmed_local_reversal",
    }


def from_feed(router, symbol, timeframe, config, now, cost_bps):
    """Use the exact cached feed only. This path makes no provider request."""
    if timeframe not in FRAMES:
        return None
    try:
        if not instrument(symbol)[4]:
            return None
    except ValueError:
        return None
    with router.guard:
        feed = router.state.get((symbol, timeframe), {})
        provider = feed.get("provider_key")
        source_id = feed.get("history_source_id")
        if (feed.get("status") != "direct" or feed.get("usable_for_signal") is not True
                or not provider or not re.fullmatch(r"[a-f0-9]{64}", source_id or "")):
            return None
        candles = feed["candles"][-(LOOKBACK + 2):]
        requested = feed.get("requested_at")
        received = feed.get("received_at")
    if source_id != history_source_id(symbol, timeframe, provider, config):
        return None
    seconds = TIMEFRAME_SECONDS[timeframe]
    current_open = int(now) // seconds * seconds
    if not (_price(requested) and _price(received) and current_open <= requested <= received <= now):
        return None
    closed = [bar for bar in candles if bar["time"] + seconds <= min(received, now)]
    if not closed or closed[-1]["time"] + seconds != current_open:
        return None
    alert = detect(closed, timeframe, cost_bps=cost_bps)
    if not alert:
        return None
    if candles[-1]["time"] == current_open:
        current = candles[-1]
        lower, upper = sorted((alert["stop"], alert["tp1"]))
        if current["low"] <= lower or current["high"] >= upper:
            return None
    return {**alert, "symbol": symbol, "timeframe": timeframe,
            "data_provider": provider, "source_id": source_id}


class ReversalWatchApplication:
    """Enrich the successful signal read with separately scoped market evidence."""

    def __init__(self, application, core):
        self.application = application
        self.core = core

    def __call__(self, environ, start_response):
        if environ.get("PATH_INFO") != "/api/signals" or environ.get("REQUEST_METHOD", "GET") != "GET":
            return self.application(environ, start_response)
        parts = []
        response = []

        def capture(status, headers, exc_info=None):
            response[:] = [status, headers, exc_info]
            return parts.append

        result = self.application(environ, capture)
        try:
            for part in result:
                parts.append(part)
        finally:
            if hasattr(result, "close"):
                result.close()

        status, headers, exc_info = response
        plain_json = any(key.lower() == "content-type" and value.startswith("application/json")
                         for key, value in headers)
        if status.startswith("200 ") and plain_json:
            try:
                query = parse_qs(environ.get("QUERY_STRING", ""))
                symbol = query.get("symbol", ["OANDA:XAUUSD"])[0].upper()
                frame = normalize_timeframe(query.get("timeframe", ["5"])[0])
                if frame in FRAMES:
                    alert = from_feed(self.core.DATA_ROUTER, symbol, frame,
                                      self.core.get_market_data_config(), time.time(),
                                      self.core.configured_engine_cost_bps())
                    if alert:
                        payload = json.loads(b"".join(parts))
                        if isinstance(payload.get("engine"), dict):
                            payload["engine"]["reversal_watch"] = alert
                            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                            headers = [(key, value) for key, value in headers if key.lower() != "content-length"]
                            headers.append(("Content-Length", str(len(body))))
                            parts = [body]
            except (TypeError, ValueError):
                # The primary response remains available if advisory data is malformed.
                pass
        if exc_info is None:
            start_response(status, headers)
        else:
            start_response(status, headers, exc_info)
        return parts
