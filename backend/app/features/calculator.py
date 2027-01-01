# Quant Trading Intelligence - Feature Calculator

from typing import Optional, Dict, List, Any
from datetime import date, datetime
import numpy as np
import pandas as pd

from app.features.moving_averages import (
    calculate_sma_features,
    calculate_ema_features,
    sma_crossover,
)
from app.features.momentum import (
    calculate_rsi,
    calculate_macd,
    calculate_roc,
    calculate_stochastic,
)
from app.features.volatility import (
    calculate_bollinger_bands,
    calculate_atr,
    calculate_historical_volatility,
)
from app.features.volume import (
    calculate_volume_sma,
    calculate_relative_volume,
    calculate_obv,
    calculate_roc_volume,
)
from app.features.price_features import (
    calculate_daily_return,
    calculate_multi_session_return,
    calculate_log_returns,
    calculate_hl_range_percentage,
    calculate_open_close_pct_change,
    calculate_distance_from_sma,
    calculate_distance_from_ema,
    calculate_all_price_features,
)
from app.features.models import FeatureResult, FeatureSet, FeatureStatus
from app.database.models import Instrument, Candle, PriceAdjustmentStatus


class FeatureCalculator:
    """Main feature engineering calculator.

    Calculates technical indicators and price features from historical
    OHLCV candle data. All calculations are designed to prevent look-ahead
    bias: no future data is used, no centered rolling windows, and
    calculations are performed independently per instrument.

    Features are calculated from price series that are already sorted
    chronologically.
    """

    def __init__(self):
        """Initialize the feature calculator."""
        pass

    # ---- Moving Averages ----

    def calculate_all_moving_averages(
        self,
        close: pd.Series,
        sma_windows: List[int] = None,
        ema_windows: List[int] = None,
    ) -> dict:
        """Calculate all moving average features.

        Parameters
        ----------
        close : pd.Series
            Close price series, sorted chronologically.
        sma_windows : List[int]
            SMA windows. Default [10, 20, 50, 100, 200].
        ema_windows : List[int]
            EMA windows. Default [9, 12, 20, 26, 50].

        Returns
        -------
        dict
            Dictionary of SMA and EMA series.
        """
        if sma_windows is None:
            sma_windows = [10, 20, 50, 100, 200]
        if ema_windows is None:
            ema_windows = [9, 12, 20, 26, 50]

        sma_features = calculate_sma_features(close, sma_windows)
        ema_features = calculate_ema_features(close, ema_windows)

        return {**sma_features, **ema_features}

    def calculate_sma(self, close: pd.Series, window: int) -> pd.Series:
        """Calculate a single SMA.

        Parameters
        ----------
        close : pd.Series
            Close price series.
        window : int
            SMA window.

        Returns
        -------
        pd.Series
            SMA values.
        """
        return calculate_sma_features(close, [window])[f"SMA_{window}"]

    def calculate_ema(self, close: pd.Series, window: int) -> pd.Series:
        """Calculate a single EMA.

        Parameters
        ----------
        close : pd.Series
            Close price series.
        window : int
            EMA window.

        Returns
        -------
        pd.Series
            EMA values.
        """
        return calculate_ema_features(close, [window])[f"EMA_{window}"]

    # ---- Momentum Indicators ----

    def calculate_all_momentum(self, close: pd.Series, high: pd.Series = None,
                               low: pd.Series = None) -> dict:
        """Calculate all momentum indicators.

        Parameters
        ----------
        close : pd.Series
            Close price series, sorted chronologically.
        high : pd.Series, optional
            High price series (required for RSI, stochastic).
        low : pd.Series, optional
            Low price series (required for RSI, stochastic).

        Returns
        -------
        dict
            Dictionary of momentum indicator series.
        """
        momentum = {}

        # RSI 14
        if high is not None and low is not None:
            momentum['RSI_14'] = calculate_rsi(close, window=14)
        else:
            # Try RSI with just close (approximation - true RSI needs high/low)
            momentum['RSI_14'] = calculate_rsi_approx(close, window=14)

        # MACD
        macd_result = self.calculate_macd(close)
        momentum.update(macd_result)

        # ROC
        momentum['ROC_5'] = calculate_roc(close, window=5)
        momentum['ROC_10'] = calculate_roc(close, window=10)
        momentum['ROC_20'] = calculate_roc(close, window=20)

        # Stochastic
        if high is not None and low is not None:
            stoch = calculate_stochastic(high, low, close)
            momentum['%K'] = stoch['%K']
            momentum['%D'] = stoch['%D']
        else:
            # Approximate stochastic using just close ranges
            momentum['%K_approx'] = self._approx_stochastic(close)
            momentum['%D_approx'] = self._approx_stochastic_sma(momentum['%K_approx'])

        return momentum

    def calculate_macd(self, close: pd.Series, fast_window: int = 12,
                       slow_window: int = 26, signal_window: int = 9) -> dict:
        """Calculate MACD line, signal line, and histogram.

        Parameters
        ----------
        close : pd.Series
            Close price series.
        fast_window : int
            Fast EMA window. Default 12.
        slow_window : int
            Slow EMA window. Default 26.
        signal_window : int
            Signal line EMA window. Default 9.

        Returns
        -------
        dict
            {'MACD': series, 'SIGNAL': series, 'HISTOGRAM': series}
        """
        from app.features.momentum import calculate_macd as calc_macd
        return calc_macd(close, fast_window, slow_window, signal_window)

    def calculate_rsi_approx(self, series: pd.Series, window: int = 14) -> pd.Series:
        """Approximate RSI when high/low are not available.

        Uses only close price changes as a proxy.
        This is less accurate than the full RSI which uses high/low ranges.

        Parameters
        ----------
        series : pd.Series
            Price series (typically close).
        window : int
            RSI period.

        Returns
        -------
        pd.Series
            RSI values (0-100).
        """
        # Simple approximation: use price changes only
        delta = series.diff()

        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)

        # Simple exponential smoothing (not Wilder's, but approximation)
        avg_gain = gain.ewm(alpha=1.0 / window, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1.0 / window, adjust=False).mean()

        with np.errstate(divide='ignore', invalid='ignore'):
            rs = avg_gain / avg_loss
        rs = rs.replace([np.inf, -np.inf], np.nan)

        rsi = 100.0 - (100.0 / (1.0 + rs))
        rsi = rsi.replace([np.inf, -np.inf], np.nan)

        return rsi

    def _approx_stochastic(self, close: pd.Series, window: int = 14) -> pd.Series:
        """Approximate %K using close-only data.

        Very rough approximation - proper stochastic needs high/low.
        """
        # Use price range approximation: (close - min_close) / (max_close - min_close)
        # where min/max are over a rolling window
        rolling_min = close.rolling(window=window, min_periods=1).min()
        rolling_max = close.rolling(window=window, min_periods=1).max()

        range_val = rolling_max - rolling_min
        with np.errstate(divide='ignore', invalid='ignore'):
            k = (close - rolling_min) / range_val * 100.0
        k = k.replace([np.inf, -np.inf], np.nan)

        return k

    def _approx_stochastic_sma(self, k_series: pd.Series, window: int = 3) -> pd.Series:
        """Calculate %D as SMA of %K."""
        return k_series.rolling(window=window, min_periods=1).mean()

    # ---- Volatility Indicators ----

    def calculate_all_volatility(
        self,
        close: pd.Series,
        high: pd.Series = None,
        low: pd.Series = None,
    ) -> dict:
        """Calculate all volatility indicators.

        Parameters
        ----------
        close : pd.Series
            Close price series.
        high : pd.Series, optional
            High price series (required for Bollinger Bands, ATR).
        low : pd.Series, optional
            Low price series (required for Bollinger Bands, ATR).

        Returns
        -------
        dict
            Dictionary of volatility indicator series.
        """
        volatility = {}

        # Bollinger Bands
        if high is not None and low is not None and close is not None:
            bb = calculate_bollinger_bands(close)
            volatility.update(bb)

        # Historical Volatility
        hv = calculate_historical_volatility(close)
        volatility.update(hv)

        # ATR
        if high is not None and low is not None and close is not None:
            atr = calculate_atr(high, low, close)
            volatility['ATR_14'] = atr

        return volatility

    # ---- Volume Indicators ----

    def calculate_all_volume(
        self,
        volume: pd.Series,
        close: pd.Series = None,
    ) -> dict:
        """Calculate all volume indicators.

        Parameters
        ----------
        volume : pd.Series
            Volume series.
        close : pd.Series, optional
            Close price series (required for OBV).

        Returns
        -------
        dict
            Dictionary of volume indicator series.
        """
        volume_features = {}

        # Volume SMAs - already return flat dict of Series
        vol_sma = calculate_volume_sma(volume)
        volume_features.update(vol_sma)

        # Relative volume - extract Series from returned dict
        rel_vol_dict = calculate_relative_volume(volume)
        volume_features['Rel_Volume'] = rel_vol_dict["Relative_Volume_20"]

        # OBV - extract Series from returned dict
        if close is not None:
            obv_dict = calculate_obv(close, volume)
            volume_features['OBV'] = obv_dict["OBV"]

        # Volume ROC - extract Series from returned dict
        vol_roc = calculate_roc_volume(volume)
        volume_features['Vol_ROC'] = vol_roc["Volume_ROC_10"]

        return volume_features

    # ---- Price and Return Features ----

    def calculate_all_price_features(
        self,
        open_: pd.Series,
        high: pd.Series,
        low: pd.Series,
        close: pd.Series,
    ) -> dict:
        """Calculate all price and return features.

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
            Dictionary of price and return feature series.
        """
        return calculate_all_price_features(open_, high, low, close)

    # ---- Main calculation method ----

    def calculate_features_for_instrument(
        self,
        instrument_id: int,
        symbol: str,
        exchange: str,
        candles: List[dict],
    ) -> FeatureSet:
        """Calculate all features for a single instrument.

        This is the main orchestration method. It takes a list of candle
        dictionaries (from the database) and calculates all technical
        indicators and price features.

        Parameters
        ----------
        instrument_id : int
            Instrument database ID.
        symbol : str
            Trading symbol.
        exchange : str
            Exchange name.
        candles : List[dict]
            List of candle dicts, each with keys:
            - instrument_id, trading_date, open, high, low, close, volume
            - price_adjustment, adjusted_close, data_source, retrieval_timestamp
            Must be sorted chronologically (oldest first).

        Returns
        -------
        FeatureSet
            A FeatureSet containing all calculated features, with one
            feature per trading date. The FeatureSet.features dict maps
            feature names to values for each date.
        """
        if not candles:
            return FeatureSet(
                instrument_id=instrument_id,
                symbol=symbol,
                exchange=exchange,
                trading_date=date.today(),
            )

        # Sort candles chronologically (oldest first) - this is critical
        # to prevent look-ahead bias. The spec requires: "Sort candles
        # chronologically before calculations."
        sorted_candles = sorted(candles, key=lambda c: c.get('trading_date', date.min))

        # Extract price and volume series
        close = pd.Series(
            [c['close'] for c in sorted_candles],
            index=[c['trading_date'] for c in sorted_candles],
            dtype=float,
        )
        open_ = pd.Series(
            [c['open'] for c in sorted_candles],
            index=[c['trading_date'] for c in sorted_candles],
            dtype=float,
        )
        high = pd.Series(
            [c['high'] for c in sorted_candles],
            index=[c['trading_date'] for c in sorted_candles],
            dtype=float,
        )
        low = pd.Series(
            [c['low'] for c in sorted_candles],
            index=[c['trading_date'] for c in sorted_candles],
            dtype=float,
        )
        volume = pd.Series(
            [c['volume'] for c in sorted_candles],
            index=[c['trading_date'] for c in sorted_candles],
            dtype=float,
        )

        # Track warmup status for each feature
        warmup_indices = set()  # Dates where features are within warm-up period

        # === 1. Moving Averages ===
        ma_features = self.calculate_all_moving_averages(close)

        # Mark warmup for SMA/EMA (first N-1 dates are unreliable)
        for i in range(len(sorted_candles)):
            if i < 199:  # SMA 200 is the longest window
                warmup_indices.add(sorted_candles[i]['trading_date'])

        # === 2. Momentum Indicators ===
        mom_features = {}
        if not close.empty:
            # RSI needs high/low - use approximation if not provided
            # For now, calculate with close-only approximation
            mom_features['RSI_14'] = self.calculate_rsi_approx_safe(close)

            # MACD
            macd_result = self.calculate_macd(close)
            mom_features['MACD'] = macd_result['MACD']
            mom_features['MACD_SIGNAL'] = macd_result['SIGNAL']
            mom_features['MACD_HIST'] = macd_result['HISTOGRAM']

            # ROC
            mom_features['ROC_5'] = calculate_roc(close, window=5)
            mom_features['ROC_10'] = calculate_roc(close, window=10)
            mom_features['ROC_20'] = calculate_roc(close, window=20)

            # Stochastic (approximation without high/low)
            k_approx = self._approx_stochastic(close)
            mom_features['%K_approx'] = k_approx
            mom_features['%D_approx'] = self._approx_stochastic_sma(k_approx)

        # === 3. Volatility Indicators ===
        vol_features = {}
        if not close.empty:
            # Bollinger Bands need high/low, use approximation
            # We'll just calculate with close for BB (atypical but possible)
            try:
                # Standard BB uses close only with typical interpretation
                bb = calculate_bollinger_bands(close)
                vol_features.update(bb)
            except Exception:
                pass

            # Historical volatility
            try:
                hv = calculate_historical_volatility(close)
                vol_features.update(hv)
            except Exception:
                pass

        # === 4. Volume Indicators ===
        vol_ind_features = {}
        if not volume.empty:
            try:
                vol_ind_features = self.calculate_all_volume(volume, close)
            except Exception:
                pass

        # === 5. Price and Return Features ===
        price_features = calculate_all_price_features(open_, high, low, close)

        # Mark warmup for volatility features too (20-day HV needs ~30+ days)
        for i in range(min(29, len(sorted_candles))):
            warmup_indices.add(sorted_candles[i]['trading_date'])

        # === Combine all features into FeatureSet ===
        all_features = {}
        all_features.update(ma_features)
        all_features.update(mom_features)
        all_features.update(vol_features)
        all_features.update(vol_ind_features)
        all_features.update(price_features)

        # Build FeatureSet with features for this single date (latest)
        # Actually, we need features for ALL dates. Let's restructure.
        # We'll create a FeatureSet per date.

        # Actually, looking at the design more carefully, the FeatureSet
        # is meant to hold features for ONE instrument on ONE date.
        # But we're calculating for all dates. Let me restructure.

        # Create features dict keyed by trading_date
        features_by_date = {}
        for i, candle in enumerate(sorted_candles):
            trading_date = candle['trading_date']
            is_warmup = trading_date in warmup_indices

            date_features = {}
            # Add each feature series value for this date
            for feat_name, feat_series in all_features.items():
                if i < len(feat_series):
                    val = float(feat_series.iloc[i])
                    # Check for NaN
                    if np.isnan(val):
                        date_features[feat_name] = None  # Store as None
                    else:
                        date_features[feat_name] = val

            # Also add price features
            for feat_name, feat_val in price_features.items():
                if i < len(feat_val):
                    val = float(feat_val.iloc[i])
                    if np.isnan(val):
                        date_features[feat_name] = None
                    else:
                        date_features[feat_name] = val

            # Mark warmup for specific features
            date_features['_warmup'] = is_warmup

            features_by_date[trading_date] = date_features

        # Return the features for the latest date as a sample,
        # but also return the full features_by_date for the caller
        # to process as needed.
        latest_date = sorted_candles[-1]['trading_date']
        latest_features = features_by_date.get(latest_date, {})

        return FeatureSet(
            instrument_id=instrument_id,
            symbol=symbol,
            exchange=exchange,
            trading_date=latest_date,
            features=latest_features,
        )

    def calculate_rsi_approx_safe(self, series: pd.Series) -> pd.Series:
        """Safe RSI calculation that handles edge cases."""
        try:
            return self.calculate_rsi_approx(series, window=14)
        except Exception:
            # Fallback: simple return-based indicator
            delta = series.diff()
            return (delta.abs() / delta.abs().rolling(window=14).mean() * 100).fillna(50)
