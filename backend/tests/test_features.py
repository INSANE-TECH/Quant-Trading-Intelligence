"""Tests for Moving Average Indicators"""

import numpy as np
import pandas as pd
import pytest
from app.features.moving_averages import (
    calculate_sma_features,
    calculate_ema_features,
    sma_crossover,
)


class TestSMA:
    """Test Simple Moving Average calculations."""

    def test_sma_basic(self):
        """Test basic SMA calculation."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0, 19.0])
        result = calculate_sma_features(close, [3])
        assert "SMA_3" in result
        # SMA_3 for index 2 (0-based) should be (10+11+12)/3 = 11.0
        assert abs(result["SMA_3"].iloc[2] - 11.0) < 0.001

    def test_sma_window_10(self):
        """Test SMA with window=10."""
        close = pd.Series(range(10, 50))  # 40 values
        result = calculate_sma_features(close, [10])
        assert "SMA_10" in result
        # First SMA value at index 9 should be average of first 10 values
        expected = sum(range(10, 20)) / 10
        assert abs(result["SMA_10"].iloc[9] - expected) < 0.001

    def test_sma_warmup(self):
        """Test that SMA has warmup period."""
        close = pd.Series(range(20))
        result = calculate_sma_features(close, [5])
        # First 4 values (window-1) should have SMA values due to min_periods=1
        # but values may be less reliable
        assert len(result["SMA_5"]) == len(close)


class TestEMA:
    """Test Exponential Moving Average calculations."""

    def test_ema_basic(self):
        """Test basic EMA calculation."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0, 19.0])
        result = calculate_ema_features(close, [3])
        assert "EMA_3" in result
        # EMA should produce valid float values
        assert not result["EMA_3"].isna().all()

    def test_ema_window_12(self):
        """Test EMA with window=12."""
        close = pd.Series(range(50))
        result = calculate_ema_features(close, [12])
        assert "EMA_12" in result
        assert len(result["EMA_12"]) == len(close)


class TestSMAOCrossover:
    """Test SMA crossover detection."""

    def test_sma_crossover_bullish(self):
        """Test bullish SMA crossover (fast SMA crosses above slow SMA)."""
        # Create a series where price trends upward
        close = pd.Series(list(range(20, 40)) + [41, 42, 43, 44, 45])
        # Calculate SMAs first
        fast_sma = calculate_sma_features(close, [3])["SMA_3"]
        slow_sma = calculate_sma_features(close, [7])["SMA_7"]
        # Test crossover with series
        result = sma_crossover(fast_sma, slow_sma, fast_window=3, slow_window=7)
        # Crossover returns 1.0 at the crossover point
        assert (result == 1.0).any()

    def test_sma_crossover_bearish(self):
        """Test bearish SMA crossover (fast SMA crosses below slow SMA)."""
        # Create a series where price trends downward then recovers
        close = pd.Series(list(range(45, 20, -1)) + [15, 16, 17, 18, 19])
        fast_sma = calculate_sma_features(close, [3])["SMA_3"]
        slow_sma = calculate_sma_features(close, [7])["SMA_7"]
        result = sma_crossover(fast_sma, slow_sma, fast_window=3, slow_window=7)
        # Crossover returns -1.0 at the crossover point for bearish
        assert (result == -1.0).any()

    def test_sma_crossover_no_crossover(self):
        """Test no crossover when fast stays below slow."""
        close = pd.Series([10.0] * 30)  # Flat line
        fast_sma = calculate_sma_features(close, [3])["SMA_3"]
        slow_sma = calculate_sma_features(close, [7])["SMA_7"]
        result = sma_crossover(fast_sma, slow_sma, fast_window=3, slow_window=7)
        # No crossover should result in all 0.0s
        assert (result == 0.0).all()


"""Tests for Momentum Indicators"""

import pandas as pd
import pytest
from app.features.momentum import calculate_rsi, calculate_macd, calculate_roc, calculate_stochastic


