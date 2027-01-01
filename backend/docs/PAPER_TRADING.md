# Paper Trading Engine Documentation

## Overview

The Paper Trading Engine is a comprehensive simulation system for quantitative trading strategies. It provides a realistic trading environment with full order lifecycle management, simulated execution with slippage and commission, real-time portfolio tracking, and integration with the Day 7 Risk Management Engine.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      Paper Trading Engine                        │
├─────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │   Account    │  │   Order      │  │   Portfolio          │  │
│  │   Management │◄─┤   Manager    │◄─┤   Manager            │  │
│  └──────────────┘  └──────┬───────┘  └──────────┬───────────┘  │
│                           │                     │              │
│                    ┌──────▼───────┐    ┌────────▼────────┐    │
│                    │  Execution   │    │  Risk Manager   │    │
│                    │  Engine      │    │  (Day 7 Engine) │    │
│                    └──────┬───────┘    └────────┬────────┘    │
│                           │                     │              │
│                    ┌──────▼─────────────────────▼────────┐    │
│                    │       Persistence Layer (SQLite)     │    │
│                    └─────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────┘
```

## Components

### 1. Account Management (`config.py`, `models.py`)

Manages paper trading accounts with:
- **Initial Equity**: Starting capital
- **Cash Balance**: Available cash for trading
- **Buying Power**: Cash + margin available
- **Margin Used**: Current margin utilization
- **Maintenance Margin**: Minimum margin requirement
- **Leverage**: Account leverage (default 1.0, max 10.0)
- **Effective Equity**: `cash_balance + unrealized_pnl`

### 2. Order Management (`orders.py`)

#### Order Types
- **MARKET**: Execute at best available price
- **LIMIT**: Execute at specified price or better
- **STOP**: Market order triggered when price reaches stop price
- **STOP_LIMIT**: Limit order triggered when price reaches stop price

#### Time in Force (TIF)
- **DAY**: Expires at end of trading day
- **GTC**: Good Till Canceled
- **IOC**: Immediate or Cancel (fill what you can, cancel rest)
- **FOK**: Fill or Kill (fill entire order or cancel)

#### Order Lifecycle
```
PENDING → SUBMITTED → PARTIAL → FILLED
                ↓
            CANCELLED
                ↓
            REJECTED
```

### 3. Execution Engine (`execution.py`)

Simulates realistic trade execution with:

#### Slippage Model
- **Base Slippage**: Configurable bps (default 1 bp)
- **Volatility Scaling**: Scales with recent volatility
- **Volume Impact**: Square-root market impact model
- **Spread Cost**: Half-spread crossing cost

#### Commission Model
- **Per Share**: Fixed cost per share (default $0.005)
- **Per Trade**: Fixed cost per trade (default $1.00)
- **Percentage**: Percentage of notional (default 0%)
- **Minimum**: Minimum commission per trade (default $1.00)

#### Fill Logic
- Price determination based on order type and market data
- Partial fill support
- IOC/FOK handling
- Fill timestamps and liquidity flags

### 4. Portfolio Manager (`portfolio.py`)

Real-time portfolio tracking:
- **Mark-to-Market**: Updates position values with latest prices
- **Unrealized P&L**: `(current_price - avg_entry_price) * quantity`
- **Realized P&L**: Accumulated from closed positions
- **VWAP Entry Price**: Volume-weighted average for multiple entries
- **Long/Short Support**: Both directions with correct P&L sign
- **Exposure Tracking**: Gross, net, long, short exposure
- **Sector/Currency Exposure**: Concentration analysis
- **Margin Calculations**: Initial and maintenance margin

### 5. Risk Integration (`risk_integration.py`)

**REUSES Day 7 Risk Engine** - Does NOT duplicate:
- `RiskValidationResult`, `DecisionOutcome`, `ViolationType`, `ViolationSeverity`
- `DrawdownTracker` with dual CircuitBreakerStatus (lifetime + period)
- `PortfolioExposure` with sector/currency concentration
- `PeriodTracker` with daily/weekly/monthly buckets
- `RiskDatabase` persistence

#### Risk Checks Performed
1. **Position Size**: Max % of equity per position
2. **Risk Per Trade**: Max risk per trade (entry to stop)
3. **Stop Loss**: Max stop loss distance
4. **Leverage**: Max portfolio leverage
5. **Gross Exposure**: Max gross exposure
6. **Net Exposure**: Max net exposure
6. **Sector Concentration**: Max per sector
7. **Currency Concentration**: Max per currency
8. **Concurrent Positions**: Max open positions
9. **Drawdown Limits**: Daily/weekly/monthly loss limits
10. **Circuit Breakers**: Lifetime and period drawdown halts

#### Risk Actions
- **APPROVE**: Order passes all checks
- **REDUCE**: Order size reduced to comply
- **REJECT**: Order rejected
- **HALT**: Trading halted due to circuit breaker

### 6. Strategy Integration

Consumes `TradeDecision` from Strategy Engine:
```python
@dataclass
class TradeDecision:
    symbol: str
    action: str          # "BUY", "SELL", "CLOSE"
    quantity: Decimal
    price: Optional[Decimal]
    stop_loss: Optional[Decimal]
    take_profit: Optional[Decimal]
    confidence: Decimal  # 0.0 - 1.0
    strategy_name: str
    metadata: Dict
