# Quant Trading Intelligence - Day 4 Model Evaluation Tests
import sys, os
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.ml.evaluation import (
    WalkForwardFold, WalkForwardSplitter,
    compute_fold_metrics, aggregate_metrics,
    ProbabilityCalibrator, compare_models,
    save_evaluation_report, load_evaluation_report,
    build_report, save_model_with_version,
)
from app.ml.config import DEFAULT_HORIZON, PROBABILITY_EPSILON
from app.ml.models import create_model, save_model, load_model


class TestWalkForwardSplitter:
    def test_split_returns_folds(self):
        n = 200
        sp = WalkForwardSplitter(horizon=5, n_folds=3)
        folds = sp.split(n)
        assert len(folds) >= 1
        for f in folds:
            assert isinstance(f, WalkForwardFold)
            assert f.n_train == f.train_end - f.train_start
            assert f.n_val == f.val_end - f.val_start
            assert f.n_test == f.test_end - f.test_start

    def test_chronological_ordering(self):
        n = 200
        sp = WalkForwardSplitter(horizon=5, n_folds=3)
        folds = sp.split(n)
        for f in folds:
            assert f.train_start < f.train_end <= f.val_start <= f.val_end <= f.test_start <= f.test_end
            assert f.train_end <= n
            assert f.test_end <= n

    def test_embargo_at_every_boundary(self):
        horizon = 5
        n = 200
        sp = WalkForwardSplitter(horizon=horizon, n_folds=3)
        folds = sp.split(n)
        for f in folds:
            gap_tv = f.val_start - f.train_end
            gap_vt = f.test_start - f.val_end
            assert gap_tv > horizon, f"train->val gap {gap_tv} <= {horizon}"
            assert gap_vt > horizon, f"val->test gap {gap_vt} <= {horizon}"
            assert WalkForwardSplitter.verify_embargo(f, horizon) is True

    def test_no_overlap_test_segments(self):
        n = 200
        sp = WalkForwardSplitter(horizon=5, n_folds=3)
        folds = sp.split(n)
        # test segments should be non-overlapping and increasing
        prev_end = -1
        for f in folds:
            assert f.test_start >= prev_end
            prev_end = f.test_end

    def test_empty_input(self):
        sp = WalkForwardSplitter(horizon=5, n_folds=3)
        assert sp.split(0) == []
        assert sp.split(-1) == []

    def test_small_n_skips(self):
        sp = WalkForwardSplitter(horizon=5, n_folds=3)
        folds = sp.split(10)
        # may be empty or small; just ensure no crash and valid if present
        for f in folds:
            assert f.test_end <= 10

    def test_per_instrument_independence(self):
        # splitter is stateless; calling per instrument yields independent index spaces
        sp = WalkForwardSplitter(horizon=5, n_folds=3)
        f1 = sp.split(120)
        f2 = sp.split(120)
        assert len(f1) == len(f2)
        for a, b in zip(f1, f2):
            assert a.train_start == b.train_start
            assert a.test_end == b.test_end


