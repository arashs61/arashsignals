"""Causal posterior restoration, temporal calibration and an untouched audit.

The audit measures forecast direction after estimated costs, not TP/SL win rate.
Balanced training changes the prior seen by a learner; undo it using only the
labels supplied to that fit. Choose temperature on early OOF predictions, choose
the model on later purged OOF predictions, then audit once. No audit outcome
selects a family, temperature, threshold or class prior.
"""
import math

import numpy as np
from sklearn.metrics import accuracy_score, balanced_accuracy_score, log_loss
from sklearn.model_selection import TimeSeriesSplit

TARGET = .80
MIN_AUDIT_DIRECTIONS = 50
PROBABILITY_EDGE = .075
SELECTION_REVISION = "temporal_prior_restored_v36"
TEMPERATURES = (1., 1.5, 2.)
MODEL_FAMILIES = ("boosting", "logistic", "ensemble")
MIN_DEVELOPMENT_PARTITION = 20


def wilson(wins, total, z=1.96):
    if total <= 0:
        return (0.0, 1.0)
    p = wins / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return max(0., center - half), min(1., center + half)


def _probabilities(values):
    """Reject invalid model output instead of manufacturing confidence."""
    probabilities = np.asarray(values, dtype=float)
    if (probabilities.ndim != 2 or probabilities.shape[1] != 3
            or not np.isfinite(probabilities).all() or (probabilities < 0).any()
            or (probabilities.sum(axis=1) <= 0).any()):
        raise ValueError("invalid_three_class_probabilities")
    return probabilities / probabilities.sum(axis=1, keepdims=True)


def temper(probabilities, temperature):
    if not np.isfinite(temperature) or temperature <= 0:
        raise ValueError("invalid_calibration_temperature")
    probabilities = _probabilities(probabilities)
    logits = np.log(np.clip(probabilities, 1e-9, 1)) / temperature
    logits -= logits.max(axis=1, keepdims=True)
    result = np.exp(logits)
    return result / result.sum(axis=1, keepdims=True)


def restore_training_prior(probabilities, training_labels):
    """Undo inverse-frequency balanced weights using this fit's labels only.

    Both production learners use w(class)=n/(k*count(class)). Their weighted
    posterior is proportional to w(class)*P(class|x). Multiplying by empirical
    training frequency reverses that fixed change of prior. This does not assert
    that the learner is otherwise well calibrated.
    """
    probabilities = _probabilities(probabilities)
    labels = np.asarray(training_labels)
    if labels.ndim != 1 or not len(labels) or not np.isin(labels, [0, 1, 2]).all():
        raise ValueError("invalid_training_prior_labels")
    counts = np.bincount(labels.astype(int), minlength=3).astype(float)
    restored = probabilities * (counts / counts.sum())
    if (restored.sum(axis=1) <= 0).any():
        raise ValueError("unsupported_training_prior")
    return restored / restored.sum(axis=1, keepdims=True)


def model_probabilities(primary, logistic, x, probability_matrix, *, training_labels=None):
    a = _probabilities(probability_matrix(primary, x))
    b = _probabilities(probability_matrix(logistic, x))
    if training_labels is not None:
        a = restore_training_prior(a, training_labels)
        b = restore_training_prior(b, training_labels)
    return {"boosting": a, "logistic": b, "ensemble": a * .72 + b * .28}


def training_prior_probabilities(labels, samples):
    """A causal, smoothed reference using supplied training labels only."""
    counts = np.bincount(np.asarray(labels, dtype=int), minlength=3).astype(float)
    prior = (counts + 1.0) / (counts.sum() + 3.0)
    return np.tile(prior, (samples, 1))


