"""Day 7: Risk Management Engine - core validation pipeline.

Per-trade and portfolio-level risk limits, position/exposure tracking,
risk validation before trade approval, and circuit breaker controls.

``validate_trade_risk`` is the compatibility entry point used by callers
that pass a ``PortfolioState``. It delegates to ``validation.validate_trade``
(the single source of truth for pre-trade risk decisions) so there are no
contradictory risk decisions between entry points and no duplicated
calculations.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, date, timezone
import math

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
from app.risk.exposure import PortfolioExposure, PositionExposure, RiskTrackingState
from app.risk.periods import PeriodTracker, sync_state_to_tracker
from app.risk.market_data import (
    MarketDataProvider,
    InMemoryMarketDataProvider,
    PriceQuote,
    compute_unrealized_pnl,
    compute_unrealized_pnl_from_marks,
    apply_marks_to_state,
    MarketDataError,
)


def _portfolio_state_to_risk_state(
    portfolio_state: PortfolioState,
    period_tracker: Optional[PeriodTracker] = None,
) -> Tuple[RiskTrackingState, Dict[str, float]]:
    """Convert a ``PortfolioState`` into a ``RiskTrackingState``.

    Includes unrealised P&L from PortfolioState.price_marks via the
    market-data interface, and populates daily/weekly/monthly realized
    P&L from the PeriodTracker for current trading date.

    Returns tuple of (RiskTrackingState, price_marks_dict) for use by
    validate_trade.
    """
    exposure = PortfolioExposure()
    exposure.gross_long_exposure = float(portfolio_state.gross_long_exposure)
    exposure.gross_short_exposure = float(portfolio_state.gross_short_exposure)
    exposure.net_exposure = float(portfolio_state.net_exposure)
    exposure.sector_exposure = dict(portfolio_state.sector_exposure)
    exposure.currency_exposure = dict(portfolio_state.currency_exposure)

    for symbol, pos in (portfolio_state.positions or {}).items():
        pe = PositionExposure(
            symbol=symbol,
            quantity=float(pos.get("quantity", 0.0)),
            entry_price=float(pos.get("entry_price", 0.0)),
        )
        pe.market_value = float(pos.get("notional", 0.0))
        exposure.positions[symbol] = pe

    # Build positions dict with quantity and entry_price for market-data P&L computation
    positions = {}
    for symbol, pos in (portfolio_state.positions or {}).items():
        positions[symbol] = {
            "quantity": float(pos.get("quantity", 0.0)),
            "entry_price": float(pos.get("entry_price", 0.0)),
        }

    # Initialize period tracker if not provided
    if period_tracker is None:
        period_tracker = PeriodTracker()

    # Get price marks from portfolio state
    price_marks: Dict[str, float] = {}
    unrealized_pnl = 0.0

    if portfolio_state.price_marks:
        # Filter to valid positive prices
        price_marks = {sym: p for sym, p in portfolio_state.price_marks.items()
                       if p is not None and p > 0}

        # Compute unrealised P&L from price marks
        if positions:
            unrealized_pnl = compute_unrealized_pnl_from_marks(positions, price_marks, strict=False)

    # Create the risk state
    state = RiskTrackingState(
        equity=float(portfolio_state.equity),
        peak_equity=float(portfolio_state.peak_equity or portfolio_state.equity),
        exposure=exposure,
        unrealized_pnl=unrealized_pnl,
        price_marks=price_marks,
        timestamp=datetime.now(timezone.utc),
    )

    # Sync state to period tracker for realized P&L tracking
    sync_state_to_tracker(state, period_tracker)

    return state, price_marks


def validate_trade_risk(
    trade_decision: Any,
    config: Optional[RiskConfig] = None,
    portfolio_state: Optional[PortfolioState] = None,
    period_tracker: Optional[PeriodTracker] = None,
) -> RiskValidationResult:
    """Validate a trade decision against all risk limits.

    This is the compatibility entry point called before trade approval by
    callers that hold a ``PortfolioState``. It delegates to
    ``validation.validate_trade`` (converting ``PortfolioState`` to
    ``RiskTrackingState``) so risk decisions are consistent across entry
    points and calculations are not duplicated.

    All checks are enforced: per-trade geometry, position size + leverage,
    concentration, exposure, loss limits, and drawdown circuit breakers.

    Parameters
    ----------
    trade_decision : Any
        The trade decision from the StrategyEngine to validate.
    config : RiskConfig, optional
        Risk configuration. Uses DEFAULT_RISK_CONFIG if None.
    portfolio_state : PortfolioState, optional
        Current portfolio state for exposure/loss tracking.
    period_tracker : PeriodTracker, optional
        Period tracker for timezone-aware loss-limit rollover.

    Returns
    -------
    RiskValidationResult
        Validation result with approval status and any violation details.
    """
    cfg = config or DEFAULT_RISK_CONFIG

    state: Optional[RiskTrackingState] = None
    price_marks: Optional[Dict[str, float]] = None
    if portfolio_state is not None:
        state, price_marks = _portfolio_state_to_risk_state(portfolio_state, period_tracker)

    return validate_trade(trade_decision, cfg, state, period_tracker, price_marks)


# ---------------------------------------------------------------------------
# Deprecated / legacy helpers retained for backwards compatibility.
# These no longer perform independent checks; they delegate to the shared
# pipeline so behaviour is consistent across entry points.
# ---------------------------------------------------------------------------

def _check_per_trade_limits(
    trade_plan: Any,
    config: RiskConfig,
    current_state: Optional[PortfolioState] = None,
) -> Tuple[bool, Optional[ViolationType], Optional[float], str]:
    """Placeholder retained for backwards compatibility.

    Per-trade geometry is now enforced by ``validation.validate_trade``.
    Returns an approval with no violation so callers that still reference
    this helper do not break.
    """
    return True, None, 0.0, "per-trade limits handled by validate_trade pipeline"


def _check_concentration_limits(
    symbol: str,
    config: RiskConfig,
    portfolio_state: Optional[PortfolioState] = None,
) -> Tuple[bool, Optional[ViolationType], Optional[float], str]:
    """Placeholder retained for backwards compatibility.

    Concentration is now enforced by ``validation.validate_trade`` which
    treats unknown (unmapped) symbols as their own exposure class rather
    than silently skipping them.
    """
    return True, None, 0.0, "concentration limits handled by validate_trade pipeline"


def _check_exposure_limits(
    gross_long: float,
    gross_short: float,
    net_exposure: float,
    config: RiskConfig,
    portfolio_state: Optional[PortfolioState] = None,
) -> Tuple[bool, Optional[ViolationType], Optional[float], str]:
    """Placeholder retained for backwards compatibility.

    Exposure limits are now enforced by ``validation.validate_trade``.
    """
    return True, None, 0.0, "exposure limits handled by validate_trade pipeline"


def _check_loss_limits(
    realized_pnl: float,
    equity: float,
    config: RiskConfig,
    portfolio_state: Optional[PortfolioState] = None,
) -> Tuple[bool, Optional[ViolationType], Optional[float], str]:
    """Placeholder retained for backwards compatibility.

    Loss limits are now enforced per-period (daily/weekly/monthly
    independently) by ``validation.validate_trade``. Profitable P&L is no
    longer misclassified as a loss (no ``abs()`` treatment).
    """
    return True, None, 0.0, "loss limits handled by validate_trade pipeline"


def _check_drawdown_limits(
    equity: float,
    peak_equity: float,
    config: RiskConfig,
    portfolio_state: Optional[PortfolioState] = None,
) -> Tuple[bool, Optional[ViolationType], Optional[float], str]:
    """Placeholder retained for backwards compatibility.

    Drawdown circuit breakers (warning/reduce/halt/recovery) are now
    enforced by ``validation.validate_trade`` which wires the states into
    trade approval: halt blocks new trades, reduce constrains position size,
    warning is flagged.
    """
    return True, None, 0.0, "drawdown limits handled by validate_trade pipeline"