```

Flow:
1. Strategy produces `TradeDecision`
2. Convert to `OrderRequest`
3. Validate via `PaperTradingRiskManager`
4. Route via `OrderRouter` to `OrderManager`
5. Execute via `ExecutionEngine`
6. Update `PortfolioManager`
7. Persist all events

### 7. Persistence Layer (`persistence.py`)

SQLite database with tables:
- **accounts**: Account state
- **orders**: Order lifecycle
- **fills**: Execution fills
- **positions**: Open/closed positions
- **portfolio_snapshots**: Daily equity curve
- **risk_events**: Risk violations and halts
- **price_quotes**: Market data history
- **strategy_decisions**: Strategy signal audit trail

All operations are transactional with WAL mode for concurrency.

### 8. FastAPI Endpoints (`api.py`)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/paper/account` | Create account |
| GET | `/paper/account/{id}` | Get account |
| GET | `/paper/account` | List accounts |
| POST | `/paper/account/{id}/orders` | Place order |
| GET | `/paper/account/{id}/orders` | List orders |
| GET | `/paper/account/{id}/orders/{oid}` | Get order |
| POST | `/paper/account/{id}/orders/{oid}/cancel` | Cancel order |
| GET | `/paper/account/{id}/positions` | Get positions |
| GET | `/paper/account/{id}/positions/{symbol}` | Get position |
| GET | `/paper/account/{id}/pnl` | Get P&L summary |
| POST | `/paper/account/{id}/step` | Execute simulation step |
| POST | `/paper/account/{id}/risk/check` | Pre-trade risk check |
| POST | `/paper/market/quote` | Set market quote (testing) |
| GET | `/paper/market/quote/{symbol}` | Get market quote |
| GET | `/paper/account/{id}/risk/events` | Get risk events |

## Configuration

### PaperTradingConfig

```python
@dataclass
class PaperTradingConfig:
    # Slippage
    slippage: SlippageConfig = SlippageConfig(
        base_slippage_bps=1.0,
        volatility_scaling=True,
        volume_impact=True,
    )
    
    # Commission
    commission: CommissionConfig = CommissionConfig(
        per_share=0.005,
        per_trade=1.0,
        percentage=0.0,
        minimum=1.0,
    )
    
    # Margin
    margin: MarginConfig = MarginConfig(
        initial_margin_pct=0.50,
        maintenance_margin_pct=0.25,
        leverage=1.0,
    )
    
    # Risk (mirrors Day 7 RiskConfig)
    max_position_pct_of_equity: float = 0.20
    max_risk_per_trade_pct: float = 0.02
    max_stop_loss_pct: float = 0.05
    max_gross_exposure_pct: float = 1.50
    max_net_exposure_pct: float = 1.00
    max_sector_exposure_pct: float = 0.30
    max_single_position_pct: float = 0.10
    max_concurrent_positions: int = 20
    daily_loss_limit_pct: float = 0.03
    weekly_loss_limit_pct: float = 0.05
    monthly_loss_limit_pct: float = 0.10
    max_drawdown_pct: float = 0.15
    max_leverage: float = 2.0
    loss_limit_period: str = "daily"
    auto_reduce_on_drawdown: bool = True
```

## Usage Example

