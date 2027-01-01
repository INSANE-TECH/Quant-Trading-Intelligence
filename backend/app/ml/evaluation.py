"""Day 4: Model evaluation, walk-forward validation, calibration, reporting.

This module implements Day 4 of the Quant Trading Intelligence roadmap:
walk-forward validation, metric computation (per fold / per instrument /
aggregated), probability calibration (sigmoid/isotonic, fit only on
chronological calibration data), model comparison vs the LogisticRegression
baseline, an untouched final test set, and persistence/reporting.

CRITICAL LEAKAGE RULES (reinforced from Day 3):
1. Calibration is fit on validation/calibration folds ONLY, never on the
   final untouched test set.
2. Walk-forward folds advance chronologically; embargo (horizon+1 gap) is
   enforced at EVERY fold boundary, including train->validation and
   validation->test.
3. No inter-instrument leakage: each instrument is evaluated independently
   unless explicitly aggregated after per-instrument computation.
4. The final test set is touched exactly once, after all model decisions.
5. Model selection/comparison uses validation folds only, never the test set.
"""
from __future__ import annotations

import json
import os
import pickle
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    brier_score_loss,
)
from sklearn.isotonic import IsotonicRegression

from app.ml.config import DEFAULT_HORIZON, PROBABILITY_EPSILON
from app.ml.models import MovementModel, validate_probabilities


CLASS_LABELS = ["UP", "DOWN", "NEUTRAL"]
NUM_CLASSES = 3


# ---------------------------------------------------------------------------
# Walk-forward validation
# ---------------------------------------------------------------------------
@dataclass
class WalkForwardFold:
    """A single walk-forward fold's index ranges (all chronological)."""
    fold_id: int
    train_start: int
    train_end: int          # exclusive
    val_start: int
    val_end: int            # exclusive
    test_start: int
    test_end: int           # exclusive
    embargo_train_val: List[int] = field(default_factory=list)
    embargo_val_test: List[int] = field(default_factory=list)
    n_train: int = 0
    n_val: int = 0
    n_test: int = 0


