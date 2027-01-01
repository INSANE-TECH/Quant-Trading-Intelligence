"""Day 8: Paper Trading Engine.

A comprehensive paper trading simulation engine with:
- Account management (equity, cash, buying power, margin)
- Order management (lifecycle, types: market/limit/stop/stop-limit, TIF: DAY/GTC/IOC/FOK)
- Simulated execution (slippage, commission, partial fills, rejections)
- Portfolio/position management (mark-to-market, unrealized/realized P&L, VWAP entry)
- Day 7 Risk Management integration (validation, drawdown, exposure, periods)
- Strategy integration (TradeDecision consumption, risk validation, order conversion)
- Persistence layer (SQLite with transactional updates)
- FastAPI REST endpoints
"""

from .config import (
    PaperTradingConfig,
    SlippageConfig,
    CommissionConfig,
    MarginConfig,
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
)

from .models import (
    Account,
    Order,
    Fill,
    Position,
    PortfolioSnapshot,
    PriceQuote,
    TradeDecision,
    OrderRequest,
    RiskEvent,
)

from .portfolio import (
    SectorCurrencyExposure,
)

from .execution import (
    ExecutionEngine,
    SlippageModel,
    CommissionModel,
    MarketDataProvider,
    InMemoryMarketDataProvider,
)

from .portfolio import PortfolioManager

from .orders import OrderManager, OrderRouter

from .risk_integration import (
    PaperTradingRiskManager,
    PaperTradingRiskAction,
    RiskCheckResult,
    create_risk_manager,
)

from .persistence import (
    PaperTradingDatabase,
    DatabaseConfig,
    get_db,
)

from .api import get_paper_trading_router

__all__ = [
    # Config
    "PaperTradingConfig",
    "SlippageConfig",
    "CommissionConfig",
    "MarginConfig",
    "OrderType",
    "TimeInForce",
    "OrderSide",
    "OrderStatus",
    # Models
    "Account",
    "Order",
    "Fill",
    "Position",
    "PortfolioSnapshot",
    "PriceQuote",
    "TradeDecision",
    "OrderRequest",
    "SectorCurrencyExposure",
    "RiskEvent",
    # Execution
    "ExecutionEngine",
    "SlippageModel",
    "CommissionModel",
    "MarketDataProvider",
    "InMemoryMarketDataProvider",
    # Portfolio
    "PortfolioManager",
    # Orders
    "OrderManager",
    "OrderRouter",
    # Risk Integration
    "PaperTradingRiskManager",
    "PaperTradingRiskAction",
    "RiskCheckResult",
    "create_risk_manager",
    # Persistence
    "PaperTradingDatabase",
    "DatabaseConfig",
    "get_db",
    # API
    "get_paper_trading_router",
]

__version__ = "1.0.0"