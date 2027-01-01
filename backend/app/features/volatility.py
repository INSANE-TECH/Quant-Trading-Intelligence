# Quant Trading Intelligence - Volatility Indicators

from typing import Optional
import numpy as np
import pandas as pd
from datetime import timedelta


def calculate_bollinger_bands(
    series: pd.Series,
    window: int = 20,
    num_std: float = 2.0
) -> dict:
    """Calculate Bollinger Bands.

    Parameters
    ----------
    series : pd.Series
        Price series (typically close prices).
    window : int
        Rolling window period. Default 20.
    num_std : float
        Number of standard deviations. Default 2.0.

    Returns
    -------
    dict
        Dictionary with keys:
        - 'BB_UPPER': Upper band = SMA + (num_std * std_dev)
        - 'BB_MIDDLE': Middle band = SMA
        - 'BB_LOWER': Lower band = SMA - (num_std * std_dev)
        - 'BB_BANDWIDTH': (upper - lower) / middle
        - '%BB': Percentage B = (close - lower) / (upper - lower)

    Notes
    -----
    - Uses SMA as the middle band.
    - Standard deviation is the rolling window std (ddof=1 by default in pandas).
    - No future data is used (rolling window uses current and previous).
    - Bands widen with volatility, contract with lower volatility.
    - %B above 1 or below 0 indicates close outside the bands.
    - Bandwidth = 0 when upper = lower (extremely low volatility).
    """
    if series.empty:
        return {
            'BB_UPPER': pd.Series(dtype=float),
            'BB_MIDDLE': pd.Series(dtype=float),
            'BB_LOWER': pd.Series(dtype=float),
            'BB_BANDWIDTH': pd.Series(dtype=float),
            '%BB': pd.Series(dtype=float),
        }

    if window < 1:
        raise ValueError(f"Bollinger window must be >= 1, got {window}")

    # Middle band = SMA
    middle = series.rolling(window=window, min_periods=1).mean()

    # Standard deviation
    std = series.rolling(window=window, min_periods=1).std()

    # Upper and lower bands
    upper = middle + (num_std * std)
    lower = middle - (num_std * std)

    # Bandwidth = (upper - lower) / middle = (2 * num_std * std) / middle
    with np.errstate(divide='ignore', invalid='ignore'):
        bandwidth = (upper - lower) / middle
    bandwidth = bandwidth.replace([np.inf, -np.inf], np.nan)

    # %B = (close - lower) / (upper - lower)
    with np.errstate(divide='ignore', invalid='ignore'):
        percent_b = (series - lower) / (upper - lower)
    percent_b = percent_b.replace([np.inf, -np.inf], np.nan)

    return {
        'BB_UPPER': upper,
        'BB_MIDDLE': middle,
        'BB_LOWER': lower,
        'BB_BANDWIDTH': bandwidth,
        '%BB': percent_b,
    }


def calculate_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    window: int = 14
) -> pd.Series:
    """Calculate Average True Range (ATR) using Wilder's smoothing.

    Parameters
    ----------
    high : pd.Series
        High prices.
    low : pd.Series
        Low prices.
    close : pd.Series
        Close prices.
    window : int
        ATR period. Default 14.

    Returns
    -------
    pd.Series
        ATR values.

    Notes
    -----
    - True Range = max(high - low, |high - close_prev|, |low - close_prev|)
    - First average: simple mean of first window True Ranges
    - Subsequent: Wilder's recursive smoothing: avg_t = (prev_avg * (n-1) + current) / n
    - No future data is used.
    - ATR has the same units as price.
    """
    if high.empty or low.empty or close.empty:
        return pd.Series(dtype=float)

    if window < 1:
        raise ValueError(f"ATR window must be >= 1, got {window}")

    # Calculate True Range for each period
    # TR = max(high - low, |high - prev_close|, |low - close_prev|

    # Shift close by 1 to get previous close
    prev_close = close.shift(1)

    # True Range components
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()

    # Maximum of the three
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    # Wilder's smoothing: first average is simple mean, then recursive
    # avg_t = (prev_avg * (window - 1) + current_tr) / window

    # First average: simple mean of first window periods
    avg_tr = true_range.rolling(window=window, min_periods=1).mean()

    # Now apply Wilder's recursive smoothing starting from index window-1
    # We need to manually implement the recursive formula
    results = []

    # Get values starting from window-1
    tr_values = true_range.iloc[window - 1:].values
    avg_values = true_range.iloc[:window].values

    # First average
    avg = np.mean(avg_values) if len(avg_values) > 0 else 0.0
    results.append(avg)

    # Recursive smoothing for remaining periods
    for i in range(1, len(tr_values)):
        avg = (avg * (window - 1) + tr_values[i - 1]) / window
        results.append(avg)

    # Build result series - pad with NaN for pre-warmup periods
    result_series = pd.Series(index=high.index[:window - 1 + len(results)], dtype=float)
    result_series.name = f"ATR_{window}"
    result_series.iloc[:window - 1] = np.nan
    result_series.iloc[window - 1:] = results

    return {f"ATR_{window}": result_series}


def calculate_historical_volatility(
    close: pd.Series,
    windows: List[int] = None,
    annualize: bool = True,
    trading_days: int = 252
) -> dict:
    """Calculate Historical Volatility.

    Historical Volatility = standard deviation of log returns * sqrt(time_scale)

    Parameters
    ----------
    close : pd.Series
        Close price series.
    windows : List[int]
        List of windows in sessions. Default [10, 20, 30].
    annualize : bool
        Whether to annualize the volatility. Default True.
    trading_days : int
        Number of trading days per year. Default 252 (US equities).

    Returns
    -------
    dict
        Dictionary mapping window names to volatility values.
        Keys are like "HV_10", "HV_20", "HV_30".

    Notes
    -----
    - Uses log returns: r_t = ln(price_t / price_{t-1})
    - HV = std(log_returns) * sqrt(annualization_factor)
    - If annualize=True: annualization_factor = trading_days
    - If annualize=False: annualization_factor = 1
    - No future data is used (calculates rolling std of past returns).
    - Warm-up period: need at least window + 1 observations.
    - Uses numpy std with ddof=1 (sample std) by default; pandas uses ddof=1 too.
    """
    if close.empty:
        if windows is None:
            windows = [10, 20, 30]
        return {f"HV_{w}": pd.Series(dtype=float) for w in windows}

    if windows is None:
        windows = [10, 20, 30]

    # Calculate log returns
    log_returns = np.log(close / close.shift(1))

    results = {}

    for window in windows:
        feature_name = f"HV_{window}"

        if window < 1:
            results[feature_name] = pd.Series(dtype=float)
            continue

        # Rolling standard deviation of log returns
        # ddof=1 gives sample std; pandas default is ddof=1
        rolling_std = log_returns.rolling(window=window, min_periods=1).std()

        # Annualize if requested
        if annualize:
            volatility = rolling_std * np.sqrt(trading_days)
        else:
            volatility = rolling_std

        results[feature_name] = volatility

    return results