class WalkForwardSplitter:
    """Chronological walk-forward splitter with embargo at every boundary.

    Produces expanding-window folds. Each fold has train / (optional val) /
    test segments separated by embargo gaps of ``horizon + 1`` indices.
    """

    def __init__(
        self,
        horizon: int = DEFAULT_HORIZON,
        n_folds: int = 3,
        test_size: float = 0.2,
        validation_size: float = 0.15,
        expanding: bool = True,
    ):
        self.horizon = horizon
        self.gap = horizon + 1
        self.n_folds = n_folds
        self.test_size = test_size
        self.validation_size = validation_size
        self.expanding = expanding

    def split(self, n: int, instrument_id: Optional[str] = None) -> List[WalkForwardFold]:
        """Return a list of WalkForwardFold for n observations.

        Folds are chronological and non-overlapping in their test segments.
        Embargo gaps are excluded from every segment.
        """
        if n <= 0:
            return []

        folds: List[WalkForwardFold] = []
        # Reserve final test_size fraction for the LAST fold's test segment,
        # and divide the remainder into n_folds train/val windows.
        total_test = max(1, int(n * self.test_size))
        # Each fold gets an equal slice of the test budget.
        per_fold_test = max(1, total_test // self.n_folds)

        # Starting cursor for fold test segments: walk from the end backwards
        # is complex; instead build folds left-to-right with expanding train.
        # We'll define fold boundaries over the observable range [0, n).
        # Fold k test segment ends at: n - (n_folds - 1 - k) * per_fold_test
        # and starts per_fold_test earlier (minus embargo).

        cursor_train_end_base = 0
        # Minimum train size
        min_train = max(10, int(n * 0.3))

        for k in range(self.n_folds):
            # test segment for this fold
            test_end = n - (self.n_folds - 1 - k) * per_fold_test
            test_start_raw = test_end - per_fold_test
            # embargo val->test
            val_test_embargo = list(range(test_start_raw - self.gap, test_start_raw))
            val_test_embargo = [i for i in val_test_embargo if 0 <= i < n]
            test_start = test_start_raw  # after embargo gap already accounted by val_end

            # validation segment (optional) sits before test with embargo
            val_size = max(1, int(n * self.validation_size / self.n_folds)) if self.validation_size > 0 else 0
            val_end_raw = test_start_raw - self.gap  # embargo gap between val and test
            val_start = max(min_train, val_end_raw - val_size)
            train_val_embargo = list(range(val_start - self.gap, val_start))
            train_val_embargo = [i for i in train_val_embargo if 0 <= i < n]

            # train segment
            if self.expanding:
                train_start = 0
            else:
                # rolling: train window of fixed-ish size
                train_start = max(0, val_start - self.gap - (val_start - cursor_train_end_base))
            train_end = val_start - self.gap  # embargo gap train->val
            if train_end <= train_start:
                train_end = train_start + 1

            # clamp
            train_start = max(0, min(train_start, n - 1))
            train_end = max(train_start + 1, min(train_end, n))
            val_start = max(train_end + self.gap, min(val_start, n))
            # ensure embargo gap train->val
            if val_start < train_end + self.gap:
                val_start = train_end + self.gap
            val_end = max(val_start, min(val_end_raw, n))
            test_start = max(val_end + self.gap, min(test_start, n))
            if test_start < val_end + self.gap:
                test_start = val_end + self.gap
            test_end = max(test_start, min(test_end, n))

            if test_start >= test_end:
                continue
            if train_end - train_start < 5:
                continue

            fold = WalkForwardFold(
                fold_id=k,
                train_start=train_start,
                train_end=train_end,
                val_start=val_start,
                val_end=val_end,
                test_start=test_start,
                test_end=test_end,
                embargo_train_val=train_val_embargo,
                embargo_val_test=val_test_embargo,
                n_train=train_end - train_start,
                n_val=val_end - val_start,
                n_test=test_end - test_start,
            )
            folds.append(fold)

        return folds

    @staticmethod
    def verify_embargo(fold: WalkForwardFold, horizon: int) -> bool:
        """Verify embargo gaps exceed horizon at both boundaries."""
        gap_tv = fold.val_start - fold.train_end
        gap_vt = fold.test_start - fold.val_end
        return gap_tv > horizon and gap_vt > horizon


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def compute_fold_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    proba: Optional[np.ndarray] = None,
    exclude_unobservable: bool = True,
) -> Dict[str, Any]:
    """Compute the full Day 4 metric set for a single fold/instrument."""
    if exclude_unobservable:
        mask = y_true != 3
        yt = y_true[mask]
        yp = y_pred[mask]
        pp = proba[mask] if proba is not None else None
    else:
        yt = y_true
        yp = y_pred
        pp = proba

    if len(yt) == 0:
        return {
            "n_observations": 0,
            "accuracy": 0.0,
            "balanced_accuracy": 0.0,
            "precision_per_class": {0: 0.0, 1: 0.0, 2: 0.0},
            "recall_per_class": {0: 0.0, 1: 0.0, 2: 0.0},
            "f1_per_class": {0: 0.0, 1: 0.0, 2: 0.0},
            "f1_macro": 0.0,
            "confusion_matrix": [[0, 0, 0], [0, 0, 0], [0, 0, 0]],
            "log_loss": None,
            "brier_score": None,
            "class_distribution": {"UP": 0, "DOWN": 0, "NEUTRAL": 0},
        }

    acc = float(accuracy_score(yt, yp))
    bal = float(balanced_accuracy_score(yt, yp))
    # per-class precision/recall/f1
    from sklearn.metrics import precision_score, recall_score
    prec = precision_score(yt, yp, labels=[0, 1, 2], average=None, zero_division=0)
    rec = recall_score(yt, yp, labels=[0, 1, 2], average=None, zero_division=0)
    f1pc = f1_score(yt, yp, labels=[0, 1, 2], average=None, zero_division=0)
    f1m = float(f1_score(yt, yp, average="macro", zero_division=0))
    cm = confusion_matrix(yt, yp, labels=[0, 1, 2]).tolist()

    # log loss (multiclass)
    ll = None
    if pp is not None and pp.shape[0] == len(yt):
        try:
            # ensure valid proba
            pp_c = np.clip(pp, PROBABILITY_EPSILON, 1.0 - PROBABILITY_EPSILON)
            pp_c = pp_c / pp_c.sum(axis=1, keepdims=True)
            ll = float(log_loss(yt, pp_c, labels=[0, 1, 2]))
        except Exception:
            ll = None

    # multiclass Brier score: mean over classes of (p - y_onehot)^2
    brier = None
    if pp is not None and pp.shape[0] == len(yt):
        try:
            onehot = np.zeros((len(yt), NUM_CLASSES))
            for i, lbl in enumerate(yt):
                if 0 <= int(lbl) < NUM_CLASSES:
                    onehot[i, int(lbl)] = 1.0
            brier = float(np.mean(np.sum((pp - onehot) ** 2, axis=1)))
        except Exception:
            brier = None

    dist = {
        "UP": int(np.sum(yt == 0)),
        "DOWN": int(np.sum(yt == 1)),
        "NEUTRAL": int(np.sum(yt == 2)),
    }

    return {
        "n_observations": int(len(yt)),
        "accuracy": acc,
        "balanced_accuracy": bal,
        "precision_per_class": {0: float(prec[0]), 1: float(prec[1]), 2: float(prec[2])},
        "recall_per_class": {0: float(rec[0]), 1: float(rec[1]), 2: float(rec[2])},
        "f1_per_class": {0: float(f1pc[0]), 1: float(f1pc[1]), 2: float(f1pc[2])},
        "f1_macro": f1m,
        "confusion_matrix": cm,
        "log_loss": ll,
        "brier_score": brier,
        "class_distribution": dist,
    }


