"""Lookahead-safe historical strategy tester for Arash AI v12."""

from __future__ import annotations

from bisect import bisect_right
import copy
from datetime import datetime, timezone
import math

from adaptive_engine import adaptive_meta_review, apply_meta_adjustment
from ml_engine import analyze_market_ai
from signal_policy import apply_ml_policy
from decision_policy import ANALYSIS_BARS, ENGINE_REVISION, policy_snapshot, finish_decision, technical_window_bars
from signal_engine import TIMEFRAME_SECONDS, confirmation_history_requirement, analyze as analyze_server_signal
from trade_tracker import evaluate_tracking, parse_utc_timestamp


TERMINAL = {"TARGET_COMPLETE", "STOPPED", "EXPIRED", "TIME_EXIT", "INVALIDATED"}
CLOSED = {"TARGET_COMPLETE", "STOPPED", "TIME_EXIT"}


def _clean_candles(candles: list[dict]) -> list[dict]:
    output = []
    for raw in sorted(candles or [], key=lambda row: int(row.get("time", 0))):
        try:
            row = {key: float(raw[key]) for key in ("open", "high", "low", "close")}
            row.update({"time": int(raw["time"]), "volume": float(raw.get("volume") or 0)})
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if (row["time"] <= 0 or row["low"] <= 0 or row["open"] <= 0
                or row["close"] <= 0 or row['volume'] < 0
                or row["high"] < max(row["open"],row["close"]) or row["low"] > min(row["open"],row["close"])
                or not all(math.isfinite(row[key]) for key in ("open", "high", "low", "close", "volume"))):
            continue
        output.append(row)
    deduplicated = {row["time"]: row for row in output}
    return [deduplicated[key] for key in sorted(deduplicated)]


def _closed_prefix(candles: list[dict], close_times: list[int], timestamp: int) -> list[dict]:
    return candles[:bisect_right(close_times, int(timestamp))]


def _cost_adjusted_r(state: dict, signal: dict, fee_bps: float, slippage_bps: float) -> tuple[float | None, float]:
    if str(state.get("status")) not in CLOSED:
        return None, 0.0
    entry_fill = float(state.get("entry_fill") or 0)
    stop = float(signal.get("stop") or 0)
    risk = abs(entry_fill - stop)
    if entry_fill <= 0 or risk <= 0:
        return None, 0.0
    cost_r = entry_fill * max(0.0, fee_bps + slippage_bps) / 10000.0 / risk
    return float(state.get("gross_r") or 0) - cost_r, cost_r


def _summary(trades: list[dict], diagnostics: dict) -> dict:
    activated = [row for row in trades if row.get("entry_fill", 0) > 0]
    closed = [row for row in trades if row.get("status") in CLOSED and row.get("net_r") is not None]
    wins = [row for row in closed if row["net_r"] > 1e-9]
    losses = [row for row in closed if row["net_r"] < -1e-9]
    breakeven = [row for row in closed if abs(row["net_r"]) <= 1e-9]
    positive = sum(row["net_r"] for row in wins)
    negative = abs(sum(row["net_r"] for row in losses))
    net_r = sum(row["net_r"] for row in closed)
    equity = peak = drawdown = 0.0
    consecutive = maximum_consecutive = 0
    for row in closed:
        equity += row["net_r"]
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
        if row["net_r"] < -1e-9:
            consecutive += 1
            maximum_consecutive = max(maximum_consecutive, consecutive)
        else:
            consecutive = 0
    result = {
        "signals": len(trades),
        "activated": len(activated),
        "closed": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "breakeven": len(breakeven),
        "ambiguous_closed": sum(bool(row.get("ambiguous")) for row in closed),
        "no_trade": sum(row.get("result") == "NO_TRADE" for row in trades),
        "open_at_end": sum(row.get("status") not in TERMINAL for row in trades),
        "win_rate": round(100 * len(wins) / len(closed), 2) if closed else None,
        "profit_factor": round(positive / negative, 3) if negative > 1e-12 else None,
        "expectancy_r": round(net_r / len(closed), 4) if closed else None,
        "net_r": round(net_r, 4),
        "max_drawdown_r": round(drawdown, 4),
        "max_consecutive_losses": maximum_consecutive,
        "tp1_rate": round(100 * sum(row.get("target_stage", 0) >= 1 for row in activated) / len(activated), 2) if activated else None,
        "tp2_rate": round(100 * sum(row.get("target_stage", 0) >= 2 for row in activated) / len(activated), 2) if activated else None,
        "tp3_rate": round(100 * sum(row.get("target_stage", 0) >= 3 for row in activated) / len(activated), 2) if activated else None,
        "sample_state": "insufficient" if len(closed) < 30 else "initial" if len(closed) < 100 else "usable",
    }
    result.update(diagnostics)
    return result


