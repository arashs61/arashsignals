"""Machine-learning confirmation engine for Arash AI v12.

The module is deliberately isolated from order execution.  It consumes only
closed OHLCV candles, trains on past observations, validates with expanding
time-series folds and returns an advisory probability distribution.  The
deterministic signal engine remains responsible for price geometry and risk.
"""

from __future__ import annotations

import os
import hashlib
import threading
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from model_selection import chronological_selection, model_probabilities, temper
from direction_features import direction_features, FEATURE_NAMES as DIRECTION_FEATURE_NAMES

try:  # XGBoost is installed in the production Docker image.
    from xgboost import XGBClassifier

    XGBOOST_AVAILABLE = True
except ImportError:  # A real gradient-boosting fallback keeps local tests usable.
    from sklearn.ensemble import HistGradientBoostingClassifier

    XGBOOST_AVAILABLE = False


from decision_policy import MODEL_VERSION, runtime_versions
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe
CLASS_SHORT, CLASS_WAIT, CLASS_LONG = 0, 1, 2
CLASS_TO_SIGNAL = {CLASS_SHORT: "SHORT", CLASS_WAIT: "WAIT", CLASS_LONG: "LONG"}
SIGNAL_TO_CLASS = {value: key for key, value in CLASS_TO_SIGNAL.items()}
FEATURE_NAMES = (
    "return_1", "return_3", "return_6", "ema_9_gap", "ema_21_gap",
    "ema_50_gap", "ema_9_slope", "rsi_14", "atr_pct", "adx_14",
    "volume_z_20", "body_pct", "upper_wick_pct", "lower_wick_pct",
    "realized_vol_20", "trend_efficiency_20", "hour_sin", "hour_cos",
) + DIRECTION_FEATURE_NAMES
PREDICTOR_REVISION = 'direction_v36_prior_restored_temporal_calibration'


@dataclass(frozen=True)
class ModelConfig:
    horizon: int
    round_trip_cost_bps: float
    min_confidence: float
    max_train_rows: int
    timeframe_seconds: int | None = None


_MODEL_CACHE: dict[tuple, dict] = {}
_MODEL_LOCK = threading.RLock()
MODEL_RESULT_STORE = None
_MODEL_TRAIN_LOCKS = [threading.Lock() for _ in range(64)]


def dependency_status() -> dict:
    return {
        "available": True,
        "primary_model": "xgboost" if XGBOOST_AVAILABLE else "hist_gradient_boosting",
        "ensemble_model": "logistic_regression",
        "regime_model": "gaussian_mixture",
        "model_version": MODEL_VERSION,
    }


def _config(timeframe: str, round_trip_cost_bps=None) -> ModelConfig:
    frame = normalize_timeframe(timeframe)
    seconds = TIMEFRAME_SECONDS[frame]
    horizon = 5 if seconds <= 300 else 3 if seconds <= 3600 else 2
    cost = float(os.getenv("ARASH_AI_COST_BPS", "10") if round_trip_cost_bps is None else round_trip_cost_bps)
    if not np.isfinite(cost) or cost < 0:
        raise ValueError('invalid_round_trip_cost')
    return ModelConfig(
        horizon=horizon,
        round_trip_cost_bps=cost,
        min_confidence=min(0.80, max(0.35, float(os.getenv("ARASH_AI_MIN_CONFIDENCE", "0.46")))),
        max_train_rows=max(350, min(5000, int(os.getenv("ARASH_AI_MAX_TRAIN_ROWS", "5000")))),
        timeframe_seconds=seconds,
    )


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    relative = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + relative)).mask(loss.eq(0) & gain.gt(0), 100.0).fillna(50.0)


def _atr_and_adx(frame: pd.DataFrame, period: int = 14) -> tuple[pd.Series, pd.Series]:
    high, low, close = frame["high"], frame["low"], frame["close"]
    previous_close = close.shift(1)
    true_range = pd.concat(
        [(high - low), (high - previous_close).abs(), (low - previous_close).abs()], axis=1
    ).max(axis=1)
    atr = true_range.ewm(alpha=1 / period, adjust=False).mean()
    up = high.diff()
    down = -low.diff()
    plus_dm = up.where((up > down) & (up > 0), 0.0)
    minus_dm = down.where((down > up) & (down > 0), 0.0)
    plus_di = 100 * plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr.replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr.replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / period, adjust=False).mean().fillna(0.0)
    return atr.fillna(0.0), adx


