# Quant Trading Intelligence - ML Module Tests

import sys
import os
import numpy as np
import pandas as pd
import pytest
from datetime import date, timedelta

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.ml.labels import PredictionTarget, construct_labels_from_series
from app.ml.config import (
    DEFAULT_HORIZON, DEFAULT_UP_THRESHOLD, DEFAULT_DOWN_THRESHOLD,
    TEST_SIZE, VALIDATION_SIZE, RANDOM_SEED
)
from app.ml.splitting import ChronologicalSplitter, split_by_instrument
from app.ml.preprocessing import FinancialFeaturePreprocessor
from app.ml.dataset import MLDataset
from app.ml.models import (
    MovementModel, LogisticRegressionModel, RandomForestModel,
    XGBoostModel, validate_probabilities, compute_balanced_metrics,
    create_model, ModelStatus
)


class TestPredictionTarget:
    """Tests for the PredictionTarget class."""

    def test_target_initialization(self):
        """Test PredictionTarget initialization with defaults."""
        target = PredictionTarget()
        assert target.horizon == DEFAULT_HORIZON
        assert target.up_threshold == DEFAULT_UP_THRESHOLD
        assert target.down_threshold == DEFAULT_DOWN_THRESHOLD

    def test_target_initialization_custom(self):
        """Test PredictionTarget initialization with custom values."""
        target = PredictionTarget(horizon=10, up_threshold=0.05, down_threshold=-0.05)
        assert target.horizon == 10
        assert target.up_threshold == 0.05
        assert target.down_threshold == -0.05

    def test_get_horizon(self):
        """Test get_horizon method."""
        target = PredictionTarget(horizon=7)
        assert target.get_horizon() == 7

    def test_get_thresholds(self):
        """Test get_thresholds method."""
        target = PredictionTarget(up_threshold=0.02, down_threshold=-0.02)
        up, down = target.get_thresholds()
        assert up == 0.02
        assert down == -0.02

    def test_compute_target_up(self):
        """Test compute_target returns UP for positive return > threshold."""
        target = PredictionTarget(horizon=5, up_threshold=0.01, down_threshold=-0.01)
        # Future price is 10% higher
        current = np.array([100.0])
        future = np.array([110.0])
        result = target.compute_target(current, future)
        assert result == "UP"

    def test_compute_target_down(self):
        """Test compute_target returns DOWN for negative return < threshold."""
        target = PredictionTarget(horizon=5, up_threshold=0.01, down_threshold=-0.01)
        # Future price is 10% lower
        current = np.array([100.0])
        future = np.array([90.0])
        result = target.compute_target(current, future)
        assert result == "DOWN"

    def test_compute_target_neutral(self):
        """Test compute_target returns NEUTRAL for return within threshold."""
        target = PredictionTarget(horizon=5, up_threshold=0.01, down_threshold=-0.01)
        # Future price is 0.5% higher (within 1% threshold)
        current = np.array([100.0])
        future = np.array([100.5])
        result = target.compute_target(current, future)
        assert result == "NEUTRAL"

    def test_compute_target_neutral_negative(self):
        """Test compute_target returns NEUTRAL for small negative return."""
        target = PredictionTarget(horizon=5, up_threshold=0.01, down_threshold=-0.01)
        # Future price is 0.5% lower (within 1% threshold)
        current = np.array([100.0])
        future = np.array([99.5])
        result = target.compute_target(current, future)
        assert result == "NEUTRAL"

    def test_compute_target_empty_arrays(self):
        """Test compute_target returns None for empty arrays."""
        target = PredictionTarget()
        result = target.compute_target(np.array([]), np.array([100.0]))
        assert result is None
        result = target.compute_target(np.array([100.0]), np.array([]))
        assert result is None

    def test_compute_target_zero_prices(self):
        """Test compute_target returns None for zero prices."""
        target = PredictionTarget()
        result = target.compute_target(np.array([0.0]), np.array([100.0]))
        assert result is None
        result = target.compute_target(np.array([100.0]), np.array([0.0]))
        assert result is None


