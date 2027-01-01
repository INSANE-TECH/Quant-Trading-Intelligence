#!/usr/bin/env python3
"""Day 4 evaluation: Run genuine model evaluation with fetched Yahoo Finance data."""

import sys
sys.path.insert(0, '/c/Projects/Quant-Trading-Intelligence/backend')

import numpy as np
import pickle
import json
from datetime import datetime
from pathlib import Path

# Import sklearn components
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, log_loss, brier_score_loss, precision_score, recall_score, confusion_matrix

# Import ML components
from app.ml.dataset import MLDataset
from app.ml.evaluation import (
    WalkForwardSplitter,
    compute_fold_metrics,
    aggregate_metrics,
    ProbabilityCalibrator,
    compare_models,
    build_report,
    save_evaluation_report,
)
from app.ml.models import MovementModel
from app.config import DATABASE_PATH

# Report paths
REPORT_DIR = Path('C:/Projects/Quant-Trading-Intelligence/backend/reports')
REPORT_DIR.mkdir(exist_ok=True)

EVALUATION_REPORT_PATH = REPORT_DIR / 'day4_evaluation_report.json'

def get_feature_names():
    """Get the list of feature names."""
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
    ]

def train_logistic_regression(X_train, y_train):
    """Train a Logistic Regression model with balanced class weights."""
    model = LogisticRegression(
        max_iter=1000,
        class_weight='balanced',
        random_state=42,
        solver='lbfgs',
    )
    model.fit(X_train, y_train)
    return model

def train_random_forest(X_train, y_train):
    """Train a Random Forest model with balanced class weights."""
    model = RandomForestClassifier(
        n_estimators=100,
        max_depth=10,
        class_weight='balanced',
        random_state=42,
        n_jobs=-1
    )
    model.fit(X_train, y_train)
    return model

def train_xgboost(X_train, y_train):
    """Train an XGBoost model with balanced class weights."""
    try:
        import xgboost as xgb
        model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=6,
            learning_rate=0.1,
            class_weight='balanced',
            random_state=42,
            use_label_encoder=False,
            eval_metric='mlogloss',
            n_jobs=-1
        )
        model.fit(X_train, y_train)
        return model
    except Exception as e:
        print(f"  XGBoost not available: {e}")
        return None

def get_model_predictions(model, X):
    """Get class predictions and probabilities from a model."""
    y_pred = model.predict(X)
    if hasattr(model, 'predict_proba'):
        proba = model.predict_proba(X)
    else:
        proba = None
    return y_pred, proba

