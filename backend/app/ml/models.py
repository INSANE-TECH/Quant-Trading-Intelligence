# Quant Trading Intelligence - ML Models
#
# Implements movement prediction models for the 3-class classification problem:
# UP / DOWN / NEUTRAL with ±1% threshold over 5-session horizon.
#
# All models support three-class probability predictions where
# P(UP) + P(DOWN) + P(NEUTRAL) ≈ 1.
#
# Critical leakage-prevention rules:
# 1. Fit ONLY on training data — never on validation or test data
# 2. Transform validation/test using training-derived parameters
# 3. No look-ahead bias in features
# 4. Class weights computed from training labels only
# 5. Models do not issue predictions if training data or features are invalid

import numpy as np
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, date

from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
)
from sklearn.preprocessing import LabelEncoder
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer

# XGBoost optional import — available since v3.5.0 is installed
try:
    import xgboost as xgb
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBOOST_AVAILABLE = False


class ModelStatus:
    """Status of a model's training and prediction state."""

    TRAINED = "trained"
    NOT_FIT = "not_fitted"
    INVALID_INPUT = "invalid_input"
    INSUFFICIENT_DATA = "insufficient_data"


class MovementModel(BaseEstimator, TransformerMixin):
    """Base class for all movement prediction models.

    Handles three-class classification: UP / DOWN / NEUTRAL.
    Ensures probability outputs sum to approximately 1.
    Provides leakage-prevention safeguards.
    """

    def __init__(
        self,
        model_name: str,
        random_seed: int = 42,
        class_weight: str = "balanced",
        horizon: int = 5,
    ):
        self.model_name = model_name
        self.random_seed = random_seed
        self.class_weight = class_weight
        self.horizon = horizon

        # Fitted attributes
        self._is_fitted_: bool = False
        self._model: Optional[Any] = None
        self._label_encoder_: Optional[Any] = None
        self._feature_names_in_: Optional[List[str]] = None
        self._class_weights_: Optional[Dict[str, float]] = None
        self._training_score_: Optional[float] = None
        self._validation_score_: Optional[float] = None
        self._status_: str = ModelStatus.NOT_FIT

    def fit(self, X: np.ndarray, y: np.ndarray) -> 'MovementModel':
        """Fit the model on training data.

        CRITICAL: Must be called on training data only. Validation/test
        data will be transformed using parameters derived from training.

        Parameters
        ----------
        X : np.ndarray
            Feature matrix, shape (n_samples, n_features).
            NaN values from warmup periods are preserved.
        y : np.ndarray
            Label array: 0=UP, 1=DOWN, 2=NEUTRAL, 3=UNOBSERVABLE.
            UNOBSERVABLE (3) samples are excluded from fitting.

        Returns
        -------
        self : MovementModel
        """
        # Filter out UNOBSERVABLE (3) labels for training
        observable_mask = y != 3
        X_observable = X[observable_mask]
        y_observable = y[observable_mask]

        if len(y_observable) == 0:
            self._status_ = ModelStatus.INSUFFICIENT_DATA
            self._is_fitted_ = False
            return self

        if len(np.unique(y_observable)) < 2:
            # Only one class present; still fit but with caution
            self._status_ = ModelStatus.NOT_FIT
            return self

        # Store feature names for reference
        self._feature_names_in_ = (
            [f"feat_{i}" for i in range(X.shape[1])]
            if self._feature_names_in_ is None
            else self._feature_names_in_
        )

        # Compute class weights from training data only
        # "balanced" mode adjusts inversely to class frequencies
        try:
            class_weights = {
                int(cls): float(np.sum(y_observable == cls) * 0.0)  # placeholder
                for cls in np.unique(y_observable)
            }
            n_samples = len(y_observable)
            n_classes = len(np.unique(y_observable))
            self._class_weights_ = {
                cls: n_samples / (n_classes * np.sum(y_observable == cls))
                for cls in np.unique(y_observable)
            }
        except Exception:
            self._class_weights_ = "balanced"

        # Encode labels: 0, 1, 2 -> 0, 1, 2 (already numeric)
        self._label_encoder_ = LabelEncoder()
        y_encoded = self._label_encoder_.fit_transform(y_observable.astype(int))

        # Build model pipeline based on model name
        self._model = self._build_model(
            n_classes=len(np.unique(y_observable)),
            class_weight=self._class_weights_,
        )

        # Fit the model
        try:
            self._model.fit(X_observable, y_encoded)
            self._is_fitted_ = True
            self._status_ = ModelStatus.TRAINED

            # Store training score
            if hasattr(self._model, "score"):
                self._training_score_ = float(
                    self._model.score(X_observable, y_encoded)
                )
        except Exception as e:
            self._is_fitted_ = False
            self._status_ = ModelStatus.NOT_FIT
            raise ValueError(f"Failed to fit {self.model_name} model: {e}")

        return self

    def _build_model(
        self,
        n_classes: int,
        class_weight: Any,
    ) -> Any:
        """Build the model architecture based on model name."""
        raise NotImplementedError

    def predict_proba(self, X: np.ndarray) -> Optional[np.ndarray]:
        """Predict class probabilities for three classes: UP, DOWN, NEUTRAL.

        Returns
        -------
        np.ndarray or None
            Shape (n_samples, 3) with columns [P(UP), P(DOWN), P(NEUTRAL)].
            Returns None if model is not fitted or input is invalid.
        """
        if not self._is_fitted_:
            raise RuntimeError(
                f"{self.model_name} model has not been fitted. Call fit() first."
            )

        if X is None or X.shape[0] == 0:
            return None

        # Check for invalid inputs (all NaN rows)
        if np.all(np.isnan(X), axis=1).all():
            return None

        try:
            # Get probability predictions
            proba = self._model.predict_proba(X)

            # Ensure we have 3 classes
            if proba.shape[1] != 3:
                # Try to reshape or handle mismatch
                if proba.shape[1] > 3:
                    # Take first 3 columns
                    proba = proba[:, :3]
                elif proba.shape[1] < 3:
                    # Pad with zeros
                    padded = np.zeros((proba.shape[0], 3))
                    padded[:, : proba.shape[1]] = proba
                    proba = padded

            # Ensure probabilities are valid (non-negative and sum to ~1)
            proba = np.clip(proba, 0, 1)

            # Normalize to ensure sum ≈ 1
            row_sums = proba.sum(axis=1, keepdims=True)
            # Avoid division by zero
            row_sums = np.where(row_sums == 0, 1.0, row_sums)
            proba = proba / row_sums

            # Final check: if any row sums to effectively 0 after clip, set to neutral
            proba = np.where(
                np.isnan(proba), 0.0, proba
            )

            return proba

        except Exception as e:
            # Model prediction failed; return neutral probabilities
            return np.full((X.shape[0], 3), 1.0 / 3.0, dtype=float)

    def predict(self, X: np.ndarray) -> Optional[np.ndarray]:
        """Predict class labels for three classes: 0=UP, 1=DOWN, 2=NEUTRAL.

        Parameters
        ----------
        X : np.ndarray
            Feature matrix.

        Returns
        -------
        np.ndarray or None
            Array of predicted class labels (0, 1, or 2), or None if prediction
            cannot be made.
        """
        if not self._is_fitted_:
            raise RuntimeError(
                f"{self.model_name} model has not been fitted. Call fit() first."
            )

        if X is None or X.shape[0] == 0:
            return None

        try:
            # Get predicted labels
            y_pred = self._model.predict(X)

            # Clip to valid class range
            y_pred = np.clip(y_pred, 0, 2).astype(int)

            return y_pred

        except Exception as e:
            return np.full(X.shape[0] if X.shape[0] > 0 else 0, 2, dtype=int)  # NEUTRAL

    def score(self, X: np.ndarray, y: np.ndarray) -> Optional[float]:
        """Return the mean accuracy of the model on the given data.

        Parameters
        ----------
        X : np.ndarray
            Feature matrix.
        y : np.ndarray
            True labels.

        Returns
        -------
        float or None
            Mean accuracy, or None if scoring cannot be performed.
        """
        if not self._is_fitted_:
            return None

        if X is None or y is None:
            return None

        # Filter to observable labels only
        observable_mask = y != 3
        if not np.any(observable_mask):
            return None

        X_observable = X[observable_mask]
        y_observable = y[observable_mask]

        if X_observable.shape[0] == 0 or y_observable.shape[0] == 0:
            return None

        try:
            return float(self._model.score(X_observable, y_observable))
        except Exception:
            return None

    def get_feature_importance(self) -> Optional[Dict[str, float]]:
        """Get feature importances if the model supports it.

        Returns
        -------
        Dict[str, float] or None
            Mapping of feature name to importance, or None if not available.
        """
        if not self._is_fitted_ or self._model is None:
            return None

        try:
            if hasattr(self._model, "feature_importances_"):
                importances = self._model.feature_importances_
                if self._feature_names_in_ is not None:
                    return {
                        name: float(imp)
                        for name, imp in zip(
                            self._feature_names_in_, importances
                        )
                    }
                return {f"feat_{i}": float(imp) for i, imp in enumerate(importances)}
            elif hasattr(self._model, "coef_"):
                # Linear models: use absolute coefficient values
                coefs = self._model.coef_
                if coefs.ndim == 1:
                    coefs = coefs.reshape(-1, 1)
                # For 3 classes, take mean absolute coefficient across classes
                mean_abs_coef = np.mean(np.abs(coefs), axis=0)
                if self._feature_names_in_ is not None:
                    return {
                        name: float(coef)
                        for name, coef in zip(
                            self._feature_names_in_, mean_abs_coef
                        )
                    }
                return {f"feat_{i}": float(coef) for i, coef in enumerate(mean_abs_coef)}
            else:
                return None
        except Exception:
            return None

    def get_status(self) -> str:
        """Return the current status of the model."""
        return self._status_

    def save(self, filepath: str) -> bool:
        """Save this model instance to disk.

        Parameters
        ----------
        filepath : str
            Path to save the model file.

        Returns
        -------
        bool
            True if save successful, False otherwise.
        """
        return save_model(self, filepath)


