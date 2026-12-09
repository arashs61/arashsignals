"""Reproducible, costed trade-outcome research model, separate from direction ML.

Only a frozen technical candidate and its eventual terminal net R are used.
Manual account P/L is not a label. Fits never see final-audit labels. JSON
artifacts contain numeric coefficients, not executable pickle objects. An
unvalidated artifact may expose research estimates but cannot approve an entry.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter
from datetime import datetime, timezone

import numpy as np

from timeframes import TIMEFRAME_SECONDS, normalize_timeframe

SCHEMA_VERSION = 1
MODEL_VERSION = "trade_outcome_v1"
CONTEXT_KEYS = ("symbol", "timeframe", "provider", "source_id", "policy_id")
FEATURE_NAMES = (
    "side_sign", "return_1", "return_3", "return_6", "return_12",
    "realized_vol_20", "atr_pct", "trend_efficiency_20", "ema_9_gap",
    "ema_21_gap", "ema_50_gap", "rsi_14", "volume_relative_20",
    "body_fraction", "upper_wick_fraction", "lower_wick_fraction",
    "stop_atr", "risk_pct", "tp1_r", "tp2_r", "tp3_r", "cost_r",
    "technical_score", "htf_aligned", "structure_confirmed", "trend_confirmed",
    "entry_early", "entry_continuation", "regime_range", "max_hold_days",
    "hour_sin", "hour_cos",
)
ADMISSION = {"probability_min": .60, "expected_net_r_min": .05}
CONSTRAINTS = {
    "minimum_train": 60, "minimum_development": 30, "minimum_calibration": 30,
    "minimum_audit_independent": 50, "minimum_admitted_independent": 30,
    "minimum_class_samples": 5, "minimum_profit_factor": 1.10,
    "maximum_drawdown_r": 12.0, "minimum_positive_blocks": 4,
    "maximum_audit_exclusion_fraction": .20,
}
MAX_AGE_SECONDS = 14 * 86400
PENALTIES = ((.01, 1.), (.1, 10.), (1., 100.))
TEMPERATURES = (1., 1.5, 2., 3.)
MAX_FEATURE_ABS = 1000.
MAX_NET_R_ABS = 100.


def _number(value):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError("boolean_is_not_numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("non_finite_number")
    return result


def _timestamp(value):
    if isinstance(value, str) and not value.replace(".", "", 1).isdigit():
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        value = parsed.timestamp()
    result = _number(value)
    if result <= 0 or result != int(result):
        raise ValueError("invalid_timestamp")
    return int(result)


def _context(context):
    if not isinstance(context, dict):
        raise ValueError("invalid_context")
    result = {}
    for key in CONTEXT_KEYS:
        value = context.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > 200:
            raise ValueError("invalid_context")
        result[key] = value.strip()
    # Preserve exact cohort spelling; do not merge provider or source identifiers.
    if normalize_timeframe(result["timeframe"]) != result["timeframe"]:
        raise ValueError("context_timeframe_not_canonical")
    return result


def _feature_vector(features):
    if not isinstance(features, dict) or set(features) != set(FEATURE_NAMES):
        raise ValueError("feature_schema_mismatch")
    result = np.asarray([_number(features[name]) for name in FEATURE_NAMES], dtype=float)
    if np.max(np.abs(result)) > MAX_FEATURE_ABS:
        raise ValueError("feature_out_of_bounds")
    if features["side_sign"] not in (-1, 1):
        raise ValueError("invalid_side_feature")
    if min(features["stop_atr"], features["risk_pct"], features["tp1_r"]) <= 0:
        raise ValueError("invalid_geometry_features")
    if not features["tp1_r"] <= features["tp2_r"] <= features["tp3_r"]:
        raise ValueError("invalid_geometry_features")
    if features["cost_r"] < 0:
        raise ValueError("invalid_cost_feature")
    return result


def _ema(values, span):
    result = float(values[0])
    alpha = 2. / (span + 1)
    for value in values[1:]:
        result += alpha * (float(value) - result)
    return result


def candidate_features(candidate, candles, timeframe):
    """Build an ordered schema from closed, decision-time data only.

    A signal_time/decision_time, when supplied, is the candle-close cutoff. Future
    bars in the supplied list are ignored. Without it the caller must supply an
    already closed prefix. Explicit estimated round-trip costs are required.
    """
    frame = normalize_timeframe(timeframe)
    seconds = TIMEFRAME_SECONDS[frame]
    if not isinstance(candidate, dict) or not isinstance(candles, (list, tuple)):
        raise ValueError("invalid_candidate_or_history")
    if candidate.get("timeframe") is not None and normalize_timeframe(candidate["timeframe"]) != frame:
        raise ValueError("candidate_timeframe_mismatch")
    cutoff_value = candidate.get("decision_time", candidate.get("signal_time"))
    cutoff = _timestamp(cutoff_value) if cutoff_value is not None else None
    rows = []
    previous_time = 0
    for raw in candles:
        stamp = _timestamp(raw["time"])
        if cutoff is not None and stamp + seconds > cutoff:
            continue
        if stamp <= previous_time:
            raise ValueError("history_not_strictly_chronological")
        prices = [_number(raw[name]) for name in ("open", "high", "low", "close")]
        opening, high, low, close = prices
        if min(prices) <= 0 or not low <= min(opening, close) <= max(opening, close) <= high:
            raise ValueError("invalid_candle_geometry")
        volume = _number(raw.get("volume") or 0)
        if volume < 0:
            raise ValueError("invalid_volume")
        rows.append((stamp, opening, high, low, close, volume))
        previous_time = stamp
    if len(rows) < 26:
        raise ValueError("insufficient_closed_history")
    rows = rows[-200:]
    values = np.asarray(rows, dtype=float)
    closes = values[:, 4]
    last = closes[-1]
    side = candidate.get("side")
    if side not in ("LONG", "SHORT"):
        raise ValueError("invalid_candidate_side")
    sign = 1. if side == "LONG" else -1.
    entry, stop, tp1, tp2, tp3 = [_number(candidate[k]) for k in ("entry", "stop", "tp1", "tp2", "tp3")]
    if min(entry, stop, tp1, tp2, tp3) <= 0:
        raise ValueError("invalid_candidate_geometry")
    geometry = stop < entry < tp1 <= tp2 <= tp3 if sign > 0 else stop > entry > tp1 >= tp2 >= tp3
    if not geometry:
        raise ValueError("invalid_candidate_geometry")
    diagnostics = candidate.get("entry_diagnostics") or {}
    cost_value = candidate.get("round_trip_cost_bps", diagnostics.get("cost_bps"))
    if cost_value is None:
        raise ValueError("missing_round_trip_cost")
    cost = _number(cost_value)
    if not 0 <= cost <= 600:
        raise ValueError("invalid_round_trip_cost")
    true_ranges = np.maximum(values[1:, 2] - values[1:, 3],
        np.maximum(abs(values[1:, 2] - closes[:-1]), abs(values[1:, 3] - closes[:-1])))
    atr = float(np.mean(true_ranges[-14:]))
    if atr <= 0:
        raise ValueError("zero_atr_history")
    risk = abs(entry - stop)
    changes = np.diff(closes[-15:])
    gain, loss = float(np.maximum(changes, 0).mean()), float(np.maximum(-changes, 0).mean())
    rsi = gain / (gain + loss) if gain + loss else .5
    candle_range = float(values[-1, 2] - values[-1, 3])
    denominator = candle_range if candle_range else 1.
    path = float(np.abs(np.diff(closes[-21:])).sum())
    volumes = values[-20:, 5]
    checks = candidate.get("checks") or {}
    hold = _number(candidate.get("max_hold_bars", max(10, min(1200, round(72000 / seconds)))))
    if not 0 < hold <= 1200:
        raise ValueError("invalid_max_hold_bars")
    hour = ((rows[-1][0] + seconds) % 86400) / 86400 * 2 * math.pi
    result = {
        "side_sign": sign,
        **{f"return_{k}": float(math.log(last / closes[-k-1])) for k in (1, 3, 6, 12)},
        "realized_vol_20": float(np.std(np.diff(np.log(closes[-21:])))),
        "atr_pct": atr / last, "trend_efficiency_20": abs(last - closes[-21]) / path if path else 0.,
        "ema_9_gap": _ema(closes, 9) / last - 1., "ema_21_gap": _ema(closes, 21) / last - 1.,
        "ema_50_gap": _ema(closes, 50) / last - 1., "rsi_14": rsi,
        "volume_relative_20": float(volumes[-1] / volumes.mean()) if volumes.mean() else 0.,
        "body_fraction": float((last - values[-1, 1]) / denominator),
        "upper_wick_fraction": float((values[-1, 2] - max(last, values[-1, 1])) / denominator),
        "lower_wick_fraction": float((min(last, values[-1, 1]) - values[-1, 3]) / denominator),
        "stop_atr": risk / atr, "risk_pct": risk / entry,
        "tp1_r": sign * (tp1 - entry) / risk, "tp2_r": sign * (tp2 - entry) / risk,
        "tp3_r": sign * (tp3 - entry) / risk, "cost_r": entry * cost / 10000 / risk,
        "technical_score": _number(candidate.get("technical_score", candidate.get("condition_score", candidate.get("score", 0)))) / 100.,
        "htf_aligned": float(bool(checks.get("higher_timeframes"))),
        "structure_confirmed": float(bool(checks.get("structure"))),
        "trend_confirmed": float(bool(checks.get("trend"))),
        "entry_early": float(candidate.get("entry_mode") == "EARLY"),
        "entry_continuation": float(candidate.get("entry_mode") == "CONTINUATION"),
        "regime_range": float(candidate.get("regime") == "RANGE"),
        "max_hold_days": hold * seconds / 86400., "hour_sin": math.sin(hour), "hour_cos": math.cos(hour),
    }
    _feature_vector(result)
    return {name: float(result[name]) for name in FEATURE_NAMES}


def _sigmoid(values):
    return 1. / (1. + np.exp(-np.clip(values, -35., 35.)))


def _log_loss(labels, probabilities):
    probabilities = np.clip(probabilities, 1e-9, 1 - 1e-9)
    return float(np.mean(-labels * np.log(probabilities) - (1 - labels) * np.log(1 - probabilities)))


def _fit_logistic(design, labels, penalty):
    weights = np.zeros(design.shape[1], dtype=float)
    regularizer = np.full(design.shape[1], penalty, dtype=float)
    regularizer[0] = 0.
    lipschitz = .25 * float(np.linalg.norm(design, 2) ** 2) / len(labels) + penalty
    step = 1. / max(lipschitz, 1e-8)
    for _ in range(600):
        gradient = design.T @ (_sigmoid(design @ weights) - labels) / len(labels) + regularizer * weights
        weights -= step * gradient
        if float(np.max(np.abs(gradient))) < 1e-8:
            break
    return weights


def _fit_return(design, returns, penalty):
    regularizer = np.eye(design.shape[1]) * penalty
    regularizer[0, 0] = 0.
    return np.linalg.solve(design.T @ design + regularizer, design.T @ returns)


def _partition(rows, boundary):
    retained = [row for row in rows if boundary is None or row["label_end_time"] < boundary]
    return retained, {
        "rows": len(retained), "start_decision_time": rows[0]["decision_time"] if rows else None,
        "end_decision_time": rows[-1]["decision_time"] if rows else None,
        "label_end_max": max((r["label_end_time"] for r in retained), default=None),
        "purged_label_overlap": len(rows) - len(retained),
    }


def _independent(rows):
    selected, occupied_until = [], 0
    for index, row in enumerate(rows):
        if row["decision_time"] >= occupied_until:
            selected.append(index)
            occupied_until = row["label_end_time"]
    return np.asarray(selected, dtype=int)


def _lower_bound(returns):
    """Five chronological block means; conservative Student-t lower bound.

    This is an uncertainty estimate, not proof of independence or a guarantee.
    """
    if len(returns) < 10:
        return None, 0
    means = np.asarray([float(np.mean(block)) for block in np.array_split(returns, 5)])
    bound = float(means.mean() - 2.776 * means.std(ddof=1) / math.sqrt(5))
    return bound, int(np.sum(means > 0))


def _trade_metrics(returns):
    returns = np.asarray(returns, dtype=float)
    if not len(returns):
        return {"samples": 0, "wins": 0, "losses": 0, "win_rate": None,
            "expectancy_r": None, "net_r": 0., "expectancy_lower_95_r": None,
            "positive_blocks": 0, "profit_factor": None, "max_drawdown_r": 0.}
    equity = np.cumsum(returns)
    peaks = np.maximum.accumulate(np.r_[0., equity])[1:]
    negative = float(-returns[returns < 0].sum())
    positive = float(returns[returns > 0].sum())
    lower, blocks = _lower_bound(returns)
    return {"samples": len(returns), "wins": int(np.sum(returns > 1e-9)),
        "losses": int(np.sum(returns < -1e-9)), "win_rate": float(np.mean(returns > 1e-9)),
        "expectancy_r": float(returns.mean()), "net_r": float(returns.sum()),
        "expectancy_lower_95_r": lower, "positive_blocks": blocks,
        "profit_factor": positive / negative if negative > 1e-12 else None,
        "max_drawdown_r": float(np.max(peaks - equity)),
        "has_loss": bool(negative > 1e-12), "all_nonnegative": bool(np.all(returns >= 0)),
    }


def _approval_failures(evidence):
    partitions, audit = evidence["partitions"], evidence["audit"]
    admitted = audit["admitted"]
    failures = []
    for name in ("train", "development", "calibration"):
        if partitions[name]["rows"] < CONSTRAINTS["minimum_" + name]:
            failures.append("insufficient_" + name)
        if min(evidence["class_counts"][name]) < CONSTRAINTS["minimum_class_samples"]:
            failures.append("insufficient_" + name + "_classes")
    if audit["independent_samples"] < CONSTRAINTS["minimum_audit_independent"]:
        failures.append("insufficient_independent_audit")
    if admitted["samples"] < CONSTRAINTS["minimum_admitted_independent"]:
        failures.append("insufficient_admitted_audit")
    if admitted["expectancy_lower_95_r"] is None or admitted["expectancy_lower_95_r"] <= 0:
        failures.append("net_expectancy_not_supported")
    if admitted["positive_blocks"] < CONSTRAINTS["minimum_positive_blocks"]:
        failures.append("unstable_chronological_blocks")
    if admitted["max_drawdown_r"] > CONSTRAINTS["maximum_drawdown_r"]:
        failures.append("drawdown_limit_failed")
    pf = admitted["profit_factor"]
    if (pf is not None and pf < CONSTRAINTS["minimum_profit_factor"]) or (pf is None and not admitted.get("all_nonnegative", False)):
        failures.append("profit_factor_not_supported")
    if audit["incremental_expectancy_lower_95_r"] is None or audit["incremental_expectancy_lower_95_r"] <= 0:
        failures.append("technical_baseline_improvement_unproven")
    if audit["log_loss"] is None or not audit["log_loss"] < evidence["baselines"]["constant_profit_probability"]["log_loss"]:
        failures.append("probability_baseline_improvement_unproven")
    if audit["label_exclusion_fraction"] > CONSTRAINTS["maximum_audit_exclusion_fraction"]:
        failures.append("audit_label_coverage_insufficient")
    return failures


def _seal(artifact):
    artifact = dict(artifact)
    artifact.pop("artifact_digest", None)
    # Also rejects NaN and ensures every public result survives strict JSON.
    payload = json.dumps(artifact, sort_keys=True, separators=(",", ":"), allow_nan=False)
    artifact["artifact_digest"] = hashlib.sha256(payload.encode()).hexdigest()
    return artifact


def _bounded_metric(value, low, high, *, optional=False):
    if value is None and optional:
        return
    number = _number(value)
    if not low <= number <= high:
        raise ValueError("artifact_metric_out_of_bounds")


def _validate_trade_metrics(metrics, maximum_samples):
    samples = metrics["samples"]
    if type(samples) is not int or not 0 <= samples <= maximum_samples:
        raise ValueError("invalid_metric_samples")
    for name in ("wins", "losses", "positive_blocks"):
        value = metrics[name]
        maximum = 5 if name == "positive_blocks" else samples
        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError("invalid_metric_count")
    if metrics["wins"] + metrics["losses"] > samples:
        raise ValueError("inconsistent_metric_counts")
    _bounded_metric(metrics["win_rate"], 0, 1, optional=not samples)
    if samples and not math.isclose(metrics["win_rate"], metrics["wins"] / samples, abs_tol=1e-10):
        raise ValueError("inconsistent_metric_win_rate")
    _bounded_metric(metrics["expectancy_r"], -MAX_NET_R_ABS, MAX_NET_R_ABS, optional=not samples)
    _bounded_metric(metrics["net_r"], -samples * MAX_NET_R_ABS, samples * MAX_NET_R_ABS)
    _bounded_metric(metrics["expectancy_lower_95_r"], -500., 500., optional=True)
    _bounded_metric(metrics["max_drawdown_r"], 0, samples * MAX_NET_R_ABS)
    _bounded_metric(metrics["profit_factor"], 0, 1e20, optional=True)
    if samples and not math.isclose(metrics["net_r"], metrics["expectancy_r"] * samples, abs_tol=1e-7):
        raise ValueError("inconsistent_metric_expectancy")


def _validate_evidence(evidence, evaluation_end):
    partitions = evidence["partitions"]
    for current, following in (("train", "development"), ("development", "calibration"), ("calibration", "audit")):
        if _timestamp(partitions[current]["label_end_max"]) >= _timestamp(partitions[following]["start_decision_time"]):
            raise ValueError("artifact_partition_label_overlap")
    if _timestamp(partitions["audit"]["label_end_max"]) != evaluation_end:
        raise ValueError("inconsistent_evaluation_time")
    for name, partition in partitions.items():
        rows, candidates = partition["rows"], partition["candidate_rows"]
        if type(rows) is not int or type(candidates) is not int or not 0 <= rows <= candidates <= 100000:
            raise ValueError("invalid_partition_count")
        counts = evidence["class_counts"][name]
        if len(counts) != 2 or any(type(n) is not int or n < 0 for n in counts) or sum(counts) != rows:
            raise ValueError("invalid_partition_class_count")
    audit = evidence["audit"]
    eligible, independent = audit["eligible_samples"], audit["independent_samples"]
    if type(eligible) is not int or type(independent) is not int or not 0 < independent <= eligible == partitions["audit"]["rows"]:
        raise ValueError("invalid_audit_samples")
    excluded = audit["excluded_candidate_samples"]
    if type(excluded) is not int or excluded < 0 or eligible + excluded != partitions["audit"]["candidate_rows"]:
        raise ValueError("invalid_audit_coverage")
    _bounded_metric(audit["label_exclusion_fraction"], 0, 1)
    if not math.isclose(audit["label_exclusion_fraction"], excluded / (eligible + excluded), abs_tol=1e-10):
        raise ValueError("invalid_audit_coverage")
    _validate_trade_metrics(audit["admitted"], independent)
    _validate_trade_metrics(evidence["baselines"]["technical_always_enter"], independent)
    if evidence["baselines"]["technical_always_enter"]["samples"] != independent:
        raise ValueError("inconsistent_baseline_samples")
    for name in ("log_loss", "brier", "expected_return_mae_r", "admission_coverage",
                 "incremental_expectancy_r", "incremental_expectancy_lower_95_r", "opportunity_net_r"):
        limits = (0., 21.) if name == "log_loss" else (0., 1.) if name in ("brier", "admission_coverage") else (0., 120.) if name == "expected_return_mae_r" else (-independent * MAX_NET_R_ABS, independent * MAX_NET_R_ABS) if name == "opportunity_net_r" else (-500., 500.)
        _bounded_metric(audit[name], *limits, optional=name == "incremental_expectancy_lower_95_r")
    _bounded_metric(evidence["baselines"]["constant_profit_probability"]["log_loss"], 0, 21.)
    approval = evidence["approval"]
    if type(approval["passed"]) is not bool or not isinstance(approval["failures"], list) or any(not isinstance(reason, str) for reason in approval["failures"]):
        raise ValueError("invalid_artifact_approval")


def train_trade_model(records, *, context):
    """Train on mature, eligible, costed outcomes in exactly one context.

    The 50/20/12/18 chronological boundaries are declared before outcome-based
    selection. Purging uses actual label end times at every boundary. Every fit
    uses train only; penalty selection uses development; temperature uses
    calibration only. Audit predictions use the frozen fitted coefficients.
    """
    cohort = _context(context)
    as_of = _timestamp(context.get("as_of", int(time.time())))
    evidence = {"exclusions": {}, "partitions": {}, "constraints": dict(CONSTRAINTS),
        "baseline_scope": "technical_common_candidate_pool; direction_ml_comparison_requires_separate_causal_replay",
        "net_r_definition": "terminal_partial_exit_gross_R_minus_explicit_round_trip_cost_R",
        "uncertainty_method": "five_chronological_blocks_student_t_2.776_not_guaranteed",
        "guaranteed": False}
    artifact = {"schema_version": SCHEMA_VERSION, "model_version": MODEL_VERSION,
        "context": cohort, "feature_names": list(FEATURE_NAMES), "admission": dict(ADMISSION),
        "trained_as_of": as_of, "evaluation_end_time": None, "expires_at": as_of,
        "available": False, "approved": False, "reason": "insufficient_mature_outcomes", "evidence": evidence}
    valid, excluded, common_pool, ids = [], Counter(), [], set()
    if not isinstance(records, (list, tuple)) or len(records) > 100000:
        raise ValueError("invalid_or_oversized_records")
    # Add separately sealed path research; the profit model's admission policy
    # and approval tests below are unchanged. Missing legacy path labels abstain.
    from target_path_model import train_path_models
    artifact['target_path_artifact'] = train_path_models(records, context={**cohort,'as_of':as_of})
    for raw in records:
        try:
            if _context(raw.get("context")) != cohort:
                excluded["context_mismatch"] += 1
                continue
            decision = _timestamp(raw.get("decision_time"))
            if decision >= as_of:
                raise ValueError("decision_not_known")
            identifier = raw.get("id")
            if isinstance(identifier, bool) or not isinstance(identifier, (str, int)) or not str(identifier):
                raise ValueError("missing_record_id")
            identifier = str(identifier)
            if identifier in ids:
                raise ValueError("duplicate_record_id")
            ids.add(identifier)
            # Split positions depend on decisions known at collection time,
            # never on whether their future outcomes are usable or profitable.
            try:
                occupied_end = _timestamp(raw.get("label_end_time"))
                if occupied_end <= decision:
                    raise ValueError("invalid_label_end")
            except (ValueError, TypeError, OverflowError):
                seconds = TIMEFRAME_SECONDS[cohort["timeframe"]]
                # Unknown/incomplete plans cannot make neighbouring outcomes
                # look independent. Reserve their declared maximum hold + expiry.
                features_for_hold = raw.get("features") or {}
                try:
                    hold_days = _number(features_for_hold.get("max_hold_days"))
                    if not 0 < hold_days <= 1200 * seconds / 86400:
                        raise ValueError("invalid_hold_feature")
                    hold_seconds = int(math.ceil(hold_days * 86400))
                except (ValueError, TypeError, AttributeError, OverflowError):
                    hold_seconds = max(10, min(1200, round(72000 / seconds))) * seconds
                occupied_end = decision + hold_seconds + 3 * seconds
            common_pool.append({"id": identifier, "decision_time": decision, "label_end_time": occupied_end})
            if raw.get("eligible") is not True or raw.get("exclusion_reason"):
                raise ValueError(str(raw.get("exclusion_reason") or "ineligible_outcome")[:100])
            label_end = _timestamp(raw.get("label_end_time"))
            if label_end <= decision:
                raise ValueError("invalid_label_end")
            if label_end > as_of:
                raise ValueError("label_not_mature")
            features = _feature_vector(raw.get("features"))
            net_r = _number(raw.get("net_r"))
            if abs(net_r) > MAX_NET_R_ABS:
                raise ValueError("net_r_out_of_bounds")
            valid.append({"id": identifier, "decision_time": decision, "label_end_time": label_end,
                "features": features, "net_r": net_r})
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
            reason = str(exc)[:100] or "invalid_record"
            excluded[reason] += 1
    valid.sort(key=lambda row: (row["decision_time"], row["id"]))
    common_pool.sort(key=lambda row: (row["decision_time"], row["id"]))
    evidence.update(input_records=len(records), same_context_candidates=len(common_pool),
        eligible_mature_records=len(valid), exclusions=dict(sorted(excluded.items())))
    n = len(common_pool)
    if n < 140:
        return _seal(artifact)
    points = (0, int(n * .50), int(n * .70), int(n * .82), n)
    partitioned = {}
    valid_by_id = {row["id"]: row for row in valid}
    for index, name in enumerate(("train", "development", "calibration", "audit")):
        candidate_rows = common_pool[points[index]:points[index+1]]
        original = [valid_by_id[row["id"]] for row in candidate_rows if row["id"] in valid_by_id]
        boundary = common_pool[points[index+1]]["decision_time"] if index < 3 else None
        partitioned[name], evidence["partitions"][name] = _partition(original, boundary)
        evidence["partitions"][name].update(candidate_rows=len(candidate_rows),
            start_decision_time=candidate_rows[0]["decision_time"],
            end_decision_time=candidate_rows[-1]["decision_time"])
    if any(len(partitioned[name]) < 10 for name in partitioned):
        artifact["reason"] = "insufficient_after_label_end_purge"
        return _seal(artifact)
    evidence["class_counts"] = {name: [sum(row["net_r"] <= 1e-9 for row in group), sum(row["net_r"] > 1e-9 for row in group)]
        for name, group in partitioned.items()}
    train_features = np.asarray([row["features"] for row in partitioned["train"]])
    mean, scale = train_features.mean(axis=0), train_features.std(axis=0)
    scale = np.where(scale >= 1e-8, scale, 1.)
    design = {name: np.column_stack((np.ones(len(group)), np.clip((np.asarray([row["features"] for row in group]) - mean) / scale, -12., 12.)))
        for name, group in partitioned.items()}
    returns = {name: np.asarray([row["net_r"] for row in group], dtype=float) for name, group in partitioned.items()}
    labels = {name: (target > 1e-9).astype(float) for name, target in returns.items()}
    candidates = []
    for classifier_penalty, return_penalty in PENALTIES:
        profit_weights = _fit_logistic(design["train"], labels["train"], classifier_penalty)
        return_weights = _fit_return(design["train"], returns["train"], return_penalty)
        log_loss = _log_loss(labels["development"], _sigmoid(design["development"] @ profit_weights))
        mae = float(np.mean(abs(design["development"] @ return_weights - returns["development"])))
        candidates.append({"classifier_penalty": classifier_penalty, "return_penalty": return_penalty,
            "development_log_loss": log_loss, "development_mae_r": mae, "development_objective": log_loss + .05 * mae,
            "profit_weights": profit_weights, "return_weights": return_weights})
    champion = min(candidates, key=lambda item: (item["development_objective"], item["classifier_penalty"]))
    logits = design["calibration"] @ champion["profit_weights"]
    calibration_board = [{"temperature": temperature, "log_loss": _log_loss(labels["calibration"], _sigmoid(logits / temperature))}
        for temperature in TEMPERATURES]
    temperature = min(calibration_board, key=lambda item: (item["log_loss"], item["temperature"]))["temperature"]
    probabilities = _sigmoid(design["audit"] @ champion["profit_weights"] / temperature)
    expected = np.clip(design["audit"] @ champion["return_weights"], -20., 20.)
    admitted = (probabilities >= ADMISSION["probability_min"]) & (expected >= ADMISSION["expected_net_r_min"])
    audit_candidates = common_pool[points[3]:points[4]]
    independent_candidates = _independent(audit_candidates)
    independent_ids = {audit_candidates[index]["id"] for index in independent_candidates}
    independent = np.asarray([index for index, row in enumerate(partitioned["audit"]) if row["id"] in independent_ids], dtype=int)
    if not len(independent):
        artifact["reason"] = "no_independent_eligible_audit"
        return _seal(artifact)
    audit_returns = returns["audit"][independent]
    audit_labels, audit_probabilities = labels["audit"][independent], probabilities[independent]
    selected = admitted[independent]
    model_opportunity_returns = np.where(selected, audit_returns, 0.)
    deltas = model_opportunity_returns - audit_returns
    incremental_lower, _ = _lower_bound(deltas)
    base_rate = float(np.clip(labels["train"].mean(), 1e-9, 1 - 1e-9))
    audit_total = evidence["partitions"]["audit"]["candidate_rows"]
    excluded_audit = audit_total - len(partitioned["audit"])
    evidence["baselines"] = {"technical_always_enter": _trade_metrics(audit_returns),
        "constant_profit_probability": {"probability": base_rate, "log_loss": _log_loss(audit_labels, np.full(len(independent), base_rate)),
            "brier": float(np.mean((base_rate - audit_labels) ** 2))},
        "current_direction_ml": {"status": "not_evaluated_in_trainer", "reason": "requires_causal_replay_at_same_decision_times"}}
    evidence["audit"] = {"eligible_samples": len(partitioned["audit"]), "independent_samples": len(independent),
        "independent_candidate_samples": len(independent_candidates),
        "excluded_candidate_samples": excluded_audit, "label_exclusion_fraction": excluded_audit / audit_total,
        "admitted": _trade_metrics(audit_returns[selected]), "opportunity_net_r": float(model_opportunity_returns.sum()),
        "admission_coverage": float(selected.mean()), "incremental_expectancy_r": float(deltas.mean()),
        "incremental_expectancy_lower_95_r": incremental_lower,
        "log_loss": _log_loss(audit_labels, audit_probabilities),
        "brier": float(np.mean((audit_probabilities - audit_labels) ** 2)),
        "expected_return_mae_r": float(np.mean(abs(expected[independent] - audit_returns)))}
    independent_set = set(independent.tolist())
    evidence["audit_predictions"] = [{"id": row["id"], "decision_time": row["decision_time"], "label_end_time": row["label_end_time"],
        "probability_profit": float(probabilities[index]), "expected_net_r": float(expected[index]),
        "admitted": bool(admitted[index]), "independent": index in independent_set, "net_r": row["net_r"]}
        for index, row in enumerate(partitioned["audit"])]
    evidence["selection"] = {"classifier_penalty": champion["classifier_penalty"], "return_penalty": champion["return_penalty"],
        "development_candidates": [{key: value for key, value in item.items() if not key.endswith("weights")} for item in candidates],
        "temperature": temperature, "calibration_candidates": calibration_board,
        "status": "development_selection_calibration_temperature_untouched_audit"}
    failures = _approval_failures(evidence)
    evaluation_end = max(row["label_end_time"] for row in partitioned["audit"])
    if as_of - evaluation_end > MAX_AGE_SECONDS:
        failures.append("stale_evaluation_data")
    evidence["approval"] = {"passed": not failures, "failures": failures,
        "scope": "research_evidence_requires_explicit_promotion; not_order_execution_permission"}
    profit_weights, return_weights = champion["profit_weights"], champion["return_weights"]
    artifact.update(available=True, approved=not failures, reason="validated_research_artifact" if not failures else failures[0],
        evaluation_end_time=evaluation_end, expires_at=min(as_of, evaluation_end) + MAX_AGE_SECONDS,
        preprocessing={"mean": mean.tolist(), "scale": scale.tolist(), "standardized_clip": 12.},
        profit_model={"coefficients": profit_weights[1:].tolist(), "intercept": float(profit_weights[0]), "temperature": temperature},
        return_model={"coefficients": return_weights[1:].tolist(), "intercept": float(return_weights[0]), "output_clip": 20.})
    return _seal(artifact)


def _unavailable(reason, evidence=None):
    return {"available": False, "approved": False, "probability_profit": None, "expected_net_r": None,
        "model_version": MODEL_VERSION, "evidence": evidence or {}, "reason": reason}


def _score_profit_candidate(artifact, features, *, context):
    """Fail closed on incompatible, malformed, future-evaluated or stale models."""
    try:
        cohort = _context(context)
        as_of = _timestamp(context.get("as_of", int(time.time())))
        if not isinstance(artifact, dict) or type(artifact.get("schema_version")) is not int or artifact.get("schema_version") != SCHEMA_VERSION or artifact.get("model_version") != MODEL_VERSION:
            return _unavailable("artifact_schema_mismatch")
        if artifact.get("artifact_digest") != _seal(artifact)["artifact_digest"]:
            return _unavailable("artifact_integrity_mismatch")
        if artifact.get("context") != cohort:
            return _unavailable("context_mismatch")
        if artifact.get("feature_names") != list(FEATURE_NAMES) or artifact.get("admission") != ADMISSION:
            return _unavailable("artifact_schema_mismatch")
        if artifact.get("available") is not True:
            return _unavailable(artifact.get("reason", "model_unavailable"), artifact.get("evidence"))
        evaluation_end = _timestamp(artifact["evaluation_end_time"])
        trained_as_of = _timestamp(artifact["trained_as_of"])
        expires_at = _timestamp(artifact["expires_at"])
        if trained_as_of < evaluation_end:
            return _unavailable("artifact_labels_not_mature_at_training")
        if as_of < max(evaluation_end, trained_as_of):
            return _unavailable("evaluation_not_known_at_decision_time")
        if as_of > expires_at or expires_at > min(evaluation_end, trained_as_of) + MAX_AGE_SECONDS:
            return _unavailable("artifact_stale")
        evidence = artifact["evidence"]
        if evidence.get("constraints") != CONSTRAINTS:
            return _unavailable("artifact_constraint_mismatch")
        _validate_evidence(evidence, evaluation_end)
        failures = _approval_failures(evidence)
        if type(artifact["approved"]) is not bool or artifact["approved"] != evidence["approval"]["passed"] or (artifact["approved"] and (failures or evidence["approval"]["failures"])):
            return _unavailable("artifact_approval_inconsistent")
        vector = _feature_vector(features)
        preprocess, profit, returns = artifact["preprocessing"], artifact["profit_model"], artifact["return_model"]
        mean = np.asarray([_number(value) for value in preprocess["mean"]])
        scale = np.asarray([_number(value) for value in preprocess["scale"]])
        weights = np.asarray([_number(value) for value in profit["coefficients"]])
        return_weights = np.asarray([_number(value) for value in returns["coefficients"]])
        if any(array.shape != (len(FEATURE_NAMES),) for array in (mean, scale, weights, return_weights)):
            return _unavailable("artifact_parameter_shape_mismatch")
        if min(scale) < 1e-8 or max(abs(mean)) > MAX_FEATURE_ABS or max(scale) > MAX_FEATURE_ABS or max(abs(weights)) > 1000 or max(abs(return_weights)) > 1000:
            return _unavailable("artifact_parameters_out_of_bounds")
        intercept, return_intercept, temperature = _number(profit["intercept"]), _number(returns["intercept"]), _number(profit["temperature"])
        if temperature not in TEMPERATURES or abs(intercept) > 1000 or abs(return_intercept) > MAX_NET_R_ABS or preprocess.get("standardized_clip") != 12. or returns.get("output_clip") != 20.:
            return _unavailable("artifact_parameters_out_of_bounds")
        standardized = np.clip((vector - mean) / scale, -12., 12.)
        probability = float(_sigmoid((intercept + standardized @ weights) / temperature))
        expected = float(np.clip(return_intercept + standardized @ return_weights, -20., 20.))
        admissible = probability >= ADMISSION["probability_min"] and expected >= ADMISSION["expected_net_r_min"]
        approved = bool(artifact["approved"] and admissible)
        reason = "validated_candidate" if approved else "candidate_below_admission_threshold" if artifact["approved"] else "model_evidence_unproven"
        compact_evidence = {"audit": evidence["audit"], "baselines": evidence["baselines"],
            "approval": evidence["approval"], "admission": dict(ADMISSION), "guaranteed": False,
            "evaluation_end_time": evaluation_end, "artifact_digest": artifact["artifact_digest"]}
        return {"available": True, "approved": approved, "probability_profit": probability,
            "expected_net_r": expected, "model_version": MODEL_VERSION, "evidence": compact_evidence, "reason": reason}
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return _unavailable("invalid_artifact_or_features")


def score_trade_candidate(artifact, features, *, context):
    """Preserve profit admission and append independently validated path research."""
    result=_score_profit_candidate(artifact,features,context=context)
    from target_path_model import score_path_models
    unavailable={'available':False,'approved':False,'entry_authority':False,
                 'automatic_promotion':False,'reason':'target_path_model_unavailable','targets':[]}
    try:
        if not isinstance(artifact,dict) or artifact.get('artifact_digest')!=_seal(artifact)['artifact_digest']:
            result['target_path']=dict(unavailable,reason='outer_artifact_integrity_mismatch')
        else:
            result['target_path']=score_path_models(artifact.get('target_path_artifact'),features,context=context)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        result['target_path']=dict(unavailable,reason='invalid_target_path_artifact')
    return result
