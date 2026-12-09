"""Causal performance meta-layer for Arash AI signals.

The forecasting model continues to learn from closed OHLCV candles.  This
module adds a deliberately small, shrinkage-based adjustment from outcomes
that were known before a new signal.  It is not allowed to invent a direction
or price level and it stays inactive until a meaningful sample exists.
"""

from __future__ import annotations

import math
import os
from trade_tracker import parse_utc_timestamp


DEFAULT_MIN_SAMPLES = max(20, min(200, int(os.getenv("ARASH_META_MIN_SAMPLES", "30"))))


def causal_costed_outcomes(rows, as_of, timeframe_seconds, round_trip_bps):
    """Use settled bar outcomes, with explicit estimated costs, in live learning."""
    result=[]
    for raw in rows:
        row=dict(raw)
        try:
            known_at=parse_utc_timestamp(row.get('closed_at'))+timeframe_seconds[str(row['timeframe'])]
            entry=float(row['entry_fill']);risk=abs(entry-float(row['stop']))
            gross=float(row['gross_r'])
            if known_at>as_of or entry<=0 or risk<=0 or not all(map(math.isfinite,(entry,risk,gross))):continue
            net=gross-entry*max(0,float(round_trip_bps))/10000/risk
        except (KeyError,ValueError,TypeError,OverflowError):continue
        if not parse_utc_timestamp(row.get('closed_at')):continue
        row.update(net_r=net,result='WIN' if net>1e-9 else 'LOSS' if net< -1e-9 else 'BREAKEVEN')
        result.append(row)
    return result


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _market_symbol(row: dict) -> str:
    return str(row.get("source_symbol") or row.get("symbol") or "").upper()


def adaptive_meta_review(signal: dict, rows: list[dict], min_samples: int | None = None) -> dict:
    """Return a bounded score adjustment from earlier, comparable outcomes.

    Rows must already be chronological or newest-first; only their relative
    order affects the gentle recency decay.  Exact symbol evidence has the
    largest weight, while same-timeframe/same-direction evidence from another
    market can only provide weak support.  Beta priors keep small samples close
    to neutral.
    """
    minimum = max(5, int(min_samples or DEFAULT_MIN_SAMPLES))
    symbol = _market_symbol(signal)
    timeframe = str(signal.get("timeframe") or "").upper()
    side = str(signal.get("side") or "").upper()
    regime = str(signal.get("regime") or "").upper()
    entry_mode = str(signal.get("entry_mode") or "").upper()

    weighted_wins = 0.0
    weighted_losses = 0.0
    weighted_r = 0.0
    total_weight = 0.0
    related_count = 0
    exact_count = 0
    exact_wins = 0
    exact_r = 0.0

    for index, raw in enumerate(rows or []):
        row = dict(raw)
        if str(row.get("timeframe") or "").upper() != timeframe:
            continue
        if str(row.get("side") or "").upper() != side:
            continue
        result = str(row.get("result") or row.get("outcome") or "").upper()
        try:
            realized_r = float(row.get("net_r", row.get("gross_r", 1.0 if result == "WIN" else -1.0)))
        except (TypeError, ValueError, OverflowError):
            continue
        if result not in {"WIN", "LOSS", "BREAKEVEN"} or not math.isfinite(realized_r):
            continue

        row_symbol = _market_symbol(row)
        exact = bool(symbol and row_symbol == symbol)
        similarity = 0.35
        if exact:
            similarity += 0.35
        if regime and str(row.get("regime") or "").upper() == regime:
            similarity += 0.15
        if entry_mode and str(row.get("entry_mode") or "").upper() == entry_mode:
            similarity += 0.15
        recency = 0.995 ** index
        weight = min(1.0, similarity) * recency
        is_win = realized_r > 1e-9
        is_loss = realized_r < -1e-9
        weighted_wins += weight if is_win else 0.0
        weighted_losses += weight if is_loss else 0.0
        weighted_r += weight * realized_r
        total_weight += weight
        related_count += 1
        if exact:
            exact_count += 1
            exact_wins += int(is_win)
            exact_r += realized_r

    # Two wins and two losses are a neutral Bayesian prior.  It prevents a
    # handful of lucky or unlucky outcomes from moving the live score.
    win_rate = (2.0 + weighted_wins) / max(4.0 + weighted_wins + weighted_losses, 1e-9)
    expectancy_r = weighted_r / total_weight if total_weight else 0.0
    exact_win_rate = exact_wins / exact_count if exact_count else None
    exact_expectancy_r = exact_r / exact_count if exact_count else None
    active = related_count >= minimum and total_weight >= minimum * 0.45
    evidence = _clamp((related_count - minimum + 1) / 70.0, 0.0, 1.0) if active else 0.0
    edge = (win_rate - 0.5) * 0.70 + math.tanh(expectancy_r) * 0.12
    adjustment = int(round(_clamp(edge * 42.0 * evidence, -8.0, 6.0))) if active else 0

    exact_failure = (
        exact_count >= minimum
        and (exact_win_rate or 0.0) < 0.38
        and (exact_expectancy_r or 0.0) < -0.12
    )
    broad_failure = related_count >= minimum * 2 and win_rate < 0.40 and expectancy_r < -0.12
    if active and (exact_failure or broad_failure):
        decision = "REJECT"
        adjustment = min(adjustment, -6)
        reason = "forward_outcomes_repeated_failure"
    elif active and (win_rate < 0.46 or expectancy_r < -0.03):
        decision = "CAUTION"
        reason = "forward_outcomes_weak"
    elif active:
        decision = "APPROVE"
        reason = "forward_outcomes_supportive"
    else:
        decision = "COLLECTING"
        reason = "not_enough_forward_samples"

    return {
        "active": active,
        "decision": decision,
        "reason": reason,
        "adjustment": adjustment,
        "confidence": round(evidence, 4),
        "samples": related_count,
        "minimum_samples": minimum,
        "effective_weight": round(total_weight, 3),
        "win_rate": round(win_rate, 4),
        "expectancy_r": round(expectancy_r, 4),
        "exact_samples": exact_count,
        "exact_win_rate": round(exact_win_rate, 4) if exact_win_rate is not None else None,
        "exact_expectancy_r": round(exact_expectancy_r, 4) if exact_expectancy_r is not None else None,
    }


def apply_meta_adjustment(candidate: dict, review: dict) -> dict:
    """Attach evidence and adjust only the bounded condition score."""
    updated = dict(candidate)
    base_score = int(updated.get("score") or 0)
    updated["score_before_meta"] = base_score
    updated["score"] = max(1, min(100, base_score + int(review.get("adjustment") or 0)))
    updated["adaptive_meta"] = dict(review)
    if review.get("active"):
        updated["rationale"] = (
            f"{updated.get('rationale', '')} · Meta {review.get('decision')} "
            f"{int(review.get('adjustment') or 0):+d} ({int(review.get('samples') or 0)} samples)"
        )[:500]
    return updated