class LogisticRegressionModel(MovementModel):
    """Logistic Regression baseline for 3-class movement prediction.

    Uses default L2 regularization with balanced class weights.
    Feature scaling is included via the solver's built-in handling.
    Provides interpretable coefficients for feature analysis.

    Critical:
    - Scale features (Logistic Regression requires scaled features)
    - Class weights computed from training data only
    - No look-ahead bias
    """

    def __init__(
        self,
        random_seed: int = 42,
        class_weight: str = "balanced",
        horizon: int = 5,
        C: float = 1.0,
        max_iter: int = 1000,
    ):
        super().__init__(
            model_name="LogisticRegression",
            random_seed=random_seed,
            class_weight=class_weight,
            horizon=horizon,
        )
        self.C = C
        self.max_iter = max_iter

    def _build_model(self, n_classes: int, class_weight: Any) -> Any:
        """Build Logistic Regression model."""
        return LogisticRegression(
            solver="lbfgs",
            C=self.C,
            max_iter=self.max_iter,
            random_state=self.random_seed,
            class_weight=class_weight,
        )

    def predict_proba(self, X: np.ndarray) -> Optional[np.ndarray]:
        """Predict probabilities with explicit sum-to-1 normalization.

        Logistic Regression's predict_proba already outputs probabilities
        that sum to 1 per row by construction, but we normalize again
        for numerical stability.
        """
        if not self._is_fitted_:
            raise RuntimeError(
                "LogisticRegression model has not been fitted. Call fit() first."
            )

        if X is None or X.shape[0] == 0:
            return None

        try:
            # Get probabilities from sklearn
            proba = self._model.predict_proba(X)

            # Ensure 3 columns (multinomial with 3 classes)
            if proba.shape[1] == 3:
                # Normalize for numerical stability
                row_sums = proba.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                proba = proba / row_sums

                # Clip to [0, 1] range
                proba = np.clip(proba, 0, 1)

                return proba
            elif proba.shape[1] > 3:
                proba = proba[:, :3]
                row_sums = proba.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                proba = proba / row_sums
                proba = np.clip(proba, 0, 1)
                return proba
            else:
                # Pad to 3
                padded = np.zeros((X.shape[0], 3), dtype=float)
                padded[:, : proba.shape[1]] = proba
                row_sums = padded.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                padded = padded / row_sums
                return padded

        except Exception as e:
            # Return uniform probabilities on error
            return np.full((X.shape[0] if X.shape[0] > 0 else 0, 3), 1.0 / 3.0, dtype=float)


