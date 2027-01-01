import numpy as np
from app.ml.dataset import MLDataset
from app.ml.preprocessing import FinancialFeaturePreprocessor
from app.ml.models import LogisticRegressionModel
from app.config import DATABASE_PATH

# Prepare feature vectors
ml_dataset = MLDataset(database_path=DATABASE_PATH)
df, labels, observable = ml_dataset.prepare_feature_vectors(instrument_id=3)
print(f'DataFrame shape: {df.shape}')
print(f'Labels shape: {labels.shape}')
print(f'Observable shape: {observable.shape}')

# Feature matrix
feature_names = ml_dataset._get_feature_names_from_calculator()
feature_matrix, _ = ml_dataset._extract_available_features(df, feature_names)
print(f'Feature matrix shape: {feature_matrix.shape}')
print(f'NaN count: {np.isnan(feature_matrix).sum()}')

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
print(f'After preprocessing: {X_imputed.shape}')
print(f'NaN count after: {np.isnan(X_imputed).sum()}')

# Split
splits = ml_dataset.split_dataset(X_imputed, y, np.ones(len(y), dtype=bool))
print(f'Train: {splits["train"]["n_observations"]}')
print(f'Val: {splits["validation"]["n_observations"]}')
print(f'Test: {splits["test"]["n_observations"]}')

# Train Logistic Regression
model = LogisticRegressionModel()
model.fit(splits['train']['X'], splits['train']['y'])
print(f'Model status: {model.get_status()}')
print(f'Training score: {model._training_score_}')

# Test predictions
if splits['test']['n_observations'] > 0:
    proba = model.predict_proba(splits['test']['X'])
    print(f'Test proba shape: {proba.shape}')
    preds = model.predict(splits['test']['X'])
    print(f'Test preds: {preds[:10]}')
    acc = model.score(splits['test']['X'], splits['test']['y'])
    print(f'Test accuracy: {acc}')