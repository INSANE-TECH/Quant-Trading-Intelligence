import numpy as np
from app.ml.dataset import MLDataset
from app.ml.preprocessing import FinancialFeaturePreprocessor
from app.ml.models import RandomForestModel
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

# Train RandomForest
model = RandomForestModel(n_estimators=200)
model.fit(splits['train']['X'], splits['train']['y'])

# Now test the full StrategyEngine integration with FORCED UP prediction
from app.strategy.engine import StrategyEngine
from app.strategy.models import MLPrediction
from app.data.storage import DataStorage
from datetime import datetime
from app.strategy.config import StrategyConfig

# Get latest candles for AAPL
storage = DataStorage(DATABASE_PATH)
candles = storage.get_all(3)

# Get latest feature set from FeatureCalculator
from app.features.calculator import FeatureCalculator
calculator = FeatureCalculator()
feature_set = calculator.calculate_features_for_instrument(
    instrument_id=3, symbol='AAPL', exchange='NASDAQ', candles=candles
)

# Create FORCED UP MLPrediction (simulate a bullish signal)
ml_pred = MLPrediction(
    model_name='RandomForest',
    probabilities=[0.70, 0.15, 0.15],  # Strong UP signal
    predicted_class=0,  # UP
    confidence=0.70,
    top_two_gap=0.55,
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
print(f'Signals: trend_up={decision.technical_signals.trend_up}, trend_down={decision.technical_signals.trend_down}')
print(f'Score breakdown: ML={decision.opportunity_score.ml_component:.1f}, Trend={decision.opportunity_score.trend_component:.1f}, Momentum={decision.opportunity_score.momentum_component:.1f}')
print(f'Explanation: {decision.explanations[0] if decision.explanations else "None"}')

# Now test Risk Management integration
print('\n=== RISK MANAGEMENT INTEGRATION ===')
from app.risk.manager import validate_trade_risk
from app.risk.models import PortfolioState
from datetime import datetime

# Create a portfolio state with the trade plan
portfolio = PortfolioState(
    timestamp=datetime.now(),
    equity=100000.0,
    positions={},
    gross_long_exposure=0.0,
    gross_short_exposure=0.0,
    net_exposure=0.0,
    daily_realized_pnl=0.0,
    weekly_realized_pnl=0.0,
    monthly_realized_pnl=0.0,
    peak_equity=100000.0,
    max_drawdown_pct=0.0,
    unrealized_pnl=0.0,
    price_marks={},
)

# Validate trade risk
if decision.trade_plan and decision.position_size and decision.position_size.valid:
    risk_result = validate_trade_risk(
        trade_decision=decision,
        config=None,
        portfolio_state=portfolio,
        period_tracker=None,
    )
    print(f'Risk validation: {risk_result}')
    print(f'  Approved: {risk_result.approved}')
    print(f'  Decision Outcome: {risk_result.decision_outcome}')
    if risk_result.violation_type:
        print(f'  Violation: {risk_result.violation_type} - {risk_result.message}')
else:
    print('No valid trade plan or position size')

# Test Paper Trading API
print('\n=== PAPER TRADING INTEGRATION ===')
from app.paper_trading.persistence import PaperTradingDatabase, DatabaseConfig
from app.paper_trading.models import Account, OrderRequest, OrderSide, OrderType, TimeInForce, PriceQuote
from app.paper_trading.portfolio import PortfolioManager
from app.paper_trading.orders import OrderRouter
from app.paper_trading.execution import ExecutionEngine, InMemoryMarketDataProvider
from app.paper_trading.risk_integration import create_risk_manager, PaperTradingRiskAction
from app.paper_trading.config import PaperTradingConfig
from decimal import Decimal
from uuid import uuid4
from datetime import datetime, timezone
from app.paper_trading.orders import OrderManager

# Create database and components
db = PaperTradingDatabase(DatabaseConfig(path="paper_trading_test.db"))
db.reset_instance()  # Ensure clean state
db = PaperTradingDatabase.get_instance(DatabaseConfig(path="paper_trading_test.db"))

# Create account
account_id = str(uuid4())
now = datetime.now(timezone.utc)
config = PaperTradingConfig()
account = Account(
    id=account_id,
    name='Test Account',
    initial_equity=Decimal("100000.0"),
    cash_balance=Decimal("100000.0"),
    buying_power=Decimal("100000.0") * Decimal(str(config.margin.leverage)),
    margin_used=Decimal("0"),
    maintenance_margin=Decimal("0"),
    currency='USD',
    leverage=Decimal("1.0"),
    created_at=now,
    updated_at=now,
    is_active=True,
    config=config,
)
db.create_account(account)
print(f'Created account: {account_id}')

# Initialize portfolio manager
portfolio_manager = PortfolioManager()
portfolio_manager.initialize_account(account)

# Initialize risk manager
risk_manager = create_risk_manager(account, portfolio_manager, config)

# Initialize order manager
from app.paper_trading.orders import OrderManager
order_manager = OrderManager(
    execution_engine=None,  # Will set after
    portfolio_manager=portfolio_manager,
    database=db,
)

# Initialize order router
order_router = OrderRouter(order_manager=order_manager)

# Initialize execution engine with synthetic price
exec_engine = ExecutionEngine(
    market_data=None,  # Will set after
)
order_manager.execution_engine = exec_engine

# Set market price via market data provider
current_price = candles[-1]['close']
market_data = InMemoryMarketDataProvider()
market_data.set_price(
    symbol='AAPL',
    bid=current_price - 0.5,
    ask=current_price + 0.5,
    last=current_price,
    bid_size=100,
    ask_size=100
)
exec_engine.market_data = market_data

# Try to place order based on decision
if decision.decision.value == 'BUY' and decision.trade_plan and decision.position_size and decision.position_size.valid:
    result = order_router.place_and_submit(
        OrderRequest(
            account_id=account_id,
            symbol='AAPL',
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal(str(decision.position_size.quantity)),
        )
    )
    print(f'Order result: success={result.success}, status={result.status}, fills={len(result.fills)}')

    fills = result.fills
    print(f'Fills: {len(fills)}')
    for fill in fills:
        print(f'  Fill: {fill.symbol} {fill.side} {fill.quantity} @ {fill.price}')

    # Check position
    positions = portfolio_manager.get_all_positions()
    print(f'Positions: {len(positions)}')
    for sym, pos in positions.items():
        print(f'  {sym}: {pos.quantity} @ {pos.avg_entry_price}')

    # Check P&L
    pnl = portfolio_manager.get_portfolio_summary()
    print(f'P&L: {pnl}')
else:
    print(f'Decision was {decision.decision.value}, no order placed')