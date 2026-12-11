"""Separate signal cohorts and report net, cost-aware outcomes only."""
import math

CLOSED = {"TARGET_COMPLETE", "STOPPED", "TIME_EXIT"}


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _valid_fill(row):
    entry, stop = _number(row.get("entry_fill")), _number(row.get("stop"))
    if entry is None or stop is None or entry <= 0 or stop <= 0 or entry == stop:
        return False
    side = row.get("side")
    if side not in (None, "", "LONG", "SHORT"):
        return False
    if side == "LONG" and stop >= entry or side == "SHORT" and stop <= entry:
        return False
    targets = [_number(row.get(f"tp{stage}")) for stage in (1, 2, 3)]
    if side in ("LONG", "SHORT") and row.get("tp1") is not None:
        if targets[0] is None or targets[0] <= 0:
            return False
        if side == "LONG" and entry >= targets[0] or side == "SHORT" and entry <= targets[0]:
            return False
    for previous, following in zip(targets, targets[1:]):
        if previous is not None and following is not None:
            if following <= 0 or side == "LONG" and following < previous or side == "SHORT" and following > previous:
                return False
    return True


def net_result(row):
    if row.get("tracking_status", row.get("status")) not in CLOSED:
        return None, None
    entry, stop = _number(row.get("entry_fill")), _number(row.get("stop"))
    risk = abs(entry - stop) if entry is not None and stop is not None else 0
    pnl = _number(row.get("hypothetical_pnl"))
    cash_risk = risk * (_number(row.get("quantity")) or 0) * (_number(row.get("quote_rate")) or 0)
    if pnl is not None:
        value = pnl / cash_risk if cash_risk > 0 and math.isfinite(cash_risk) else None
        return (value if value is not None and math.isfinite(value) else None), pnl
    bps, gross = _number(row.get("round_trip_cost_bps")), _number(row.get("gross_r"))
    if bps is None or bps < 0 or gross is None or risk <= 0 or entry is None or entry <= 0:
        return None, None
    value = gross - entry * bps / 10000 / risk
    return (value, None) if math.isfinite(value) else (None, None)


def qualify_closed_outcome(row):
    """Explain metric eligibility without filling in missing legacy costs.

    A supplied finite hypothetical_pnl is an already-costed recorded result.
    Callers must not construct it with an assumed zero cost when cost is absent.
    Reason counts use the first reason, so each excluded close is counted once.
    """
    closed = row.get("tracking_status", row.get("status")) in CLOSED
    pnl, bps = _number(row.get("hypothetical_pnl")), _number(row.get("round_trip_cost_bps"))
    cost_basis = "recorded_net_pnl" if pnl is not None else "recorded_cost_bps" if bps is not None and bps >= 0 else "missing" if row.get("round_trip_cost_bps") is None else "invalid"
    assessments = {"closed": closed, "exact_source": bool(row.get("exact_source", True)),
                   "unambiguous": not bool(row.get("ambiguous")),
                   "fill_geometry": "valid" if _valid_fill(row) else "invalid", "cost_basis": cost_basis}
    reasons = []
    if not closed:
        reasons.append("not_closed")
    else:
        if 'tracking_protocol' in row and row['tracking_protocol'] != 'observed_closed_bars_v1':
            reasons.append('legacy_tracking_timing_unverified')
        if not assessments["exact_source"]: reasons.append("nonexact_source")
        if not assessments["unambiguous"]: reasons.append("ambiguous_exit")
        if assessments["fill_geometry"] == "invalid": reasons.append("invalid_fill_geometry")
        if cost_basis == "missing": reasons.append("missing_cost")
        elif cost_basis == "invalid": reasons.append("invalid_net_result")
    value, net_pnl = net_result(row) if closed else (None, None)
    if closed and cost_basis not in {"missing", "invalid"} and value is None and net_pnl is None:
        reasons.append("invalid_net_result")
    eligible = closed and not reasons
    basis = "recorded_net_pnl_over_cash_risk" if net_pnl is not None and value is not None else "recorded_net_pnl_without_risk_basis" if net_pnl is not None else "recorded_cost_bps" if value is not None else "unavailable"
    return {"closed": closed, "eligible": eligible, "exclusion_reason": reasons[0] if reasons else None,
            "exclusion_reasons": reasons, "net_r": value if eligible else None,
            "net_pnl": net_pnl if eligible else None, "net_r_basis": basis if eligible else "unavailable",
            "assessments": assessments}