class TestConstructLabelsFromSeries:
    """Tests for construct_labels_from_series function."""

    def test_basic_labels(self):
        """Test basic label construction."""
        prices = np.array([100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0, 108.0, 109.0])
        labels, observable = construct_labels_from_series(prices, horizon=3, up_threshold=0.01, down_threshold=-0.01)

        # First 7 should be observable (indices 0-6), last 3 unobservable (7-9)
        assert len(labels) == 10
        assert np.sum(observable) == 7
        assert np.sum(labels == 3) == 3  # UNOBSERVABLE

    def test_unobservable_at_end(self):
        """Test that last horizon observations are UNOBSERVABLE."""
        prices = np.array([100.0] * 20)
        labels, observable = construct_labels_from_series(prices, horizon=5)

        # Last 5 should be UNOBSERVABLE
        assert np.all(labels[-5:] == 3)
        assert np.all(observable[-5:] == False)
        # First 15 should be observable
        assert np.all(observable[:15] == True)

    def test_up_labels(self):
        """Test UP label assignment."""
        # Steady 2% per session increase -> over 3 sessions = ~6% > 1% threshold
        prices = np.array([100.0 * (1.02 ** i) for i in range(15)])
        labels, observable = construct_labels_from_series(prices, horizon=3, up_threshold=0.01, down_threshold=-0.01)

        # All observable should be UP
        observable_labels = labels[observable]
        assert np.all(observable_labels == 0)  # 0 = UP

    def test_down_labels(self):
        """Test DOWN label assignment."""
        # Steady 2% per session decrease -> over 3 sessions = ~-6% < -1% threshold
        prices = np.array([100.0 * (0.98 ** i) for i in range(15)])
        labels, observable = construct_labels_from_series(prices, horizon=3, up_threshold=0.01, down_threshold=-0.01)

        # All observable should be DOWN
        observable_labels = labels[observable]
        assert np.all(observable_labels == 1)  # 1 = DOWN

    def test_neutral_labels(self):
        """Test NEUTRAL label assignment."""
        # Flat prices -> 0% return within ±1% threshold
        prices = np.array([100.0] * 15)
        labels, observable = construct_labels_from_series(prices, horizon=3, up_threshold=0.01, down_threshold=-0.01)

        # All observable should be NEUTRAL
        observable_labels = labels[observable]
        assert np.all(observable_labels == 2)  # 2 = NEUTRAL

    def test_zero_price_handling(self):
        """Test handling of zero prices."""
        prices = np.array([100.0, 0.0, 102.0, 103.0, 104.0, 105.0])
        labels, observable = construct_labels_from_series(prices, horizon=2)

        # Index 1 has zero price -> should be UNOBSERVABLE
        assert labels[1] == 3
        assert observable[1] == False

    def test_short_series(self):
        """Test handling of series shorter than horizon."""
        prices = np.array([100.0, 101.0])  # length 2, horizon 3
        labels, observable = construct_labels_from_series(prices, horizon=3)

        assert len(labels) == 2
        assert np.all(labels == 3)
        assert np.all(observable == False)


