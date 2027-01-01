# Quant Trading Intelligence - Price and Return Features

from typing import Optional, Dict, List
import numpy as np
import pandas as pd
from datetime import date


def calculate_daily_return(
    close: pd.Series
) -> dict:
    """Calculate Daily Percentage Return.

    Daily Return = (close_t - close_{t-1}) / close_{t-1}

    Parameters
    ----------
    close : pd.Series
        Close price series.

    Returns
    -------
    dict
        Dictionary with key "Daily_Return" containing daily returns (decimal).

    Notes
    -----
    - No future data is used.
    - First value is NaN (no previous period to compare).
    - Uses close-to-close returns.
    - Return is in decimal form (e.g., 0.1 = 10%).
    """
    if close.empty:
        return {"Daily_Return": pd.Series(dtype=float, index=close.index if hasattr(close, 'index') else None)}

    return {"Daily_Return": close.pct_change()}


def calculate_multi_session_return(
    close: pd.Series,
    windows: List[int] = None
) -> dict:
    """Calculate Multi-Session Returns.

    Parameters
    ----------
    close : pd.Series
        Close price series.
    windows : List[int]
        List of session windows. Default [5, 10, 20, 50].

    Returns
    -------
    dict
        Dictionary mapping feature names to return values.
        Keys are like "Return_5", "Return_10", etc.
    """
    if close.empty:
        if windows is None:
            windows = [5, 10, 20, 50]
        return {f"Return_{w}": pd.Series(dtype=float) for w in windows}

    if windows is None:
        windows = [5, 10, 20, 50]

    returns = {}
    for window in windows:
        feature_name = f"Return_{window}"
        # Return over window periods: (price_t / price_{t-window} - 1) * 100
        returns[feature_name] = (close / close.shift(window) - 1.0) * 100.0

    return returns


def calculate_log_returns(
    close: pd.Series
) -> dict:
    """Calculate Logarithmic Returns.

    Log Return = ln(close_t / close_{t-1}) = ln(close_t) - ln(close_{t-1})

    Parameters
    ----------
    close : pd.Series
        Close price series.

    Returns
    -------
    dict
        Dictionary with key "Log_Return" containing logarithmic returns.

    Notes
    -----
    - No future data is used.
    - First value is NaN.
    - Log returns are time-additive: r_{t1+t2} ≈ r_t1 + r_t2
    - Better for mathematical modeling than simple percentage returns.
    """
    if close.empty:
        return {"Log_Return": pd.Series(dtype=float, index=close.index if hasattr(close, 'index') else None)}

    return {"Log_Return": np.log(close / close.shift(1))}


def calculate_hl_range_percentage(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series = None
) -> dict:
    """Calculate High-Low Percentage Range.

    HL_PCT = (high - low) / low * 100

    Parameters
    ----------
    high : pd.Series
        High prices.
    low : pd.Series
        Low prices.
    close : pd.Series, optional
        Close prices (not used in calculation, but accepted for API compatibility).

    Returns
    -------
    dict
        Dictionary with key "HL_PCT" containing high-low percentage range values.

    Notes
    -----
    - No future data is used.
    - First value may be NaN or 0 depending on data.
    - Measures the daily trading range as a percentage of the low.
    """
    if high.empty or low.empty:
        return {"HL_PCT": pd.Series(dtype=float)}

    with np.errstate(divide='ignore', invalid='ignore'):
        result = (high - low) / low * 100.0
    result = result.replace([np.inf, -np.inf], np.nan)

    return {"HL_PCT": result}


def calculate_open_close_pct_change(
    open_: pd.Series,
    close: pd.Series,
    high: pd.Series = None,
    low: pd.Series = None
) -> dict:
    """Calculate Open-to-Close Percentage Change.

    Open_Close_PCT = (close - open) / open * 100

    Parameters
    ----------
    open_ : pd.Series
        Open prices.
    close : pd.Series
        Close prices.
    high : pd.Series, optional
        High prices (not used in calculation, but accepted for API compatibility).
    low : pd.Series, optional
        Low prices (not used in calculation, but accepted for API compatibility).

    Returns
    -------
    dict
        Dictionary with key "Open_Close_PCT" containing open-close percentage change values.

    Notes
    -----
    - No future data is used.
    - Positive values = close above open (bullish day).
    - Negative values = close below open (bearish day).
    - Zero or NaN if open is 0.
    """
    if open_.empty or close.empty:
        return {"Open_Close_PCT": pd.Series(dtype=float)}

    with np.errstate(divide='ignore', invalid='ignore'):
        result = (close - open_) / open_ * 100.0
    result = result.replace([np.inf, -np.inf], np.nan)

    return {"Open_Close_PCT": result}