def run_instrument_evaluation(instrument_symbol, df, labels, observable, feature_names):
    """Run walk-forward evaluation for a single instrument."""
    print(f"\n{'='*60}")
    print(f"Evaluating: {instrument_symbol}")
    print(f"{'='*60}")

    n = len(df)
    if n == 0:
        print(f"  No data for {instrument_symbol}")
        return None

    print(f"  Total observations: {n}")

    # Extract features and labels
    close = df['close'].values.astype(float)

    # Build feature matrix using the same logic as MLDataset
    from app.ml.dataset import MLDataset
    dataset = MLDataset(str(DATABASE_PATH))
    feature_matrix, _ = dataset._extract_available_features(df, feature_names)

    # labels and observable come from prepare_feature_vectors (passed in)
    # Count class distribution
    obs_labels = labels[observable]
    up_count = np.sum(obs_labels == 0)
    down_count = np.sum(obs_labels == 1)
    neutral_count = np.sum(obs_labels == 2)
    unobs_count = np.sum(obs_labels == 3)

    print(f"  Label distribution (observable): UP={up_count}, DOWN={down_count}, NEUTRAL={neutral_count}")
    print(f"  Unobservable labels: {unobs_count}")

    if np.sum(observable) < 100:
        print(f"  Skipping: insufficient observable data ({np.sum(observable)} observations)")
        return None

    # Genuine expanding-window walk-forward validation with embargo at every
    # boundary (train->validation and validation->test). Uses the shared
    # WalkForwardSplitter so folds are chronological, non-overlapping in test,
    # and the embargo gap (horizon+1 = 6) exceeds the horizon (5).
    splitter = WalkForwardSplitter(horizon=5, n_folds=3, test_size=0.2, validation_size=0.15)
    folds = splitter.split(n)
    print(f"  Walk-forward folds produced: {len(folds)} (embargo gap = {splitter.gap} > horizon 5)")

    if not folds:
        print(f"  Skipping: no valid walk-forward folds")
        return None

    # Build per-fold data: filter observable labels, impute NaN from train mean.
    fold_data = []
    for fold in folds:
        train_X = feature_matrix[fold.train_start:fold.train_end].copy()
        train_y = labels[fold.train_start:fold.train_end].copy()
        val_X = feature_matrix[fold.val_start:fold.val_end].copy()
        val_y = labels[fold.val_start:fold.val_end].copy()
        test_X = feature_matrix[fold.test_start:fold.test_end].copy()
        test_y = labels[fold.test_start:fold.test_end].copy()

        def filter_observable(X, y):
            mask = y != 3
            return X[mask], y[mask]

        train_X, train_y = filter_observable(train_X, train_y)
        val_X, val_y = filter_observable(val_X, val_y)
        test_X, test_y = filter_observable(test_X, test_y)

        # Impute NaN features: fit imputation values on train, apply to all splits
        train_mean = np.nanmean(train_X, axis=0)
        train_mean = np.where(np.isnan(train_mean), 0.0, train_mean)
        fill = np.broadcast_to(train_mean, train_X.shape)
        train_X[np.isnan(train_X)] = fill[np.isnan(train_X)]
        fill = np.broadcast_to(train_mean, val_X.shape)
        val_X[np.isnan(val_X)] = fill[np.isnan(val_X)]
        fill = np.broadcast_to(train_mean, test_X.shape)
        test_X[np.isnan(test_X)] = fill[np.isnan(test_X)]

        if len(train_y) < 10 or len(val_y) < 5 or len(test_y) < 5:
            print(f"  Skipping fold {fold.fold_id}: insufficient data after filtering "
                  f"(train={len(train_y)}, val={len(val_y)}, test={len(test_y)})")
            continue

        train_dates = df['trading_date'].iloc[fold.train_start:fold.train_end]
        val_dates = df['trading_date'].iloc[fold.val_start:fold.val_end]
        test_dates = df['trading_date'].iloc[fold.test_start:fold.test_end]

        fold_data.append({
            'fold': fold,
            'train_X': train_X, 'train_y': train_y,
            'val_X': val_X, 'val_y': val_y,
            'test_X': test_X, 'test_y': test_y,
            'train_date_range': [str(train_dates.iloc[0]), str(train_dates.iloc[-1])],
            'val_date_range': [str(val_dates.iloc[0]), str(val_dates.iloc[-1])],
            'test_date_range': [str(test_dates.iloc[0]), str(test_dates.iloc[-1])],
            'embargo_train_val': list(fold.embargo_train_val),
            'embargo_val_test': list(fold.embargo_val_test),
        })

    if not fold_data:
        print(f"  Skipping: no folds with sufficient data after filtering")
        return None

    print(f"  Valid folds: {len(fold_data)}")
    for fd in fold_data:
        f = fd['fold']
        print(f"    fold {f.fold_id}: train=[{f.train_start},{f.train_end}) n={len(fd['train_y'])} "
              f"dates={fd['train_date_range']} | val=[{f.val_start},{f.val_end}) n={len(fd['val_y'])} "
              f"dates={fd['val_date_range']} | test=[{f.test_start},{f.test_end}) n={len(fd['test_y'])} "
              f"dates={fd['test_date_range']} | embargo_tv={f.val_start - f.train_end} embargo_vt={f.test_start - f.val_end}")

    # Train and evaluate each model across all folds.
    results = {}
    model_names = ['LogisticRegression', 'RandomForest', 'XGBoost']

    for model_name in model_names:
        print(f"\n  --- {model_name} ---")
        model_results = {
            'instrument': instrument_symbol,
            'model': model_name,
            'folds': [],
            'aggregated': {},
            'test_metrics': {},
            'calibration_before': [],
            'calibration_after': [],
        }

        fold_val_metrics = []
        fold_test_metrics = []

        for fd in fold_data:
            fold = fd['fold']
            fold_result = {'fold_id': fold.fold_id}

            # Train model on this fold's expanding training window
            if model_name == 'LogisticRegression':
                model = train_logistic_regression(fd['train_X'], fd['train_y'])
            elif model_name == 'RandomForest':
                model = train_random_forest(fd['train_X'], fd['train_y'])
            else:
                model = train_xgboost(fd['train_X'], fd['train_y'])
                if model is None:
                    print(f"    fold {fold.fold_id}: XGBoost unavailable, skipping fold")
                    continue

            # ---- Validation evaluation ----
            val_pred, val_proba = get_model_predictions(model, fd['val_X'])
            val_metrics = compute_fold_metrics(fd['val_y'], val_pred, val_proba)
            fold_result['validation'] = val_metrics
            print(f"    fold {fold.fold_id} val: acc={val_metrics['accuracy']:.4f} "
                  f"bal_acc={val_metrics['balanced_accuracy']:.4f} f1={val_metrics['f1_macro']:.4f}")

            # Calibration fit on validation (chronological calibration) data ONLY.
            calibrator = ProbabilityCalibrator(method='isotonic')
            calibrator.fit(val_proba, fd['val_y'])
            cal_before = calibrator.calibration_error(val_proba, fd['val_y'])
            model_results['calibration_before'].append(
                {'fold_id': fold.fold_id, 'ECE': cal_before})

            # ---- Test evaluation (uncalibrated) ----
            test_pred, test_proba = get_model_predictions(model, fd['test_X'])
            test_metrics = compute_fold_metrics(fd['test_y'], test_pred, test_proba)
            fold_result['test'] = test_metrics
            print(f"    fold {fold.fold_id} test: acc={test_metrics['accuracy']:.4f} "
                  f"bal_acc={test_metrics['balanced_accuracy']:.4f} f1={test_metrics['f1_macro']:.4f}")

            # Calibrated test evaluation (calibration fit on validation, applied to test)
            calibrated_test_proba = calibrator.transform(test_proba)
            calibrated_test_metrics = compute_fold_metrics(fd['test_y'], test_pred, calibrated_test_proba)
            cal_after = calibrator.calibration_error(calibrated_test_proba, fd['test_y'])
            fold_result['calibrated_test'] = calibrated_test_metrics
            model_results['calibration_after'].append(
                {'fold_id': fold.fold_id, 'ECE': cal_after})
            print(f"    fold {fold.fold_id} calibrated test: ECE={cal_after:.4f}")

            # Fold metadata (dates + embargo boundaries)
            fold_result['train_date_range'] = fd['train_date_range']
            fold_result['val_date_range'] = fd['val_date_range']
            fold_result['test_date_range'] = fd['test_date_range']
            fold_result['embargo_train_val'] = fd['embargo_train_val']
            fold_result['embargo_val_test'] = fd['embargo_val_test']

            model_results['folds'].append(fold_result)
            fold_val_metrics.append(val_metrics)
            fold_test_metrics.append(test_metrics)

        # Aggregated validation metrics are used for model comparison/selection
        # (validation folds only — never the test set).
        model_results['aggregated'] = aggregate_metrics(fold_val_metrics)
        # Aggregated test metrics are the final held-out evaluation (reported separately).
        model_results['test_metrics'] = aggregate_metrics(fold_test_metrics)

        results[model_name] = model_results

    return results