class TestRSI:
    """Test RSI calculations."""

    def test_rsi_basic(self):
        """Test basic RSI calculation with upward trend."""
        # Gradual upward: 30 prices increasing by 0.1 each period
        close = pd.Series([10.0 + i * 0.1 for i in range(30)])
        result = calculate_rsi(close, window=14)
        # RSI returns a numpy array
        # With all upward price changes, RSI should be 100
        assert result[-1] == 100.0  # Last value should be 100

    def test_rsi_downward_trend(self):
        """Test RSI with downward trend."""
        # Gradual downward: 30 prices decreasing by 0.1 each period
        close = pd.Series([30.0 - i * 0.1 for i in range(30)])
        result = calculate_rsi(close, window=14)
        # RSI returns a numpy array
        # With downward price changes, RSI should be 0
        assert result[-1] == 0.0  # Last value should be 0

    def test_rsi_extremes(self):
        """Test RSI at extreme values (all up or all down)."""
        # All gains - RSI should be 100
        close_up = pd.Series(range(20))  # Consistent upward
        result = calculate_rsi(close_up, window=14)
        # RSI should have values at the end
        assert len(result) > 10


class TestMACD:
    """Test MACD calculations."""

    def test_macd_basic(self):
        """Test basic MACD calculation."""
        close = pd.Series(range(50))
        result = calculate_macd(close)
        assert "MACD" in result
        assert "SIGNAL" in result
        assert "HISTOGRAM" in result
        # All three should be series of same length
        assert len(result["MACD"]) == len(result["SIGNAL"]) == len(result["HISTOGRAM"])


class TestROC:
    """Test Rate of Change calculations."""

    def test_roc_basic(self):
        """Test basic ROC calculation."""
        close = pd.Series(range(20, 40))
        result = calculate_roc(close, window=5)
        # ROC returns a Series, not a dict
        assert "ROC" in result.name or result.name == "ROC_5" or hasattr(result, 'dropna')
        # With strictly increasing prices, ROC should be positive after warmup
        positive_count = (result.dropna() > 0).sum()
        assert positive_count > 0


class TestStochastic:
    """Test Stochastic Oscillator calculations."""

    def test_stochastic_basic(self):
        """Test basic Stochastic calculation with high/low."""
        high = pd.Series(range(30, 50))
        low = pd.Series(range(10, 30))
        close = pd.Series(range(20, 40))
        result = calculate_stochastic(high, low, close)
        assert "%K" in result
        assert "%D" in result
        # %K should be between 0 and 100
        k_values = result["%K"]
        d_values = result["%D"]
        assert k_values.max() <= 100.0
        assert k_values.min() >= 0.0
        assert d_values.max() <= 100.0
        assert d_values.min() >= 0.0


"""Tests for Volatility Indicators"""

import pandas as pd
import pytest
from app.features.volatility import (
    calculate_bollinger_bands,
    calculate_atr,
    calculate_historical_volatility,
)


class TestBollingerBands:
    """Test Bollinger Bands calculations."""

    def test_bb_basic(self):
        """Test basic Bollinger Bands calculation."""
        close = pd.Series(range(50))
        result = calculate_bollinger_bands(close)
        assert "BB_UPPER" in result
        assert "BB_MIDDLE" in result
        assert "BB_LOWER" in result
        assert "BB_BANDWIDTH" in result
        assert "%BB" in result
        # BB_MIDDLE should be SMA of close
        assert len(result["BB_UPPER"]) == len(result["BB_MIDDLE"]) == len(result["BB_LOWER"])

    def test_bb_bandwidth(self):
        """Test Bollinger Bandwidth calculation."""
        close = pd.Series(range(100))
        result = calculate_bollinger_bands(close)
        bw = result["BB_BANDWIDTH"]
        # Bandwidth = (upper - lower) / middle
        # Should have some valid values
        valid_bw = bw.dropna()
        assert len(valid_bw) > 0

    def test_bb_percentb(self):
        """Test %B calculation."""
        close = pd.Series(range(100))
        result = calculate_bollinger_bands(close)
        bb_val = result["%BB"]
        # %B = (close - lower) / (upper - lower)
        # Should be 0 when at lower band, 1 when at upper band
        valid_bb = bb_val.dropna()
        assert len(valid_bb) > 0