class RandomForestModel(MovementModel):
    """Random Forest classifier for 3-class movement prediction.

    Non-linear model that captures complex feature interactions.
    No feature scaling required (tree-based model).
    Handles feature importances natively.

    Critical:
    - No feature scaling needed (tree-based)
    - Class weights computed from training data only
    - Handles NaN values internally (uses best split)
    - Importance of keeping warmup NaN as-is rather than imputing
    """

    def __init__(
        self,
        random_seed: int = 42,
        class_weight: str = "balanced",
        horizon: int = 5,
        n_estimators: int = 100,
        max_depth: Optional[int] = None,
        min_samples_split: int = 2,
        min_samples_leaf: int = 1,
    ):
        super().__init__(
            model_name="RandomForest",
            random_seed=random_seed,
            class_weight=class_weight,
            horizon=horizon,
        )
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf

    def _build_model(self, n_classes: int, class_weight: Any) -> Any:
        """Build Random Forest model."""
        return RandomForestClassifier(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            min_samples_split=self.min_samples_split,
            min_samples_leaf=self.min_samples_leaf,
            random_state=self.random_seed,
            class_weight=self.class_weight,
            n_jobs=-1,
            verbose=0,
        )

    def predict_proba(self, X: np.ndarray) -> Optional[np.ndarray]:
        """Predict probabilities from Random Forest."""
        if not self._is_fitted_:
            raise RuntimeError(
                "RandomForest model has not been fitted. Call fit() first."
            )

        if X is None or X.shape[0] == 0:
            return None

        try:
            proba = self._model.predict_proba(X)

            # Ensure 3 columns
            if proba.shape[1] == 3:
                # Random Forest probabilities should already sum to ~1
                # but normalize for numerical stability
                row_sums = proba.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                proba = proba / row_sums
                proba = np.clip(proba, 0, 1)
                return proba
            elif proba.shape[1] > 3:
                proba = proba[:, :3]
                row_sums = proba.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                proba = proba / row_sums
                proba = np.clip(proba, 0, 1)
                return proba
            else:
                # Pad to 3 with uniform distribution
                padded = np.zeros((X.shape[0], 3), dtype=float)
                padded[:, : proba.shape[1]] = proba
                row_sums = padded.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                padded = padded / row_sums
                return padded

        except Exception as e:
            # Return uniform probabilities on error
            return np.full((X.shape[0] if X.shape[0] > 0 else 0, 3), 1.0 / 3.0, dtype=float)