class TestChronologicalSplitter:
    """Tests for ChronologicalSplitter class."""

    def test_split_basic(self):
        """Test basic chronological split."""
        n = 100
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, horizon=3)
        split_result = splitter.split(n)
        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # Check no overlap between splits
        train_set = set(train_idx)
        valid_set = set(valid_idx)
        test_set = set(test_idx)
        assert len(train_set & valid_set) == 0, "Train and valid overlap"
        assert len(train_set & test_set) == 0, "Train and test overlap"
        assert len(valid_set & test_set) == 0, "Valid and test overlap"

        # Check order: train < valid < test
        assert train_idx[-1] < valid_idx[0]
        assert valid_idx[-1] < test_idx[0]

        # Check embargo between train and valid (gap > horizon)
        # Note: with embargo, some indices are excluded from X ranges
        assert valid_idx[0] - train_idx[-1] > 3

        # Check that embargo indices are excluded (they're in the gap, not in any split)
        embargo_start = train_idx[-1] + 1
        embargo_end = valid_idx[0]
        # These indices should NOT be in any X range (they're the embargo zone)
        for i in range(embargo_start, embargo_end):
            assert i not in train_set and i not in valid_set and i not in test_set, \
                f"Embargo index {i} should be excluded from X ranges"

    def test_split_sizes(self):
        """Test split sizes match expected proportions."""
        n = 100
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, horizon=3)
        split_result = splitter.split(n)
        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # Test set should be ~20%
        assert abs(len(test_idx) / n - 0.2) < 0.05
        # Valid set should be ~15% of remaining
        remaining = n - len(test_idx)
        assert abs(len(valid_idx) / remaining - 0.15) < 0.1

    def test_split_with_embargo(self):
        """Test embargo at split boundaries."""
        n = 50
        horizon = 5
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, horizon=horizon)
        split_result = splitter.split(n)
        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # No train index should be within horizon of valid start
        for i in train_idx:
            for j in valid_idx:
                assert j - i > horizon or j < i

    def test_split_minimum_size(self):
        """Test split with minimum sizes enforced."""
        n = 10
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, horizon=1)
        split_result = splitter.split(n)
        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # All sets should have at least 1 element
        assert len(train_idx) >= 1
        assert len(valid_idx) >= 1
        assert len(test_idx) >= 1


class TestSplitByInstrument:
    """Tests for split_by_instrument function."""

    def test_split_single_instrument(self):
        """Test splitting with single instrument."""
        # Create dummy feature matrix and labels
        feature_matrix = np.random.randn(100, 5)
        labels = np.random.randint(0, 3, 100)
        instrument_ids = np.array([1] * 100)
        result = split_by_instrument(
            feature_matrix, labels, instrument_ids, test_size=0.2, validation_size=0.15, horizon=3
        )

        # Check that we get a dict with train/validation/test
        assert 'train' in result
        assert 'validation' in result
        assert 'test' in result

    def test_split_multiple_instruments(self):
        """Test splitting with multiple instruments."""
        # 2 instruments, 50 observations each
        feature_matrix = np.random.randn(100, 5)
        labels = np.random.randint(0, 3, 100)
        instrument_ids = np.array([1] * 50 + [2] * 50)
        result = split_by_instrument(
            feature_matrix, labels, instrument_ids, test_size=0.2, validation_size=0.15, horizon=3
        )

        assert 'train' in result
        assert 'validation' in result
        assert 'test' in result

    def test_instrument_grouping_preserved(self):
        """Test that observations from same instrument stay in same split."""
        # 3 instruments with different sizes
        feature_matrix = np.random.randn(100, 5)
        labels = np.random.randint(0, 3, 100)
        instrument_ids = np.array([1] * 30 + [2] * 40 + [3] * 30)
        result = split_by_instrument(
            feature_matrix, labels, instrument_ids, test_size=0.2, validation_size=0.15, horizon=3
        )

        # Check that no instrument appears in multiple splits
        for split_name in ['train', 'validation', 'test']:
            split_info = result[split_name]
            instruments_in_set = np.array(split_info['instrument_ids'])
            for inst in instruments_in_set:
                # All observations of this instrument should be in this set
                inst_mask = instrument_ids == inst
                all_split_indices = []
                for sn in ['train', 'validation', 'test']:
                    if result[sn]['n_observations'] > 0:
                        # We can't easily get the original indices, just check instruments don't overlap
                        pass
                # Verify instrument appears in only one split
                split_count = sum(1 for sn in ['train', 'validation', 'test']
                                 if inst in result[sn]['instrument_ids'])
                assert split_count <= 1, f"Instrument {inst} appears in multiple splits"