```python
from app.paper_trading import (
    PaperTradingConfig,
    Account,
    PortfolioManager,
    OrderRouter,
    ExecutionEngine,
    InMemoryMarketDataProvider,
    create_risk_manager,
)
from decimal import Decimal
from datetime import datetime, timezone
from uuid import uuid4

# 1. Setup
config = PaperTradingConfig()
market_data = InMemoryMarketDataProvider()

# Set initial prices
market_data.set_price("AAPL", PriceQuote(
    symbol="AAPL",
    bid=Decimal("150.00"),
    ask=Decimal("150.05"),
    last=Decimal("150.02"),
    timestamp=datetime.now(timezone.utc),
))

# 2. Create account
account = Account(
    id=str(uuid4()),
    name="Test Account",
    initial_equity=Decimal("100000"),
    cash_balance=Decimal("100000"),
    buying_power=Decimal("100000"),
    currency="USD",
    leverage=Decimal("1.0"),
    created_at=datetime.now(timezone.utc),
    updated_at=datetime.now(timezone.utc),
)

# 3. Initialize components
portfolio = PortfolioManager(market_data=market_data, config=config)
portfolio.initialize_account(account)

execution = ExecutionEngine(
    market_data=market_data,
    slippage_model=SlippageModel(config.slippage),
    commission_model=CommissionModel(config.commission),
)

order_manager = OrderManager(config=config)
router = OrderRouter(
    order_manager=order_manager,
    portfolio_manager=portfolio,
    execution_engine=execution,
    config=config,
)

risk_manager = create_risk_manager(account, portfolio, config)

# 4. Place order
order = router.route_order(
    account_id=account.id,
    symbol="AAPL",
    side=OrderSide.BUY,
    order_type=OrderType.MARKET,
    quantity=Decimal("100"),
)

# 5. Execute simulation step
fills = router.execute_pending_order(order)
for fill in fills:
    print(f"Fill: {fill.quantity} @ {fill.price}")

# 6. Update marks and get P&L
portfolio.update_all_marks()
snapshot = portfolio.create_snapshot(account)
print(f"Equity: {snapshot.total_equity}")
print(f"Unrealized P&L: {snapshot.total_unrealized_pnl}")

# 7. Risk status
cb_status = risk_manager.get_circuit_breaker_status()
print(f"Circuit Breaker: {cb_status}")
```

## Testing

Run the test suite:

```bash
# Unit tests
pytest backend/tests/test_paper_trading/ -v

# Integration tests
pytest backend/tests/test_paper_trading/integration/ -v

# Property-based tests
pytest backend/tests/test_paper_trading/property/ -v

# All paper trading tests
pytest backend/tests/test_paper_trading/ -v --tb=short
```

### Test Coverage Areas

1. **Config Tests**: Enum validation, default values, serialization
2. **Model Tests**: Dataclass creation, computed properties, JSON roundtrip
3. **Execution Tests**: Slippage calculation, commission calculation, fill price determination
4. **Portfolio Tests**: Position VWAP, unrealized P&L (long/short), exposure calculation, margin
5. **Order Tests**: Lifecycle transitions, cancellation, partial fills, TIF handling
6. **Risk Integration Tests**: Validation flow, circuit breaker, drawdown tracking
7. **Persistence Tests**: CRUD operations, transactions, concurrent access
8. **API Tests**: Endpoint responses, error handling, validation
9. **Integration Tests**: Full order-to-fill-to-P&L workflow
10. **Property Tests**: Fill logic invariants, P&L conservation, risk limits

## Integration with Day 7 Risk Engine

The paper trading engine **reuses** (not duplicates) the Day 7 Risk Management:

```python
# Day 7 components imported and used directly:
from app.risk.validation import validate_trade, RiskValidationResult, DecisionOutcome
from app.risk.drawdown import DrawdownTracker, CircuitBreakerStatus
from app.risk.exposure import PortfolioExposure
from app.risk.periods import PeriodTracker
from app.risk.persistence import RiskDatabase
from app.risk.models import RiskTrackingState, PortfolioExposure, PositionExposure
```

This ensures:
- Single source of truth for risk logic
- Consistent behavior between backtesting and paper trading
- Shared persistence for audit trail
- No configuration drift

## Database Schema