def select_candidate(predictions, labels, *, calibration_predictions=None,
                     calibration_labels=None):
    """Fit temperatures separately from labels used to rank families.

    The no-calibration-arguments form retains the old development-only helper.
    Production always supplies disjoint, purged calibration/selection partitions.
    """
    if calibration_predictions is None:
        choices = []
        for name, probabilities in predictions.items():
            for temperature in TEMPERATURES:
                loss = float(log_loss(labels, temper(probabilities, temperature), labels=[0, 1, 2]))
                choices.append({"model": name, "temperature": temperature,
                                "development_log_loss": loss})
    else:
        if calibration_labels is None:
            raise ValueError("missing_calibration_labels")
        choices = []
        for name, probabilities in predictions.items():
            calibration_choices = [
                (float(log_loss(calibration_labels,
                                temper(calibration_predictions[name], temperature),
                                labels=[0, 1, 2])), temperature)
                for temperature in TEMPERATURES
            ]
            calibration_loss, temperature = min(calibration_choices)
            loss = float(log_loss(labels, temper(probabilities, temperature), labels=[0, 1, 2]))
            choices.append({"model": name, "temperature": temperature,
                            "calibration_log_loss": calibration_loss,
                            "development_log_loss": loss})
    selected = min(choices, key=lambda item: (
        item["development_log_loss"], item["model"], item["temperature"]))
    return selected, choices


def _audit_diagnostics(prediction, confidence, edge, labels, independent, config):
    direction = independent & (prediction != 1)
    confident = direction & (confidence >= config.min_confidence)
    eligible = confident & (edge >= PROBABILITY_EDGE)
    confusion = np.zeros((3, 3), dtype=int)
    independent_confusion = np.zeros((3, 3), dtype=int)
    for actual, predicted, scheduled in zip(labels, prediction, independent):
        confusion[int(actual), int(predicted)] += 1
        if scheduled:
            independent_confusion[int(actual), int(predicted)] += 1
    class_metrics = []
    for label, name in enumerate(("SHORT", "WAIT", "LONG")):
        actual_count = int((labels == label).sum())
        predicted_count = int((prediction == label).sum())
        correct = int(confusion[label, label])
        class_metrics.append({
            "class": name, "actual": actual_count, "predicted": predicted_count,
            "correct": correct,
            "precision": correct / predicted_count if predicted_count else None,
            "recall": correct / actual_count if actual_count else None,
        })
    return {
        "revision": SELECTION_REVISION,
        "classes": ["SHORT", "WAIT", "LONG"],
        "confusion_matrix": confusion.tolist(),
        "independent_confusion_matrix": independent_confusion.tolist(),
        "class_metrics": class_metrics,
        # Mutually exclusive exclusions explain the effective sample count.
        # These diagnostics never feed threshold or model selection.
        "attrition": {
            "audit_rows": int(len(labels)),
            "not_on_independent_schedule": int((~independent).sum()),
            "independent_rows": int(independent.sum()),
            "excluded_wait": int((independent & (prediction == 1)).sum()),
            "excluded_low_confidence": int((direction & ~confident).sum()),
            "excluded_low_edge": int((confident & ~eligible).sum()),
            "eligible_directional_predictions": int(eligible.sum()),
        },
        "requirements": {
            "minimum_confidence": float(config.min_confidence),
            "minimum_probability_edge": PROBABILITY_EDGE,
            "nonoverlap_stride": int(config.horizon),
            "minimum_directional_samples": MIN_AUDIT_DIRECTIONS,
            "minimum_lower_95": TARGET,
            "minimum_wins_at_minimum_samples": next(
                wins for wins in range(MIN_AUDIT_DIRECTIONS + 1)
                if wilson(wins, MIN_AUDIT_DIRECTIONS)[0] >= TARGET),
            "positive_net_expectancy_required": True,
            "cumulative_forward_counter": False,
        },
    }


