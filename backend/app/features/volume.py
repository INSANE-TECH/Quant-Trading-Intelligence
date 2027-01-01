# Quant Trading Intelligence - Volume Indicators

from typing import Optional, List, Union
import numpy as np
import pandas as pd


def calculate_volume_sma(
    volume: pd.Series,
    window: Union[int, List[int]] = None
) -> dict:
    """Calculate Volume Simple Moving Averages.

    Parameters
    ----------
    volume : pd.Series
        Volume series.
    window : int or List[int]
        SMA window(s). Single int or list of windows. Default [20, 50].

    Returns
    -------
    dict
        Dictionary mapping feature names to SMA values.
        Keys are like "Volume_SMA_20", "Volume_SMA_50".
    """
    if window is None:
        windows = [20, 50]
    elif isinstance(window, int):
        windows = [window]
    else:
        windows = window

    if volume.empty:
        return {f"Volume_SMA_{w}": pd.Series(dtype=float) for w in windows}

    features = {}
    for w in windows:
        feature_name = f"Volume_SMA_{w}"
        features[feature_name] = (
            volume.rolling(window=w, min_periods=1).mean()
        )

    return features


def calculate_relative_volume(
    volume: pd.Series,
    window: int = 20
) -> dict:
    """Calculate Relative Volume.

    Relative Volume = current_volume / volume_sma_window

    Parameters
    ----------
    volume : pd.Series
        Volume series.
    window : int
        SMA window for comparison. Default 20.

    Returns
    -------
    dict
        Dictionary with key "Relative_Volume_20" containing relative volume values.

    Notes
    -----
    - RV = volume_t / SMA_volume_window
    - RV > 1 means current volume is above average
    - RV < 1 means current volume is below average
    - No future data is used.
    - Warm-up period: NaN until window periods have passed.
    """
    if volume.empty:
        return {"Relative_Volume_20": pd.Series(dtype=float)}

    if window < 1:
        raise ValueError(f"Relative volume window must be >= 1, got {window}")

    # Calculate volume SMA
    vol_sma = volume.rolling(window=window, min_periods=1).mean()

    # Relative volume = current volume / average volume
    with np.errstate(divide='ignore', invalid='ignore'):
        rel_vol = volume / vol_sma
    rel_vol = rel_vol.replace([np.inf, -np.inf], np.nan)

    return {"Relative_Volume_20": rel_vol}


def calculate_obv(
    close: pd.Series,
    volume: pd.Series
) -> dict:
    """Calculate On-Balance Volume (OBV).

    OBV is a cumulative volume-weighted indicator that uses price
    direction to add or subtract volume.

    The calculation:
    - OBV_0 = 0
    - For each period t:
      - If price_t > price_{t-1}: OBV_t = OBV_{t-1} + volume_t
      - If price_t < price_{t-1}: OBV_t = OBV_{t-1} - volume_t
      - If price_t == price_{t-1}: OBV_t = OBV_{t-1}

    Parameters
    ----------
    close : pd.Series
        Close price series.
    volume : pd.Series
        Volume series.

    Returns
    -------
    dict
        Dictionary with key "OBV" containing OBV values.

    Notes
    -----
    - No future data is used (only previous price and current volume).
    - OBV is cumulative - values grow over time.
    - The first OBV value is 0 (before any price changes are recorded).
    - Large OBV swings can confirm or diverge from price trends.
    """
    if close.empty or volume.empty:
        return {"OBV": pd.Series(dtype=float, index=close.index if hasattr(close, 'index') else None)}

    if len(close) != len(volume):
        min_len = min(len(close), len(volume))
        close = close.iloc[:min_len]
        volume = volume.iloc[:min_len]

    # Initialize OBV series
    obv = pd.Series(index=close.index, dtype=float)
    obv.iloc[0] = 0.0  # Start at 0

    # Calculate price changes
    price_changes = close.diff()

    # OBV calculation: cumulative sum
    for i in range(1, len(close)):
        if price_changes.iloc[i] > 0:
            # Price up: add volume
            obv.iloc[i] = obv.iloc[i - 1] + volume.iloc[i]
        elif price_changes.iloc[i] < 0:
            # Price down: subtract volume
            obv.iloc[i] = obv.iloc[i - 1] - volume.iloc[i]
        else:
            # Price unchanged: keep previous OBV
            obv.iloc[i] = obv.iloc[i - 1]

    # Also set the first period's OBV based on the first price change logic
    # Actually, let's handle period 0 properly
    if len(close) >= 1:
        obv.iloc[0] = 0.0  # OBV starts at 0

    return {"OBV": obv}


def calculate_roc_volume(
    volume: pd.Series,
    window: int = 10
) -> dict:
    """Calculate Volume Rate of Change.

    ROC = (volume_t - volume_{t-window}) / volume_{t-window} * 100

    Parameters
    ----------
    volume : pd.Series
        Volume series.
    window : int
        Lookback window. Default 10.

    Returns
    -------
    dict
        Dictionary with key "Volume_ROC_5" containing volume ROC values.

    Notes
    -----
    - No future data is used.
    - Returns NaN until window periods have passed.
    - ROC = 100 * (volume_t / volume_{t-window} - 1)
    """
    if volume.empty:
        return {"Volume_ROC_10": pd.Series(dtype=float)}

    if window < 1:
        raise ValueError(f"Volume ROC window must be >= 1, got {window}")

    # ROC = (current_volume - volume_window_ago) / volume_window_ago * 100
    roc = volume.pct_change(periods=window) * 100.0

    return {"Volume_ROC_10": roc}