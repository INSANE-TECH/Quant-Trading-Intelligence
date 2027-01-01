# Quant Trading Intelligence - Momentum Indicators

from typing import Optional
import numpy as np
import pandas as pd
from scipy import stats
from app.features.moving_averages import calculate_ema


def calculate_rsi(
    series: pd.Series,
    window: int = 14
) -> pd.Series:
    """Calculate RSI using Wilder's smoothing method.

    Uses Wilder's (1978) original smoothing method, which is a
    recursive exponential smoothing of gains and losses.

    The calculation:
    1. Calculate absolute price changes: delta_t = price_t - price_{t-1}
    2. Separate gains (positive deltas) and losses (absolute value of negative deltas)
    3. Calculate average gain and average loss using Wilder's smoothing:
       - First average: simple mean of first window periods
       - Subsequent: avg_t = (prev_avg * (window - 1) + current) / window
    4. RS = avg_gain / avg_loss
    5. RSI = 100 - (100 / (1 + RS))

    Parameters
    ----------
    series : pd.Series
        Price series (typically close prices).
    window : int
        RSI period. Default 14.

    Returns
    -------
    pd.Series
        RSI values ranging from 0 to 100.

    Notes
    -----
    - Wilder's smoothing is used, NOT simple exponential smoothing.
    - The first RSI value is at index `window` (0-indexed), computed after
      collecting `window` price changes (deltas from indices 0 to window-1).
    - RSI ranges from 0 to 100 by construction.
    - Zero average loss (with gains) -> RSI = 100
    - Zero average gain (with losses) -> RSI = 0
    - Both avg gain and avg loss are 0 (flat prices) -> RSI = 50
    - No future data is used.
    """
    if window < 1:
        raise ValueError(f"RSI window must be >= 1, got {window}")

    if series.empty:
        return pd.Series(index=series.index, dtype=float)

    # Calculate price changes
    delta = series.diff().dropna()

    # Separate gains and losses
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)

    # Need at least 'window' deltas to compute the first RSI
    if len(gain) < window:
        # Not enough data for even one full RSI calculation
        # Return NaN series with same index
        return pd.Series(index=series.index, dtype=float)

    # First average: simple mean of first window periods
    first_gain_avg = gain.iloc[:window].mean()
    first_loss_avg = loss.iloc[:window].mean()

    # Handle edge cases for initial RSI
    if first_loss_avg == 0 and first_gain_avg == 0:
        # Flat prices (no gains, no losses) -> RSI = 50
        result_len = len(series)
        result = pd.Series(np.full(result_len, np.nan), index=series.index, dtype=float)
        # RSI = 50 starting from index window (after first window deltas)
        if result_len > window:
            result.iloc[window:] = 50.0
        return result

    if first_loss_avg == 0:
        # All gains in first window -> RSI = 100
        initial_rsi = 100.0
    elif first_gain_avg == 0:
        # All losses in first window -> RSI = 0
        initial_rsi = 0.0
    else:
        rs = first_gain_avg / first_loss_avg
        initial_rsi = 100.0 - (100.0 / (1 + rs))

    # Recursive Wilder's smoothing
    avg_gain = first_gain_avg
    avg_loss = first_loss_avg

    # Build result: first valid RSI at index window (0-indexed)
    # We have len(gain) deltas total, which gives us len(gain) - window + 1 RSI values
    # First RSI uses deltas 0..window-1, second uses deltas 1..window, etc.
    num_rsi_values = len(gain) - window + 1

    # Start with NaN for the first window positions, then the initial RSI,
    # then recursive results
    rsi_values = [initial_rsi]

    # Apply recursive smoothing for subsequent periods
    # For each subsequent RSI, we use the next delta after the initial window
    for i in range(1, num_rsi_values):
        # The delta that's new compared to the previous RSI calculation
        delta_idx = window - 1 + i  # index into the gain/loss series
        if delta_idx < len(gain):
            g = gain.iloc[delta_idx]
            l = loss.iloc[delta_idx]
        else:
            g = 0
            l = 0

        # Wilder's recursive smoothing
        avg_gain = (avg_gain * (window - 1) + g) / window
        avg_loss = (avg_loss * (window - 1) + l) / window

        # Calculate RS and RSI
        if avg_loss == 0:
            rsi = 100.0
        elif avg_gain == 0:
            rsi = 0.0
        else:
            rs = avg_gain / avg_loss
            rsi = 100.0 - (100.0 / (1 + rs))

        rsi_values.append(rsi)

    # Build full result series aligned with original prices
    result_len = len(series)
    result = pd.Series(index=series.index[:result_len], dtype=float)

    # Place NaN for first window positions, then RSI values
    # rsi_values has num_rsi_values entries starting at index window
    rsi_array = np.full(result_len, np.nan)
    rsi_array[window:window + num_rsi_values] = rsi_values

    return rsi_array


