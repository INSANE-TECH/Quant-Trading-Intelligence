# Model Evaluation and Reliability

Day 4 of the Quant Trading Intelligence roadmap. This document describes the
walk-forward validation, metric computation, probability calibration, model
comparison, and final untouched test-set protocol implemented in
`backend/app/ml/evaluation.py`.

## Scope

- Walk-forward validation with embargo at every boundary.
- Metric computation: per instrument, per fold, and aggregated.
- Probability calibration (sigmoid / isotonic), fit only on chronological
  calibration data.
- Model comparison vs. the Logistic Regression baseline.
- A single, final, untouched test evaluation.
- Persistence and reproducibility of reports and model versions.

Out of scope (Day 4 does NOT include): strategy decisions, backtesting,
risk management, paper trading, or frontend changes.

## Walk-forward validation

`WalkForwardSplitter` produces expanding-window folds. Each fold contains
train / validation / test segments separated by embargo gaps of
`horizon + 1` indices (7 for the default 5-session horizon).

- Folds advance chronologically; test segments are non-overlapping.
- Embargo gaps are excluded from every segment.
- `WalkForwardSplitter.verify_embargo(fold, horizon)` asserts
  `val_start - train_end > horizon` and `test_start - val_end > horizon`.

## Metrics

`compute_fold_metrics(y_true, y_pred, proba)` returns:

- `n_observations`
- `accuracy`
- `balanced_accuracy`
- `precision_per_class` (UP / DOWN / NEUTRAL)
- `recall_per_class`
- `f1_per_class`
- `f1_macro`
- `confusion_matrix` (3x3)
- `log_loss` (multiclass, when probabilities supplied)
- `brier_score` (multiclass, mean squared error vs one-hot)
- `class_distribution` (UP / DOWN / NEUTRAL counts)

UNOBSERVABLE (label 3) samples are excluded by default.
`aggregate_metrics` averages across folds (unweighted).

## Probability calibration

`ProbabilityCalibrator` supports `sigmoid` (Platt scaling via logistic
regression per class) and `isotonic` (IsotonicRegression, used when at
least 50 calibration samples are available). Output rows are renormalized
to sum to ~1.

Rules:
- Calibration is fit on chronological validation/calibration folds ONLY.
- Never fit on the final untouched test set.
- `calibration_error` reports multiclass ECE (one-vs-rest, 10 bins).

## Model comparison

`compare_models` compares each model's aggregated `balanced_accuracy` and
`f1_macro` to the `LogisticRegression` baseline via deltas and a
`better_than_baseline` flag. The recommended model is selected by
`(balanced_accuracy, f1_macro)`. Selection uses validation folds only.

## Final untouched test set

The final test set is evaluated exactly once, after all model decisions
are finalized. `build_report` stores `final_test_metrics` once per report.
No repeated tuning on the test set is permitted.

## Persistence and reproducibility

- `save_evaluation_report` / `load_evaluation_report`: JSON reports with
  fold ranges, embargo indices, fold metrics, aggregated metrics,
  calibration before/after, comparison, final test metrics, and
  `generated_at` timestamp.
- `save_model_with_version` stamps `_model_version_` on the model and
  persists via pickle, enabling model-version linkage in reports.
- Determinism: `RANDOM_SEED` (42) is used by model constructors.

## Limitations

- Classification metrics do NOT imply profitability. A model with high
  accuracy/balanced accuracy is not by itself a profitable strategy.
- Metrics are computed on historical, in-sample walk-forward folds and
  do not guarantee out-of-sample performance.
- Class imbalance is handled via class weights, not resampling.
- Warmup NaNs are preserved, not imputed, for technical indicators.