def automatic_performance(rows):
    groups = {}
    ordered = sorted(rows, key=lambda r: (str(r.get("closed_at") or r.get("created_at") or ""), int(r.get("id") or 0)))
    for row in ordered:
        key = (row.get("source_symbol") or row["symbol"], row["timeframe"],
               row.get("signal_source") or "unknown", row.get("policy_id") or "legacy",
               row.get("data_provider") or row.get("provider") or "unknown")
        g = groups.setdefault(key, dict(symbol=key[0], timeframe=key[1], signal_source=key[2],
            policy_id=key[3], provider=key[4], total_signals=0, activated=0, open_now=0, pending_now=0, closed=0,
            expired=0, invalidated=0, evaluated_closed=0, excluded_closed=0, unpriced_closed=0,
            entry_unverified=0, stop_before_tp1=0, stop_after_tp1=0, time_exits=0, ambiguous_closed=0,
            wins=0, losses=0, breakeven=0, tp1_hits=0, tp2_hits=0, tp3_hits=0,
            gross_r=0., net_r=0., net_r_count=0, positive_r=0., negative_r=0.,
            equity_r=0., peak_r=0., max_drawdown_r=0., consecutive_losses=0,
            max_consecutive_losses=0, costed_count=0, net_pnl=0., metric_basis="net_after_costs",
            exclusion_reason_counts={}))
        g["total_signals"] += 1
        g["activated"] += bool(row.get("entry_hit_at"))
        state = row.get("tracking_status", row.get("status"))
        g["open_now"] += state in {"OPEN", "PARTIAL"}
        g["pending_now"] += state == "PENDING_ENTRY"
        g["expired"] += state == "EXPIRED"
        g["invalidated"] += state == "INVALIDATED"
        g["entry_unverified"] += state == "ENTRY_UNVERIFIED"
        stage = int(row.get("target_stage") or 0)
        for n in (1, 2, 3): g[f"tp{n}_hits"] += stage >= n
        if state not in CLOSED: continue
        g["closed"] += 1
        g["ambiguous_closed"] += bool(row.get("ambiguous"))
        qualification = qualify_closed_outcome(row)
        if not qualification["eligible"]:
            reason = qualification["exclusion_reason"]
            g["exclusion_reason_counts"][reason] = g["exclusion_reason_counts"].get(reason, 0) + 1
            g["excluded_closed" if reason in {"nonexact_source", "ambiguous_exit", "invalid_fill_geometry", "legacy_tracking_timing_unverified"} else "unpriced_closed"] += 1
            continue
        g["gross_r"] += _number(row.get("gross_r")) or 0
        g["stop_before_tp1"] += state == "STOPPED" and stage == 0
        g["stop_after_tp1"] += state == "STOPPED" and stage > 0
        g["time_exits"] += state == "TIME_EXIT"
        value, pnl = qualification["net_r"], qualification["net_pnl"]
        outcome = pnl if pnl is not None else value
        g["evaluated_closed"] += 1
        if pnl is not None:
            g["costed_count"] += 1; g["net_pnl"] += pnl
        if outcome > 1e-9:
            g["wins"] += 1; g["consecutive_losses"] = 0
        elif outcome < -1e-9:
            g["losses"] += 1; g["consecutive_losses"] += 1
            g["max_consecutive_losses"] = max(g["max_consecutive_losses"], g["consecutive_losses"])
        else:
            g["breakeven"] += 1; g["consecutive_losses"] = 0
        if value is not None:
            g["net_r_count"] += 1; g["net_r"] += value
            g["positive_r"] += max(0., value); g["negative_r"] += max(0., -value)
            g["equity_r"] += value; g["peak_r"] = max(g["peak_r"], g["equity_r"])
            g["max_drawdown_r"] = max(g["max_drawdown_r"], g["peak_r"]-g["equity_r"])
    for g in groups.values():
        n, nr = g["evaluated_closed"], g["net_r_count"]
        g["win_rate_denominator"] = n
        g["qualification_coverage"] = round(100*n/g["closed"], 1) if g["closed"] else None
        g["net_r_coverage"] = round(100*nr/g["closed"], 1) if g["closed"] else None
        g["win_rate"] = round(100*g["wins"]/n, 1) if n else None
        g["expectancy_r"] = round(g["net_r"]/nr, 4) if nr else None
        g["profit_factor"] = round(g["positive_r"]/g["negative_r"], 3) if g["negative_r"] > 1e-12 else None
        g["win_rate_interval_95"] = None
        if n:
            p, z = g["wins"]/n, 1.96
            center, spread = (p+z*z/(2*n))/(1+z*z/n), z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
            g["win_rate_interval_95"] = [round(100*(center-spread),1), round(100*(center+spread),1)]
        for k in ("gross_r", "net_r", "max_drawdown_r"): g[k] = round(g[k], 4)
        for stage in (1,2,3): g[f"tp{stage}_rate"] = round(100*g[f"tp{stage}_hits"]/g["activated"],1) if g["activated"] else None
        g["net_pnl"] = round(g["net_pnl"], 2)
        g["sample_state"] = "نمونه بسیار کم" if n < 30 else "نمونه اولیه" if n < 100 else "نیازمند ارزیابی دوره‌های مختلف"
        for k in ("positive_r", "negative_r", "equity_r", "peak_r", "consecutive_losses"): g.pop(k)
    return sorted(groups.values(), key=lambda g: (-g["closed"], g["symbol"], g["timeframe"], g["signal_source"]))