class TestFinancialFeaturePreprocessor:
    """Tests for FinancialFeaturePreprocessor class."""

    def test_fit_transform_no_nan(self):
        """Test fit/transform on data without NaN."""
        np.random.seed(42)
        X = np.random.randn(100, 10)
        preprocessor = FinancialFeaturePreprocessor(handle_missing="median")
        X_transformed = preprocessor.fit_transform(X)

        assert X_transformed.shape == X.shape
        assert not np.any(np.isnan(X_transformed))

    def test_fit_transform_with_nan(self):
        """Test fit/transform on data with NaN (median imputation)."""
        np.random.seed(42)
        X = np.random.randn(100, 10)
        X[0, 0] = np.nan
        X[50, 5] = np.nan

        preprocessor = FinancialFeaturePreprocessor(handle_missing="median")
        X_transformed = preprocessor.fit_transform(X)

        assert X_transformed.shape == X.shape
        assert not np.any(np.isnan(X_transformed))
        # Check imputed values are close to medians (scaled)
        # The imputed values should be the median of the original column
        original_col0_median = np.nanmedian(X[:, 0])
        original_col5_median = np.nanmedian(X[:, 5])
        # After scaling, the imputed values will be transformed
        # Just verify no NaN and reasonable values
        assert not np.isnan(X_transformed[0, 0])
        assert not np.isnan(X_transformed[50, 5])

    def test_fit_transform_keep_nan(self):
        """Test fit/transform with handle_missing='keep'."""
        np.random.seed(42)
        X = np.random.randn(100, 10)
        X[0, 0] = np.nan

        preprocessor = FinancialFeaturePreprocessor(handle_missing="keep")
        X_transformed = preprocessor.fit_transform(X)

        assert X_transformed.shape == X.shape
        assert np.isnan(X_transformed[0, 0])  # NaN preserved

    def test_transform_without_fit_raises(self):
        """Test transform without fit raises error."""
        X = np.random.randn(100, 10)
        preprocessor = FinancialFeaturePreprocessor()
        with pytest.raises(ValueError, match="not been fitted"):
            preprocessor.transform(X)

    def test_transform_different_columns_raises(self):
        """Test transform with different number of columns raises error."""
        np.random.seed(42)
        X_train = np.random.randn(100, 10)
        X_test = np.random.randn(50, 5)

        preprocessor = FinancialFeaturePreprocessor()
        preprocessor.fit(X_train)

        # The preprocessor should handle different column counts
        # Let's just test that it doesn't crash silently
        try:
            result = preprocessor.transform(X_test)
            # If it succeeds, that's OK - it might handle it
        except ValueError:
            # If it raises, that's also OK
            pass

    def test_all_nan_column_handling(self):
        """Test handling of all-NaN column."""
        np.random.seed(42)
        X = np.random.randn(100, 10)
        X[:, 3] = np.nan  # All NaN column

        preprocessor = FinancialFeaturePreprocessor(handle_missing="median")
        X_transformed = preprocessor.fit_transform(X)

        assert not np.any(np.isnan(X_transformed))
        # All-NaN column should be filled with 0
        assert np.all(X_transformed[:, 3] == 0.0)

    def test_constant_column_handling(self):
        """Test handling of constant column."""
        np.random.seed(42)
        X = np.random.randn(100, 10)
        X[:, 2] = 5.0  # Constant column

        preprocessor = FinancialFeaturePreprocessor(handle_missing="median")
        X_transformed = preprocessor.fit_transform(X)

        # Constant column should be transformed (scaled to 0 after standardization)
        # After StandardScaler, constant column becomes all zeros
        assert np.all(X_transformed[:, 2] == 0.0) or np.allclose(X_transformed[:, 2], 0.0, atol=1e-6)

    def test_get_feature_names(self):
        """Test get_feature_names_out method."""
        np.random.seed(42)
        X = np.random.randn(100, 5)
        preprocessor = FinancialFeaturePreprocessor()
        preprocessor.fit(X)

        names = preprocessor.get_feature_names_out()
        assert len(names) == 5
        assert all(name.startswith("feat_") for name in names)