```sql
-- Accounts
CREATE TABLE accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    initial_equity REAL NOT NULL,
    cash_balance REAL NOT NULL,
    buying_power REAL NOT NULL,
    margin_used REAL NOT NULL DEFAULT 0,
    maintenance_margin REAL NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'USD',
    leverage REAL NOT NULL DEFAULT 1.0,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    config_json TEXT
);

-- Orders
CREATE TABLE orders (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    order_type TEXT NOT NULL,
    time_in_force TEXT NOT NULL DEFAULT 'DAY',
    quantity REAL NOT NULL,
    filled_quantity REAL NOT NULL DEFAULT 0,
    remaining_quantity REAL NOT NULL,
    limit_price REAL,
    stop_price REAL,
    avg_fill_price REAL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    submitted_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    filled_at TIMESTAMP,
    cancelled_at TIMESTAMP,
    rejected_at TIMESTAMP,
    rejection_reason TEXT,
    parent_order_id TEXT,
    tags_json TEXT,
    metadata_json TEXT,
    FOREIGN KEY (account_id) REFERENCES accounts(id)
);

-- Fills
CREATE TABLE fills (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity REAL NOT NULL,
    price REAL NOT NULL,
    commission REAL NOT NULL DEFAULT 0,
    slippage REAL NOT NULL DEFAULT 0,
    trade_id TEXT,
    executed_at TIMESTAMP NOT NULL,
    liquidity TEXT,
    FOREIGN KEY (order_id) REFERENCES orders(id),
    FOREIGN KEY (account_id) REFERENCES accounts(id)
);

-- Positions
CREATE TABLE positions (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    quantity REAL NOT NULL DEFAULT 0,
    avg_entry_price REAL NOT NULL DEFAULT 0,
    current_price REAL NOT NULL DEFAULT 0,
    market_value REAL NOT NULL DEFAULT 0,
    unrealized_pnl REAL NOT NULL DEFAULT 0,
    realized_pnl REAL NOT NULL DEFAULT 0,
    total_cost_basis REAL NOT NULL DEFAULT 0,
    opened_at TIMESTAMP,
    updated_at TIMESTAMP NOT NULL,
    closed_at TIMESTAMP,
    is_open INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (account_id) REFERENCES accounts(id),
    UNIQUE(account_id, symbol)
);

-- Portfolio Snapshots
CREATE TABLE portfolio_snapshots (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    timestamp TIMESTAMP NOT NULL,
    total_equity REAL NOT NULL,
    cash_balance REAL NOT NULL,
    buying_power REAL NOT NULL,
    margin_used REAL NOT NULL DEFAULT 0,
    total_unrealized_pnl REAL NOT NULL DEFAULT 0,
    total_realized_pnl REAL NOT NULL DEFAULT 0,
    gross_exposure REAL NOT NULL DEFAULT 0,
    net_exposure REAL NOT NULL DEFAULT 0,
    long_exposure REAL NOT NULL DEFAULT 0,
    short_exposure REAL NOT NULL DEFAULT 0,
    num_positions INTEGER NOT NULL DEFAULT 0,
    sector_exposure_json TEXT,
    currency_exposure_json TEXT,
    drawdown_pct REAL NOT NULL DEFAULT 0,
    peak_equity REAL NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(id)
);

-- Risk Events
CREATE TABLE risk_events (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    details_json TEXT,
    created_at TIMESTAMP NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0,
    acknowledged_at TIMESTAMP,
    FOREIGN KEY (account_id) REFERENCES accounts(id)
);
```

## Error Handling

| Error Code | HTTP Status | Description |
|------------|-------------|-------------|
| ACCOUNT_NOT_FOUND | 404 | Account ID doesn't exist |
| ORDER_NOT_FOUND | 404 | Order ID doesn't exist |
| POSITION_NOT_FOUND | 404 | Position doesn't exist |
| INVALID_ORDER_STATUS | 400 | Cannot perform action on current order status |
| RISK_REJECTED | 400 | Order rejected by risk engine |
| TRADING_HALTED | 403 | Circuit breaker triggered halt |
| INSUFFICIENT_BUYING_POWER | 400 | Not enough buying power for order |
| MARKET_DATA_STALE | 400 | Price quote too old for execution |
| VALIDATION_ERROR | 422 | Request validation failed |

## Performance Considerations

- **WAL Mode**: SQLite WAL for concurrent read/write
- **Connection Pooling**: Thread-local connections
- **Indexes**: On all query paths (account_id, symbol, timestamp, status)
- **Batch Operations**: Bulk inserts for snapshots and fills
- **Lazy Loading**: Positions loaded on demand
- **Caching**: Market data cached in memory

## Monitoring & Observability

Key metrics to track:
- Order fill rate
- Average slippage (bps)
- Commission as % of volume
- Risk rejection rate
- Circuit breaker triggers
- Portfolio drawdown
- Margin utilization
- API latency (p50, p95, p99)

## Security

- Input validation on all endpoints
- SQL injection prevention via parameterized queries
- No authentication in paper trading (add for production)
- Rate limiting recommended for production deployment
- Audit trail via risk_events and strategy_decisions tables

## Future Enhancements

1. **Multi-account support** with isolated risk limits
2. **Options/Futures support** with Greeks tracking
3. **WebSocket streaming** for real-time updates
4. **Backtest replay** mode with historical data
5. **Advanced order types**: OCO, bracket, trailing stops
6. **Portfolio optimization** integration
7. **Real-time risk dashboard**