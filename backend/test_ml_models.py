import numpy as np
from app.ml.dataset import MLDataset
from app.ml.preprocessing import FinancialFeaturePreprocessor
from app.ml.models import LogisticRegressionModel, RandomForestModel, XGBoostModel
from app.config import DATABASE_PATH

# Prepare feature vectors
ml_dataset = MLDataset(database_path=DATABASE_PATH)
df, labels, observable = ml_dataset.prepare_feature_vectors(instrument_id=3)
feature_names = ml_dataset._get_feature_names_from_calculator()
feature_matrix, _ = ml_dataset._extract_available_features(df, feature_names)

# Get valid indices
valid_observable = observable & ~np.all(np.isnan(feature_matrix), axis=1)
X = feature_matrix[valid_observable]
y = labels[valid_observable]
print(f'Valid X shape: {X.shape}')
print(f'Valid y shape: {y.shape}')
print(f'Class distribution: {ml_dataset.get_class_distribution(y)}')

# Use FinancialFeaturePreprocessor with imputation
preprocessor = FinancialFeaturePreprocessor(scale='standard', handle_missing='mean')
X_imputed = preprocessor.fit_transform(X)

# Split
splits = ml_dataset.split_dataset(X_imputed, y, np.ones(len(y), dtype=bool))
print(f'Train: {splits["train"]["n_observations"]}')
print(f'Val: {splits["validation"]["n_observations"]}')
print(f'Test: {splits["test"]["n_observations"]}')

# Train and evaluate all models
models = {
    'LogisticRegression': LogisticRegressionModel(),
    'RandomForest': RandomForestModel(n_estimators=100),
}

# Add XGBoost if available
try:
    models['XGBoost'] = XGBoostModel(n_estimators=100)
except ImportError:
    print("XGBoost not available")

for name, model in models.items():
    print(f'\n--- {name} ---')
    model.fit(splits['train']['X'], splits['train']['y'])
    print(f'Model status: {model.get_status()}')
    print(f'Training score: {model._training_score_:.4f}')

    if splits['test']['n_observations'] > 0:
        proba = model.predict_proba(splits['test']['X'])
        preds = model.predict(splits['test']['X'])
        acc = model.score(splits['test']['X'], splits['test']['y'])
        print(f'Test accuracy: {acc:.4f}')

        # Validation accuracy
        if splits['validation']['n_observations'] > 0:
            val_acc = model.score(splits['validation']['X'], splits['validation']['y'])
            print(f'Validation accuracy: {val_acc:.4f}')

        # Show some probabilities
        print(f'Sample probas (first 5):')
        for i in range(min(5, len(proba))):
            print(f'  {proba[i]} -> pred={preds[i]}, true={splits["test"]["y"][i]}')

        # Feature importance
        importance = model.get_feature_importance()
        if importance:
            sorted_imp = sorted(importance.items(), key=lambda x: x[1], reverse=True)
            print(f'Top 10 features:')
            for feat, imp in sorted_imp[:10]:
                print(f'  {feat}: {imp:.4f}')