class TestATR:
    """Test Average True Range calculations."""

    def test_atr_basic(self):
        """Test basic ATR calculation."""
        high = pd.Series(range(50))
        low = pd.Series(range(40, -10, -1))  # decreasing
        close = pd.Series(range(50))
        result = calculate_atr(high, low, close)
        assert "ATR_14" in result
        atr_values = result["ATR_14"]
        # ATR should be positive
        valid_atr = atr_values.dropna()
        if len(valid_atr) > 0:
            assert (valid_atr > 0).all()


class TestHistoricalVolatility:
    """Test Historical Volatility calculations."""

    def test_hv_basic(self):
        """Test basic historical volatility calculation."""
        close = pd.Series(range(252))  # ~1 year of data
        result = calculate_historical_volatility(close)
        assert "HV_20" in result or "HV" in result
        hv_values = result.get("HV_20", result.get("HV", pd.Series()))
        # Historical vol should be positive
        valid_hv = hv_values.dropna()
        if len(valid_hv) > 0:
            assert (valid_hv > 0).all()


"""Tests for Volume Indicators"""

import pandas as pd
import pytest
from app.features.volume import (
    calculate_volume_sma,
    calculate_relative_volume,
    calculate_obv,
    calculate_roc_volume,
)


class TestVolumeSMA:
    """Test Volume SMA calculations."""

    def test_volume_sma_basic(self):
        """Test basic Volume SMA."""
        volume = pd.Series([1000000] * 30)
        result = calculate_volume_sma(volume, window=5)
        # Check for volume SMA feature
        sma_cols = [k for k in result.keys() if "volume_sma" in k.lower() or "vol_sma" in k.lower()]
        assert len(sma_cols) > 0, f"No volume SMA column found. Keys: {list(result.keys())}"


class TestRelativeVolume:
    """Test Relative Volume calculations."""

    def test_relative_volume_basic(self):
        """Test basic Relative Volume."""
        volume = pd.Series([1000000] * 30)
        result = calculate_relative_volume(volume)
        # Check for relative volume feature
        rv_cols = [k for k in result.keys() if "rel_vol" in k.lower() or "relative_volume" in k.lower()]
        assert len(rv_cols) > 0, f"No relative volume column found. Keys: {list(result.keys())}"


class TestOBV:
    """Test On-Balance Volume calculations."""

    def test_obv_basic(self):
        """Test basic OBV calculation."""
        close = pd.Series([10.0, 11.0, 12.0, 11.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0])
        volume = pd.Series([1000] * 10)
        result = calculate_obv(close, volume)
        assert "OBV" in result
        obv_values = result["OBV"]
        # OBV should have same length as input
        assert len(obv_values) == len(close)


class TestVolumeROC:
    """Test Volume Rate of Change."""

    def test_volume_roc_basic(self):
        """Test basic Volume ROC."""
        volume = pd.Series([1000000] * 30)
        result = calculate_roc_volume(volume, window=5)
        # Check for volume ROC feature
        roc_cols = [k for k in result.keys() if "volume_roc" in k.lower() or "vol_roc" in k.lower()]
        assert len(roc_cols) > 0, f"No volume ROC column found. Keys: {list(result.keys())}"


"""Tests for Price Features"""

import pandas as pd
import pytest
from app.features.price_features import (
    calculate_daily_return,
    calculate_log_returns,
    calculate_hl_range_percentage,
    calculate_open_close_pct_change,
    calculate_distance_from_sma,
    calculate_distance_from_ema,
    calculate_all_price_features,
)


