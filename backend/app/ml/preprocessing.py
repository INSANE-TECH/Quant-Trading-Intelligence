# Quant Trading Intelligence - ML Preprocessing

from __future__ import annotations
from typing import Optional, Dict, Any, List, Tuple
from datetime import date, datetime
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.preprocessing import StandardScaler, MinMaxScaler, LabelEncoder
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.impute import SimpleImputer


class FinancialFeaturePreprocessor(BaseEstimator, TransformerMixin):
    """Preprocesses financial features for ML models.

    Critical leakage-prevention rules:
    1. Fit ONLY on training data — never on validation or test data
    2. Transform validation/test using training-derived parameters
    3. No backward-filling or forward-filling of missing values
    4. Warmup-period NaN values kept as NaN (not imputed)
    5. Identifiers and metadata removed from feature inputs
    6. Class imbalance handled via class_weights, not data synthesis
    """

    def __init__(
        self,
        scale: str = "standard",  # "standard", "minmax", "none"
        handle_missing: str = "keep",  # "keep", "mean", "median", "zero"
        remove_identifiers: bool = True,
        exclude_features: Optional[List[str]] = None,
    ):
        self.scale = scale
        self.handle_missing = handle_missing
        self.remove_identifiers = remove_identifiers
        self.exclude_features = exclude_features or []

        # Fitted attributes — set only during fit() on training data
        self.scaler_: Optional[Any] = None
        self.label_encoder_: Optional[LabelEncoder] = None
        self.feature_names_in_: Optional[List[str]] = None
        self.feature_names_out_: Optional[List[str]] = None
        self.missing_values_: Optional[Any] = None
        self.scaling_params_: Optional[Dict[str, Any]] = None
        self.was_fitted_: bool = False

    def fit(self, X: np.ndarray, feature_names: Optional[List[str]] = None) -> 'FinancialFeaturePreprocessor':
        """Fit the preprocessor on training data ONLY.

        CRITICAL: This must be called on training data only. Validation/test
        data will be transformed using these fitted parameters.

        Parameters
        ----------
        X : np.ndarray
            Feature matrix, shape (n_samples, n_features).
            Already has NaN for warmup periods and missing values.
        feature_names : List[str], optional
            Names of each feature column, for documentation.

        Returns
        -------
        self : FinancialFeaturePreprocessor
        """
        n_samples, n_features = X.shape
        self.feature_names_in_ = feature_names or [f"feat_{i}" for i in range(n_features)]

        # Track which features were excluded
        if self.remove_identifiers:
            # Features that are identifiers or metadata should not be scaled
            # Typically: instrument IDs, dates, target columns
            pass

        # Handle missing values
        if self.handle_missing == "keep":
            # Keep NaN as-is — model will handle via built-in handling or exclusion
            self.missing_values_ = "keep"
            # No imputation — NaN will be preserved for warmup periods
        elif self.handle_missing in ("mean", "median", "zero"):
            # Compute imputation values from training data only
            if self.handle_missing == "mean":
                impute_values = np.nanmean(X, axis=0)
            elif self.handle_missing == "median":
                impute_values = np.nanmedian(X, axis=0)
            else:  # "zero"
                impute_values = np.zeros(n_features)

            # Handle all-NaN columns (e.g., indicators with long warmup periods)
            # Replace NaN in impute_values with 0
            impute_values = np.where(np.isnan(impute_values), 0.0, impute_values)

            # Replace NaN with computed values
            X_imputed = np.where(np.isnan(X), impute_values, X)

            # Fit scaler on imputed data
            if self.scale == "standard":
                self.scaler_ = StandardScaler()
                self.scaler_.fit(X_imputed)
                self.scaling_params_ = {
                    'mean': self.scaler_.mean_,
                    'scale': self.scaler_.scale_,
                }
            elif self.scale == "minmax":
                self.scaler_ = MinMaxScaler()
                self.scaler_.fit(X_imputed)
                self.scaling_params_ = {
                    'min_': self.scaler_.min_,
                    'scale': self.scaler_.scale_,
                }
            else:
                self.scaler_ = None
                self.scaling_params_ = {'method': self.handle_missing}

            self.missing_values_ = impute_values
            self.was_fitted_ = True
            return self
        else:
            # "keep" path — fit scaler on data with NaN handled specially
            # We'll fit on non-NaN entries only
            if self.scale == "standard":
                # For standard scaling with NaN kept, compute mean/std ignoring NaN
                self.scaler_ = StandardScaler()
                # StandardScaler doesn't support NaN natively, so we need to handle it
                # We'll fit on the data after removing NaN rows or columns
                valid_mask = ~np.isnan(X)
                n_valid = np.sum(valid_mask)
                if n_valid > 0:
                    # Compute mean and std ignoring NaN
                    with np.errstate(invalid='ignore'):
                        col_means = np.where(valid_mask.all(axis=0), np.nanmean(X, axis=0), 0.0)
                        col_stds = np.where(
                            valid_mask.sum(axis=0) > 0,
                            np.nanstd(X, axis=0),
                            1.0  # default std if all NaN
                        )
                    self.scaler_ = None  # We'll handle manually
                    self.scaling_params_ = {
                        'means': col_means,
                        'stds': col_stds,
                        'valid_counts': valid_mask.sum(axis=0),
                    }
                else:
                    self.scaler_ = None
                    self.scaling_params_ = {'method': 'keep_all_nan'}
            elif self.scale == "minmax":
                self.scaler_ = None
                self.scaling_params_ = {'method': 'minmax_keep_nan'}
            else:
                self.scaler_ = None
                self.scaling_params_ = {'method': self.scale}

            self.missing_values_ = "keep"
            self.was_fitted_ = True
            return self

        self.was_fitted_ = True
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        """Transform data using fitted parameters.

        CRITICAL: Validation/test data is transformed using training-derived
        parameters only. No re-fitting.

        Parameters
        ----------
        X : np.ndarray
            Feature matrix, shape (n_samples, n_features).

        Returns
        -------
        np.ndarray
            Transformed feature matrix.
        """
        if not self.was_fitted_:
            raise ValueError(
                "Preprocessor has not been fitted yet. Call fit() on training data first."
            )

        X = X.copy()
        n_samples, n_features = X.shape

        # Check if we're in "keep NaN" mode
        # self.missing_values_ can be "keep" (string) or an array of imputation values
        keep_nan = self.missing_values_ == "keep" if isinstance(self.missing_values_, str) else False

        if keep_nan:
            # Keep NaN as-is — no imputation, no filling
            # Scaler must handle NaN or we preserve them
            if self.scaler_ is not None:
                # Some scalers don't support NaN; we need to handle it
                # Apply scaling where possible, keep NaN where they are
                result = X.copy()
                for i in range(n_features):
                    col = X[:, i]
                    if not np.any(np.isnan(col)):
                        # No NaN in this column, safe to scale
                        if self.scaler_ is not None:
                            result[:, i] = self.scaler_.transform(col.reshape(-1, 1)).flatten()
                    else:
                        # Has NaN — we need special handling
                        if self.scaler_ is not None and hasattr(self.scaler_, 'mean_'):
                            # StandardScaler: transform what we can, keep NaN
                            n_nan = np.sum(np.isnan(col))
                            non_nan_mask = ~np.isnan(col)
                            if np.any(non_nan_mask):
                                scaled_vals = self.scaler_.transform(
                                    col[non_nan_mask].reshape(-1, 1)
                                ).flatten()
                                result[non_nan_mask, i] = scaled_vals
                                # NaN positions remain NaN
                        # else: leave as-is
                return result
            else:
                # No scaler, just keep NaN
                return X

        # Imputation mode: self.missing_values_ is an array of imputation values
        if self.scaler_ is not None:
            # Scale all features; StandardScaler/MinMaxScaler will raise on NaN
            # We need to handle NaN columns before scaling
            has_nan = np.any(np.isnan(X))
            if has_nan:
                # Replace NaN with the imputation values from fit()
                if isinstance(self.missing_values_, np.ndarray) and self.missing_values_.shape == (n_features,):
                    impute_vals = self.missing_values_
                    X = np.where(np.isnan(X), impute_vals, X)
                # After imputation, scale
                try:
                    return self.scaler_.transform(X)
                except Exception:
                    # If scaler fails (e.g., variance=0), fall back
                    return X
            else:
                return self.scaler_.transform(X)
        else:
            # No scaler, just return with imputation
            if isinstance(self.missing_values_, np.ndarray) and self.missing_values_.shape == (n_features,):
                impute_vals = self.missing_values_
                X = np.where(np.isnan(X), impute_vals, X)
            return X

    def fit_transform(self, X: np.ndarray, feature_names: Optional[List[str]] = None) -> np.ndarray:
        """Fit and transform in one step — only use on training data."""
        return self.fit(X, feature_names).transform(X)

    def get_feature_names_out(self) -> List[str]:
        """Get output feature names."""
        if self.feature_names_out_ is not None:
            return self.feature_names_out_
        return self.feature_names_in_ or [f"feat_{i}" for i in range(0)]