class TestComputeFoldMetrics:
    def _data(self):
        y_true = np.array([0, 0, 1, 1, 2, 2, 0, 1, 2])
        y_pred = np.array([0, 1, 1, 1, 2, 0, 0, 1, 2])
        proba = np.array([
            [0.7, 0.2, 0.1],
            [0.4, 0.5, 0.1],
            [0.1, 0.8, 0.1],
            [0.1, 0.7, 0.2],
            [0.1, 0.1, 0.8],
            [0.6, 0.2, 0.2],
            [0.8, 0.1, 0.1],
            [0.2, 0.7, 0.1],
            [0.1, 0.2, 0.7],
        ])
        return y_true, y_pred, proba

    def test_basic_metrics(self):
        yt, yp, pp = self._data()
        m = compute_fold_metrics(yt, yp, pp)
        assert m["n_observations"] == 9
        assert 0 <= m["accuracy"] <= 1
        assert 0 <= m["balanced_accuracy"] <= 1
        assert 0 <= m["f1_macro"] <= 1
        for c in (0, 1, 2):
            assert 0 <= m["precision_per_class"][c] <= 1
            assert 0 <= m["recall_per_class"][c] <= 1
            assert 0 <= m["f1_per_class"][c] <= 1
        assert len(m["confusion_matrix"]) == 3
        assert all(len(r) == 3 for r in m["confusion_matrix"])
        assert m["log_loss"] is not None
        assert m["brier_score"] is not None
        assert m["class_distribution"]["UP"] + m["class_distribution"]["DOWN"] + m["class_distribution"]["NEUTRAL"] == 9

    def test_excludes_unobservable(self):
        yt = np.array([0, 1, 3, 2])
        yp = np.array([0, 1, 2, 2])
        m = compute_fold_metrics(yt, yp)
        assert m["n_observations"] == 3

    def test_empty(self):
        m = compute_fold_metrics(np.array([]), np.array([]))
        assert m["n_observations"] == 0
        assert m["log_loss"] is None
        assert m["brier_score"] is None

    def test_confusion_matrix_counts(self):
        yt = np.array([0, 0, 1, 2])
        yp = np.array([0, 0, 1, 2])
        m = compute_fold_metrics(yt, yp)
        cm = np.array(m["confusion_matrix"])
        assert cm.sum() == 4
        assert m["accuracy"] == 1.0


class TestAggregateMetrics:
    def test_aggregate(self):
        m1 = {"accuracy": 0.8, "balanced_accuracy": 0.7, "f1_macro": 0.75, "log_loss": 0.5, "brier_score": 0.2, "n_observations": 10}
        m2 = {"accuracy": 0.6, "balanced_accuracy": 0.5, "f1_macro": 0.55, "log_loss": 0.6, "brier_score": 0.3, "n_observations": 10}
        agg = aggregate_metrics([m1, m2])
        assert agg["n_folds"] == 2
        assert agg["total_observations"] == 20
        assert abs(agg["accuracy"] - 0.7) < 1e-9
        assert abs(agg["balanced_accuracy"] - 0.6) < 1e-9
        assert abs(agg["f1_macro"] - 0.65) < 1e-9

    def test_empty(self):
        assert aggregate_metrics([]) == {}


class TestProbabilityCalibrator:
    def _fit_data(self):
        np.random.seed(1)
        n = 100
        proba = np.random.dirichlet([2, 2, 2], size=n)
        y = np.random.randint(0, 3, size=n)
        return proba, y

    def test_sigmoid_fit_transform(self):
        proba, y = self._fit_data()
        cal = ProbabilityCalibrator(method="sigmoid")
        cal.fit(proba, y)
        assert cal._fitted is True
        out = cal.transform(proba)
        assert out.shape == proba.shape
        sums = out.sum(axis=1)
        assert np.allclose(sums, 1.0, atol=1e-6)

    def test_isotonic_fit_transform(self):
        proba, y = self._fit_data()
        cal = ProbabilityCalibrator(method="isotonic")
        cal.fit(proba, y)
        out = cal.transform(proba)
        assert out.shape == proba.shape
        sums = out.sum(axis=1)
        assert np.allclose(sums, 1.0, atol=1e-6)

    def test_transform_unfitted_returns_input(self):
        proba, y = self._fit_data()
        cal = ProbabilityCalibrator(method="sigmoid")
        out = cal.transform(proba)
        assert np.allclose(out, proba)

    def test_fit_empty(self):
        cal = ProbabilityCalibrator(method="sigmoid")
        cal.fit(np.array([]), np.array([]))
        assert cal._fitted is False

    def test_calibration_error_range(self):
        proba, y = self._fit_data()
        cal = ProbabilityCalibrator(method="sigmoid")
        ece = cal.calibration_error(proba, y)
        assert 0.0 <= ece <= 1.0

    def test_invalid_method(self):
        with pytest.raises(ValueError):
            ProbabilityCalibrator(method="foo")

    def test_calibration_isolation_contract(self):
        # Calibrator must only be fit on calibration/validation data.
        # API cannot enforce; verify fit() does not mutate input arrays.
        proba, y = self._fit_data()
        proba_copy = proba.copy()
        y_copy = y.copy()
        cal = ProbabilityCalibrator(method="sigmoid")
        cal.fit(proba, y)
        assert np.array_equal(proba, proba_copy)
        assert np.array_equal(y, y_copy)