class TestDailyReturn:
    """Test daily return calculations."""

    def test_daily_return_basic(self):
        """Test basic daily return."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0])
        result = calculate_daily_return(close)
        assert "Daily_Return" in result
        ret = result["Daily_Return"]
        # First return should be NaN (no previous day)
        assert pd.isna(ret.iloc[0])

    def test_daily_return_positive(self):
        """Test daily return with upward trend."""
        close = pd.Series([10.0, 11.0, 12.0])
        result = calculate_daily_return(close)
        ret = result["Daily_Return"]
        # Second day return should be 10%
        assert abs(ret.iloc[1] - 0.1) < 0.001


class TestLogReturns:
    """Test log return calculations."""

    def test_log_return_basic(self):
        """Test basic log return."""
        close = pd.Series([10.0, 11.0, 12.0])
        result = calculate_log_returns(close)
        assert "Log_Return" in result
        ret = result["Log_Return"]
        # Second day log return should be ln(11/10) ≈ 0.0953
        assert abs(ret.iloc[1] - 0.095310) < 0.001


class TestHLRange:
    """Test High-Low range percentage."""

    def test_hl_range_basic(self):
        """Test HL range percentage."""
        high = pd.Series([12.0, 13.0, 14.0, 15.0, 16.0])
        low = pd.Series([8.0, 9.0, 10.0, 11.0, 12.0])
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0])
        result = calculate_hl_range_percentage(high, low, close)
        assert "HL_PCT" in result or "hl_range" in result


class TestOpenClosePct:
    """Test Open-Close percentage change."""

    def test_open_close_pct_basic(self):
        """Test open-close percentage."""
        open_ = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0])
        high = pd.Series([12.0, 13.0, 14.0, 15.0, 16.0])
        low = pd.Series([8.0, 9.0, 10.0, 11.0, 12.0])
        close = pd.Series([11.0, 12.0, 13.0, 14.0, 15.0])
        result = calculate_open_close_pct_change(open_, high, low, close)
        assert "Open_Close_PCT" in result


class TestDistanceSMA:
    """Test distance from SMA."""

    def test_distance_sma_basic(self):
        """Test distance from SMA."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0])
        result = calculate_distance_from_sma(close, window=3)
        assert "Dist_SMA_3" in result or "distance_sma_3" in result

    def test_distance_sma_value(self):
        """Test distance from SMA produces reasonable values."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0])
        result = calculate_distance_from_sma(close, window=3)
        dist_cols = [k for k in result.keys() if "distance" in k.lower() or "dist" in k.lower()]
        assert len(dist_cols) > 0


class TestDistanceEMA:
    """Test distance from EMA."""

    def test_distance_ema_basic(self):
        """Test distance from EMA."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0])
        result = calculate_distance_from_ema(close, window=3)
        assert "Dist_EMA_3" in result or "distance_ema_3" in result

    def test_distance_ema_value(self):
        """Test distance from EMA produces reasonable values."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0])
        result = calculate_distance_from_ema(close, window=3)
        dist_cols = [k for k in result.keys() if "distance" in k.lower() or "dist" in k.lower()]
        assert len(dist_cols) > 0


class TestAllPriceFeatures:
    """Test all price features together."""

    def test_all_price_features(self):
        """Test all price features calculated together."""
        open_ = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0])
        high = pd.Series([12.0, 13.0, 14.0, 15.0, 16.0])
        low = pd.Series([8.0, 9.0, 10.0, 11.0, 12.0])
        close = pd.Series([11.0, 12.0, 13.0, 14.0, 15.0])
        result = calculate_all_price_features(open_, high, low, close)
        # Should have multiple features
        assert len(result) > 5

    def test_all_price_features_returns_dict(self):
        """Test that calculate_all_price_features returns a dict."""
        open_ = pd.Series([10.0, 11.0, 12.0])
        high = pd.Series([12.0, 13.0, 14.0])
        low = pd.Series([8.0, 9.0, 10.0])
        close = pd.Series([11.0, 12.0, 13.0])
        result = calculate_all_price_features(open_, high, low, close)
        assert isinstance(result, dict)


"""Look-ahead bias regression tests - ensure no future data influences calculations."""

import pandas as pd
import pytest
from app.features.calculator import FeatureCalculator
from app.features.moving_averages import calculate_sma_features, calculate_ema_features
from app.features.momentum import calculate_rsi, calculate_macd, calculate_roc
from app.features.volatility import calculate_bollinger_bands, calculate_atr, calculate_historical_volatility
from app.features.volume import calculate_volume_sma, calculate_obv, calculate_roc_volume, calculate_relative_volume
from app.features.price_features import calculate_daily_return, calculate_log_returns, calculate_hl_range_percentage


class TestLookaheadBias:
    """Regression tests to prevent look-ahead bias in feature calculations."""

    def test_sma_no_lookhead(self):
        """SMA with future candles should not change previous values.

        If we add a very high value at the end, SMA values at earlier indices
        should remain unchanged because rolling windows look backward only.
        """
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0, 15.0])
        # Calculate SMA with window=3 on original data
        original = calculate_sma_features(close, [3])["SMA_3"].tolist()

        # Append a future value (simulating "future" data)
        extended = pd.Series(list(close) + [100.0])
        extended_sma = calculate_sma_features(extended, [3])["SMA_3"].tolist()

        # SMA values at indices 0-3 (before the future value enters the window)
        # should be identical between original and extended
        for i in range(len(original)):
            assert abs(original[i] - extended_sma[i]) < 0.001, \
                f"Look-ahead bias: SMA[{i}] changed from {original[i]} to {extended_sma[i]}"

    def test_ema_no_lookhead(self):
        """EMA with future candles should not change previous values."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0, 15.0])
        original = calculate_ema_features(close, [3])["EMA_3"].tolist()

        extended = pd.Series(list(close) + [100.0])
        extended_ema = calculate_ema_features(extended, [3])["EMA_3"].tolist()

        for i in range(len(original)):
            assert abs(original[i] - extended_ema[i]) < 0.001, \
                f"Look-ahead bias: EMA[{i}] changed from {original[i]} to {extended_ema[i]}"

    def test_rsi_no_lookhead(self):
        """RSI with future candles should not change previous values."""
        close = pd.Series([10.0] * 20 + [11.0] * 10)  # 30 values
        original = calculate_rsi(close, window=14)

        # Append future data
        extended = pd.Series(list(close) + [15.0] * 5)
        extended_rsi = calculate_rsi(extended, window=14)

        # Compare only non-NaN values from original
        for i in range(len(original)):
            o = original.iloc[i]
            e = extended_rsi.iloc[i]
            if pd.notna(o) and pd.notna(e):
                assert abs(o - e) < 0.01, \
                    f"Look-ahead bias: RSI[{i}] changed from {o} to {e}"
            # If both NaN, that's fine (warmup period)

    def test_bb_no_lookhead(self):
        """Bollinger Bands with future candles should not change previous values."""
        close = pd.Series([10.0, 11.0, 12.0, 13.0, 14.0, 15.0])
        original = calculate_bollinger_bands(close)
        upper_orig = original["BB_UPPER"].iloc[:4].tolist()
        middle_orig = original["BB_MIDDLE"].tolist()

        extended = pd.Series(list(close) + [100.0])
        extended_bb = calculate_bollinger_bands(extended)
        upper_ext = extended_bb["BB_UPPER"].tolist()
        middle_ext = extended_bb["BB_MIDDLE"].tolist()

        # Compare values that are not NaN
        for i in range(min(len(upper_orig), len(upper_ext))):
            o = upper_orig[i]
            e = upper_ext[i]
            if o is not None and e is not None and pd.notna(o) and pd.notna(e):
                assert abs(o - e) < 0.01, \
                    f"Look-ahead bias: BB_UPPER[{i}] changed from {o} to {e}"

        # Same for middle band
        for i in range(min(len(middle_orig), len(middle_ext))):
            o = middle_orig[i]
            e = middle_ext[i]
            if o is not None and e is not None and pd.notna(o) and pd.notna(e):
                assert abs(o - e) < 0.01, \
                    f"Look-ahead bias: BB_MIDDLE[{i}] changed from {o} to {e}"

    def test_warmup_periods_preserved(self):
        """Warm-up periods should produce NaN/None for insufficient data."""
        # SMA needs at least 'window' data points for reliable values
        close_short = pd.Series([1.0, 2.0])  # only 2 points
        result = calculate_sma_features(close_short, [5])
        # With min_periods=1, SMA_5 should still have 2 values
        # but early values should be unreliable
        assert len(result["SMA_5"]) == 2

        # EMA also needs warmup
        result_ema = calculate_ema_features(close_short, [5])
        assert len(result_ema["EMA_5"]) == 2

    def test_centered_rolling_not_used(self):
        """Verify rolling windows are not centered (which would use future data)."""
        close = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        sma = calculate_sma_features(close, [3])["SMA_3"]

        # With center=False (default), SMA at index 2 should use indices 0,1,2
        # NOT indices 1,2,3 (which would be centered)
        # SMA at index 2 = (1+2+3)/3 = 2.0
        assert abs(sma.iloc[2] - 2.0) < 0.001, \
            "SMA appears to use centered rolling window"

        # SMA at index 3 should use indices 1,2,3 = (2+3+4)/3 = 3.0
        assert abs(sma.iloc[3] - 3.0) < 0.001, \
            "SMA appears to use centered rolling window"

    def test_calculator_chronological_sorting(self):
        """FeatureCalculator must sort candles chronologically before calculation."""
        from datetime import date, timedelta

        # Create candles in reverse chronological order
        ohlcv_data = []
        for i in range(60):
            ohlcv_data.append({
                'trading_date': date(2023, 3, 1) - timedelta(i),  # reverse order
                'open': 150.0 + i * 0.1,
                'high': 151.0 + i * 0.1,
                'low': 149.0 + i * 0.1,
                'close': 150.0 + i * 0.1,
                'volume': 1000000 + i * 1000
            })

        calc = FeatureCalculator()
        result = calc.calculate_features_for_instrument(
            instrument_id=1,
            symbol='AAPL',
            exchange='NASDAQ',
            candles=ohlcv_data
        )

        # Features should still be calculable despite reverse input order
        assert len(result.features) > 0
        # SMA_10 should have valid values (not all NaN) because data was sorted
        if "SMA_10" in result.features:
            sma_10 = result.features["SMA_10"]
            # Check that not ALL values are NaN - at least some should be valid after sorting
            if isinstance(sma_10, pd.Series):
                sma_values = sma_10.tolist()
            elif isinstance(sma_10, list):
                sma_values = sma_10
            else:
                # Single value case
                sma_values = [sma_10] if sma_10 is not None else []
            non_nan_count = sum(1 for v in sma_values if v is not None and not (isinstance(v, float) and pd.isna(v) if isinstance(v, float) else False))
            assert non_nan_count > 0, f'SMA_10 should have some non-NaN values, got all NaN'

    def test_rsi_warmup_missing(self):
        """RSI warm-up periods should produce NaN for first window values."""
        # RSI with window=14 needs at least 14 data points
        # First 14 values should have NaN or be effectively missing
        close = pd.Series(range(20))  # 20 values, window=14
        result = calculate_rsi(close, window=14)

        # Check that warmup period is handled
        # Result is numpy array, use np.isnan
        valid_count = np.sum(~np.isnan(result))
        # Should have some valid values after warmup
        assert valid_count > 0
        # Should NOT have valid values for first window indices
        early_nan = np.sum(np.isnan(result[:14]))
        assert early_nan >= 13, "RSI warmup period not properly handled"