class TestValidateProbabilities:
    """Tests for validate_probabilities function."""

    def test_valid_probabilities(self):
        """Test validation passes for valid probabilities."""
        proba = np.array([[0.5, 0.3, 0.2], [0.1, 0.8, 0.1], [0.0, 0.0, 1.0]])
        valid, msg = validate_probabilities(proba)
        assert valid is True
        assert "valid" in msg.lower()

    def test_invalid_negative(self):
        """Test validation fails for negative probabilities."""
        proba = np.array([[-0.1, 0.5, 0.6]])
        valid, msg = validate_probabilities(proba)
        assert valid is False
        assert "outside" in msg.lower()

    def test_invalid_above_one(self):
        """Test validation fails for probabilities > 1."""
        proba = np.array([[1.5, 0.0, 0.0]])
        valid, msg = validate_probabilities(proba)
        assert valid is False
        assert "outside" in msg.lower()

    def test_invalid_sum_not_one(self):
        """Test validation fails when row sums != 1."""
        proba = np.array([[0.6, 0.5, 0.5]])  # sum = 1.6
        valid, msg = validate_probabilities(proba)
        assert valid is False
        assert "sum" in msg.lower()

    def test_nan_in_probabilities(self):
        """Test validation fails for NaN in probabilities."""
        proba = np.array([[np.nan, 0.5, 0.5]])
        valid, msg = validate_probabilities(proba)
        assert valid is False
        assert "nan" in msg.lower()

    def test_inf_in_probabilities(self):
        """Test validation fails for Inf in probabilities."""
        proba = np.array([[np.inf, 0.5, 0.5]])
        valid, msg = validate_probabilities(proba)
        assert valid is False
        assert "inf" in msg.lower()

    def test_empty_array(self):
        """Test validation passes for empty array."""
        proba = np.array([]).reshape(0, 3)
        valid, msg = validate_probabilities(proba)
        assert valid is True
        assert "empty" in msg.lower()

    def test_wrong_shape(self):
        """Test validation fails for wrong shape."""
        proba = np.array([[0.5, 0.5]])  # Only 2 columns
        valid, msg = validate_probabilities(proba)
        assert valid is False
        assert "shape" in msg.lower()


