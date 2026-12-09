from __future__ import annotations

from datetime import datetime, timezone
import math


TERMINAL_STATES = {"TARGET_COMPLETE", "STOPPED", "EXPIRED", "TIME_EXIT", "INVALIDATED"}
ACTIVE_STATES = {"PENDING_ENTRY", "OPEN", "PARTIAL"}
TARGET_WEIGHTS = (0.40, 0.35, 0.25)


def timeframe_seconds(timeframe: str, mapping: dict[str, int]) -> int:
    return int(mapping.get(str(timeframe).upper(), 300))


def default_max_hold_bars(timeframe: str, mapping: dict[str, int]) -> int:
    """Keep the v10.9 horizon close to twenty hours, with safe bounds."""
    seconds = timeframe_seconds(timeframe, mapping)
    return max(10, min(1200, round(80 * 900 / max(seconds, 1))))


def parse_utc_timestamp(value) -> int:
    if value in (None, ""):
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip().replace("T", " ").removesuffix("Z")
    try:
        return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
    except ValueError:
        return 0


def sql_time(timestamp: int | float | None) -> str:
    if not timestamp:
        return ""
    return datetime.fromtimestamp(int(timestamp), timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _finite_price(value) -> float:
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError("invalid_price")
    return result


def _event(event_type: str, timestamp: int, price: float, note: str = "") -> dict:
    return {"event_type": event_type, "event_time": int(timestamp), "price": float(price), "note": note[:300]}


def _r_multiple(side: str, entry_fill: float, stop: float, exit_price: float) -> float:
    risk = abs(entry_fill - stop)
    if risk <= 0:
        return 0.0
    direction = 1 if side == "LONG" else -1
    return direction * (exit_price - entry_fill) / risk


def _realized_r(side: str, entry_fill: float, stop: float, targets: tuple[float, float, float],
                target_stage: int, final_price: float | None = None) -> float:
    result = 0.0
    for index in range(min(max(target_stage, 0), 3)):
        result += TARGET_WEIGHTS[index] * _r_multiple(side, entry_fill, stop, targets[index])
    if final_price is not None and target_stage < 3:
        result += sum(TARGET_WEIGHTS[target_stage:]) * _r_multiple(side, entry_fill, stop, final_price)
    return result


def evaluate_tracking(signal: dict, tracking: dict | None, candles: list[dict], now_timestamp: int,
                      timeframe_map: dict[str, int]) -> tuple[dict, list[dict]]:
    """Advance one signal using chronological OHLC data without future-bar assumptions.

    Entry is the next available bar open after the signal timestamp. When a stop and a
    target are both touched in the same OHLC bar, the stop is processed first. This is
    intentionally conservative because OHLC alone cannot reveal intrabar order.
    """
    side = str(signal["side"]).upper()
    entry = _finite_price(signal["entry"])
    stop = _finite_price(signal["stop"])
    targets = tuple(_finite_price(signal[key]) for key in ("tp1", "tp2", "tp3"))
    if side not in {"LONG", "SHORT"}:
        raise ValueError("invalid_side")
    valid_geometry = stop < entry < targets[0] <= targets[1] <= targets[2] if side == "LONG" else stop > entry > targets[0] >= targets[1] >= targets[2]
    if not valid_geometry:
        raise ValueError("invalid_geometry")

    signal_time = int(signal.get("signal_time") or 0)
    expiry = parse_utc_timestamp(signal.get("expires_at"))
    state = dict(tracking or {})
    state.setdefault("status", "PENDING_ENTRY")
    state.setdefault("target_stage", 0)
    state.setdefault("bars_held", 0)
    state.setdefault("last_candle_time", 0)
    state.setdefault("entry_fill", 0.0)
    state.setdefault("entry_hit_at", "")
    state.setdefault("tp1_hit_at", "")
    state.setdefault("tp2_hit_at", "")
    state.setdefault("tp3_hit_at", "")
    state.setdefault("stop_hit_at", "")
    state.setdefault("closed_at", "")
    state.setdefault("exit_price", 0.0)
    state.setdefault("gross_r", 0.0)
    state.setdefault("result", "")
    state.setdefault("ambiguous", 0)
    state.setdefault("close_reason", "")
    max_hold = int(state.get("max_hold_bars") or signal.get("max_hold_bars") or default_max_hold_bars(signal.get("timeframe", "5"), timeframe_map))
    state["max_hold_bars"] = max(1, max_hold)
    events: list[dict] = []

    if state["status"] in TERMINAL_STATES:
        return state, events

    eligible = sorted(
        (dict(bar) for bar in candles if int(bar.get("time", 0)) >= signal_time and int(bar.get("time", 0)) >= int(state["last_candle_time"] or 0)),
        key=lambda bar: int(bar["time"]),
    )

    expected_first = int(signal.get("tracking_expected_first_open") or 0)
    # Expiry requires evidence that an executable entry did not happen. An
    # unavailable feed is not that evidence: the original first open may still
    # be recovered, including after the entry deadline. The live wrapper pins
    # that opening time so a truncated response cannot re-anchor the plan.
    entry_window_proven_closed = bool(expiry and expected_first > expiry)
    if state["status"] == "PENDING_ENTRY" and not entry_window_proven_closed:
        first_missing = expected_first and not any(int(bar["time"]) == expected_first for bar in eligible)
        if not eligible or first_missing:
            first_due = expected_first or signal_time
            seconds = timeframe_seconds(signal.get("timeframe", "5"), timeframe_map)
            if int(now_timestamp) >= first_due + seconds and not state.get("last_error"):
                state["last_error"] = "entry_history_unavailable"
            return state, events
        if state.get("last_error") == "entry_history_unavailable":
            state["last_error"] = ""

    for bar in eligible:
        bar_time = int(bar["time"])
        is_new_bar = bar_time > int(state.get("last_candle_time") or 0)
        bar_open = _finite_price(bar["open"])
        bar_high = _finite_price(bar["high"])
        bar_low = _finite_price(bar["low"])
        bar_close = _finite_price(bar["close"])
        if bar_low > bar_high:
            continue

        if state["status"] == "PENDING_ENTRY":
            if expiry and bar_time > expiry:
                entry_window_proven_closed = True
                break
            valid_fill = (stop < bar_open < targets[0]) if side == "LONG" else (stop > bar_open > targets[0])
            if not valid_fill:
                state.update({"status": "INVALIDATED", "closed_at": sql_time(bar_time),
                              "exit_price": bar_open, "result": "NO_TRADE",
                              "close_reason": "next_open_outside_entry_zone", "last_candle_time": bar_time})
                events.append(_event("INVALIDATED", bar_time, bar_open, "قیمت بازشدن بعدی خارج از محدوده ورود تا هدف اول یا حد ضرر بود."))
                return state, events
            state.update({"status": "OPEN", "entry_fill": bar_open, "entry_hit_at": sql_time(bar_time),
                          "last_candle_time": bar_time})
            events.append(_event("ENTRY", bar_time, bar_open, "ورود نظری در قیمت بازشدن نخستین کندل بعد از سیگنال."))

        if state["status"] not in {"OPEN", "PARTIAL"}:
            continue

        entry_fill = float(state["entry_fill"] or entry)
        current_stage = int(state["target_stage"] or 0)
        stop_touched = bar_low <= stop if side == "LONG" else bar_high >= stop
        next_target_touched = current_stage < 3 and (bar_high >= targets[current_stage] if side == "LONG" else bar_low <= targets[current_stage])
        if stop_touched:
            if next_target_touched:
                state["ambiguous"] = 1
            stop_fill = min(stop,bar_open) if side=='LONG' else max(stop,bar_open)
            gap = stop_fill != stop
            gross_r = _realized_r(side, entry_fill, stop, targets, current_stage, stop_fill)
            state.update({"status": "STOPPED", "stop_hit_at": sql_time(bar_time), "closed_at": sql_time(bar_time),
                          "exit_price": stop_fill, "gross_r": gross_r,
                          "result": "WIN" if gross_r > 1e-9 else "LOSS" if gross_r < -1e-9 else "BREAKEVEN",
                          "close_reason": "stop_gap" if gap else "stop_before_target_when_intrabar_order_unknown" if next_target_touched else "stop_hit",
                          "last_candle_time": bar_time})
            note = "قیمت از حد ضرر عبور کرد؛ خروج در قیمت بدترِ آغاز کندل ثبت شد." if gap else "حد ضرر و هدف در یک کندل لمس شدند؛ برای جلوگیری از خوش‌بینی، حد ضرر مقدم ثبت شد." if next_target_touched else "حد ضرر لمس شد."
            events.append(_event("STOP", bar_time, stop_fill, note))
            return state, events

        while current_stage < 3:
            touched = bar_high >= targets[current_stage] if side == "LONG" else bar_low <= targets[current_stage]
            if not touched:
                break
            current_stage += 1
            state["target_stage"] = current_stage
            state[f"tp{current_stage}_hit_at"] = sql_time(bar_time)
            events.append(_event(f"TP{current_stage}", bar_time, targets[current_stage - 1], f"هدف {current_stage} لمس شد."))

        if is_new_bar:
            state["bars_held"] = int(state.get("bars_held") or 0) + 1
        state["last_candle_time"] = bar_time
        if current_stage >= 3:
            gross_r = _realized_r(side, entry_fill, stop, targets, 3)
            state.update({"status": "TARGET_COMPLETE", "closed_at": sql_time(bar_time),
                          "exit_price": targets[2], "gross_r": gross_r, "result": "WIN",
                          "close_reason": "tp3_hit"})
            return state, events
        state["status"] = "PARTIAL" if current_stage else "OPEN"
        if int(state["bars_held"]) >= max_hold:
            gross_r = _realized_r(side, entry_fill, stop, targets, current_stage, bar_close)
            state.update({"status": "TIME_EXIT", "closed_at": sql_time(bar_time),
                          "exit_price": bar_close, "gross_r": gross_r,
                          "result": "WIN" if gross_r > 1e-9 else "LOSS" if gross_r < -1e-9 else "BREAKEVEN",
                          "close_reason": "maximum_holding_bars"})
            events.append(_event("TIME_EXIT", bar_time, bar_close, "حداکثر زمان نگهداری تمام شد."))
            return state, events

    if state["status"] == "PENDING_ENTRY" and expiry and int(now_timestamp) >= expiry and entry_window_proven_closed:
        state.update({"status": "EXPIRED", "closed_at": sql_time(expiry), "result": "NO_TRADE",
                      "close_reason": "entry_window_expired"})
        events.append(_event("EXPIRED", expiry, entry, "مهلت ورود بدون تشکیل کندل قابل اجرا تمام شد."))
    return state, events


def hypothetical_pnl(tracking: dict, snapshot: dict) -> float | None:
    """Convert a terminal tracking result into a cost-aware user snapshot result."""
    if str(tracking.get("status") or tracking.get("tracking_status")) not in {"TARGET_COMPLETE", "STOPPED", "TIME_EXIT"}:
        return None
    quantity = float(snapshot.get("quantity") or 0)
    quote_rate = float(snapshot.get("quote_rate") or 0)
    total_cost = float(snapshot.get("total_cost") or 0)
    entry_fill = float(tracking.get("entry_fill") or 0)
    stop = float(snapshot.get("stop") or 0)
    targets = tuple(float(snapshot.get(key) or 0) for key in ("tp1", "tp2", "tp3"))
    exit_price = float(tracking.get("exit_price") or 0)
    side = str(snapshot.get("side") or "")
    stage = int(tracking.get("target_stage") or 0)
    if quantity <= 0 or quote_rate <= 0 or entry_fill <= 0 or stop <= 0 or exit_price <= 0 or side not in {"LONG", "SHORT"}:
        return None
    direction = 1 if side == "LONG" else -1
    gross = 0.0
    for index in range(min(stage, 3)):
        gross += TARGET_WEIGHTS[index] * direction * (targets[index] - entry_fill) * quantity * quote_rate
    if stage < 3:
        gross += sum(TARGET_WEIGHTS[stage:]) * direction * (exit_price - entry_fill) * quantity * quote_rate
    return gross - max(total_cost, 0.0)
