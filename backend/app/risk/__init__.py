"""Day 7: Risk Management Engine package.

Package for the Risk Management Engine providing per-trade and portfolio-level
risk limits, position/exposure tracking, risk validation before trade approval,
and circuit breaker controls.

Modules:
- config: RiskConfig dataclass with all risk-control parameters
- models: Data classes (RiskEvent, RiskViolation, PortfolioState, RiskValidationResult)
- manager: Core risk validation pipeline (validate_trade function)
- exposure: Position and exposure tracking
- drawdown: Drawdown circuit breakers
- validation: Pre-trade risk validation
- periods: Period rollover tracking (daily/weekly/monthly)
- market_data: Market data interface for unrealised P&L computation
- persistence: SQLite-backed audit trail and state recovery
"""

from app.risk.config import RiskConfig, DEFAULT_RISK_CONFIG
from app.risk.models import (
    RiskEvent,
    RiskViolation,
    PortfolioState,
    RiskValidationResult,
    DecisionOutcome,
    ViolationType,
    ViolationSeverity,
)
from app.risk.validation import validate_trade
from app.risk.exposure import PortfolioExposure, RiskTrackingState, PositionExposure
from app.risk.drawdown import (
    DrawdownLimits,
    CircuitBreakerStatus,
    DrawdownTracker,
    CircuitBreakerState,
)
from app.risk.periods import (
    PeriodBucket,
    PeriodTracker,
    is_leap_year,
    month_end_date,
    week_boundary,
    sync_state_to_tracker,
)
from app.risk.market_data import (
    MarketDataError,
    PriceQuote,
    MarketDataProvider,
    InMemoryMarketDataProvider,
    compute_unrealized_pnl,
    compute_unrealized_pnl_from_marks,
    apply_marks_to_state,
)
from app.risk.persistence import RiskDatabase, get_risk_db, init_risk_db

__all__ = [
    "RiskConfig",
    "DEFAULT_RISK_CONFIG",
    "RiskEvent",
    "RiskViolation",
    "PortfolioState",
    "RiskValidationResult",
    "DecisionOutcome",
    "ViolationType",
    "ViolationSeverity",
    "validate_trade",
    "PortfolioExposure",
    "RiskTrackingState",
    "PositionExposure",
    "DrawdownLimits",
    "CircuitBreakerStatus",
    "DrawdownTracker",
    "CircuitBreakerState",
    "PeriodBucket",
    "PeriodTracker",
    "is_leap_year",
    "month_end_date",
    "week_boundary",
    "sync_state_to_tracker",
    "MarketDataError",
    "PriceQuote",
    "MarketDataProvider",
    "InMemoryMarketDataProvider",
    "compute_unrealized_pnl",
    "compute_unrealized_pnl_from_marks",
    "apply_marks_to_state",
    "RiskDatabase",
    "get_risk_db",
    "init_risk_db",
]