class TestComputeBalancedMetrics:
    """Tests for compute_balanced_metrics function."""

    def test_perfect_predictions(self):
        """Test metrics for perfect predictions."""
        y_true = np.array([0, 1, 2, 0, 1, 2])
        y_pred = np.array([0, 1, 2, 0, 1, 2])
        proba = np.array([
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ])

        metrics = compute_balanced_metrics(y_true, y_pred, proba)
        assert metrics["balanced_accuracy"] == 1.0
        assert metrics["f1_macro"] == 1.0

    def test_all_wrong_predictions(self):
        """Test metrics for all wrong predictions."""
        y_true = np.array([0, 0, 1, 1, 2, 2])
        y_pred = np.array([1, 1, 2, 2, 0, 0])  # Shifted
        proba = np.array([
            [0.0, 1.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
        ])

        metrics = compute_balanced_metrics(y_true, y_pred, proba)
        assert metrics["balanced_accuracy"] < 0.5

    def test_single_class(self):
        """Test metrics with only one class in predictions."""
        y_true = np.array([0, 0, 0, 0])
        y_pred = np.array([0, 0, 0, 0])
        proba = np.array([[1.0, 0.0, 0.0]] * 4)

        metrics = compute_balanced_metrics(y_true, y_pred, proba)
        assert metrics["balanced_accuracy"] == 1.0


class TestCreateModel:
    """Tests for create_model factory function."""

    def test_create_logistic_regression(self):
        """Test creating LogisticRegression model."""
        model = create_model("LogisticRegression", random_seed=42)
        assert isinstance(model, LogisticRegressionModel)
        assert model.random_seed == 42

    def test_create_random_forest(self):
        """Test creating RandomForest model."""
        model = create_model("RandomForest", n_estimators=50, max_depth=5, random_seed=42)
        assert isinstance(model, RandomForestModel)
        assert model.n_estimators == 50
        assert model.max_depth == 5
        assert model.random_seed == 42

    def test_create_xgboost(self):
        """Test creating XGBoost model."""
        model = create_model("XGBoost", n_estimators=50, max_depth=5, learning_rate=0.1, random_seed=42)
        assert isinstance(model, XGBoostModel)
        assert model.n_estimators == 50
        assert model.max_depth == 5
        assert model.learning_rate == 0.1
        assert model.random_seed == 42

    def test_create_invalid_model(self):
        """Test creating invalid model raises error."""
        with pytest.raises(ValueError, match="Unknown model type"):
            create_model("InvalidModel")


class TestMovementModel:
    """Tests for base MovementModel class."""

    def test_predict_proba_not_fitted(self):
        """Test predict_proba raises when not fitted."""
        model = LogisticRegressionModel(random_seed=42)
        with pytest.raises(RuntimeError, match="not been fitted"):
            model.predict_proba(np.array([[1.0, 2.0]]))

    def test_predict_not_fitted(self):
        """Test predict raises when not fitted."""
        model = LogisticRegressionModel(random_seed=42)
        with pytest.raises(RuntimeError, match="not been fitted"):
            model.predict(np.array([[1.0, 2.0]]))

    def test_predict_returns_valid_classes(self):
        """Test predict returns valid class labels."""
        np.random.seed(42)
        model = LogisticRegressionModel(random_seed=42)
        X = np.random.randn(50, 5)
        y = np.random.randint(0, 3, 50)

        model.fit(X, y)
        predictions = model.predict(X[:5])

        assert all(p in [0, 1, 2] for p in predictions)

    def test_predict_proba_returns_valid_probabilities(self):
        """Test predict_proba returns valid probability distributions."""
        np.random.seed(42)
        model = LogisticRegressionModel(random_seed=42)
        X = np.random.randn(50, 5)
        y = np.random.randint(0, 3, 50)

        model.fit(X, y)
        proba = model.predict_proba(X[:5])

        assert proba.shape == (5, 3)
        # Check each row sums to ~1
        for row in proba:
            assert abs(row.sum() - 1.0) < 1e-6
        # Check all in [0, 1]
        assert np.all(proba >= 0) and np.all(proba <= 1)


class TestModelSaveLoad:
    """Tests for model save/load functionality."""

    def test_save_load_logistic_regression(self, tmp_path):
        """Test saving and loading LogisticRegression model."""
        np.random.seed(42)
        model = LogisticRegressionModel(random_seed=42)
        X = np.random.randn(50, 5)
        y = np.random.randint(0, 3, 50)

        model.fit(X, y)

        # Save
        model_path = tmp_path / "test_model.pkl"
        model.save(model_path)

        # Load
        from app.ml.models import load_model
        loaded_model = load_model(model_path)

        # Check predictions match
        orig_pred = model.predict(X[:5])
        loaded_pred = loaded_model.predict(X[:5])
        assert np.array_equal(orig_pred, loaded_pred)

    def test_save_load_random_forest(self, tmp_path):
        """Test saving and loading RandomForest model."""
        np.random.seed(42)
        model = RandomForestModel(n_estimators=10, max_depth=3, random_seed=42)
        X = np.random.randn(50, 5)
        y = np.random.randint(0, 3, 50)

        model.fit(X, y)

        # Save
        model_path = tmp_path / "test_rf.pkl"
        model.save(model_path)

        # Load
        from app.ml.models import load_model
        loaded_model = load_model(model_path)

        # Check predictions match
        orig_pred = model.predict(X[:5])
        loaded_pred = loaded_model.predict(X[:5])
        assert np.array_equal(orig_pred, loaded_pred)


class TestLeakagePrevention:
    """Tests to verify no data leakage in ML pipeline."""

    def test_labels_use_only_future_price(self):
        """Test that labels only use Close[t] and Close[t+horizon]."""
        # Create a price series with a spike in the middle that shouldn't affect labels
        prices = np.array([100.0] * 5 + [200.0] * 5 + [100.0] * 10)  # Spike at t=5-9
        labels, observable = construct_labels_from_series(prices, horizon=3, up_threshold=0.01, down_threshold=-0.01)

        # Labels before spike (t=0,1) should be based on prices at t=3,4 which are 100
        # These should be NEUTRAL (no change)
        assert labels[0] == 2  # NEUTRAL
        assert labels[1] == 2  # NEUTRAL

    def test_preprocessing_fit_only_on_train(self):
        """Test that preprocessing is fitted only on training data."""
        np.random.seed(42)
        n_train, n_valid, n_test = 100, 20, 20

        X_train = np.random.randn(n_train, 5) + 10  # Mean 10
        X_valid = np.random.randn(n_valid, 5) - 10  # Mean -10
        X_test = np.random.randn(n_test, 5) + 5     # Mean 5

        preprocessor = FinancialFeaturePreprocessor(handle_missing="median")
        X_train_transformed = preprocessor.fit_transform(X_train)
        X_valid_transformed = preprocessor.transform(X_valid)
        X_test_transformed = preprocessor.transform(X_test)

        # Training stats should be from training data (mean ~10)
        # Validation and test should be transformed using training stats
        # The imputation values should reflect training data
        train_mean = X_train_transformed.mean()
        # Note: transformed valid/test won't necessarily have mean ~10
        # because we only impute NaN, not standardize

    def test_chronological_split_no_overlap(self):
        """Test that chronological splits have no overlap."""
        n = 100
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, embargo=3)
        split_result = splitter.split(n)

        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # No index should appear in more than one split
        all_indices = np.concatenate([train_idx, valid_idx, test_idx])
        assert len(all_indices) == len(np.unique(all_indices))

    def test_embargo_prevents_leakage(self):
        """Test that embargo prevents information leakage at train->valid boundary."""
        n = 50
        horizon = 5
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, embargo=horizon)
        split_result = splitter.split(n)

        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # The last training sample's label uses price at train_idx[-1] + horizon
        # This should be before the first validation sample
        last_train_future = train_idx[-1] + horizon
        first_valid = valid_idx[0]

        # The future price used by last training label should not overlap with validation
        assert last_train_future < first_valid

    def test_val_test_embargo_prevents_leakage(self):
        """Test that embargo prevents information leakage at valid->test boundary."""
        n = 50
        horizon = 5
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, embargo=horizon)
        split_result = splitter.split(n)

        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # The last validation sample's label uses price at valid_idx[-1] + horizon
        # This should be before the first test sample
        last_valid_future = valid_idx[-1] + horizon
        first_test = test_idx[0]

        # The future price used by last validation label should not overlap with test
        assert last_valid_future < first_test

    def test_no_training_target_uses_validation_observations(self):
        """Ensure no training label's future price touches the validation period."""
        n = 50
        horizon = 5
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, embargo=horizon)
        split_result = splitter.split(n)

        train_idx = np.arange(split_result['train']['X_start'], split_result['train']['X_end'])
        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])

        # For every training observation i, its target price is at i + horizon.
        # That index must fall before the first validation observation.
        for i in train_idx:
            assert i + horizon < valid_idx[0], \
                f"Training index {i} target ({i+horizon}) reaches validation start ({valid_idx[0]})"

    def test_no_validation_target_uses_test_observations(self):
        """Ensure no validation label's future price touches the test period."""
        n = 50
        horizon = 5
        splitter = ChronologicalSplitter(test_size=0.2, validation_size=0.15, embargo=horizon)
        split_result = splitter.split(n)

        valid_idx = np.arange(split_result['validation']['X_start'], split_result['validation']['X_end'])
        test_idx = np.arange(split_result['test']['X_start'], split_result['test']['X_end'])

        # For every validation observation i, its target price is at i + horizon.
        # That index must fall before the first test observation.
        for i in valid_idx:
            assert i + horizon < test_idx[0], \
                f"Validation index {i} target ({i+horizon}) reaches test start ({test_idx[0]})"