def calculate_macd(
    series: pd.Series,
    fast_window: int = 12,
    slow_window: int = 26,
    signal_window: int = 9
) -> dict:
    """Calculate MACD (Moving Average Convergence Divergence).

    Parameters
    ----------
    series : pd.Series
        Price series (typically close prices).
    fast_window : int
        Fast EMA window. Default 12.
    slow_window : int
        Slow EMA window. Default 26.
    signal_window : int
        Signal line EMA window. Default 9.

    Returns
    -------
    dict
        Dictionary with keys:
        - 'MACD': EMA(fast) - EMA(slow)
        - 'SIGNAL': EMA(MACD, signal_window)
        - 'HISTOGRAM': MACD - SIGNAL
    """
    if series.empty:
        return {'MACD': pd.Series(dtype=float),
                'SIGNAL': pd.Series(dtype=float),
                'HISTOGRAM': pd.Series(dtype=float)}

    # Calculate fast and slow EMAs
    fast_ema = calculate_ema(series, fast_window)
    slow_ema = calculate_ema(series, slow_window)

    # MACD line = fast EMA - slow EMA
    # Align both to same length
    min_len = min(len(fast_ema), len(slow_ema))
    macd_line = fast_ema.iloc[:min_len] - slow_ema.iloc[:min_len]

    # Signal line = EMA of MACD
    signal_line = calculate_ema(macd_line, signal_window)

    # Histogram = MACD - Signal
    histogram = macd_line - signal_line

    # Align back to original series index
    result_len = min(len(series), len(macd_line), len(signal_line), len(histogram))
    result = {
        'MACD': pd.Series(macd_line.values[:result_len], index=series.index[:result_len], dtype=float),
        'SIGNAL': pd.Series(signal_line.values[:result_len], index=series.index[:result_len], dtype=float),
        'HISTOGRAM': pd.Series(histogram.values[:result_len], index=series.index[:result_len], dtype=float),
    }

    return result


def calculate_roc(
    series: pd.Series,
    window: int
) -> pd.Series:
    """Calculate Rate of Change (ROC).

    ROC = (price_t - price_{t-window}) / price_{t-window} * 100

    Parameters
    ----------
    series : pd.Series
        Price series.
    window : int
        Number of periods to look back.

    Returns
    -------
    pd.Series
        ROC values as percentages.

    Notes
    -----
    - ROC = 100 * (price_t / price_{t-window} - 1)
    - No future data is used.
    - Returns NaN until window periods have passed.
    """
    if window < 1:
        raise ValueError(f"ROC window must be >= 1, got {window}")

    if series.empty:
        return pd.Series(index=series.index, dtype=float)

    # ROC = (current_price - price_window_periods_ago) / price_window_periods_ago
    roc = series.pct_change(periods=window) * 100.0
    # Alternatively: (series - series.shift(window)) / series.shift(window) * 100
    # But pct_change is equivalent and cleaner
    roc.name = f"ROC_{window}"

    return roc


def calculate_stochastic(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    k_window: int = 14,
    d_window: int = 3
) -> dict:
    """Calculate Stochastic Oscillator (%K and %D).

    Parameters
    ----------
    high : pd.Series
        High prices.
    low : pd.Series
        Low prices.
    close : pd.Series
        Close prices.
    k_window : int
        %K window. Default 14.
    d_window : int
        %D smoothing window. Default 3.

    Returns
    -------
    dict
        Dictionary with keys:
        - '%K': Fast stochastic (%K)
        - '%D': Slow stochastic (%D), 3-period SMA of %K

    Notes
    -----
    - %K = (close - lowest_low) / (highest_high - lowest_low) * 100
    - Where lowest_low = min(low over k_window periods ending at current)
    - And highest_high = max(high over k_window periods ending at current)
    - %D = SMA(%K, d_window)
    - No future data is used (rolling window uses current and previous).
    - %K and %D range from 0 to 100.
    """
    if high.empty or low.empty or close.empty:
        return {'%K': pd.Series(dtype=float), '%D': pd.Series(dtype=float)}

    if k_window < 1:
        raise ValueError(f"Stochastic K window must be >= 1, got {k_window}")

    if d_window < 1:
        raise ValueError(f"Stochastic D window must be >= 1, got {d_window}")

    # Calculate %K
    # highest_high = max(high over k_window periods)
    # lowest_low = min(low over k_window periods)
    # %K = (close - lowest_low) / (highest_high - lowest_low) * 100

    highest_high = high.rolling(window=k_window, min_periods=1).max()
    lowest_low = low.rolling(window=k_window, min_periods=1).min()

    # Avoid division by zero when highest_high == lowest_low
    range_val = highest_high - lowest_low
    range_val = range_val.replace(0, np.nan)  # Set to NaN when range is zero

    # %K calculation
    with np.errstate(divide='ignore', invalid='ignore'):
        k = (close - lowest_low) / range_val * 100.0
    k = k.replace([np.inf, -np.inf], np.nan)

    # %D = SMA of %K over d_window periods
    d = k.rolling(window=d_window, min_periods=1).mean()

    return {'%K': k, '%D': d}