def calculate_distance_from_sma(
    close: pd.Series,
    window: int
) -> dict:
    """Calculate Distance from SMA as percentage.

    Distance = (close - sma) / sma * 100

    Parameters
    ----------
    close : pd.Series
        Close prices.
    window : int
        SMA window period.

    Returns
    -------
    dict
        Dictionary with key "Dist_SMA_{window}" containing distance from SMA values.

    Notes
    -----
    - No future data is used (SMA calculated from rolling window).
    - Positive = above SMA, Negative = below SMA.
    - Division by zero handled (NaN when SMA is 0).
    """
    if close.empty:
        return {"Dist_SMA_0": pd.Series(dtype=float)}

    sma_series = close.rolling(window=window, min_periods=1).mean()

    with np.errstate(divide='ignore', invalid='ignore'):
        result = (close - sma_series) / sma_series * 100.0
    result = result.replace([np.inf, -np.inf], np.nan)

    return {f"Dist_SMA_{window}": result}


def calculate_distance_from_ema(
    close: pd.Series,
    window: int
) -> dict:
    """Calculate Distance from EMA as percentage.

    Distance = (close - ema) / ema * 100

    Parameters
    ----------
    close : pd.Series
        Close prices.
    window : int
        EMA window period.

    Returns
    -------
    dict
        Dictionary with key "Dist_EMA_{window}" containing distance from EMA values.

    Notes
    -----
    - No future data is used (EMA calculated from rolling window).
    - Positive = above EMA, Negative = below EMA.
    """
    if close.empty:
        return {"Dist_EMA_0": pd.Series(dtype=float)}

    ema_series = close.ewm(alpha=1.0/window, adjust=False).mean()

    with np.errstate(divide='ignore', invalid='ignore'):
        result = (close - ema_series) / ema_series * 100.0
    result = result.replace([np.inf, -np.inf], np.nan)

    return {f"Dist_EMA_{window}": result}


def calculate_all_price_features(
    open_: pd.Series,
    high: pd.Series,
    low: pd.Series,
    close: pd.Series
) -> dict:
    """Calculate All Price and Return Features.

    Convenience function to calculate all price/return features at once.

    Parameters
    ----------
    open_ : pd.Series
        Open prices.
    high : pd.Series
        High prices.
    low : pd.Series
        Low prices.
    close : pd.Series
        Close prices.

    Returns
    -------
    dict
        Dictionary with all price feature series.
        Keys include:
        - 'Daily_Return': Daily percentage return.
        - 'Log_Return': Log return.
        - 'Return_5': 5-session return percent.
        - 'Return_10': 10-session return percent.
        - 'Return_20': 20-session return percent.
        - 'Return_50': 50-session return percent.
        - 'HL_PCT': High-low percentage range.
        - 'Open_Close_PCT': Open-close percentage change.
        - 'Dist_from_SMA_20': Distance from SMA 20 percent.
        - 'Dist_from_EMA_20': Distance from EMA 20 percent.
    """
    features = {}

    # Daily return - extract Series from returned dict
    daily_ret_dict = calculate_daily_return(close)
    features['Daily_Return'] = daily_ret_dict["Daily_Return"]

    # Log return - extract Series from returned dict
    log_ret_dict = calculate_log_returns(close)
    features['Log_Return'] = log_ret_dict["Log_Return"]

    # Multi-session returns
    returns = calculate_multi_session_return(close, [5, 10, 20, 50])
    features.update(returns)

    # High-low range - extract Series from returned dict
    hl_dict = calculate_hl_range_percentage(high, low)
    features['HL_PCT'] = hl_dict["HL_PCT"]

    # Open-close change - extract Series from returned dict
    oc_dict = calculate_open_close_pct_change(open_, close)
    features['Open_Close_PCT'] = oc_dict["Open_Close_PCT"]

    # Distance from SMA 20 - calculate inline with window=20
    sma_20 = close.rolling(window=20, min_periods=1).mean()
    dist_sma_dict = calculate_distance_from_sma(close, window=20)
    features['Dist_from_SMA_20'] = dist_sma_dict[f"Dist_SMA_20"]

    # Distance from EMA 20 - calculate inline with window=20
    ema_20 = close.ewm(alpha=1.0/20, adjust=False).mean()
    dist_ema_dict = calculate_distance_from_ema(close, window=20)
    features['Dist_from_EMA_20'] = dist_ema_dict[f"Dist_EMA_20"]

    return features