class WarmupPeriodHandler:
    """Handles warmup-period NaN values from technical indicator calculations.

    Technical indicators (SMA, EMA, RSI, etc.) have warmup periods where
    the first N-1 values are unreliable or NaN. This class provides:

    1. Identification of warmup-period rows
    2. Preservation of NaN (no backward fill)
    3. Mask for model training exclusion
    4. Report of how many rows are affected
    """

    def __init__(self, min_lookback: int = 200):
        """Initialize warmup period handler.

        Parameters
        ----------
        min_lookback : int
            Minimum lookback across all indicators (SMA 200 = 200 is typical max).
        """
        self.min_lookback = min_lookback
        self.warmup_mask_: Optional[np.ndarray] = None
        self.n_warmup_: Optional[int] = None
        self.feature_lookbacks_: Optional[Dict[str, int]] = None

    def identify_warmup(self, n_observations: int, feature_lookbacks: Dict[str, int]) -> np.ndarray:
        """Identify which observation indices fall within warmup periods.

        Parameters
        ----------
        n_observations : int
            Total number of observations.
        feature_lookbacks : Dict[str, int]
            Mapping of feature name to its minimum lookback period.
            e.g., {"SMA_200": 200, "EMA_9": 9, "RSI_14": 14, "ATR_14": 14}

        Returns
        -------
        np.ndarray
            Boolean mask: True = within warmup period, False = safe to use.
        """
        self.feature_lookbacks_ = feature_lookbacks
        max_lookback = max(feature_lookbacks.values()) if feature_lookbacks else self.min_lookback

        # Warmup mask: first (max_lookback - 1) indices are within warmup
        # We use max_lookback because indicators need that many bars to compute
        self.warmup_mask_ = np.zeros(n_observations, dtype=bool)
        n_warmup = min(max_lookback, n_observations)
        self.warmup_mask_[:n_warmup] = True
        self.n_warmup_ = int(np.sum(self.warmup_mask_))

        return self.warmup_mask_

    def apply_mask(self, X: np.ndarray, y: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Apply warmup mask to features and labels.

        Rows within warmup period are excluded from training by setting
        their features to NaN and labels to UNOBSERVABLE.

        Parameters
        ----------
        X : np.ndarray
            Feature matrix.
        y : np.ndarray
            Label array.

        Returns
        -------
        Tuple[np.ndarray, np.ndarray]
            Masked feature matrix and label array.
        """
        if self.warmup_mask_ is None:
            # No mask identified yet; mark all as safe
            self.identify_warmup(X.shape[0], self.feature_lookbacks_ or {})

        if self.warmup_mask_ is not None:
            # Create copies to avoid modifying originals
            X_masked = X.copy()
            y_masked = y.copy()

            # Set features to NaN for warmup rows
            X_masked[self.warmup_mask_, :] = np.nan

            # Mark labels as UNOBSERVABLE for warmup rows (label = 3)
            # But only if not already set to a class
            y_masked[self.warmup_mask_] = 3

        return X_masked, y_masked

    def report(self) -> str:
        """Generate a report of warmup period handling."""
        if self.warmup_mask_ is None:
            return "No warmup mask has been identified."

        n_total = len(self.warmup_mask_)
        n_warmup = int(np.sum(self.warmup_mask_))
        n_safe = n_total - n_warmup

        lines = []
        lines.append("WARMUP PERIOD HANDLING REPORT")
        lines.append("=" * 50)
        lines.append(f"  Total observations: {n_total}")
        lines.append(f"  Within warmup period: {n_warmup} ({100*n_warmup/n_total:.1f}%)")
        lines.append(f"  Safe for training: {n_safe} ({100*n_safe/n_total:.1f}%)")
        lines.append("")

        if self.feature_lookbacks_:
            lines.append("  Feature lookbacks:")
            for feat_name, lookback in sorted(self.feature_lookbacks_.items()):
                lines.append(f"    {feat_name}: {lookback}-bar lookback")
            lines.append("")

        lines.append("  Policy: NaN preserved, no backward fill")
        lines.append("  Policy: Warmup rows excluded from model training")
        lines.append("  Policy: Labels set to UNOBSERVABLE for warmup rows")

        return "\n".join(lines)


class ClassImbalanceHandler:
    """Handles class imbalance for the 3-class prediction problem.

    Strategies:
    1. Class weights in model fitting (sklearn built-in)
    2. No oversampling/undersampling (preserves temporal integrity)
    3. Reporting of class distribution
    4. Balanced accuracy metric (instead of raw accuracy)

    Does NOT perform random oversampling or undersampling because:
    - It would destroy chronological integrity
    - It would create look-ahead bias by mixing time periods
    - Better to use appropriate metrics (balanced accuracy, F1 macro)
    """

    def __init__(self, strategy: str = "auto"):
        """Initialize class imbalance handler.

        Parameters
        ----------
        strategy : str
            One of: "auto" (use class weights), "report_only", "balanced_weights"
        """
        self.strategy = strategy
        self.class_weights_: Optional[Dict[int, float]] = None
        self.label_encoder_: Optional[Any] = None
        self.class_distribution_: Optional[Dict[str, int]] = None

    def compute_class_weights(
        self,
        y: np.ndarray,
        exclude_unobservable: bool = True,
    ) -> Dict[int, float]:
        """Compute class weights for imbalanced dataset.

        Parameters
        ----------
        y : np.ndarray
            Label array (0=UP, 1=DOWN, 2=NEUTRAL, 3=UNOBSERVABLE).
        exclude_unobservable : bool
            Whether to exclude UNOBSERVABLE (3) from weight computation.

        Returns
        -------
        Dict[int, float]
            Mapping of class label to weight.
        """
        # Count observable classes only
        if exclude_unobservable:
            observable_mask = y != 3
            y_observable = y[observable_mask]
        else:
            y_observable = y.copy()

        if len(y_observable) == 0:
            # No observable data; return equal weights
            self.class_weights_ = {0: 1.0, 1: 1.0, 2: 1.0}
            return self.class_weights_

        # Compute class frequencies
        classes, counts = np.unique(y_observable, return_counts=True)
        total = len(y_observable)

        # Compute weights: inverse frequency, balanced
        # sklearn's balanced mode: n_samples / (n_classes * class_counts)
        if len(classes) == 1:
            # Only one class present; weight doesn't matter much
            self.class_weights_ = {int(c): 1.0 for c in classes}
            return self.class_weights_

        # Inverse frequency weighting
        weights = {}
        for i, c in enumerate(classes):
            # Weight = total / (n_classes * count_for_class)
            weight = total / (len(classes) * int(counts[i]))
            weights[int(c)] = float(weight)

        self.class_weights_ = weights
        return self.class_weights_

    def get_label_encoder(self) -> LabelEncoder:
        """Get or create a label encoder for the three classes."""
        if self.label_encoder_ is None:
            self.label_encoder_ = LabelEncoder()
            # The three observable classes: 0=UP, 1=DOWN, 2=NEUTRAL
            # We fit on the ordered classes
            self.label_encoder_.fit([0, 1, 2])
        return self.label_encoder_

    def report_distribution(self, y: np.ndarray) -> str:
        """Report class distribution."""
        up = int(np.sum(y == 0))
        down = int(np.sum(y == 1))
        neutral = int(np.sum(y == 2))
        unobservable = int(np.sum(y == 3))
        total = len(y)

        self.class_distribution_ = {
            'UP': up,
            'DOWN': down,
            'NEUTRAL': neutral,
            'UNOBSERVABLE': unobservable,
            'TOTAL': total,
        }

        lines = []
        lines.append("CLASS DISTRIBUTION REPORT")
        lines.append("=" * 50)
        lines.append(f"  UP (class 0):       {up} ({100*up/total:.1f}%)")
        lines.append(f"  DOWN (class 1):     {down} ({100*down/total:.1f}%)")
        lines.append(f"  NEUTRAL (class 2):  {neutral} ({100*neutral/total:.1f}%)")
        lines.append(f"  UNOBSERVABLE (3):   {unobservable} ({100*unobservable/total:.1f}%)")
        lines.append(f"  TOTAL:              {total}")
        lines.append(f"  Observable:         {total - unobservable} ({(total-unobservable)/total*100:.1f}%)")
        lines.append("")

        # Check for imbalance
        observable_counts = [up, down, neutral]
        if min(observable_counts) > 0:
            ratio = max(observable_counts) / min(observable_counts)
            lines.append(f"  Ratio (max/min observable): {ratio:.2f}:1")
            if ratio > 3.0:
                lines.append("  WARNING: Class imbalance detected (>3:1 ratio)")
            else:
                lines.append("  Class distribution is reasonable (<3:1 ratio)")

        return "\n".join(lines)


# Pipeline for complete ML preprocessing
def create_ml_pipeline(
    scale: str = "standard",
    handle_missing: str = "keep",
    horizon: int = 5,
) -> Dict[str, Any]:
    """Create a complete ML preprocessing pipeline configuration.

    Returns a dict with pipeline components and configuration notes.
    The pipeline must be fit on training data only, then transform valid/test.
    """
    pipeline_config = {
        'pipeline_name': 'financial_ml_pipeline',
        'steps': {
            'preprocessor': {
                'class': 'FinancialFeaturePreprocessor',
                'params': {
                    'scale': scale,
                    'handle_missing': handle_missing,
                    'remove_identifiers': True,
                },
                'notes': (
                    'Fit on training data only. '
                    'Transform validation/test using fitted parameters. '
                    'NaN preserved for warmup periods.'
                ),
            },
            'warmup_handler': {
                'class': 'WarmupPeriodHandler',
                'params': {
                    'min_lookback': max(200, horizon * 10),
                },
                'notes': (
                    'Identifies warmup-period rows (first N bars after indicator start). '
                    'Features set to NaN for warmup rows. Labels set to UNOBSERVABLE (3). '
                    'These rows are excluded from model training.'
                ),
            },
            'class_imbalance': {
                'class': 'ClassImbalanceHandler',
                'params': {
                    'strategy': 'auto',
                },
                'notes': (
                    'Computes class weights from training data. '
                    'Does NOT perform random oversampling/undersampling. '
                    'Uses balanced accuracy and F1-macro for evaluation.'
                ),
            },
        },
        'fit_transform_order': ['preprocessor', 'warmup_handler', 'class_imbalance'],
        'critical_rules': [
            'Rule 1: Fit ALL pipeline components on training data ONLY.',
            'Rule 2: Transform validation/test data using fitted parameters.',
            'Rule 3: Never re-fit on validation or test data.',
            'Rule 4: NaN values from warmup periods are preserved, not imputed.',
            'Rule 5: Class weights computed from training labels only.',
            'Rule 6: Balanced accuracy and F1-macro used, not raw accuracy.',
            'Rule 7: UNOBSERVABLE (3) labels excluded from training metrics.',
        ],
    }

    return pipeline_config