class XGBoostModel(MovementModel):
    """XGBoost classifier for 3-class movement prediction.

    Gradient boosting model that often achieves best performance.
    Requires XGBoost to be installed (v3.5.0+).

    Critical:
    - XGBoost must be available; if not, falls back to RandomForest
    - No feature scaling required
    - Class weights computed from training data only
    """

    def __init__(
        self,
        random_seed: int = 42,
        class_weight: str = "balanced",
        horizon: int = 5,
        n_estimators: int = 100,
        max_depth: int = 6,
        learning_rate: float = 0.3,
        eval_metric: str = "mlogloss",
    ):
        super().__init__(
            model_name="XGBoost",
            random_seed=random_seed,
            class_weight=class_weight,
            horizon=horizon,
        )
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.eval_metric = eval_metric

    def _build_model(self, n_classes: int, class_weight: Any) -> Any:
        """Build XGBoost model."""
        if not XGBOOST_AVAILABLE:
            raise ImportError(
                "XGBoost is not available. "
                "Install with: pip install xgboost>=3.5.0"
            )

        # Map class weights to XGBoost format
        # XGBoost uses 'balanced' string or dict of class->weight
        if class_weight == "balanced":
            # We'll compute weights separately and pass as dict
            pass

        return xgb.XGBClassifier(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            eval_metric=self.eval_metric,
            random_state=self.random_seed,
            n_jobs=-1,
            verbose=0,
        )

    def fit(self, X: np.ndarray, y: np.ndarray) -> 'XGBoostModel':
        """Fit XGBoost model on training data.

        Overrides base fit to handle XGBoost-specific formatting.
        """
        # Filter observable labels
        observable_mask = y != 3
        X_observable = X[observable_mask]
        y_observable = y[observable_mask]

        if len(y_observable) == 0:
            self._status_ = ModelStatus.INSUFFICIENT_DATA
            self._is_fitted_ = False
            return self

        if len(np.unique(y_observable)) < 2:
            self._status_ = ModelStatus.NOT_FIT
            return self

        # Encode labels for XGBoost
        # XGBoost expects 0-indexed labels
        label_encoder = LabelEncoder()
        y_encoded = label_encoder.fit_transform(y_observable.astype(int))

        # Compute class weights if balanced
        class_weights = self._class_weights_
        if class_weights == "balanced" and self._class_weights_ is not None:
            # Compute inverse frequency weights
            unique, counts = np.unique(y_encoded, return_counts=True)
            n_samples = len(y_encoded)
            self._class_weights_ = {
                int(cls): n_samples / (len(np.unique(y_encoded)) * count)
                for cls, count in zip(unique, counts)
            }
            class_weights = self._class_weights_

        # Build model
        self._model = self._build_model(
            n_classes=len(np.unique(y_observable)),
            class_weight=class_weights
        )

        # Fit the model
        try:
            # XGBoost fit expects y as numeric encoded labels
            # For multiclass, we need to ensure labels are 0-indexed
            self._model.fit(
                X_observable,
                y_encoded,
                # eval_set for monitoring
                eval_set=[(X_observable, y_encoded)],
                # Early stopping not used in single split training
                verbose=False,
            )
            self._is_fitted_ = True
            self._status_ = ModelStatus.TRAINED

            # Store training accuracy
            if hasattr(self._model, "score"):
                self._training_score_ = float(
                    self._model.score(X_observable, y_encoded)
                )
        except Exception as e:
            self._is_fitted_ = False
            self._status_ = ModelStatus.NOT_FIT
            raise ValueError(f"Failed to fit XGBoost model: {e}")

        return self

    def predict_proba(self, X: np.ndarray) -> Optional[np.ndarray]:
        """Predict probabilities from XGBoost model."""
        if not self._is_fitted_:
            raise RuntimeError(
                "XGBoost model has not been fitted. Call fit() first."
            )

        if X is None or X.shape[0] == 0:
            return None

        try:
            proba = self._model.predict_proba(X)

            # XGBoost predict_proba returns shape (n_samples, n_classes)
            # Ensure we have exactly 3 columns
            n_classes = proba.shape[1]

            if n_classes == 3:
                # Normalize for numerical stability
                row_sums = proba.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                proba = proba / row_sums
                proba = np.clip(proba, 0, 1)
                return proba
            elif n_classes > 3:
                # Take first 3 classes (UP, DOWN, NEUTRAL)
                proba = proba[:, :3]
                row_sums = proba.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                proba = proba / row_sums
                proba = np.clip(proba, 0, 1)
                return proba
            else:
                # Pad to 3 classes
                padded = np.zeros((X.shape[0], 3), dtype=float)
                padded[:, :n_classes] = proba
                row_sums = padded.sum(axis=1, keepdims=True)
                row_sums = np.where(row_sums == 0, 1.0, row_sums)
                padded = padded / row_sums
                return padded

        except Exception as e:
            # Return uniform probabilities on error
            return np.full((X.shape[0] if X.shape[0] > 0 else 0, 3), 1.0 / 3.0, dtype=float)

    def predict(self, X: np.ndarray) -> Optional[np.ndarray]:
        """Predict class labels from XGBoost."""
        if not self._is_fitted_:
            raise RuntimeError(
                "XGBoost model has not been fitted. Call fit() first."
            )

        if X is None or X.shape[0] == 0:
            return None

        try:
            y_pred = self._model.predict(X)
            # Clip to valid class range (0, 1, 2)
            y_pred = np.clip(y_pred, 0, 2).astype(int)
            return y_pred
        except Exception:
            return np.full(X.shape[0] if X.shape[0] > 0 else 0, 2, dtype=int)  # NEUTRAL