def main():
    print("="*60)
    print("DAY 4 EVALUATION - GENUINE MODEL EVALUATION")
    print("="*60)
    print(f"Date: {datetime.now().isoformat()}")
    print(f"Database: {DATABASE_PATH}")

    # Import dataset preparation
    dataset = MLDataset(str(DATABASE_PATH))

    # Get instrument IDs
    instrument_ids = dataset.get_instrument_ids()
    print(f"\nFound {len(instrument_ids)} instruments in database")

    if len(instrument_ids) == 0:
        print("No instruments found. Exiting.")
        return

    feature_names = get_feature_names()

    all_results = {}

    for inst_id in instrument_ids:
        # Get instrument info
        from app.data.storage import DataStorage
        storage = DataStorage(str(DATABASE_PATH))
        inst_info = storage.get_instrument(inst_id)

        if inst_info is None:
            continue

        symbol = inst_info['symbol']

        # Get data for this instrument
        df, labels, observable = dataset.prepare_feature_vectors(inst_id)

        if df is None or df.empty or labels is None:
            print(f"\nNo data for {symbol} (ID: {inst_id})")
            continue

        # Run evaluation
        result = run_instrument_evaluation(symbol, df, labels, observable, feature_names)

        if result:
            all_results[symbol] = result

    # Build comparison report
    print("\n" + "="*60)
    print("MODEL COMPARISON")
    print("="*60)

    comparison_results = {}
    for symbol, results in all_results.items():
        comparison = compare_models(results)
        comparison_results[symbol] = comparison
        print(f"\n{symbol}:")
        for model_name, comp in comparison['comparisons'].items():
            print(f"  {model_name}: balanced_acc={comp['balanced_accuracy']:.4f}, "
                  f"vs_baseline={comp['delta_balanced_accuracy_vs_baseline']:.4f}")
        print(f"  Recommended: {comparison.get('recommended_model', 'N/A')}")

    # Build final report
    final_report = {
        'evaluation_date': datetime.now().isoformat(),
        'database_path': str(DATABASE_PATH),
        'instrument_count': len(all_results),
        'instruments': list(all_results.keys()),
        'results_by_instrument': all_results,
        'comparison_by_instrument': comparison_results,
        'horizon': 5,
        'thresholds': {'up': 0.01, 'down': -0.01},
    }

    # Save report
    save_evaluation_report(final_report, str(EVALUATION_REPORT_PATH))
    print(f"\n\nReport saved to: {EVALUATION_REPORT_PATH}")

    # Print summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)

    for symbol, results in all_results.items():
        print(f"\n{symbol} (test = final held-out test set of walk-forward folds):")
        for model_name, model_res in results.items():
            test_metrics = model_res.get('test_metrics', {})
            agg = model_res.get('aggregated', {})
            print(f"  {model_name}:")
            print(f"    validation (aggregated): bal_acc={agg.get('balanced_accuracy', 0):.4f} "
                  f"f1={agg.get('f1_macro', 0):.4f} folds={agg.get('n_folds', 0)} "
                  f"obs={agg.get('total_observations', 0)}")
            print(f"    test (held-out): bal_acc={test_metrics.get('balanced_accuracy', 0):.4f} "
                  f"f1={test_metrics.get('f1_macro', 0):.4f} log_loss={test_metrics.get('log_loss')} "
                  f"brier={test_metrics.get('brier_score')} obs={test_metrics.get('total_observations', 0)}")

if __name__ == '__main__':
    main()