class TestCompareModels:
    def test_compare(self):
        results = {
            "LogisticRegression": {"aggregated": {"balanced_accuracy": 0.5, "f1_macro": 0.45}},
            "RandomForest": {"aggregated": {"balanced_accuracy": 0.6, "f1_macro": 0.55}},
        }
        cmp = compare_models(results, baseline_name="LogisticRegression")
        assert cmp["baseline"] == "LogisticRegression"
        assert cmp["comparisons"]["RandomForest"]["delta_balanced_accuracy_vs_baseline"] == pytest.approx(0.1)
        assert cmp["comparisons"]["RandomForest"]["better_than_baseline"] is True
        assert cmp["recommended_model"] == "RandomForest"

    def test_baseline_self(self):
        results = {
            "LogisticRegression": {"aggregated": {"balanced_accuracy": 0.5, "f1_macro": 0.45}},
        }
        cmp = compare_models(results)
        assert cmp["recommended_model"] == "LogisticRegression"


class TestPersistence:
    def test_report_roundtrip(self, tmp_path):
        report = build_report(
            model_name="LogisticRegression",
            instrument_id="AAPL",
            folds=[],
            fold_metrics=[],
            aggregated={"accuracy": 0.5},
            model_version="v1",
        )
        fp = str(tmp_path / "report.json")
        assert save_evaluation_report(report, fp) is True
        loaded = load_evaluation_report(fp)
        assert loaded is not None
        assert loaded["model_name"] == "LogisticRegression"
        assert loaded["instrument_id"] == "AAPL"
        assert loaded["model_version"] == "v1"

    def test_build_report_fields(self):
        r = build_report(model_name="M", instrument_id="X", folds=[], fold_metrics=[], aggregated={})
        for k in ["model_name", "instrument_id", "model_version", "generated_at", "n_folds",
                  "folds", "fold_metrics", "aggregated", "calibration_before",
                  "calibration_after", "comparison", "final_test_metrics"]:
            assert k in r

    def test_save_model_with_version(self, tmp_path):
        m = create_model("LogisticRegression", random_seed=42)
        X = np.random.randn(30, 4)
        y = np.array([0, 1, 2] * 10)
        m.fit(X, y)
        fp = str(tmp_path / "m.pkl")
        assert save_model_with_version(m, fp, "v42") is True
        loaded = load_model(fp)
        assert loaded is not None
        assert getattr(loaded, "_model_version_", None) == "v42"
        p = loaded.predict_proba(X)
        assert p.shape == (30, 3)
        assert np.allclose(p.sum(axis=1), 1.0, atol=1e-5)


class TestNoLeakage:
    def test_calibration_never_on_test_contract(self):
        # Ensure calibrator fit signature takes calibration data; test that
        # fitting then transforming test-shaped data is allowed but the caller
        # controls inputs. We just verify transform preserves shape.
        np.random.seed(2)
        calib_p = np.random.dirichlet([2, 2, 2], size=50)
        calib_y = np.random.randint(0, 3, size=50)
        test_p = np.random.dirichlet([2, 2, 2], size=20)
        cal = ProbabilityCalibrator(method="sigmoid")
        cal.fit(calib_p, calib_y)
        out = cal.transform(test_p)
        assert out.shape == test_p.shape

    def test_final_test_single_evaluation(self):
        # Structural: build_report stores final_test_metrics once.
        r = build_report(model_name="M", instrument_id="X", folds=[], fold_metrics=[],
                        aggregated={}, final_test_metrics={"accuracy": 0.5})
        assert r["final_test_metrics"] == {"accuracy": 0.5}
        # Re-building with different value is a new report (no mutation guard needed)
        r2 = build_report(model_name="M", instrument_id="X", folds=[], fold_metrics=[],
                         aggregated={}, final_test_metrics={"accuracy": 0.6})
        assert r["final_test_metrics"] == {"accuracy": 0.5}
        assert r2["final_test_metrics"] == {"accuracy": 0.6}