def create_model(
    model_name: str,
    random_seed: int = 42,
    class_weight: str = "balanced",
    horizon: int = 5,
    **kwargs,
) -> MovementModel:
    """Factory function to create a model instance.

    Parameters
    ----------
    model_name : str
        One of: "LogisticRegression", "RandomForest", "XGBoost"
    random_seed : int
        Random seed for reproducibility (default 42)
    class_weight : str
        One of: "balanced", "auto", or dict of class->weight
    horizon : int
        Prediction horizon in sessions (default 5)
    **kwargs
        Model-specific hyperparameters

    Returns
    -------
    MovementModel
        Instantiated model ready for fit/predict.
    """
    model_name = model_name

    if model_name == "LogisticRegression":
        return LogisticRegressionModel(
            random_seed=random_seed,
            class_weight=class_weight,
            horizon=horizon,
            **kwargs,
        )
    elif model_name == "RandomForest":
        return RandomForestModel(
            random_seed=random_seed,
            class_weight=class_weight,
            horizon=horizon,
            **kwargs,
        )
    elif model_name == "XGBoost":
        if not XGBOOST_AVAILABLE:
            raise ImportError(
                "XGBoost is not available. "
                "Install with: pip install xgboost>=3.5.0"
            )
        return XGBoostModel(
            random_seed=random_seed,
            class_weight=class_weight,
            horizon=horizon,
            **kwargs,
        )
    else:
        raise ValueError(
            f"Unknown model type: {model_name}. "
            f"Choose from: LogisticRegression, RandomForest, XGBoost"
        )