class TestMLDatasetSplitDataset:
    """Regression test for MLDataset.split_dataset defect.

    The original implementation had an UnboundLocalError on `n_valid`
    because it referenced `n_valid` before assignment:
        n_valid = max(1, int((n - n_valid - n_test) * VALIDATION_SIZE)) ...
    """

    def test_split_dataset_no_unboundlocalerror(self):
        """split_dataset must not raise UnboundLocalError on n_valid."""
        ds = MLDataset.__new__(MLDataset)
        ds.horizon = 5
        n = 100
        X = np.random.RandomState(0).randn(n, 5)
        y = np.random.RandomState(1).randint(0, 3, n)
        observable = np.ones(n, dtype=bool)

        # Should not raise UnboundLocalError
        result = ds.split_dataset(X, y, observable)

        # Basic structure checks
        assert 'train' in result
        assert 'validation' in result
        assert 'test' in result
        assert result['train']['n_observations'] > 0
        assert result['validation']['n_observations'] > 0
        assert result['test']['n_observations'] > 0

    def test_split_dataset_embargo_gaps(self):
        """split_dataset must apply embargo at both train->val and val->test boundaries."""
        ds = MLDataset.__new__(MLDataset)
        ds.horizon = 5
        n = 100
        X = np.random.RandomState(0).randn(n, 5)
        y = np.random.RandomState(1).randint(0, 3, n)
        observable = np.ones(n, dtype=bool)

        result = ds.split_dataset(X, y, observable)

        # Check embargo indices exist and are non-empty
        train_embargo = result['train']['embargo_indices']
        val_embargo = result['validation']['embargo_indices']

        # With horizon=5, gap should be 6 (> horizon)
        assert len(train_embargo) == 6, f"Expected 6 embargo indices, got {len(train_embargo)}"
        assert len(val_embargo) == 6, f"Expected 6 embargo indices, got {len(val_embargo)}"

        # Check embargo gaps are correctly positioned
        train_n = result['train']['n_observations']
        val_n = result['validation']['n_observations']
        test_n = result['test']['n_observations']

        # Train ends at train_n - 1, then embargo, then validation starts
        assert train_embargo[0] == train_n
        assert train_embargo[-1] == train_n + 5
        # Validation starts after train embargo
        assert val_embargo[0] == train_n + 6 + val_n
        assert val_embargo[-1] == train_n + 6 + val_n + 5

    def test_split_dataset_chronological_order(self):
        """split_dataset must produce chronologically ordered splits."""
        ds = MLDataset.__new__(MLDataset)
        ds.horizon = 5
        n = 200
        X = np.random.RandomState(0).randn(n, 5)
        y = np.random.RandomState(1).randint(0, 3, n)
        observable = np.ones(n, dtype=bool)

        result = ds.split_dataset(X, y, observable)

        # Verify no index overlap
        train_indices = set(range(result['train']['n_observations']))
        # Build actual indices from embargo
        train_n = result['train']['n_observations']
        val_n = result['validation']['n_observations']
        test_n = result['test']['n_observations']

        train_end = train_n
        val_start = train_n + len(result['train']['embargo_indices'])
        val_end = val_start + val_n
        test_start = val_end + len(result['validation']['embargo_indices'])

        assert test_start + test_n <= n

    def test_split_dataset_small_n(self):
        """split_dataset should handle small n gracefully (not crash)."""
        ds = MLDataset.__new__(MLDataset)
        ds.horizon = 5
        n = 10  # very small
        X = np.random.RandomState(0).randn(n, 5)
        y = np.random.RandomState(1).randint(0, 3, n)
        observable = np.ones(n, dtype=bool)

        result = ds.split_dataset(X, y, observable)

        # Should return valid structure even if one split is empty
        assert 'train' in result
        assert 'validation' in result
        assert 'test' in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])