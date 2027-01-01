# Quant Trading Intelligence - Moving Averages

from enum import Enum
from typing import Optional
import numpy as np
import pandas as pd


class MovingAverageType(Enum):
    """Type of moving average."""
    SMA = "sma"
    EMA = "ema"


def calculate_sma(
    series: pd.Series,
    window: int
) -> pd.Series:
    """Calculate Simple Moving Average.

    Uses pandas rolling window with minimum_periods=1 to handle
    insufficient observations gracefully.

    Parameters
    ----------
    series : pd.Series
        Price series (must be numeric, no NaN handling by this function).
    window : int
        Number of periods for the moving average.

    Returns
    -------
    pd.Series
        SMA values indexed to match input. Will contain NaN for
        positions where window observations are not available
        (when min_periods > available data, but with min_periods=1
        this will start after the first observation).

    Notes
    -----
    - A rolling window of size W uses the current and W-1 previous
      observations.
    - No future data is used.
    - min_periods=1 ensures we get a value as soon as 1 observation
      is available (SMA starts immediately but is unreliable until
      window periods have passed).
    """
    if window < 1:
        raise ValueError(f"SMA window must be >= 1, got {window}")

    if series.empty:
        return pd.Series(index=series.index, dtype=float)

    result = series.rolling(window=window, min_periods=1).mean()
    return result


def calculate_ema(
    series: pd.Series,
    window: int
) -> pd.Series:
    """Calculate Exponential Moving Average using Wilder's smoothing.

    Uses pandas ewm with adjust=False for Wilder's original method,
    which applies recursive weighting rather than direct exponential
    weighting.

    Parameters
    ----------
    series : pd.Series
        Price series (must be numeric).
    window : int
        Number of periods for the EMA.

    Returns
    -------
    pd.Series
        EMA values indexed to match input.

    Notes
    -----
    - alpha = 1 / window for Wilder's method with ewm adjust=False
    - The first EMA value is set to the first observation (pandas default).
    - No future data is used.
    - With adjust=False, the weighting is: EMA_t = alpha * price_t
      + (1 - alpha) * EMA_{t-1}, which is Wilder's original method.
    """
    if window < 1:
        raise ValueError(f"EMA window must be >= 1, got {window}")

    if series.empty:
        return pd.Series(index=series.index, dtype=float)

    # Wilder's smoothing: alpha = 1 / window
    # ewm adjust=False gives Wilder's original recursive method
    alpha = 1.0 / window
    result = series.ewm(alpha=alpha, adjust=False).mean()
    return result


def calculate_sma_features(
    prices: pd.Series,
    windows: List[int]
) -> dict:
    """Calculate multiple SMA features.

    Parameters
    ----------
    prices : pd.Series
        Price series.
    windows : List[int]
        List of SMA windows (e.g., [10, 20, 50, 100, 200]).

    Returns
    -------
    dict
        Dictionary mapping feature names to pd.Series values.
        Keys are like "SMA_10", "SMA_20", etc.
    """
    features = {}
    for window in windows:
        feature_name = f"SMA_{window}"
        features[feature_name] = calculate_sma(prices, window)
    return features


def calculate_ema_features(
    prices: pd.Series,
    windows: List[int]
) -> dict:
    """Calculate multiple EMA features.

    Parameters
    ----------
    prices : pd.Series
        Price series.
    windows : List[int]
        List of EMA windows (e.g., [9, 12, 20, 26, 50]).

    Returns
    -------
    dict
        Dictionary mapping feature names to pd.Series values.
        Keys are like "EMA_9", "EMA_12", etc.
    """
    features = {}
    for window in windows:
        feature_name = f"EMA_{window}"
        features[feature_name] = calculate_ema(prices, window)
    return features


def sma_crossover(
    fast_series: pd.Series,
    slow_series: pd.Series,
    fast_window: int,
    slow_window: int
) -> pd.Series:
    """Calculate SMA crossover signal.

    Returns 1 when fast SMA crosses above slow SMA,
    -1 when fast SMA crosses below slow SMA,
    0 otherwise.

    A crossover occurs when the fast SMA transitions from
    below to above (or above to below) the slow SMA.

    Parameters
    ----------
    fast_series : pd.Series
        Fast SMA values.
    slow_series : pd.Series
        Slow SMA values.
    fast_window : int
        Fast SMA window.
    slow_window : int
        Slow SMA window.

    Returns
    -------
    pd.Series
        Crossover signals indexed to match input.
        Values: 1 (bullish crossover), -1 (bearish crossover), 0 (no crossover or NaN).
    """
    fast_sma = calculate_sma(fast_series, fast_window)
    slow_sma = calculate_sma(slow_series, slow_window)

    # Align both to same index
    aligned = pd.DataFrame({
        'fast': fast_sma,
        'slow': slow_sma
    }).dropna()

    if aligned.empty:
        return pd.Series(index=fast_series.index, dtype=int)

    # Calculate crossover
    # fast crosses above slow: fast goes from <= slow to > slow
    # fast crosses below slow: fast goes from >= slow to < slow
    crossover = pd.Series(0, index=aligned.index)

    # Bullish: fast was <= slow, now > slow
    bullish_mask = (aligned['fast'].shift(1) <= aligned['slow'].shift(1)) & (aligned['fast'] > aligned['slow'])
    # Bearish: fast was >= slow, now < slow
    bearish_mask = (aligned['fast'].shift(1) >= aligned['slow'].shift(1)) & (aligned['fast'] < aligned['slow'])

    crossover.loc[bullish_mask] = 1
    crossover.loc[bearish_mask] = -1

    # Reindex back to original series index
    result = pd.Series(index=fast_series.index, dtype=float)
    result.loc[aligned.index] = crossover
    return result