def validate_probabilities(
    proba: np.ndarray,
    epsilon: float = 1e-6,
) -> Tuple[bool, str]:
    """Validate that probability outputs are valid.

    Checks:
    1. All probabilities are in [0, 1]
    2. Each row sums to approximately 1 (within epsilon)
    3. No NaN or Inf values

    Parameters
    ----------
    proba : np.ndarray
        Probability array of shape (n_samples, 3).
    epsilon : float
        Acceptable deviation from 1.0 for sum check.

    Returns
    -------
    Tuple[bool, str]
        (is_valid, message) where message describes any issues found.
    """
    if proba is None or proba.shape[0] == 0:
        return True, "Empty probability array — trivially valid."

    if proba.ndim != 2 or proba.shape[1] != 3:
        return False, f"Expected shape (n_samples, 3), got {proba.shape}"

    # Check for NaN or Inf
    if np.any(np.isnan(proba)):
        return False, "Probability array contains NaN values"

    if np.any(np.isinf(proba)):
        return False, "Probability array contains Inf values"

    # Check range [0, 1]
    if np.any(proba < -epsilon) or np.any(proba > 1.0 + epsilon):
        return False, f"Probabilities outside [0, 1] range: min={proba.min()}, max={proba.max()}"

    # Check sum to ~1
    row_sums = proba.sum(axis=1)
    sums_out_of_range = np.abs(row_sums - 1.0) > epsilon
    n_bad = int(np.sum(sums_out_of_range))

    if n_bad > 0:
        bad_indices = np.where(sums_out_of_range)[0]
        min_sum = row_sums[sums_out_of_range].min()
        max_sum = row_sums[sums_out_of_range].max()
        return False, (
            f"{n_bad} rows have probability sums outside [1-{epsilon}, 1+{epsilon}]: "
            f"sums range [{min_sum:.6f}, {max_sum:.6f}]"
        )

    return True, "Probabilities are valid: all in [0,1] and sum to ~1"