def run_historical_backtest(
    chart_candles: list[dict],
    mid_candles: list[dict],
    high_candles: list[dict],
    *,
    symbol: str,
    timeframe: str,
    mid_frame: str,
    high_frame: str,
    model_version: str,
    fee_bps: float = 10.0,
    slippage_bps: float = 4.0,
    max_trades_per_day: int = 0,
    use_ml: bool = True,
    use_adaptive: bool = True,
    minimum_training_bars: int = 1400,
    ml_gate_mode: str = 'strict',
    spread_bps: float = 0.0,
    technical_analyzer=analyze_server_signal,
    ml_analyzer=analyze_market_ai,
    adaptive_seed=None, progress=None, cancelled=None, strategy="main",
) -> dict:
    """Replay the live decision path using only information known at each bar.

    Signals are evaluated at a bar close, filled at the next available bar open,
    and settled by the same conservative tracker used for live forward tests.
    One position is allowed at a time for a symbol/timeframe.
    """
    from research_strategies import STRATEGY_ID, RULES, analyze as research_analyzer
    if strategy not in {'main',STRATEGY_ID}: raise ValueError('invalid_backtest_strategy')
    research = strategy != 'main'
    if research:
        technical_analyzer=research_analyzer
        use_ml=use_adaptive=False
        adaptive_seed=[]
    timeframe = str(timeframe).upper()
    if timeframe not in TIMEFRAME_SECONDS:
        raise ValueError("invalid_timeframe")
    chart = _clean_candles(chart_candles)
    mid = _clean_candles(mid_candles)
    high = _clean_candles(high_candles)
    warmup = max(60, int(minimum_training_bars if use_ml else 60))
    if not research and timeframe == '1' and technical_analyzer is analyze_server_signal:
        warmup = max(warmup, technical_window_bars(timeframe))
    if len(chart) < warmup + 2:
        raise ValueError("not_enough_backtest_candles")
    chart_seconds = TIMEFRAME_SECONDS[timeframe]
    chart_window = technical_window_bars(timeframe)
    mid_seconds = TIMEFRAME_SECONDS.get(str(mid_frame).upper(), chart_seconds)
    high_seconds = TIMEFRAME_SECONDS.get(str(high_frame).upper(), mid_seconds)
    mid_close_times = [row["time"] + mid_seconds for row in mid]
    high_close_times = [row["time"] + high_seconds for row in high]
    fee_bps = max(0.0, min(float(fee_bps), 200.0))
    slippage_bps = max(0.0, min(float(slippage_bps), 200.0))
    spread_bps = max(0.0, min(float(spread_bps), 200.0))
    daily_limit = max(0, min(int(max_trades_per_day), 20))
    total_cost_bps = fee_bps + slippage_bps + spread_bps
    dataset_end = chart[-1]["time"] + chart_seconds

    trades: list[dict] = []
    prior_outcomes: list[dict] = list(reversed(adaptive_seed or []))
    policy = policy_snapshot(total_cost_bps, daily_limit, use_ml=use_ml, use_adaptive=use_adaptive, mode=ml_gate_mode)
    if research:
        import hashlib, json
        policy={**policy,'strategy':strategy,'research_only':True,'rules':RULES}
        policy['policy_id']=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()
    trades_by_day: dict[str, int] = {}
    unavailable_until = 0
    diagnostics = {
        "technical_setups": 0,
        "ml_rejected": 0,
        "meta_rejected": 0,
        "daily_limit_skips": 0,
        "overlap_skips": 0,
        "ml_unavailable": 0, "confirmation_skips": 0, "technical_reasons": {},
    }

    for index in range(warmup - 1, len(chart) - 1):
        if cancelled and cancelled():
            raise ValueError("backtest_cancelled")
        if progress and (index-warmup+1) % 10 == 0:
            progress(round(10+85*(index-warmup+1)/max(1,len(chart)-warmup)))
        signal_time = chart[index]["time"] + chart_seconds
        if signal_time < unavailable_until:
            diagnostics["overlap_skips"] += 1
            continue
        day_key = datetime.fromtimestamp(signal_time, timezone.utc).strftime("%Y-%m-%d")
        if daily_limit and trades_by_day.get(day_key, 0) >= daily_limit:
            diagnostics["daily_limit_skips"] += 1
            continue
        chart_prefix = chart[:index + 1]
        mid_prefix = _closed_prefix(mid, mid_close_times, signal_time)
        high_prefix = _closed_prefix(high, high_close_times, signal_time)
        if not research and (len(mid_prefix)<confirmation_history_requirement(timeframe) or len(high_prefix)<confirmation_history_requirement(timeframe)):
            diagnostics['confirmation_skips']+=1
            continue
        technical = technical_analyzer(
            chart_prefix[-chart_window:], mid_prefix[-1000:], high_prefix[-1000:], timeframe, symbol,
            data_exact=True, providers=("historical", "historical", "historical"),
            mid_frame=mid_frame, high_frame=high_frame, model_version=model_version,
            round_trip_cost_bps=total_cost_bps,
        )
        candidate = technical.get("candidate")
        if not technical.get("ready") or not candidate:
            reason=technical.get('reason','no_setup')
            diagnostics['technical_reasons'][reason]=diagnostics['technical_reasons'].get(reason,0)+1
            continue
        diagnostics["technical_setups"] += 1

        ml_result = {"available": False, "approved": False, "signal": "WAIT"}
        if use_ml:
            ml_result = ml_analyzer(chart_prefix[-policy["ml_window_bars"]:], timeframe, symbol, round_trip_cost_bps=total_cost_bps)
            if not ml_result.get('available'):diagnostics['ml_unavailable']+=1
        evaluated, meta = (technical, {}) if research else finish_decision(technical, ml_result, list(reversed(prior_outcomes)), policy)
        candidate = evaluated['candidate']
        if not evaluated['ready']:
            diagnostics['meta_rejected' if evaluated.get('reason') == 'adaptive_forward_performance_gate' else 'ml_rejected'] += 1
            continue

        candidate["signal_time"] = signal_time
        candidate["expires_at"] = datetime.fromtimestamp(
            signal_time + chart_seconds * 3, timezone.utc
        ).strftime("%Y-%m-%d %H:%M:%S")
        future = chart[index + 1:]
        state, events = evaluate_tracking(candidate, None, future, dataset_end, TIMEFRAME_SECONDS)
        net_r, cost_r = _cost_adjusted_r(state, candidate, fee_bps, slippage_bps+spread_bps)
        trade = {
            "symbol": symbol,
            "timeframe": timeframe,
            "side": candidate["side"],
            "entry_mode": candidate.get("entry_mode", "FULL"),
            "regime": candidate.get("regime", ""),
            "score": int(candidate.get("score") or 0),
            "signal_time": signal_time,
            # Keep the decision-time anchor evidence independently of mutable
            # analyzer inputs and the report's shared settings dictionary.
            "entry_diagnostics": copy.deepcopy(candidate.get("entry_diagnostics") or {}),
            "policy_id": candidate.get("policy_id") or policy["policy_id"],
            "policy_snapshot": copy.deepcopy(candidate.get("policy_snapshot") or policy),
            "entry": round(float(candidate["entry"]), 10),
            "entry_fill": round(float(state.get("entry_fill") or 0), 10),
            "stop": round(float(candidate["stop"]), 10),
            "tp1": round(float(candidate["tp1"]), 10),
            "tp2": round(float(candidate["tp2"]), 10),
            "tp3": round(float(candidate["tp3"]), 10),
            "status": state.get("status", ""),
            "result": state.get("result", ""),
            "target_stage": int(state.get("target_stage") or 0),
            "exit_price": round(float(state.get("exit_price") or 0), 10),
            "closed_at": state.get("closed_at", ""),
            "gross_r": round(float(state.get("gross_r") or 0), 4),
            "cost_r": round(cost_r, 4),
            "net_r": round(net_r, 4) if net_r is not None else None,
            "close_reason": state.get("close_reason", ""),
            "ambiguous": int(state.get("ambiguous") or 0),
            "ml_confidence": round(float(ml_result.get("confidence") or 0), 4) if use_ml else None,
            "meta": meta, "research_evidence": candidate.get("research_evidence"),
            "events": events,
        }
        trades.append(trade)
        trades_by_day[day_key] = trades_by_day.get(day_key, 0) + 1
        closed_timestamp = parse_utc_timestamp(state.get("closed_at"))
        # OHLC outcome is only known at the closing bar's close, not its open.
        # An open position at the dataset end occupies the remainder of the test.
        unavailable_until = (max(signal_time+chart_seconds,closed_timestamp+chart_seconds)
                             if state['status'] in TERMINAL else dataset_end)
        if trade["status"] in CLOSED and trade["net_r"] is not None and not trade["ambiguous"]:
            prior_outcomes.append({
                "symbol": symbol, "source_symbol": symbol, "timeframe": timeframe,
                "side": trade["side"], "regime": trade["regime"],
                "entry_mode": trade["entry_mode"], "result": "WIN" if trade["net_r"] > 0 else "LOSS" if trade["net_r"] < 0 else "BREAKEVEN",
                "net_r": trade["net_r"], "gross_r": trade["gross_r"],
            })

    summary = _summary(trades, diagnostics)
    return {
        "engine": "arash_historical_backtest_v2",
        "lookahead_free": True,
        "entry_policy": "next_bar_open",
        "same_bar_policy": "stop_first",
        "partial_exit_weights": [0.40, 0.35, 0.25],
        "symbol": symbol,
        "timeframe": timeframe,
        "bars": len(chart),
        "from_time": chart[0]["time"],
        "to_time": chart[-1]["time"],
        "settings": {
            "strategy":strategy,"research_only":research,"research_rules":RULES if research else None,
            "fee_bps": fee_bps,
            "slippage_bps": slippage_bps,
            "spread_bps": spread_bps, "ml_gate_mode": ml_gate_mode,
            "max_trades_per_day": daily_limit,
            "use_ml": bool(use_ml),
            "use_adaptive": bool(use_adaptive),
            "minimum_training_bars": warmup,
            "test_bars":len(chart)-warmup, "external_ai_included":False, "historical_news_included":False, "evaluation_scope":"price_and_local_ml_only_not_full_live_news_policy",
            "engine_revision":ENGINE_REVISION, "round_trip_cost_bps":total_cost_bps,
            "policy":policy, "policy_id":policy["policy_id"],
            "adaptive_seed_count":len(adaptive_seed or []),
            "initial_position":"flat", "initial_daily_count":0,
            "adaptive_seed_mode":"confirmed_forward_before_test" if adaptive_seed is not None else "isolated_replay",
            "from_time":chart[warmup-1]['time']+chart_seconds,
            "technical_window_bars":chart_window,
            "to_time":chart[-1]['time']+chart_seconds,
        },
        "summary": summary,
        "trades": trades,
    }
