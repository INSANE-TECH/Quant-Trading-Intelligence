import numpy as np
from app.ml.dataset import MLDataset
from app.ml.preprocessing import FinancialFeaturePreprocessor
from app.ml.models import LogisticRegressionModel, RandomForestModel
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

# Use FinancialFeaturePreprocessor with imputation
preprocessor = FinancialFeaturePreprocessor(scale='standard', handle_missing='mean')
X_imputed = preprocessor.fit_transform(X)

# Split
splits = ml_dataset.split_dataset(X_imputed, y, np.ones(len(y), dtype=bool))

# Train RandomForest (better for this data)
model = RandomForestModel(n_estimators=200)
model.fit(splits['train']['X'], splits['train']['y'])

# Now test the full StrategyEngine integration
from app.strategy.engine import StrategyEngine
from app.strategy.models import MLPrediction
from app.data.storage import DataStorage
from datetime import datetime

# Get latest candles for AAPL
storage = DataStorage(DATABASE_PATH)
candles = storage.get_all(3)
print(f'Total candles: {len(candles)}')

# Get latest feature set from FeatureCalculator
from app.features.calculator import FeatureCalculator
calculator = FeatureCalculator()
feature_set = calculator.calculate_features_for_instrument(
    instrument_id=3, symbol='AAPL', exchange='NASDAQ', candles=candles
)
print(f'Feature set: {feature_set}')

# Create MLPrediction from latest data
latest_X = X_imputed[-1:].reshape(1, -1)
proba = model.predict_proba(latest_X)
pred = model.predict(latest_X)
print(f'Latest proba: {proba}')
print(f'Latest pred: {pred}')

ml_pred = MLPrediction(
    model_name='RandomForest',
    probabilities=proba[0].tolist(),
    predicted_class=int(pred[0]),
    confidence=float(np.max(proba[0])),
    top_two_gap=float(np.sort(proba[0])[-1] - np.sort(proba[0])[-2]),
    prediction_timestamp=datetime.now(),
    is_valid=True,
    validation_message='OK',
)
print(f'MLPrediction: {ml_pred}')

# Test StrategyEngine
engine = StrategyEngine()
decision = engine.generate_decision(
    instrument_id=3,
    symbol='AAPL',
    exchange='NASDAQ',
    candles=candles,
    ml_prediction=ml_pred,
    feature_set=feature_set,
    has_existing_position=False,
)
print(f'\nDecision: {decision.decision}')
print(f'Reasons: {decision.reasons}')
print(f'Plan: {decision.trade_plan}')
print(f'Position Size: {decision.position_size}')
print(f'Score: {decision.opportunity_score}')
print(f'Signals: {decision.technical_signals}')
print(f'Explanation: {decision.explanations[0] if decision.explanations else "None"}')