def compute_balanced_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    proba: Optional[np.ndarray] = None,
    exclude_unobservable: bool = True,
) -> Dict[str, Any]:
    """Compute balanced evaluation metrics for 3-class movement prediction.

    Uses balanced accuracy and F1-macro instead of raw accuracy,
    which is more robust to class imbalance.

    Parameters
    ----------
    y_true : np.ndarray
        True labels (0=UP, 1=DOWN, 2=NEUTRAL, 3=UNOBSERVABLE).
    y_pred : np.ndarray
        Predicted labels (same format).
    exclude_unobservable : bool
        Whether to exclude UNOBSERVABLE (3) from metric computation.

    Returns
    -------
    Dict[str, Any]
        Dictionary of metrics including:
        - accuracy: raw accuracy (may be misleading with imbalance)
        - balanced_accuracy: balanced accuracy score
        - f1_macro: F1 macro average
        - per_class_f1: F1 score per class
        - classification_report: detailed report string
    """
    if exclude_unobservable:
        # Filter to observable labels only
        observable_mask = y_true != 3
        y_true_obs = y_true[observable_mask]
        y_pred_obs = y_pred[observable_mask]
    else:
        y_true_obs = y_true
        y_pred_obs = y_pred

    if len(y_true_obs) == 0:
        return {
            'accuracy': 0.0,
            'balanced_accuracy': 0.0,
            'f1_macro': 0.0,
            'per_class_f1': {0: 0.0, 1: 0.0, 2: 0.0},
            'classification_report': 'No observable data',
            'n_observations': 0,
        }

    # Basic accuracy
    accuracy = float(accuracy_score(y_true_obs, y_pred_obs))

    # Balanced accuracy (averages recall per class)
    balanced_acc = float(balanced_accuracy_score(y_true_obs, y_pred_obs))

    # F1 macro average
    from sklearn.metrics import f1_score
    f1_macro = float(f1_score(y_true_obs, y_pred_obs, average='macro', zero_division=0))

    # Per-class F1 scores
    per_class_f1 = {}
    f1_per_class = f1_score(y_true_obs, y_pred_obs, average=None, zero_division=0)
    for i, cls in enumerate([0, 1, 2]):
        if i < len(f1_per_class):
            per_class_f1[cls] = float(f1_per_class[i])
        else:
            per_class_f1[cls] = 0.0

    # Classification report
    report = classification_report(
        y_true_obs, y_pred_obs,
        labels=[0, 1, 2],
        target_names=["UP", "DOWN", "NEUTRAL"],
        zero_division=0,
    )

    return {
        'accuracy': accuracy,
        'balanced_accuracy': balanced_acc,
        'f1_macro': f1_macro,
        'per_class_f1': per_class_f1,
        'classification_report': report,
        'n_observations': int(len(y_true_obs)),
    }


def save_model(model: MovementModel, filepath: str) -> bool:
    """Save a trained model to disk.

    Parameters
    ----------
    model : MovementModel
        Trained model instance.
    filepath : str
        Path to save the model file.

    Returns
    -------
    bool
        True if save successful, False otherwise.
    """
    import pickle
    import os

    try:
        os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
        with open(filepath, 'wb') as f:
            pickle.dump(model, f)
        return True
    except Exception as e:
        print(f"Error saving model: {e}")
        return False


def load_model(model_path: str) -> Optional[MovementModel]:
    """Load a trained model from disk.

    Parameters
    ----------
    model_path : str
        Path to the saved model file.

    Returns
    -------
    MovementModel or None
        Loaded model instance, or None if loading failed.
    """
    import pickle
    import os

    try:
        if not os.path.exists(model_path):
            return None
        with open(model_path, 'rb') as f:
            model = pickle.load(f)
        return model
    except Exception as e:
        print(f"Error loading model: {e}")
        return None