def aggregate_metrics(fold_metrics_list: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate per-fold metrics by simple averaging (unweighted across folds)."""
    if not fold_metrics_list:
        return {}
    keys_numeric = ["accuracy", "balanced_accuracy", "f1_macro"]
    out: Dict[str, Any] = {}
    for k in keys_numeric:
        vals = [fm.get(k, 0.0) for fm in fold_metrics_list if fm.get(k) is not None]
        out[k] = float(np.mean(vals)) if vals else 0.0
    # aggregate log_loss / brier if present
    for k in ["log_loss", "brier_score"]:
        vals = [fm.get(k) for fm in fold_metrics_list if fm.get(k) is not None]
        out[k] = float(np.mean(vals)) if vals else None
    out["n_folds"] = len(fold_metrics_list)
    out["total_observations"] = int(sum(fm.get("n_observations", 0) for fm in fold_metrics_list))
    return out


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------
class ProbabilityCalibrator:
    """Calibrates predicted probabilities using sigmoid or isotonic regression.

    Calibration is fit on chronological calibration data ONLY. Never on the
    final untouched test set.
    """

    def __init__(self, method: str = "sigmoid"):
        if method not in ("sigmoid", "isotonic"):
            raise ValueError("method must be 'sigmoid' or 'isotonic'")
        self.method = method
        self._calibrators: List[Any] = []
        self._fitted = False
        self._min_samples_for_isotonic = 50

    def fit(self, proba: np.ndarray, y_true: np.ndarray) -> "ProbabilityCalibrator":
        """Fit calibrators on calibration data (chronological, not test set)."""
        if proba is None or len(proba) == 0:
            self._fitted = False
            return self
        # filter observable
        mask = y_true != 3
        p = proba[mask]
        y = y_true[mask]
        if len(y) == 0:
            self._fitted = False
            return self

        n_classes = NUM_CLASSES
        self._calibrators = []
        for c in range(n_classes):
            binary_y = (y == c).astype(int)
            col = p[:, c]
            if self.method == "isotonic" and len(y) >= self._min_samples_for_isotonic:
                iso = IsotonicRegression(out_of_bounds="clip")
                iso.fit(col, binary_y)
                self._calibrators.append(("isotonic", iso))
            else:
                # sigmoid (Platt) scaling via a simple logistic on the logit
                # Use sklearn's CalibratedClassifierCV-style: fit logistic
                from sklearn.linear_model import LogisticRegression as _LR
                # Build 1D feature
                Xc = col.reshape(-1, 1)
                try:
                    lr = _LR(max_iter=1000)
                    lr.fit(Xc, binary_y)
                    self._calibrators.append(("sigmoid", lr))
                except Exception:
                    self._calibrators.append(("identity", None))
        self._fitted = True
        return self

    def transform(self, proba: np.ndarray) -> np.ndarray:
        """Apply fitted calibration to probabilities, renormalize to sum ~1."""
        if not self._fitted or proba is None or len(proba) == 0:
            return proba
        out = np.zeros_like(proba, dtype=float)
        for c in range(NUM_CLASSES):
            col = proba[:, c]
            kind, model = self._calibrators[c]
            if kind == "isotonic":
                out[:, c] = model.predict(col)
            elif kind == "sigmoid":
                out[:, c] = model.predict_proba(col.reshape(-1, 1))[:, 1]
            else:
                out[:, c] = col
        # clip + renormalize
        out = np.clip(out, PROBABILITY_EPSILON, 1.0)
        row_sums = out.sum(axis=1, keepdims=True)
        row_sums = np.where(row_sums == 0, 1.0, row_sums)
        out = out / row_sums
        return out

    def calibration_error(self, proba: np.ndarray, y_true: np.ndarray, n_bins: int = 10) -> float:
        """Expected Calibration Error (multiclass, one-vs-rest averaged)."""
        if proba is None or len(proba) == 0:
            return 0.0
        mask = y_true != 3
        p = proba[mask]
        y = y_true[mask]
        if len(y) == 0:
            return 0.0
        ece_total = 0.0
        for c in range(NUM_CLASSES):
            binary = (y == c).astype(int)
            conf = p[:, c]
            # bin
            bins = np.linspace(0, 1, n_bins + 1)
            ece = 0.0
            for i in range(n_bins):
                in_bin = (conf >= bins[i]) & (conf < bins[i + 1])
                if i == n_bins - 1:
                    in_bin = (conf >= bins[i]) & (conf <= bins[i + 1])
                if np.sum(in_bin) == 0:
                    continue
                acc_bin = np.mean(binary[in_bin])
                conf_bin = np.mean(conf[in_bin])
                ece += (np.sum(in_bin) / len(y)) * abs(acc_bin - conf_bin)
            ece_total += ece
        return float(ece_total / NUM_CLASSES)


# ---------------------------------------------------------------------------
# Model comparison
# ---------------------------------------------------------------------------
def compare_models(
    model_results: Dict[str, Dict[str, Any]],
    baseline_name: str = "LogisticRegression",
) -> Dict[str, Any]:
    """Compare models against the LogisticRegression baseline.

    model_results: {model_name: {"aggregated": {...}, "folds": [...]}}
    Selection is based on validation folds only (caller's responsibility).
    """
    out: Dict[str, Any] = {"baseline": baseline_name, "comparisons": {}}
    base = model_results.get(baseline_name, {}).get("aggregated", {})
    base_bal = base.get("balanced_accuracy", 0.0)
    base_f1 = base.get("f1_macro", 0.0)
    for name, res in model_results.items():
        agg = res.get("aggregated", {})
        bal = agg.get("balanced_accuracy", 0.0)
        f1m = agg.get("f1_macro", 0.0)
        out["comparisons"][name] = {
            "balanced_accuracy": bal,
            "f1_macro": f1m,
            "delta_balanced_accuracy_vs_baseline": float(bal - base_bal),
            "delta_f1_macro_vs_baseline": float(f1m - base_f1),
            "better_than_baseline": bool(bal > base_bal and f1m >= base_f1),
        }
    # recommendation: best by balanced_accuracy then f1_macro
    best = None
    best_key = (-1.0, -1.0)
    for name, c in out["comparisons"].items():
        key = (c["balanced_accuracy"], c["f1_macro"])
        if key > best_key:
            best_key = key
            best = name
    out["recommended_model"] = best
    return out


# ---------------------------------------------------------------------------
# Persistence / reporting
# ---------------------------------------------------------------------------
def save_evaluation_report(report: Dict[str, Any], filepath: str) -> bool:
    """Persist an evaluation report (JSON) to disk."""
    try:
        os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
        with open(filepath, "w") as f:
            json.dump(report, f, indent=2, default=str)
        return True
    except Exception as e:
        print(f"Error saving report: {e}")
        return False


def load_evaluation_report(filepath: str) -> Optional[Dict[str, Any]]:
    try:
        if not os.path.exists(filepath):
            return None
        with open(filepath, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading report: {e}")
        return None


def build_report(
    model_name: str,
    instrument_id: str,
    folds: List[WalkForwardFold],
    fold_metrics: List[Dict[str, Any]],
    aggregated: Dict[str, Any],
    calibration_before: Optional[Dict[str, Any]] = None,
    calibration_after: Optional[Dict[str, Any]] = None,
    comparison: Optional[Dict[str, Any]] = None,
    final_test_metrics: Optional[Dict[str, Any]] = None,
    model_version: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "model_name": model_name,
        "instrument_id": instrument_id,
        "model_version": model_version or model_name,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "n_folds": len(folds),
        "folds": [
            {
                "fold_id": f.fold_id,
                "train_range": [f.train_start, f.train_end],
                "val_range": [f.val_start, f.val_end],
                "test_range": [f.test_start, f.test_end],
                "n_train": f.n_train,
                "n_val": f.n_val,
                "n_test": f.n_test,
                "embargo_train_val": f.embargo_train_val,
                "embargo_val_test": f.embargo_val_test,
            }
            for f in folds
        ],
        "fold_metrics": fold_metrics,
        "aggregated": aggregated,
        "calibration_before": calibration_before,
        "calibration_after": calibration_after,
        "comparison": comparison,
        "final_test_metrics": final_test_metrics,
    }


def save_model_with_version(model: MovementModel, filepath: str, version: str) -> bool:
    """Persist model and stamp version attribute."""
    try:
        model._model_version_ = version
    except Exception:
        pass
    return bool(model.save(filepath))