def _feature_frame(candles: list[dict], config: ModelConfig) -> pd.DataFrame:
    frame = pd.DataFrame(candles, columns=["time", "open", "high", "low", "close", "volume"])
    for column in ("time", "open", "high", "low", "close", "volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.replace([np.inf, -np.inf], np.nan)
    timestamps_valid = (frame["time"].notna() & frame["time"].ge(0)
                        & frame["time"].eq(np.floor(frame["time"]))
                        & frame["time"].le(np.iinfo(np.int64).max // 1_000_000_000))
    prices_valid = (frame[["open", "high", "low", "close"]].gt(0).all(axis=1)
                    & frame["low"].le(frame[["open", "close"]].min(axis=1))
                    & frame["high"].ge(frame[["open", "close"]].max(axis=1))
                    & frame["volume"].ge(0) & frame.notna().all(axis=1))
    input_last_time = frame.loc[timestamps_valid, "time"].max() if timestamps_valid.any() else None
    latest_input = frame.loc[frame["time"].eq(input_last_time)].tail(1)
    input_latest_valid = bool(not latest_input.empty and prices_valid.loc[latest_input.index].iloc[-1])
    # Preserve the newest raw input identity before rejecting invalid OHLC rows.
    # Otherwise an unusable newest candle could silently fall back to an older one.
    frame = frame.loc[timestamps_valid & prices_valid].sort_values("time", kind="mergesort").drop_duplicates("time", keep="last")
    close = frame["close"]
    log_close = np.log(close.clip(lower=1e-12))
    frame["return_1"] = log_close.diff(1)
    frame["return_3"] = log_close.diff(3)
    frame["return_6"] = log_close.diff(6)
    ema_9 = close.ewm(span=9, adjust=False).mean()
    ema_21 = close.ewm(span=21, adjust=False).mean()
    ema_50 = close.ewm(span=50, adjust=False).mean()
    frame["ema_9_gap"] = ema_9 / close - 1
    frame["ema_21_gap"] = ema_21 / close - 1
    frame["ema_50_gap"] = ema_50 / close - 1
    frame["ema_9_slope"] = ema_9.pct_change(3)
    frame["rsi_14"] = _rsi(close) / 100
    atr, adx = _atr_and_adx(frame)
    frame["atr_pct"] = atr / close
    frame["adx_14"] = adx / 100
    volume_mean = frame["volume"].rolling(20).mean()
    volume_std = frame["volume"].rolling(20).std()
    # Forex feeds can omit volume (represented as zero). A constant-volume
    # window has no volume information; its neutral feature is zero, not NaN.
    # Keep the initial rolling warmup and all missing price checks intact.
    frame["volume_z_20"] = ((frame["volume"] - volume_mean) / volume_std.replace(0,np.nan)).mask(volume_std.eq(0),0.0)
    candle_range = (frame["high"] - frame["low"]).replace(0, np.nan)
    frame["body_pct"] = (frame["close"] - frame["open"]) / candle_range
    frame["upper_wick_pct"] = (frame["high"] - frame[["open", "close"]].max(axis=1)) / candle_range
    frame["lower_wick_pct"] = (frame[["open", "close"]].min(axis=1) - frame["low"]) / candle_range
    frame["realized_vol_20"] = frame["return_1"].rolling(20).std()
    net_move = close.diff(20).abs()
    path_move = close.diff().abs().rolling(20).sum().replace(0, np.nan)
    frame["trend_efficiency_20"] = net_move / path_move
    utc_hour = pd.to_datetime(frame["time"], unit="s", utc=True).dt.hour
    frame["hour_sin"] = np.sin(2 * np.pi * utc_hour / 24)
    frame["hour_cos"] = np.cos(2 * np.pi * utc_hour / 24)
    additions = direction_features(frame, atr)
    for name in DIRECTION_FEATURE_NAMES:
        frame[name] = additions[name]

    future_return = close.shift(-config.horizon) / close - 1
    if config.timeframe_seconds is not None:
        contiguous_target = pd.Series(True, index=frame.index)
        for step in range(1, config.horizon + 1):
            contiguous_target &= (frame["time"].shift(-step)
                                  - frame["time"].shift(-(step - 1))).eq(config.timeframe_seconds)
        # Session closures and missing/invalid bars invalidate only the targets
        # that cross them; the rest of a forex history remains usable.
        future_return = future_return.where(contiguous_target)
    dynamic_threshold = np.maximum(
        config.round_trip_cost_bps / 10000.0,
        frame["atr_pct"].fillna(0.0) * 0.30,
    )
    frame["future_return"] = future_return
    frame["target"] = np.select(
        [future_return < -dynamic_threshold, future_return > dynamic_threshold],
        [CLASS_SHORT, CLASS_LONG],
        default=CLASS_WAIT,
    ).astype(int)
    result = frame.replace([np.inf, -np.inf], np.nan)
    result.attrs.update(input_last_time=input_last_time,
                        input_timestamps_valid=bool(timestamps_valid.all()),
                        input_latest_valid=input_latest_valid)
    return result


def _sample_weights(labels: np.ndarray) -> np.ndarray:
    values, counts = np.unique(labels, return_counts=True)
    weights = {int(value): len(labels) / (len(values) * count) for value, count in zip(values, counts)}
    return np.array([weights[int(label)] for label in labels], dtype=float)


def _primary_model(seed: int, compact: bool = False):
    if XGBOOST_AVAILABLE:
        return XGBClassifier(
            objective="multi:softprob", num_class=3,
            n_estimators=90 if compact else 180,
            max_depth=3, learning_rate=0.05 if compact else 0.035,
            min_child_weight=5, subsample=0.82, colsample_bytree=0.82,
            reg_alpha=0.10, reg_lambda=1.25, gamma=0.02,
            tree_method="hist", eval_metric="mlogloss", n_jobs=1,
            random_state=seed,
        )
    return HistGradientBoostingClassifier(
        learning_rate=0.06 if compact else 0.04,
        max_iter=90 if compact else 170,
        max_leaf_nodes=15, min_samples_leaf=18,
        l2_regularization=1.2, random_state=seed,
    )


def _probability_matrix(model, features: np.ndarray) -> np.ndarray:
    raw = model.predict_proba(features)
    result = np.zeros((len(features), 3), dtype=float)
    for index, label in enumerate(model.classes_):
        result[:, int(label)] = raw[:, index]
    return result


def _fit_pair(features: np.ndarray, labels: np.ndarray, seed: int, compact: bool = False):
    primary = _primary_model(seed, compact=compact)
    logistic = make_pipeline(StandardScaler(), LogisticRegression(
        max_iter=700, C=0.55, class_weight="balanced", solver="lbfgs", random_state=seed
    ))
    weights = _sample_weights(labels)
    primary.fit(features, labels, sample_weight=weights)
    logistic.fit(features, labels)
    return primary, logistic


def _ensemble_probability(primary, logistic, features: np.ndarray) -> np.ndarray:
    return _probability_matrix(primary, features) * 0.72 + _probability_matrix(logistic, features) * 0.28


def _walk_forward(features: np.ndarray, labels: np.ndarray, returns: np.ndarray, config: ModelConfig) -> dict:
    return chronological_selection(features,labels,returns,config,_fit_pair,_probability_matrix)


def _detect_regime(feature_frame: pd.DataFrame) -> tuple[str, float]:
    columns = ["atr_pct", "realized_vol_20", "adx_14", "trend_efficiency_20"]
    sample = feature_frame[columns].dropna().tail(500)
    if len(sample) < 120:
        latest = feature_frame.iloc[-1]
        if float(latest.get("adx_14", 0)) >= 0.22 and float(latest.get("trend_efficiency_20", 0)) >= 0.25:
            return "TREND", 0.55
        return "RANGE", 0.55
    scaled = StandardScaler().fit_transform(sample)
    mixture = GaussianMixture(n_components=3, covariance_type="full", reg_covar=1e-5, random_state=42)
    clusters = mixture.fit_predict(scaled)
    probabilities = mixture.predict_proba(scaled[-1:])[0]
    summary = sample.assign(cluster=clusters).groupby("cluster").mean()
    volatile_cluster = int((summary["atr_pct"] + summary["realized_vol_20"]).idxmax())
    trend_rank = (summary["adx_14"] + summary["trend_efficiency_20"]).sort_values(ascending=False).index.tolist()
    trend_cluster = next((int(item) for item in trend_rank if int(item) != volatile_cluster), int(trend_rank[0]))
    latest_cluster = int(clusters[-1])
    label = "VOLATILE" if latest_cluster == volatile_cluster else "TREND" if latest_cluster == trend_cluster else "RANGE"
    return label, round(float(probabilities[latest_cluster]), 4)


def _top_features(primary, latest_features: np.ndarray, training_features: np.ndarray) -> list[dict]:
    if hasattr(primary, "feature_importances_"):
        importance = np.asarray(primary.feature_importances_, dtype=float)
    else:
        spread = np.nanstd(training_features, axis=0)
        centered = np.abs(latest_features - np.nanmean(training_features, axis=0))
        importance = centered / np.where(spread > 1e-12, spread, 1.0)
    if not np.isfinite(importance).all() or float(importance.sum()) <= 0:
        importance = np.ones(len(FEATURE_NAMES), dtype=float)
    importance = importance / importance.sum()
    ranking = np.argsort(importance)[::-1][:6]
    return [{"name": FEATURE_NAMES[index], "importance": round(float(importance[index]), 4)} for index in ranking]


def prediction_target(row, config) -> dict:
    """Expose the existing label definition for later calibration, without refitting."""
    return {'schema':'direction_return_v1','horizon_bars':config.horizon,
            'threshold_return':max(config.round_trip_cost_bps/10000.0,float(row['atr_pct'])*0.30),
            'reference_time':int(row['time']),'reference_close':float(row['close']),
            'classes':['SHORT','WAIT','LONG'],
            'threshold_rule':'max_round_trip_cost_and_0.30_atr_pct'}


def analyze_market_ai(candles: list[dict], timeframe: str, symbol: str, *, round_trip_cost_bps=None) -> dict:
    """Train/evaluate the ensemble and predict the next closed-bar direction."""
    started = time.perf_counter()
    config = _config(timeframe, round_trip_cost_bps)
    try:
        frame = _feature_frame(candles[-config.max_train_rows :], config)
        usable_features = frame[list(FEATURE_NAMES)].notna().all(axis=1)
        training_mask = usable_features & frame["future_return"].notna()
        training = frame.loc[training_mask].copy()
        latest = frame.loc[usable_features].tail(1)
        if not frame.attrs.get("input_timestamps_valid", False):
            return {**dependency_status(), "available": False, "approved": False,
                    "signal": "WAIT", "reason": "invalid_candle_timestamp",
                    "training_samples": int(len(training)), "received_candles": len(candles)}
        if (not frame.attrs.get("input_latest_valid", False)
                or (not latest.empty and latest.iloc[-1]["time"] != frame.attrs.get("input_last_time"))):
            return {**dependency_status(), "available": False, "approved": False,
                    "signal": "WAIT", "reason": "latest_features_unavailable",
                    "training_samples": int(len(training)), "received_candles": len(candles)}
        if (len(training) < 260 or latest.empty
                or set(training["target"].unique()) != {CLASS_SHORT, CLASS_WAIT, CLASS_LONG}):
            return {
                **dependency_status(), "available": False,
                "reason": "not_enough_training_data" if len(training)<260 or latest.empty else "not_enough_target_classes",
                "minimum_training_samples":260, "received_candles":len(candles),
                "target_classes":len(set(training["target"].unique())),
                "training_samples": int(len(training)), "signal": "WAIT", "approved": False,
            }
        target_contract=prediction_target(latest.iloc[-1],config)
        key = (
            MODEL_VERSION, PREDICTOR_REVISION, tuple(runtime_versions().items()), dependency_status()["primary_model"],config.min_confidence,
            str(symbol).upper(), str(timeframe).upper(), int(frame.iloc[-1]["time"]), len(training),
            config.horizon, config.round_trip_cost_bps,
            hashlib.sha256(pd.util.hash_pandas_object(
                frame[["time", "open", "high", "low", "close", "volume"]], index=False
            ).values.tobytes()).hexdigest(),
        )
        # Expensive fitting is serialised only for this cache key. Other markets
        # remain independent; the worker queue separately bounds total CPU use.
        with _MODEL_TRAIN_LOCKS[hash(key) % len(_MODEL_TRAIN_LOCKS)]:
            with _MODEL_LOCK:
                cached = _MODEL_CACHE.get(key)
            disk_key = hashlib.sha256(repr(key).encode()).hexdigest()
            if not cached and MODEL_RESULT_STORE:
                cached = MODEL_RESULT_STORE().get(disk_key)
            if cached:
                return {**cached, "prediction_target":target_contract, "cache_hit": True, "latency_ms": round((time.perf_counter() - started) * 1000)}

            features = training[list(FEATURE_NAMES)].to_numpy(dtype=float)
            labels = training["target"].to_numpy(dtype=int)
            future_returns = training["future_return"].to_numpy(dtype=float)
            validation = _walk_forward(features, labels, future_returns, config)
            primary, logistic = _fit_pair(features, labels, 4242, compact=True)
            latest_features = latest[list(FEATURE_NAMES)].to_numpy(dtype=float)
            selection=validation['selection']
            probabilities=temper(model_probabilities(primary,logistic,latest_features,_probability_matrix,
                training_labels=labels)[selection['model']],selection['temperature'])[0]
            predicted_class = int(np.argmax(probabilities))
            raw_confidence = float(probabilities[predicted_class])
            regime, regime_confidence = _detect_regime(frame.loc[usable_features])

            enough_validation = validation["folds"] >= 3 and validation["directional_predictions"] >= 30
            validation_pass = (
                enough_validation
                and validation["balanced_accuracy"] >= 0.34
                and validation["net_expectancy_bps"] > 0
                and validation["positive_folds"] >= 2
                and validation.get("quality_target",{}).get("supported") is True
                and validation.get("forecast_skill",{}).get("supported") is True
            )
            probability_edge = abs(float(probabilities[CLASS_LONG]) - float(probabilities[CLASS_SHORT]))
            signal = CLASS_TO_SIGNAL[predicted_class]
            confidence_pass = raw_confidence >= config.min_confidence and probability_edge >= 0.075
            regime_pass = not (regime == "RANGE" and raw_confidence < config.min_confidence + 0.06)
            approved = signal in {"LONG", "SHORT"} and confidence_pass and validation_pass and regime_pass
            result = {
                **dependency_status(),
                "available": True,
                "approved": bool(approved),
                "signal": signal,
                "confidence": round(raw_confidence, 4),
                "probability_short": round(float(probabilities[CLASS_SHORT]), 4),
                "probability_wait": round(float(probabilities[CLASS_WAIT]), 4),
                "probability_long": round(float(probabilities[CLASS_LONG]), 4),
                "probability_edge": round(probability_edge, 4),
                "min_confidence": config.min_confidence,
                "regime": regime,
                "regime_confidence": regime_confidence,
                "prediction_horizon_bars": config.horizon,
                "prediction_target":target_contract,
                "round_trip_cost_bps": config.round_trip_cost_bps,
                "training_samples": int(len(training)),
                "received_candles":len(candles),
                "model_input_candles":len(frame),
                "maximum_training_candles":config.max_train_rows,
                "predictor_revision":PREDICTOR_REVISION,
                "feature_count":len(FEATURE_NAMES),
                "validation": validation,
                "forecast_skill_supported": validation.get("forecast_skill",{}).get("supported") is True,
                "selected_model":selection["model"], "calibration_temperature":selection["temperature"],
                "intelligence_effect":"required_aligned_prediction_held_out_quality_and_causal_reference_gate",
                "gates": {
                    "confidence": bool(confidence_pass),
                    "validation": bool(validation_pass),
                    "regime": bool(regime_pass),
                },
                "top_features": _top_features(primary, latest_features[0], features),
                "last_candle_time": int(frame.iloc[-1]["time"]),
                "trained_at": int(time.time()),
                "cache_hit": False,
                "latency_ms": round((time.perf_counter() - started) * 1000),
            }
            with _MODEL_LOCK:
                if len(_MODEL_CACHE) > 80:
                    _MODEL_CACHE.pop(next(iter(_MODEL_CACHE)), None)
                _MODEL_CACHE[key] = result
            if MODEL_RESULT_STORE:
                MODEL_RESULT_STORE().put(disk_key,result)
            return dict(result)
    except Exception as exc:  # The deterministic risk engine must remain available.
        return {
            **dependency_status(), "available": False, "approved": False, "signal": "WAIT",
            "reason": f"{type(exc).__name__}: {str(exc)[:160]}",
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }


def clear_model_cache() -> None:
    with _MODEL_LOCK:
        _MODEL_CACHE.clear()
