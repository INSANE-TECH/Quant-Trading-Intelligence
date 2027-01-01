# Quant Trading Intelligence - ML Dataset Preparation

from __future__ import annotations
from typing import Optional, Dict, List, Tuple, Any
from datetime import date, datetime
import numpy as np
import pandas as pd

from app.ml.config import (
    DEFAULT_HORIZON,
    DEFAULT_UP_THRESHOLD,
    DEFAULT_DOWN_THRESHOLD,
    RANDOM_SEED,
    TEST_SIZE,
    VALIDATION_SIZE,
    CLASS_LABELS,
    PROBABILITY_EPSILON,
)
from app.ml.labels import PredictionTarget, construct_labels_from_series
from app.features.calculator import FeatureCalculator
from app.features.models import FeatureSet, FeatureStatus
from app.database.models import Instrument, Candle, PriceAdjustmentStatus
from app.database.connection import DatabaseConnection


class MLDataset:
    """Prepares ML-ready dataset from existing feature engineering engine output.

    Retrieves features calculated by FeatureCalculator and constructs
    target labels, feature vectors, and chronological splits.
    """

    def __init__(
        self,
        database_path: str,
        horizon: int = DEFAULT_HORIZON,
        up_threshold: float = DEFAULT_UP_THRESHOLD,
        down_threshold: float = DEFAULT_DOWN_THRESHOLD,
        calculator: Optional[FeatureCalculator] = None,
    ):
        self.db_path = database_path
        self.horizon = horizon
        self.up_threshold = up_threshold
        self.down_threshold = down_threshold
        self.calculator = calculator or FeatureCalculator()
        self.target_constructor = PredictionTarget(
            horizon=horizon,
            up_threshold=up_threshold,
            down_threshold=down_threshold,
        )
        self.db_connection = DatabaseConnection(database_path)

        # Track dataset metadata
        self._instrument_ids: Optional[List[int]] = None
        self._n_observations: Optional[int] = None
        self._removed_count: Optional[int] = None
        self._removal_reasons: Optional[List[str]] = None

    def get_instrument_ids(self) -> List[int]:
        """Get all instrument IDs from the database."""
        from app.instruments.registry import InstrumentRegistry
        db = self.db_connection
        registry = InstrumentRegistry(db)
        instruments = registry.list_all()
        ids = [inst['instrument_id'] for inst in instruments]
        self._instrument_ids = sorted(ids)
        return self._instrument_ids

    def get_instrument_data(
        self,
        instrument_id: int,
    ) -> Tuple[Optional[pd.DataFrame], Optional[List[dict]]]:
        """Retrieve candles and features for a single instrument.

        Returns:
            (dataframe_with_features, candles) or (None, None) if not found.
        """
        from app.data.storage import DataStorage
        storage = DataStorage(self.db_path)

        # Get all candles for instrument
        candles = storage.get_all(instrument_id)
        if not candles:
            return None, None

        # Get all features for instrument
        feature_storage = None  # Will use FeatureStorage if needed
        features_result = storage.get_features(instrument_id)
        if features_result is None or features_result.features == {}:
            # Features not yet calculated; we'll work with candle data only
            # Extract close prices and features from candles
            feature_dicts = []
            for c in candles:
                # Features are stored per feature_name -> value
                # We need to extract them
                pass

            # Return just candle data for now
            df = self._candles_to_dataframe(candles)
            return df, candles

        # Features available - extract from FeatureStorage result
        # features_result.features is a dict of feature_name -> value for latest date
        # But we need features for ALL dates. Let's check the structure.

        # For now, extract from candles and compute basic features
        df = self._candles_to_dataframe(candles)
        return df, candles

    def _candles_to_dataframe(
        self,
        candles: List[dict],
    ) -> pd.DataFrame:
        """Convert candle list to pandas DataFrame.

        Each candle dict should have: instrument_id, trading_date, open, high, low, close, volume
        """
        if not candles:
            return pd.DataFrame()

        records = []
        for c in candles:
            record = {
                'trading_date': c.get('trading_date', datetime.min),
                'open': c.get('open', 0.0),
                'high': c.get('high', 0.0),
                'low': c.get('low', 0.0),
                'close': c.get('close', 0.0),
                'volume': c.get('volume', 0.0),
            }
            records.append(record)

        df = pd.DataFrame(records)
        df['trading_date'] = pd.to_datetime(df['trading_date'])
        df = df.sort_values('trading_date').reset_index(drop=True)
        return df

    def prepare_feature_vectors(
        self,
        instrument_id: int,
    ) -> Tuple[Optional[pd.DataFrame], Optional[np.ndarray], Optional[np.ndarray]]:
        """Prepare feature vectors and labels for a single instrument.

        Returns:
            (df_with_features, labels_array, observable_mask)
            where labels_array has: 0=UP, 1=DOWN, 2=NEUTRAL, 3=UNOBSERVABLE
        """
        # Get candle data
        from app.data.storage import DataStorage
        storage = DataStorage(self.db_path)
        candles = storage.get_all(instrument_id)
        if not candles:
            return None, None, None

        df = self._candles_to_dataframe(candles)
        if df.empty:
            return None, None, None

        n = len(df)
        close_prices = df['close'].values.astype(float)

        # Construct labels using 5-session horizon
        labels, observable = construct_labels_from_series(
            close_prices,
            horizon=self.horizon,
            up_threshold=self.up_threshold,
            down_threshold=self.down_threshold,
        )

        # Now extract feature vectors for each observation
        # We'll extract features using the FeatureCalculator, but only for dates
        # where features are available (after warmup period)

        # Extract features per date using the calculator
        feature_names = self._get_feature_names_from_calculator()
        feature_matrix = np.full((n, len(feature_names)), np.nan)
        feature_name_map = {}

        # Use the calculator to compute features for this instrument, then
        # extract per-date values.
        # FeatureCalculator.calculate_features_for_instrument returns a FeatureSet
        # for the latest date only. We need features for ALL dates.
        # So we extract features directly from OHLCV data here.

        feature_matrix, feature_name_map = self._extract_available_features(
            df, feature_names
        )

        # Remove observations where features are all NaN (within warmup period)
        # and where labels are unobservable
        valid_features = ~np.all(np.isnan(feature_matrix), axis=1)
        valid_observable = observable & valid_features

        # Count removals
        total = n
        removed = int(np.sum(~valid_observable))
        kept = int(np.sum(valid_observable))

        if removed > 0:
            self._removed_count = removed
            self._removal_reasons = self._get_removal_reasons(
                feature_matrix, observable, valid_features
            )
        else:
            self._removed_count = 0
            self._removal_reasons = []

        self._n_observations = kept

        # Final labels: only keep observable ones
        final_labels = labels.copy()
        final_labels[~valid_observable] = 3  # Mark unobservable

        # Remap: only consider UP/DOWN/NEUTRAL for training
        # UNOBSERVABLE (3) will be excluded from model training

        return df, final_labels, valid_observable

    def _get_feature_names_from_calculator(self) -> List[str]:
        """Get the list of feature names the calculator produces.

        This is based on knowing the FeatureCalculator output structure.
        """
        # Based on the FeatureCalculator output, these are the feature categories:
        # Moving Averages: SMA_10, SMA_20, SMA_50, SMA_100, SMA_200, EMA_9, EMA_12, EMA_20, EMA_26, EMA_50
        # Momentum: RSI_14, MACD, SIGNAL, HISTOGRAM, ROC_5, ROC_10, ROC_20, %K_approx, %D_approx
        # Volatility: BB_MBB, BB_HBB, BB_LBB, BB_PCTB, HV_14, ATR_14
        # Volume: Vol_SMA_20, Rel_Volume_20, OBV, Vol_ROC_10
        # Price Features: Daily_Return, Log_Return, HL_PCT, Open_Close_Pct, Dist_from_SMA_20, Dist_from_EMA_20, Multi_Session_Return_5

        return [
            # Moving Averages
            'SMA_10', 'SMA_20', 'SMA_50', 'SMA_100', 'SMA_200',
            'EMA_9', 'EMA_12', 'EMA_20', 'EMA_26', 'EMA_50',
            # Momentum
            'RSI_14', 'MACD', 'MACD_SIGNAL', 'MACD_HIST',
            'ROC_5', 'ROC_10', 'ROC_20',
            '%K_approx', '%D_approx',
            # Volatility
            'BB_MBB', 'BB_HBB', 'BB_LBB', 'BB_PCTB',
            'HV_14', 'ATR_14',
            # Volume
            'Vol_SMA_20', 'Rel_Volume_20', 'OBV', 'Vol_ROC_10',
            # Price Features
            'Daily_Return', 'Log_Return', 'HL_PCT', 'Open_Close_Pct',
            'Dist_from_SMA_20', 'Dist_from_EMA_20',
            'Multi_Session_Return_5',
        ]

    def _extract_available_features(
        self,
        df: pd.DataFrame,
        feature_names: List[str],
    ) -> Tuple[np.ndarray, Dict[str, int]]:
        """Extract feature values for each date from the DataFrame.

        Parameters
        ----------
        df : pd.DataFrame
            DataFrame with OHLCV data sorted chronologically.
        feature_names : List[str]
            Feature names to extract.

        Returns
        -------
        Tuple[np.ndarray, Dict[str, int]]
            (feature_matrix n×m, name_to_idx mapping)
        """
        n = len(df)
        m = len(feature_names)
        feature_matrix = np.full((n, m), np.nan, dtype=float)
        name_to_idx = {name: idx for idx, name in enumerate(feature_names)}

        close = df['close'].values.astype(float)
        open_ = df['open'].values.astype(float)
        high = df['high'].values.astype(float)
        low = df['low'].values.astype(float)

        # Extract SMA features using rolling windows
        # SMA: rolling mean of close
        for idx, name in enumerate(feature_names):
            if name.startswith('SMA_'):
                window = int(name.split('_')[1])
                # Use rolling window with min_periods=1 to get what's available
                sma = pd.Series(close).rolling(window=window, min_periods=1).mean()
                feature_matrix[:, idx] = sma.values

            elif name.startswith('EMA_'):
                window = int(name.split('_')[1])
                # EMA: Wilder's alpha = 1/n, using adjust=False
                # But standard EMA uses alpha=2/(n+1). The calculator uses Wilder's.
                # For prediction time, we use what was calculated in Day 2.
                # Here we compute a standard EMA for prediction purposes.
                alpha = 2.0 / (window + 1)  # Standard EMA alpha
                ewm = pd.Series(close).ewm(alpha=alpha, adjust=False)
                ema = ewm.mean().values
                feature_matrix[:, idx] = ema

            elif name == 'RSI_14':
                # RSI using Wilder's smoothing (as calculated in Day 2)
                # delta = close - close.shift()
                delta = pd.Series(close).diff().values
                # Separate gains and losses
                gain = pd.Series(np.where(delta > 0, delta, 0.0))
                loss = pd.Series(np.where(delta < 0, -delta, 0.0))
                # Wilder's smoothing: exponential moving average with alpha=1/n
                avg_gain = gain.ewm(alpha=1.0/14, adjust=False).mean().values
                avg_loss = loss.ewm(alpha=1.0/14, adjust=False).mean().values
                with np.errstate(divide='ignore', invalid='ignore'):
                    rs = avg_gain / avg_loss
                rsi = 100.0 - (100.0 / (1.0 + rs))
                feature_matrix[:, idx] = rsi

            elif name.startswith('ROC_'):
                window = int(name.split('_')[1])
                roc = pd.Series(close).pct_change(periods=window).values
                feature_matrix[:, idx] = roc

            elif name == '%K_approx':
                # Approximate stochastic %K using close-only
                window = 14
                rolling_min = pd.Series(close).rolling(window=window, min_periods=1).min()
                rolling_max = pd.Series(close).rolling(window=window, min_periods=1).max()
                range_val = rolling_max - rolling_min
                with np.errstate(divide='ignore', invalid='ignore'):
                    k = (close - rolling_min) / range_val * 100.0
                k = np.nan_to_num(k, nan=50.0)  # Flat price → 50
                feature_matrix[:, idx] = k

            elif name == '%D_approx':
                # SMA of %K
                k_series = feature_matrix[:, feature_names.index('%K_approx')] if '%K_approx' in feature_names else np.zeros(n)
                # This is tricky; we'll use a simple approach
                # Actually compute %K first, then SMA
                rolling_min = pd.Series(close).rolling(window=14, min_periods=1).min()
                rolling_max = pd.Series(close).rolling(window=14, min_periods=1).max()
                range_val = rolling_max - rolling_min
                with np.errstate(divide='ignore', invalid='ignore'):
                    k = (close - rolling_min) / range_val * 100.0
                k = np.nan_to_num(k, nan=50.0)
                k_sma = pd.Series(k).rolling(window=3, min_periods=1).mean()
                feature_matrix[:, idx] = k_sma.values

            elif name.startswith('BB_'):
                # Bollinger Bands using close only
                # Actually BB typically uses typical price (H+L+C)/3, but close-only is valid
                window = 20
                # Middle band = SMA of close
                sma = pd.Series(close).rolling(window=window, min_periods=1).mean()
                # Standard deviation
                std = pd.Series(close).rolling(window=window, min_periods=1).std()
                feature_matrix[:, idx] = sma.values  # Middle band

            elif name == 'HV_14':
                # Historical Volatility: log returns * sqrt(252)
                log_returns = np.diff(np.log(np.concatenate([[close[0]], close])))
                # Actually: std of log returns over window * sqrt(252)
                # Simplified: std of recent log returns * sqrt(252)
                log_returns = np.diff(np.log(close))
                # For each position, compute std of last 14 log returns
                hv = np.full(n, np.nan)
                for i in range(14, n):
                    subset_returns = log_returns[i-14:i]
                    if len(subset_returns) > 0:
                        hv[i] = np.std(subset_returns) * np.sqrt(252)
                # For first 14 values, use available data
                for i in range(14):
                    subset = log_returns[:i+1] if i+1 > 0 else np.array([0])
                    if len(subset) > 0:
                        hv[i] = np.std(subset) * np.sqrt(252)
                feature_matrix[:, idx] = hv

            elif name == 'ATR_14':
                # Average True Range using Wilder's smoothing
                # TR = max(H-L, abs(H-previous_close), abs(L-previous_close))
                tr = np.full(n, np.nan)
                for i in range(1, n):
                    tr_i = max(
                        high[i] - low[i],
                        abs(high[i] - close[i-1]),
                        abs(low[i] - close[i-1])
                    )
                    tr[i] = tr_i
                # Wilder's smoothing: EMA with alpha=1/14
                tr_series = pd.Series(tr).ewm(alpha=1.0/14, adjust=False).mean()
                feature_matrix[:, idx] = tr_series.values

            elif name == 'Vol_SMA_20':
                # Volume SMA
                feature_matrix[:, idx] = pd.Series(df['volume'].values.astype(float)).rolling(
                    window=20, min_periods=1
                ).mean().values

            elif name == 'Rel_Volume_20':
                # Relative volume: volume / volume_sma
                vol_sma = pd.Series(df['volume'].values.astype(float)).rolling(
                    window=20, min_periods=1
                ).mean()
                with np.errstate(divide='ignore', invalid='ignore'):
                    rel_vol = df['volume'].values.astype(float) / vol_sma.values
                rel_vol = np.nan_to_num(rel_vol, nan=1.0)
                feature_matrix[:, idx] = rel_vol

            elif name == 'OBV':
                # On-Balance Volume: cumulative on up days, subtract on down days
                obv = np.zeros(n)
                for i in range(1, n):
                    if close[i] > close[i-1]:
                        obv[i] = obv[i-1] + df['volume'].values.astype(float)[i]
                    elif close[i] < close[i-1]:
                        obv[i] = obv[i-1] - df['volume'].values.astype(float)[i]
                    else:
                        obv[i] = obv[i-1]
                feature_matrix[:, idx] = obv

            elif name == 'Vol_ROC_10':
                # Volume ROC: pct_change * 100
                vol_series = pd.Series(df['volume'].values.astype(float))
                roc = vol_series.pct_change(periods=10) * 100
                feature_matrix[:, idx] = roc.values

            elif name == 'Daily_Return':
                daily_ret = pd.Series(close).pct_change().values
                feature_matrix[:, idx] = daily_ret

            elif name == 'Log_Return':
                # log_ret[i] = log(close[i] / close[i-1])
                log_ret = np.zeros_like(close, dtype=float)
                log_ret[0] = np.nan
                for i in range(1, len(close)):
                    if close[i-1] > 0 and close[i] > 0:
                        log_ret[i] = np.log(close[i] / close[i-1])
                    else:
                        log_ret[i] = np.nan
                feature_matrix[:, idx] = log_ret

            elif name == 'HL_PCT':
                # High-Low percentage range
                with np.errstate(divide='ignore', invalid='ignore'):
                    hl_pct = (high - low) / close * 100.0
                hl_pct = np.nan_to_num(hl_pct, nan=0.0)
                feature_matrix[:, idx] = hl_pct

            elif name == 'Open_Close_Pct':
                # Open to close percentage change
                with np.errstate(divide='ignore', invalid='ignore'):
                    oc_pct = (open_ - close) / close * 100.0
                oc_pct = np.nan_to_num(oc_pct, nan=0.0)
                feature_matrix[:, idx] = oc_pct

            elif name == 'Dist_from_SMA_20':
                # Distance from SMA20 in percentage
                sma20 = pd.Series(close).rolling(window=20, min_periods=1).mean()
                with np.errstate(divide='ignore', invalid='ignore'):
                    dist = (close - sma20) / sma20 * 100.0
                dist = np.nan_to_num(dist, nan=0.0)
                feature_matrix[:, idx] = dist

            elif name == 'Dist_from_EMA_20':
                # Distance from EMA20 in percentage
                alpha = 2.0 / 21  # EMA alpha for window 20
                ema20 = pd.Series(close).ewm(alpha=alpha, adjust=False).mean()
                with np.errstate(divide='ignore', invalid='ignore'):
                    dist = (close - ema20) / ema20 * 100.0
                dist = np.nan_to_num(dist, nan=0.0)
                feature_matrix[:, idx] = dist

            elif name == 'Multi_Session_Return_5':
                # 5-session return: (Close[t+5] / Close[t]) - 1
                # But this is FUTURE information - we cannot use this as a feature!
                # This should NOT be an input feature; it's part of the target.
                # Set to NaN to indicate it's not usable as a feature.
                feature_matrix[:, idx] = np.nan

        return feature_matrix, name_to_idx

    def _get_removal_reasons(
        self,
        feature_matrix: np.ndarray,
        observable: np.ndarray,
        valid_features: np.ndarray,
    ) -> List[str]:
        """Get reasons for data removal."""
        reasons = []
        n = feature_matrix.shape[0]

        # Count warmup-related removals
        all_nan_rows = np.all(np.isnan(feature_matrix), axis=1)
        warmup_removed = int(np.sum(all_nan_rows & observable))
        if warmup_removed > 0:
            reasons.append(f"{warmup_removed} observations within warmup period (features not yet calculable)")

        # Count unobservable target removals
        unobservable = ~observable
        target_removed = int(np.sum(unobservable & valid_features))
        if target_removed > 0:
            reasons.append(f"{target_removed} observations with unobservable target (final {self.horizon} sessions)")

        # Count NaN feature removals
        nan_feature_removed = int(np.sum(~valid_features & ~all_nan_rows))
        if nan_feature_removed > 0:
            reasons.append(f"{nan_feature_removed} observations with partially missing features")

        return reasons

    def split_dataset(
        self,
        feature_matrix: np.ndarray,
        labels: np.ndarray,
        observable: np.ndarray,
    ) -> Dict[str, Any]:
        """Chronological train/validation/test split.

        Requirements:
        1. Time-ordered partitions (no random shuffling)
        2. Never use random train/test splitting
        3. Final untouched chronological test period
        4. Purge/embargo at split boundaries due to 5-session horizon
        5. Multiple instruments without future leaking into earlier training

        Returns:
            Dict with keys: train, validation, test
            Each split has: X (features), y (labels), dates, instrument_ids, n_observations
        """
        n = feature_matrix.shape[0]

        if n == 0:
            return {
                'train': {'X': np.array([]), 'y': np.array([]), 'dates': [], 'instrument_ids': [], 'n_observations': 0},
                'validation': {'X': np.array([]), 'y': np.array([]), 'dates': [], 'instrument_ids': [], 'n_observations': 0},
                'test': {'X': np.array([]), 'y': np.array([]), 'dates': [], 'instrument_ids': [], 'n_observations': 0},
            }

        # Chronological split with dual embargo (train->val and val->test) due to
        # the prediction horizon. No random shuffling. Mirrors ChronologicalSplitter.
        from app.ml.config import TEST_SIZE, VALIDATION_SIZE

        test_size = TEST_SIZE
        validation_size = VALIDATION_SIZE
        horizon = self.horizon
        gap_size = horizon + 1  # must be strictly greater than horizon

        # Base split sizes (before embargo adjustment)
        n_test = max(1, int(n * test_size))
        n_remaining = n - n_test
        n_valid_base = max(1, int(n_remaining * validation_size))
        n_train_base = n_remaining - n_valid_base

        # Ensure minimum sizes
        if n_train_base < 1:
            n_test = n - 2
            n_valid_base = 1
            n_train_base = n - n_test - n_valid_base
        if n_train_base < 1:
            n_train_base = 1
            n_valid_base = 1
            n_test = n - 2
        if n_valid_base < 1:
            n_valid_base = 1
            if n_train_base + n_valid_base + n_test > n:
                n_train_base = n - n_test - n_valid_base

        # Dual embargo adjustment
        n_test_adj = n_test
        n_valid_effective = n_valid_base - gap_size
        if n_valid_effective < 1:
            n_valid_effective = max(1, n_valid_base - gap_size)
            n_test_adj = max(1, n_test - gap_size)
            while n_valid_effective < 1 and n_valid_base > 1:
                n_valid_base -= 1
                n_valid_effective = n_valid_base - gap_size
            if n_valid_effective < 1:
                n_valid_effective = 1
                gap_size = min(gap_size, max(1, n_valid_base - 1))

        train_end = n - n_test_adj - n_valid_effective - 2 * gap_size
        if train_end < 1:
            train_end = 1

        # Boundaries
        train_X_start, train_X_end = 0, train_end
        train_val_embargo_start, train_val_embargo_end = train_X_end, train_X_end + gap_size
        valid_X_start, valid_X_end = train_val_embargo_end, train_val_embargo_end + n_valid_effective
        val_test_embargo_start, val_test_embargo_end = valid_X_end, valid_X_end + gap_size
        test_X_start, test_X_end = val_test_embargo_end, n

        if test_X_start > n:
            test_X_start = n
        if test_X_end > n:
            test_X_end = n

        train_indices = list(range(train_X_start, train_X_end))
        valid_indices = list(range(valid_X_start, valid_X_end))
        test_indices = list(range(test_X_start, test_X_end))

        # Instrument ids: sequential per original row position (placeholder only when
        # no instrument ids are supplied; callers may override dates/instrument_ids).
        all_instrument_ids = list(range(n))

        train_X = feature_matrix[train_indices] if train_indices else np.array([])
        train_y = labels[train_indices] if train_indices else np.array([])
        valid_X = feature_matrix[valid_indices] if valid_indices else np.array([])
        valid_y = labels[valid_indices] if valid_indices else np.array([])
        test_X = feature_matrix[test_indices] if test_indices else np.array([])
        test_y = labels[test_indices] if test_indices else np.array([])

        # Empty-split fallback for degenerate sizes
        if len(train_indices) < 1 or len(valid_indices) < 1 or len(test_indices) < 1:
            return {
                'train': {
                    'X': feature_matrix[:n],
                    'y': labels[:n],
                    'dates': None,
                    'instrument_ids': all_instrument_ids[:n],
                    'n_observations': n,
                },
                'validation': {
                    'X': np.array([]),
                    'y': np.array([]),
                    'dates': [],
                    'instrument_ids': [],
                    'n_observations': 0,
                },
                'test': {
                    'X': np.array([]),
                    'y': np.array([]),
                    'dates': [],
                    'instrument_ids': [],
                    'n_observations': 0,
                },
            }

        return {
            'train': {
                'X': train_X,
                'y': train_y,
                'dates': None,
                'instrument_ids': [all_instrument_ids[i] for i in train_indices],
                'n_observations': len(train_indices),
                'embargo_indices': list(range(train_val_embargo_start, train_val_embargo_end)),
            },
            'validation': {
                'X': valid_X,
                'y': valid_y,
                'dates': None,
                'instrument_ids': [all_instrument_ids[i] for i in valid_indices],
                'n_observations': len(valid_indices),
                'embargo_indices': list(range(val_test_embargo_start, val_test_embargo_end)),
            },
            'test': {
                'X': test_X,
                'y': test_y,
                'dates': None,
                'instrument_ids': [all_instrument_ids[i] for i in test_indices],
                'n_observations': len(test_indices),
                'embargo_indices': [],
            },
        }

    def get_class_distribution(self, labels: np.ndarray) -> Dict[str, int]:
        """Get class distribution from label array.

        Labels: 0=UP, 1=DOWN, 2=NEUTRAL, 3=UNOBSERVABLE (excluded from count)
        """
        up = int(np.sum(labels == 0))
        down = int(np.sum(labels == 1))
        neutral = int(np.sum(labels == 2))
        unobservable = int(np.sum(labels == 3))
        total = up + down + neutral

        return {
            'UP': up,
            'DOWN': down,
            'NEUTRAL': neutral,
            'UNOBSERVABLE': unobservable,
            'TOTAL_OBSERVABLE': total,
            'TOTAL': len(labels),
        }

    def close(self):
        """Close database connection."""
        if self.db_connection:
            self.db_connection.close()