def audit_metrics(probabilities, labels, returns, config, *, offset=0):
    probabilities = _probabilities(probabilities)
    labels = np.asarray(labels, dtype=int)
    returns = np.asarray(returns, dtype=float)
    if (not len(labels) or len(probabilities) != len(labels) or len(returns) != len(labels)
            or not np.isin(labels, [0, 1, 2]).all() or not np.isfinite(returns).all()
            or config.horizon <= 0):
        raise ValueError("invalid_audit_data")
    prediction = np.argmax(probabilities, axis=1)
    confidence = np.max(probabilities, axis=1)
    edge = np.abs(probabilities[:, 2] - probabilities[:, 0])
    # Fix the horizon-spaced evaluation schedule before seeing outcomes.
    independent = (np.arange(len(labels)) % config.horizon) == 0
    eligible = (independent & (prediction != 1) & (confidence >= config.min_confidence)
                & (edge >= PROBABILITY_EDGE))
    n = int(eligible.sum())
    wins = int((prediction[eligible] == labels[eligible]).sum())
    low, high = wilson(wins, n)
    direction = np.where(prediction == 2, 1., np.where(prediction == 0, -1., 0.))
    net = direction[eligible] * returns[eligible] - config.round_trip_cost_bps / 10000
    mean = float(np.mean(net) * 10000) if n else 0.
    blocks = np.array_split(np.arange(len(labels)), 3)
    positive = sum(
        bool(eligible[block].any())
        and float(np.mean((direction[block] * returns[block]
                           - config.round_trip_cost_bps / 10000)[eligible[block]])) > 0
        for block in blocks)
    onehot = np.eye(3)[labels]
    bins = []
    for start, end in ((0, .5), (.5, .6), (.6, .7), (.7, .8), (.8, .9), (.9, 1.00001)):
        mask = (confidence >= start) & (confidence < end)
        if mask.any():
            bins.append({"from": start, "to": min(end, 1), "samples": int(mask.sum()),
                         "mean_probability": float(confidence[mask].mean()),
                         "observed_accuracy": float((prediction[mask] == labels[mask]).mean())})
    failures = []
    if n < MIN_AUDIT_DIRECTIONS:
        failures.append("insufficient_independent_directional_samples")
    if low < TARGET:
        failures.append("directional_lower_bound_below_target")
    if mean <= 0:
        failures.append("nonpositive_net_expectancy")
    return {
        "samples": len(labels), "accuracy": float(accuracy_score(labels, prediction)),
        "balanced_accuracy": float(balanced_accuracy_score(labels, prediction)),
        "directional_hit_rate": wins / n if n else 0., "directional_predictions": n,
        "net_expectancy_bps": mean, "positive_folds": int(positive),
        "log_loss": float(log_loss(labels, probabilities, labels=[0, 1, 2])),
        "brier_multiclass": float(np.mean(np.sum((probabilities - onehot) ** 2, axis=1))),
        "reliability_bins": bins, "audit_start_index": offset,
        "nonoverlap_stride": config.horizon,
        "diagnostics": _audit_diagnostics(prediction, confidence, edge, labels, independent, config),
        "quality_target": {
            "target": TARGET, "minimum_samples": MIN_AUDIT_DIRECTIONS, "samples": n,
            "wins": wins, "observed_rate": wins / n if n else None,
            "lower_95": low, "upper_95": high,
            "supported": bool(n >= MIN_AUDIT_DIRECTIONS and low >= TARGET and mean > 0),
            "failure_reasons": failures,
            "metric": "held_out_direction_after_cost_threshold_not_trade_win_rate",
            "guaranteed": False,
        },
    }


def _insufficient_selection(folds, boundaries, audit_start, development_end):
    return {
        "folds": folds, "samples": 0, "directional_predictions": 0,
        "balanced_accuracy": 0., "net_expectancy_bps": 0., "positive_folds": 0,
        "quality_target": {"target": TARGET, "supported": False, "samples": 0,
                           "minimum_samples": MIN_AUDIT_DIRECTIONS, "guaranteed": False},
        "selection": {"model": "ensemble", "temperature": 1.,
                      "status": "insufficient_development_data", "boundaries": boundaries,
                      "revision": SELECTION_REVISION,
                      "development_end_index": development_end - 1,
                      "audit_start_index": audit_start},
    }


