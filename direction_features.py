"""Fixed causal feature hypotheses for the direction model.

All values use information available at the current candle close.  The same
transform serves training and inference; it neither reads labels nor fits
normalization on the complete history.  These features are hypotheses to test
on chronological development data, not a claim of predictive profitability.

Momentum and EMA separation are measured in current ATR units to match the
volatility-aware target.  Prior channel levels exclude the current candle so a
breakout remains observable.  Signed efficiency distinguishes upward from
downward persistence, and volume pressure is neutral when a feed has no volume.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


FEATURE_NAMES = (
    "momentum_3_atr",
    "momentum_12_atr",
    "ema_9_21_spread_atr",
    "ema_21_slope_3_atr",
    "prior_channel_20_position",
    "prior_high_20_distance_atr",
    "prior_low_20_distance_atr",
    "signed_efficiency_20",
    "volume_pressure_20",
    "atr_14_50_ratio",
)


def _ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """Retain unknown warmup rows; a known flat denominator is neutral."""
    result = numerator / denominator.where(denominator.gt(0))
    return result.mask(denominator.eq(0), 0.0)


def direction_features(frame: pd.DataFrame, atr: pd.Series) -> pd.DataFrame:
    """Return ten causal, scale-independent features without mutating input.

    ``frame`` contains validated, chronological OHLCV candles and ``atr`` is the
    existing causal ATR14 series aligned to its index.  Missing rolling warmup
    remains missing, preventing incomplete rows from silently becoming training
    examples.  Zero ATR/volume/range carries a neutral value, never an infinity.
    Label, future-return and timestamp columns are deliberately not accessed.
    """
    if not atr.index.equals(frame.index):
        raise ValueError("direction_feature_atr_index_mismatch")
    close, high, low = frame["close"], frame["high"], frame["low"]
    opened, volume = frame["open"], frame["volume"]
    result = pd.DataFrame(index=frame.index)

    result["momentum_3_atr"] = _ratio(close.diff(3), atr)
    result["momentum_12_atr"] = _ratio(close.diff(12), atr)
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()
    result["ema_9_21_spread_atr"] = _ratio(ema9 - ema21, atr)
    result["ema_21_slope_3_atr"] = _ratio(ema21.diff(3), atr)

    prior_high = high.rolling(20, min_periods=20).max().shift(1)
    prior_low = low.rolling(20, min_periods=20).min().shift(1)
    prior_range = prior_high - prior_low
    # Center the channel at zero.  A genuine breakout may exceed [-1, 1].
    position = _ratio(2 * close - prior_high - prior_low, prior_range)
    result["prior_channel_20_position"] = position
    result["prior_high_20_distance_atr"] = _ratio(close - prior_high, atr)
    result["prior_low_20_distance_atr"] = _ratio(close - prior_low, atr)

    path = close.diff().abs().rolling(20, min_periods=20).sum()
    result["signed_efficiency_20"] = _ratio(close.diff(20), path)
    signed_volume = np.sign(close - opened) * volume
    total_volume = volume.rolling(20, min_periods=20).sum()
    result["volume_pressure_20"] = _ratio(
        signed_volume.rolling(20, min_periods=20).sum(), total_volume
    )

    previous_close = close.shift(1)
    true_range = pd.concat(
        [high - low, (high - previous_close).abs(), (low - previous_close).abs()],
        axis=1,
    ).max(axis=1)
    atr50 = true_range.ewm(alpha=1 / 50, adjust=False).mean()
    # Both zero represents no volatility at either horizon, hence neutral zero.
    result["atr_14_50_ratio"] = _ratio(atr - atr50, atr50)
    return result.loc[:, FEATURE_NAMES].replace([np.inf, -np.inf], np.nan)
