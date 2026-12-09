"""Versioned decision policy shared by live analysis and chronological replay."""
import hashlib
import json
import os
from functools import lru_cache
from importlib.metadata import version, PackageNotFoundError
from adaptive_engine import DEFAULT_MIN_SAMPLES

from adaptive_engine import adaptive_meta_review, apply_meta_adjustment
from signal_engine import PIVOT_BREAK_IDENTITY
from signal_policy import apply_ml_policy
from stop_policy import STOP_POLICY_VERSION
from timeframes import normalize_timeframe

ENGINE_REVISION = "ready45"
MODEL_VERSION = "v12.32 Causal Direction Ensemble"
ANALYSIS_BARS = 1400
TECHNICAL_WINDOW_BY_TIMEFRAME = {"1": 3000}


def technical_window_bars(timeframe):
    """Retain the configured slow EMA instead of silently shortening it on 1m."""
    return TECHNICAL_WINDOW_BY_TIMEFRAME.get(normalize_timeframe(timeframe), ANALYSIS_BARS)


@lru_cache(maxsize=1)
def runtime_versions():
    dependencies={}
    for package in ('numpy','pandas','scikit-learn','xgboost','xgboost-cpu'):
        try: dependencies[package]=version(package)
        except PackageNotFoundError: dependencies[package]='unavailable'
    return dependencies


def policy_snapshot(cost_bps, daily_limit, *, use_ml=True, use_adaptive=True, mode="strict"):
    policy = {
        "engine_revision": ENGINE_REVISION, "model_version": MODEL_VERSION,
        "round_trip_cost_bps": float(cost_bps), "max_trades_per_day": int(daily_limit),
        "use_ml": bool(use_ml), "use_adaptive": bool(use_adaptive), "ml_gate_mode": mode,
        "ml_min_confidence":min(.80,max(.35,float(os.getenv("ARASH_AI_MIN_CONFIDENCE",".46")))),
        "ml_max_train_rows":max(350,min(5000,int(os.getenv("ARASH_AI_MAX_TRAIN_ROWS","5000")))),
        "adaptive_min_samples":DEFAULT_MIN_SAMPLES, "dependencies":runtime_versions(),
        "technical_window_bars": ANALYSIS_BARS,
        "technical_window_by_timeframe": TECHNICAL_WINDOW_BY_TIMEFRAME,
        "technical_window_revision": "complete_slow_ema_window_v42",
        "ml_window_bars":max(350,min(5000,int(os.getenv("ARASH_AI_MAX_TRAIN_ROWS","5000")))),
        "adaptive_scope": "same_market_confirmed_same_policy_same_source",
        "stop_policy": STOP_POLICY_VERSION,
        "stop_reference_window": "current_pivot_right_plus_two_v1",
        "pivot_break_identity": PIVOT_BREAK_IDENTITY,
        "model_selection":"temporal_prior_restored_v36",
        "direction_features":"causal_signed_atr_channel_volume_v36",
        "direction_history":"exact_closed_source_archive_extension_v36",
        "forecast_reference":"past_training_class_frequency_laplace_1",
        "forecast_skill_required":True,
        "entry_validation":"active_costed_plan_or_legacy_direction_v45",
        "ml_label_timing":"consecutive_timeframe_intervals_only",
        "ml_current_features_required":True,
        "forecast_target":.80,"forecast_min_audit_samples":50,"forecast_min_wilson_lower":.80,
        "live_news_policy":"fresh_feed_and_event_risk_veto_v1",
        "entry_policy": "next_bar_open", "same_bar_policy": "stop_first",
        "partial_exit_weights": [.40, .35, .25], "entry_expiry_bars": 3,
    }
    policy["policy_id"] = hashlib.sha256(json.dumps(policy, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return policy


def finish_decision(technical, ml, outcomes, policy, *, meta_review=None, trade_evidence=None, trade_context=None):
    """Identical ML, score adjustment and adaptive veto in both execution paths."""
    from entry_validation import trade_entry_evidence
    active=bool(isinstance(trade_evidence,dict) and trade_evidence.get('active_model_present'))
    # Annotate with the honest direction forecast in either path. An active
    # trade model has its own target and must never rewrite direction approval.
    result = apply_ml_policy(technical, ml, policy["ml_gate_mode"], enabled=policy["use_ml"])
    if active and result.get('candidate'):
        result.update(ready=technical.get('ready') is True,reason=technical.get('reason',''))
        result['candidate']['round_trip_cost_bps']=policy['round_trip_cost_bps']
        entry=trade_entry_evidence(result['candidate'],trade_evidence,trade_context,policy['round_trip_cost_bps'])
        result['entry_model']=entry
        result['candidate']['ai_payload']={**(result['candidate'].get('ai_payload') or {}),'entry_model':entry}
        if result.get('ready') and entry.get('approved') is not True:
            result.update(ready=False,reason=entry['reason'])
    if result.get("reason") == "ai_validation_gate" and (ml.get("validation") or {}).get("quality_target",{}).get("supported") is False:
        result["reason"]="ai_quality_target_unproven"
    candidate = result.get("candidate")
    if not candidate:
        return result, {}
    review = (meta_review if meta_review is not None else adaptive_meta_review(candidate, outcomes, min_samples=policy["adaptive_min_samples"])) if policy["use_adaptive"] else {
        "active": False, "decision": "DISABLED", "adjustment": 0, "samples": 0,
    }
    candidate = apply_meta_adjustment(candidate, review)
    candidate.update(policy_id=policy["policy_id"], policy_snapshot=policy,
                     round_trip_cost_bps=policy["round_trip_cost_bps"],
                     ai_payload={**ml,**(candidate.get('ai_payload') or {}), "adaptive_meta": review})
    if result.get("ready") and review.get("decision") == "REJECT":
        result.update(ready=False, reason="adaptive_forward_performance_gate")
    candidate["setup_reason"] = result.get("reason", "")
    result["candidate"] = candidate
    return result, review