def chronological_selection(features, labels, returns, config, fit_pair, probability_matrix):
    n = len(labels)
    audit_start = max(190, int(n * .65))
    development_end = audit_start - config.horizon
    predictions = {name: [] for name in MODEL_FAMILIES}
    actual, indices, prior_predictions, boundaries = [], [], [], []
    folds = 0
    # Gap prevents training targets from using prices in the next validation fold.
    if development_end <= config.horizon + 3 or audit_start >= n:
        return _insufficient_selection(folds, boundaries, audit_start, development_end)
    for train, test in TimeSeriesSplit(n_splits=3, gap=config.horizon).split(features[:development_end]):
        if len(train) < 60 or set(np.unique(labels[train])) != {0, 1, 2}:
            continue
        a, b = fit_pair(features[train], labels[train], 5200 + folds, compact=True)
        for name, probabilities in model_probabilities(
                a, b, features[test], probability_matrix, training_labels=labels[train]).items():
            predictions[name].extend(probabilities.tolist())
        prior_predictions.extend(training_prior_probabilities(labels[train], len(test)).tolist())
        actual.extend(labels[test].tolist())
        indices.extend(test.tolist())
        folds += 1
        boundaries.append({"train_end": int(train[-1]), "test_start": int(test[0]),
                           "test_end": int(test[-1])})
    if folds < 2 or set(np.unique(labels[:development_end])) != {0, 1, 2}:
        return _insufficient_selection(folds, boundaries, audit_start, development_end)

    actual = np.asarray(actual)
    indices = np.asarray(indices)
    calibration_count = len(actual) // 2
    calibration_end = int(indices[calibration_count - 1]) if calibration_count else -1
    selection_start = int(np.searchsorted(indices, calibration_end + config.horizon + 1))
    if (calibration_count < MIN_DEVELOPMENT_PARTITION
            or len(actual) - selection_start < MIN_DEVELOPMENT_PARTITION):
        return _insufficient_selection(folds, boundaries, audit_start, development_end)
    calibration = {name: np.asarray(values[:calibration_count]) for name, values in predictions.items()}
    selection = {name: np.asarray(values[selection_start:]) for name, values in predictions.items()}
    selected, leaderboard = select_candidate(
        selection, actual[selection_start:], calibration_predictions=calibration,
        calibration_labels=actual[:calibration_count])
    # Earlier labels chose temperature and cannot be reused to claim dev skill.
    development_prior_loss = float(log_loss(
        actual[selection_start:], np.asarray(prior_predictions)[selection_start:], labels=[0, 1, 2]))
    a, b = fit_pair(features[:development_end], labels[:development_end], 5250, compact=True)
    audit = temper(model_probabilities(
        a, b, features[audit_start:], probability_matrix,
        training_labels=labels[:development_end])[selected["model"]], selected["temperature"])
    metrics = audit_metrics(audit, labels[audit_start:], returns[audit_start:], config, offset=audit_start)
    prior = training_prior_probabilities(labels[:development_end], n - audit_start)
    prior_metrics = audit_metrics(prior, labels[audit_start:], returns[audit_start:], config, offset=audit_start)
    # Audit outcomes can veto entry, but never select or refit model/temperature.
    metrics["forecast_skill"] = {
        "reference": "past_training_class_frequency_laplace_1",
        "development_model_log_loss": selected["development_log_loss"],
        "development_reference_log_loss": development_prior_loss,
        "audit_model_log_loss": metrics["log_loss"],
        "audit_reference_log_loss": prior_metrics["log_loss"],
        "audit_reference_accuracy": prior_metrics["accuracy"],
        "audit_reference_balanced_accuracy": prior_metrics["balanced_accuracy"],
        "audit_reference_brier_multiclass": prior_metrics["brier_multiclass"],
        "supported": bool(selected["development_log_loss"] < development_prior_loss - 1e-6
                          and metrics["log_loss"] < prior_metrics["log_loss"] - 1e-6),
        "metric": "probability_log_loss_against_causal_prior_not_trade_profitability",
    }
    metrics.update(folds=folds, selection={
        **selected, "status": "selected_on_development_only", "candidates": leaderboard,
        "revision": SELECTION_REVISION,
        "probability_transform": "inverse_balanced_class_weight_training_frequency",
        "temperature_grid": list(TEMPERATURES),
        "calibration_samples": calibration_count,
        "calibration_start_index": int(indices[0]),
        "calibration_end_index": calibration_end,
        "selection_samples": len(actual) - selection_start,
        "selection_start_index": int(indices[selection_start]),
        "selection_end_index": int(indices[-1]),
        "calibration_selection_purge_gap": config.horizon,
        "development_reference_log_loss": development_prior_loss,
        "development_end_index": development_end - 1,
        "audit_start_index": audit_start, "purge_gap": config.horizon,
        "boundaries": boundaries,
    })
    return metrics
