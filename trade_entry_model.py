"""Fixed side-normalized trade-outcome model, never a direction-confidence boost.

The label, chronological partitions, maturity purges, costs and admission tests
come unchanged from ``trade_outcome_model``. Only the decision-time feature
representation changes. Historical comparison remains exploratory; fitting a
wrapper does not authorize promotion or order execution.
"""
from __future__ import annotations

import copy

import trade_outcome_model as base

SCHEMA_VERSION = 1
MODEL_VERSION = "trade_entry_side_normalized_v1"
SIGNED_FEATURES = ("return_1", "return_3", "return_6", "return_12",
                   "ema_9_gap", "ema_21_gap", "ema_50_gap")
FEATURE_TRANSFORM = {
    "revision": "fixed_side_normalization_v1",
    "signed_features": list(SIGNED_FEATURES),
    "rsi_14": "0.5 + side_sign * (raw_rsi_14 - 0.5)",
    "short_wicks": "swap_upper_lower",
    "other_features": "unchanged",
    "fitted_parameters": False,
}
MIRRORED_FIELDS = ("context", "feature_names", "admission", "trained_as_of",
                   "evaluation_end_time", "expires_at", "available", "approved",
                   "reason", "evidence")


def normalize_entry_features(raw_features):
    """Validate the complete raw schema and return a separate transformed copy."""
    base._feature_vector(raw_features)
    result = {name: base._number(raw_features[name]) for name in base.FEATURE_NAMES}
    sign = result["side_sign"]
    for name in SIGNED_FEATURES:
        result[name] *= sign
    result["rsi_14"] = .5 + sign * (result["rsi_14"] - .5)
    if sign < 0:
        result["upper_wick_fraction"], result["lower_wick_fraction"] = (
            result["lower_wick_fraction"], result["upper_wick_fraction"])
    # The base trainer/scorer receives its exact schema, with no missing-value
    # substitution and no change to geometry, estimated costs or holding time.
    base._feature_vector(result)
    return result


def _training_records(records):
    if not isinstance(records, (list, tuple)) or len(records) > 100000:
        raise ValueError("invalid_or_oversized_records")
    result = copy.deepcopy(records)
    for row in result:
        if not isinstance(row, dict):
            continue
        try:
            row["features"] = normalize_entry_features(row.get("features"))
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            # Retain the invalid raw feature object. The unchanged base trainer
            # records its exclusion and reserves candidate occupancy as before.
            pass
    return result


def train_trade_entry_model(records, *, context):
    """Train the single predeclared representation using the base protocol."""
    inner = base.train_trade_model(_training_records(records), context=context)
    wrapper = {"schema_version": SCHEMA_VERSION, "model_version": MODEL_VERSION,
               "base_model_version": base.MODEL_VERSION,
               "feature_transform": copy.deepcopy(FEATURE_TRANSFORM),
               "base_artifact": inner,
               "automatic_promotion": False, "order_execution_authority": False}
    wrapper.update({key: copy.deepcopy(inner[key]) for key in MIRRORED_FIELDS})
    return base._seal(wrapper)


def _unavailable(reason):
    return {"available": False, "approved": False, "probability_profit": None,
            "expected_net_r": None, "model_version": MODEL_VERSION,
            "evidence": {}, "reason": reason}


def score_trade_entry_candidate(artifact, raw_features, *, context):
    """Validate both sealed layers before applying the fixed transform once."""
    try:
        if (not isinstance(artifact, dict)
                or type(artifact.get("schema_version")) is not int
                or artifact.get("schema_version") != SCHEMA_VERSION
                or artifact.get("model_version") != MODEL_VERSION
                or artifact.get("base_model_version") != base.MODEL_VERSION):
            return _unavailable("entry_artifact_schema_mismatch")
        if artifact.get("artifact_digest") != base._seal(artifact)["artifact_digest"]:
            return _unavailable("entry_artifact_integrity_mismatch")
        if (artifact.get("feature_transform") != FEATURE_TRANSFORM
                or artifact.get("automatic_promotion") is not False
                or artifact.get("order_execution_authority") is not False):
            return _unavailable("entry_artifact_transform_mismatch")
        cohort = base._context(context)
        if artifact.get("context") != cohort:
            return _unavailable("context_mismatch")
        inner = artifact.get("base_artifact")
        if (not isinstance(inner, dict)
                or inner.get("artifact_digest") != base._seal(inner)["artifact_digest"]):
            return _unavailable("entry_inner_integrity_mismatch")
        if (type(inner.get("schema_version")) is not int
                or inner.get("schema_version") != base.SCHEMA_VERSION
                or inner.get("model_version") != base.MODEL_VERSION
                or any(type(artifact.get(key)) is not type(inner.get(key))
                       or artifact.get(key) != inner.get(key) for key in MIRRORED_FIELDS)):
            return _unavailable("entry_artifact_metadata_mismatch")
        # Base checks retain all evidence consistency, time, expiry, parameter,
        # context and fixed-admission requirements even for resealed artifacts.
        result = base.score_trade_candidate(inner,
            normalize_entry_features(raw_features), context=context)
        result = copy.deepcopy(result)
        result["model_version"] = MODEL_VERSION
        result["feature_transform"] = FEATURE_TRANSFORM["revision"]
        if result.get("available"):
            result["evidence"]["base_artifact_digest"] = inner["artifact_digest"]
            result["evidence"]["artifact_digest"] = artifact["artifact_digest"]
        return result
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return _unavailable("invalid_entry_artifact_or_features")


def score_any_trade_candidate(artifact, features, *, context):
    """Explicit dispatch; an unknown model never falls back to legacy scoring."""
    if isinstance(artifact,dict) and artifact.get('model_version')==MODEL_VERSION:
        return score_trade_entry_candidate(artifact,features,context=context)
    if isinstance(artifact,dict) and artifact.get('model_version')==base.MODEL_VERSION:
        return base.score_trade_candidate(artifact,features,context=context)
    return _unavailable('artifact_schema_mismatch')


def compare_trade_entry_models(records, *, context):
    """Report the two fixed models on identical historical candidate identities.

    This convenience comparison cannot select or promote a model. A historical
    audit inspected in previous research is not new independent evidence.
    """
    legacy = base.train_trade_model(records, context=context)
    entry = train_trade_entry_model(records, context=context)
    report = {"context": base._context(context), "mode": "research",
              "historical_evidence": "exploratory_requires_new_independent_forward",
              "automatic_winner_selected": False, "automatic_promotion": False,
              "same_frozen_labels_costs_and_admission": True,
              "legacy": legacy, "entry": entry}
    if legacy.get("available") and entry.get("available"):
        left, right = legacy["evidence"], entry["evidence"]
        keys = ("id", "decision_time", "label_end_time", "independent", "net_r")
        if (left["partitions"] != right["partitions"]
                or [{key: row[key] for key in keys} for row in left["audit_predictions"]]
                   != [{key: row[key] for key in keys} for row in right["audit_predictions"]]):
            raise ValueError("entry_comparison_candidate_identity_mismatch")
        report["paired"] = {
            "independent_audit_samples": left["audit"]["independent_samples"],
            "log_loss_delta_entry_minus_legacy": right["audit"]["log_loss"] - left["audit"]["log_loss"],
            "brier_delta_entry_minus_legacy": right["audit"]["brier"] - left["audit"]["brier"],
            "opportunity_net_r_delta": right["audit"]["opportunity_net_r"] - left["audit"]["opportunity_net_r"],
        }
    return report
