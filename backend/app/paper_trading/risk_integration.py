"""Day 8: Paper Trading Engine - Risk Management Integration.

Integrates with Day 7 Risk Management Engine (validation.py, drawdown.py, exposure.py,
periods.py, persistence.py, models.py) - REUSE, NOT DUPLICATE.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, date, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Any, Callable
from enum import Enum
import threading
import json
from uuid import uuid4
from .config import PaperTradingConfig, OrderSide
from .models import (
    Account,
    Order,
    OrderRequest,
    Position,
    Fill,
    PriceQuote,
    RiskEvent,
    OrderStatus,
    PortfolioSnapshot,
)
from .portfolio import PortfolioManager
from .persistence import PaperTradingDatabase

# Import Day 7 Risk Management components
from app.risk.validation import (
    validate_trade,
    RiskValidationResult,
    DecisionOutcome,
    ViolationType,
    ViolationSeverity,
    RiskConfig,
)
from app.risk.exposure import (
    RiskTrackingState,
    PortfolioExposure as RiskPortfolioExposure,
    PositionExposure,
    SectorCurrencyExposure as RiskSectorCurrencyExposure,
)
from app.risk.drawdown import DrawdownTracker, CircuitBreakerStatus, DailyDrawdownReset
from app.risk.periods import PeriodTracker
from app.risk.persistence import RiskDatabase, get_risk_db


class PaperTradingRiskAction(str, Enum):
    """Risk actions for paper trading."""
    APPROVE = "APPROVE"
    REDUCE = "REDUCE"
    REJECT = "REJECT"
    HALT = "HALT"


@dataclass
class RiskCheckResult:
    """Result of a risk check for paper trading."""
    action: PaperTradingRiskAction
    approved: bool
    adjusted_quantity: Optional[float] = None
    violations: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    risk_state: Optional[RiskTrackingState] = None
    message: str = ""

    @property
    def is_valid(self) -> bool:
        """Alias for approved for test compatibility."""
        return self.approved

    @property
    def rejection_reason(self) -> Optional[str]:
        """Return message if not approved, None otherwise."""
        return self.message if not self.approved else None


class PaperTradingRiskManager:
    """Manages risk validation for paper trading using Day 7 Risk Engine."""

    def __init__(
        self,
        account: Account,
        portfolio_manager: PortfolioManager,
        config: PaperTradingConfig,
        risk_config: Optional[RiskConfig] = None,
        database: Optional[PaperTradingDatabase] = None,
    ):
        self.account = account
        self.portfolio_manager = portfolio_manager
        self.config = config
        self.risk_config = risk_config or self._create_default_risk_config()
        self.database = database

        # Day 7 Risk Engine components
        from app.risk.drawdown import DrawdownLimits
        limits = DrawdownLimits(
            drawdown_warning_pct=self.risk_config.drawdown_warning_pct,
            drawdown_reduce_pct=self.risk_config.drawdown_reduce_pct,
            drawdown_halt_pct=self.risk_config.drawdown_halt_pct,
            drawdown_recovery_pct=self.risk_config.drawdown_recovery_pct,
            drawdown_reset_period=self.risk_config.drawdown_reset_period,
            drawdown_reset_time=self.risk_config.drawdown_reset_time,
        )
        self.drawdown_tracker = DrawdownTracker(
            limits=limits,
            peak_equity=account.initial_equity,
            current_equity=account.initial_equity,
        )
        self.period_tracker = PeriodTracker(
            tz_name="UTC",
        )
        self.risk_db = get_risk_db()

        # Risk tracking state
        self.risk_state = RiskTrackingState(
            equity=account.initial_equity,
            peak_equity=account.initial_equity,
            exposure=RiskPortfolioExposure(),
        )

        # Initialize drawdown tracker with initial equity
        self.drawdown_tracker.update_equity(account.initial_equity, datetime.now(timezone.utc))

        # Callbacks
        self.on_risk_event: Optional[Callable[[RiskEvent], None]] = None
        self.on_halt: Optional[Callable[[str], None]] = None

    def set_database(self, database: PaperTradingDatabase) -> None:
        """Set database reference for persistence."""
        self.database = database

    def _create_default_risk_config(self) -> RiskConfig:
        """Create default risk configuration from paper trading config."""
        # Map PaperTradingConfig fields to RiskConfig fields
        drawdown_halt_pct = float(getattr(self.config, 'max_drawdown_pct', Decimal('0.15')))

        return RiskConfig(
            max_position_pct_of_equity=float(getattr(self.config, 'max_position_pct_of_equity', Decimal('0.20'))),
            max_risk_per_trade_pct=float(getattr(self.config, 'max_risk_per_trade_pct', Decimal('0.02'))),
            max_stop_loss_pct=float(getattr(self.config, 'max_stop_loss_pct', Decimal('0.05'))),
            max_gross_exposure_pct=float(getattr(self.config, 'max_gross_exposure_pct', Decimal('1.50'))),
            max_net_exposure_pct=float(getattr(self.config, 'max_net_exposure_pct', Decimal('1.00'))),
            max_sector_concentration_pct=float(getattr(self.config, 'max_sector_exposure_pct', Decimal('0.30'))),
            max_currency_exposure_pct=float(getattr(self.config, 'max_currency_exposure_pct', Decimal('0.50'))),
            max_concurrent_positions=int(getattr(self.config, 'max_concurrent_positions', 20)),
            max_daily_loss_pct=float(getattr(self.config, 'daily_loss_limit_pct', Decimal('0.03'))),
            max_weekly_loss_pct=float(getattr(self.config, 'weekly_loss_limit_pct', Decimal('0.05'))),
            max_monthly_loss_pct=float(getattr(self.config, 'monthly_loss_limit_pct', Decimal('0.10'))),
            drawdown_halt_pct=drawdown_halt_pct,
            max_leverage=float(getattr(self.config, 'max_leverage', Decimal('2.0'))),
            auto_reduce_on_drawdown=getattr(self.config, 'auto_reduce_on_drawdown', True),
            drawdown_warning_pct=drawdown_halt_pct * 0.33,  # Warning at 1/3 of halt
            drawdown_reduce_pct=drawdown_halt_pct * 0.67,   # Reduce at 2/3 of halt
            drawdown_recovery_pct=drawdown_halt_pct * 0.20, # Recovery at 20% of halt
            drawdown_reset_period=getattr(self.config, 'loss_limit_period', 'daily'),
        )

    def _convert_account_to_risk_state(self) -> RiskTrackingState:
        """Convert paper trading account/portfolio to RiskTrackingState."""
        # Update equity with unrealized P&L - convert to float for Day 7 engine
        effective_equity = float(self.account.effective_equity)

        # Get portfolio exposure
        positions = self.portfolio_manager.get_all_positions()
        exposure = RiskPortfolioExposure()

        # Get sector/currency maps from portfolio manager
        sector_map = getattr(self.portfolio_manager, 'sector_map', {})
        currency_map = getattr(self.portfolio_manager, 'currency_map', {})

        # Compute total unrealized P&L from positions
        total_unrealized = Decimal("0")
        for symbol, position in positions.items():
            # Update exposure using the update_position method with sector/currency maps
            exposure.update_position(
                symbol=symbol,
                price=float(position.current_price) if position.current_price else 0.0,
                quantity=float(position.quantity),
                sector_map=sector_map,
                currency_map=currency_map,
            )
            total_unrealized += position.unrealized_pnl

        # Update risk state
        self.risk_state.equity = effective_equity
        self.risk_state.peak_equity = max(self.risk_state.peak_equity, effective_equity)
        self.risk_state.exposure = exposure
        self.risk_state.timestamp = datetime.now(timezone.utc)
        self.risk_state.unrealized_pnl = float(total_unrealized)

        # Attach drawdown tracker for validation
        self.risk_state.drawdown_tracker = self.drawdown_tracker

        # Copy period metadata from drawdown tracker to risk state
        self.risk_state.period_peak_equity = self.drawdown_tracker._reset_helper.peak_since_reset
        self.risk_state.period_identifier = self.drawdown_tracker._reset_helper.period_identifier
        self.risk_state.period_reset_period = self.drawdown_tracker._reset_helper.reset_period
        self.risk_state.lifetime_halt_acknowledged = self.drawdown_tracker.lifetime_status.lifetime_halt_acknowledged
        self.risk_state.period_halt_acknowledged = self.drawdown_tracker.period_status.period_halt_acknowledged

        return self.risk_state

    def _create_trade_plan_from_order(self, order: Order, market_data: Any = None) -> Dict[str, Any]:
        """Create trade plan dict for risk validation from order."""
        # For market orders, get current market price
        entry_price = 0.0
        if order.limit_price:
            entry_price = float(order.limit_price)
        elif market_data:
            quote = market_data.get_price(order.symbol)
            if quote and quote.last:
                entry_price = float(quote.last)

        trade_plan = {
            "direction": "long" if order.side == OrderSide.BUY else "short",
            "entry_price": entry_price,
            "take_profit": 0.0,  # Not in order model
            "quantity": float(order.quantity),
        }

        # Add stop_loss: use order's stop_price if provided, otherwise use default from config
        if order.stop_price and float(order.stop_price) > 0:
            trade_plan["stop_loss"] = float(order.stop_price)
        elif entry_price > 0:
            # Default stop loss based on max_stop_loss_pct from config (default 5%)
            # Use slightly less than max to avoid floating point precision issues
            max_stop_pct = float(getattr(self.config, 'max_stop_loss_pct', Decimal('0.05')))
            safe_stop_pct = max_stop_pct * 0.98  # 98% of max to avoid precision issues
            if order.side == OrderSide.BUY:
                trade_plan["stop_loss"] = entry_price * (1 - safe_stop_pct)
            else:
                trade_plan["stop_loss"] = entry_price * (1 + safe_stop_pct)

        return trade_plan

    def validate_order(self, order_request: OrderRequest, account: Account, market_data: Any = None) -> RiskCheckResult:
        """Validate an order request against risk limits."""
        # Create an Order object from the request for validation
        order = Order(
            id=str(uuid4()),
            account_id=order_request.account_id,
            symbol=order_request.symbol,
            side=order_request.side,
            order_type=order_request.order_type,
            quantity=order_request.quantity,
            limit_price=order_request.limit_price,
            stop_price=order_request.stop_price,
            time_in_force=order_request.time_in_force,
            status=OrderStatus.PENDING,
            client_order_id=order_request.client_order_id,
            tags=order_request.tags,
        )

        # Convert account/portfolio to risk state
        risk_state = self._convert_account_to_risk_state()

        # Create trade plan for validation
        trade_plan = self._create_trade_plan_from_order(order, market_data)

        # Get current price marks for unrealized P&L
        price_marks = {}
        for symbol, position in self.portfolio_manager.get_all_positions().items():
            quote = self.portfolio_manager.market_data.get_price(symbol)
            if quote:
                price_marks[symbol] = float(quote.last)

        # Create a trade decision object compatible with Day 7 validation
        # validate_trade expects an object with a 'trade_plan' attribute
        class TradeDecisionWrapper:
            def __init__(self, plan):
                self.trade_plan = plan

        trade_decision = TradeDecisionWrapper(trade_plan)

        # Run Day 7 validation
        result = validate_trade(
            trade_decision=trade_decision,
            state=risk_state,
            config=self.risk_config,
            price_marks=price_marks if price_marks else None,
        )

        # Convert result to paper trading action
        action = self._map_decision_outcome(result.decision_outcome)
        approved = result.decision_outcome in (DecisionOutcome.APPROVED, DecisionOutcome.REDUCED)
        adjusted_qty = result.metadata.get("reduced_quantity") if result.metadata else None

        # Create violations list from single violation fields
        violations = []
        if result.violation_type and result.decision_outcome != DecisionOutcome.APPROVED:
            violations.append({
                "type": result.violation_type.value if hasattr(result.violation_type, 'value') else str(result.violation_type),
                "severity": result.severity.value if hasattr(result.severity, 'value') else str(result.severity),
                "message": result.message,
                "breach_pct": result.breach_pct,
            })

        # Check for halt conditions (decision_outcome HALTED)
        if result.decision_outcome == DecisionOutcome.HALTED:
            action = PaperTradingRiskAction.HALT
            approved = False
            if self.on_halt:
                self.on_halt("Trading halted by risk engine")

        # Log risk event
        self._log_risk_event(order, result, action)

        return RiskCheckResult(
            action=action,
            approved=approved,
            adjusted_quantity=adjusted_qty,
            violations=violations,
            warnings=[v["message"] for v in violations if v["severity"] == "WARNING"],
            risk_state=risk_state,
            message=result.message or "Risk check complete",
        )

    def _map_decision_outcome(self, outcome: DecisionOutcome) -> PaperTradingRiskAction:
        """Map Day 7 DecisionOutcome to PaperTradingRiskAction."""
        mapping = {
            DecisionOutcome.APPROVED: PaperTradingRiskAction.APPROVE,
            DecisionOutcome.REDUCED: PaperTradingRiskAction.REDUCE,
            DecisionOutcome.REJECTED: PaperTradingRiskAction.REJECT,
            DecisionOutcome.HALTED: PaperTradingRiskAction.HALT,
        }
        return mapping.get(outcome, PaperTradingRiskAction.REJECT)

    def _log_risk_event(
        self,
        order: Order,
        result: RiskValidationResult,
        action: PaperTradingRiskAction,
    ) -> None:
        """Log risk event to Day 7 persistence."""
        event_type = "VALIDATION"
        severity = "INFO"

        if action == PaperTradingRiskAction.REJECT:
            event_type = "VIOLATION"
            severity = "ERROR"
        elif action == PaperTradingRiskAction.REDUCE:
            event_type = "REDUCE"
            severity = "WARNING"
        elif action == PaperTradingRiskAction.HALT:
            event_type = "HALT"
            severity = "CRITICAL"

        # Build violations list from single violation fields
        violations_list = []
        if result.violation_type and result.decision_outcome != DecisionOutcome.APPROVED:
            violations_list.append({
                "type": result.violation_type.value if hasattr(result.violation_type, 'value') else str(result.violation_type),
                "severity": result.severity.value if hasattr(result.severity, 'value') else str(result.severity),
                "message": result.message,
                "breach_pct": result.breach_pct,
            })

        details_dict = {
            "order_id": order.id,
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": str(order.quantity),
            "outcome": result.decision_outcome.value if hasattr(result.decision_outcome, 'value') else str(result.decision_outcome),
            "violations": violations_list,
        }

        event = RiskEvent(
            account_id=self.account.id,
            event_type=event_type,
            severity=severity,
            message=result.message or f"Order {action.value}",
            details_json=json.dumps(details_dict),
        )

        # Save to Day 7 risk database
        try:
            event_id = self.risk_db.log_event(
                event_type=event.event_type,
                symbol=order.symbol,
                details=event.message,
                severity=event.severity,
                violation_type=", ".join([v["type"] for v in violations_list]) if violations_list else None,
                approved=action == PaperTradingRiskAction.APPROVE,
                trade_decision_id=order.id,
            )

            for v in violations_list:
                self.risk_db.log_violation(
                    event_id=event_id,
                    violation_type=v["type"],
                    severity=v["severity"],
                    message=v["message"],
                    breach_pct=v["breach_pct"],
                )

            self.risk_db.save_validation_result(
                event_id=event_id,
                approved=action == PaperTradingRiskAction.APPROVE,
                decision_outcome=result.decision_outcome.value if hasattr(result.decision_outcome, 'value') else str(result.decision_outcome),
                severity=severity,
                violation_type=", ".join([v["type"] for v in violations_list]) if violations_list else None,
                message=result.message or "",
            )
        except Exception:
            # Don't let persistence failures block trading
            pass

        if self.on_risk_event:
            self.on_risk_event(event)

    def update_drawdown(self) -> None:
        """Update drawdown tracker with current equity."""
        effective_equity = self.account.effective_equity
        self.drawdown_tracker.update_equity(effective_equity, datetime.now(timezone.utc))

        # Update risk state peak equity
        if effective_equity > self.risk_state.peak_equity:
            self.risk_state.peak_equity = effective_equity

    def get_circuit_breaker_status(self) -> Dict[str, Any]:
        """Get current circuit breaker status."""
        return {
            "lifetime_status": self.drawdown_tracker.lifetime_status.state,
            "period_status": self.drawdown_tracker.period_status.state,
            "lifetime_drawdown_pct": self.drawdown_tracker.compute_lifetime_drawdown_pct() * 100,
            "period_drawdown_pct": self.drawdown_tracker.compute_period_drawdown_pct() * 100,
            "should_reduce": self.drawdown_tracker.should_reduce_position(),
        }

    def get_loss_limits_status(self) -> Dict[str, Any]:
        """Get current loss limit status."""
        return {
            "daily_pnl": self.risk_state.daily_realized_pnl,
            "weekly_pnl": self.risk_state.weekly_realized_pnl,
            "monthly_pnl": self.risk_state.monthly_realized_pnl,
            "daily_limit": self.risk_config.daily_loss_limit_pct * self.risk_state.equity,
            "weekly_limit": self.risk_config.weekly_loss_limit_pct * self.risk_state.equity,
            "monthly_limit": self.risk_config.monthly_loss_limit_pct * self.risk_state.equity,
        }

    def get_exposure_status(self) -> Dict[str, Any]:
        """Get current exposure status."""
        exposure = self.risk_state.exposure
        return {
            "gross_exposure": exposure.gross_exposure,
            "net_exposure": exposure.net_exposure,
            "long_exposure": exposure.gross_long_exposure,
            "short_exposure": exposure.gross_short_exposure,
            "gross_limit": self.risk_config.max_gross_exposure_pct * self.risk_state.equity / 100,
            "net_limit": self.risk_config.max_net_exposure_pct * self.risk_state.equity / 100,
            "num_positions": len(exposure.positions),
            "max_positions": self.risk_config.max_concurrent_positions,
        }

    def acknowledge_halt(self, halt_type: str = "period") -> bool:
        """Acknowledge a trading halt."""
        if halt_type == "lifetime":
            self.risk_state.lifetime_halt_acknowledged = True
        elif halt_type == "period":
            self.risk_state.period_halt_acknowledged = True
        else:
            return False

        # Persist acknowledgement
        try:
            self.risk_db.save_portfolio_snapshot(
                equity=self.risk_state.equity,
                peak_equity=self.risk_state.peak_equity,
                daily_realized_pnl=self.risk_state.daily_realized_pnl,
                weekly_realized_pnl=self.risk_state.weekly_realized_pnl,
                monthly_realized_pnl=self.risk_state.monthly_realized_pnl,
                gross_long_exposure=self.risk_state.exposure.gross_long_exposure,
                gross_short_exposure=self.risk_state.exposure.gross_short_exposure,
                net_exposure=self.risk_state.exposure.net_exposure,
                sector_exposure={},
                currency_exposure={},
                status="active",
                period_peak_equity=self.risk_state.period_peak_equity,
                period_identifier=self.risk_state.period_identifier,
                period_reset_period=self.risk_state.period_reset_period,
                lifetime_halt_acknowledged=self.risk_state.lifetime_halt_acknowledged,
                period_halt_acknowledged=self.risk_state.period_halt_acknowledged,
            )
        except Exception:
            pass

        return True

    def save_state(self) -> None:
        """Save current risk state to database."""
        try:
            # Prefer PaperTradingDatabase for account-specific snapshots
            if self.database is not None:
                # Use create_snapshot from PaperTradingDatabase
                from app.paper_trading.models import PortfolioSnapshot
                snapshot = PortfolioSnapshot(
                    id=str(uuid4()),
                    account_id=self.account.id,
                    timestamp=datetime.now(timezone.utc),
                    total_equity=Decimal(str(self.risk_state.equity)),
                    cash_balance=Decimal("0"),  # Will be updated separately
                    buying_power=Decimal("0"),
                    margin_used=Decimal("0"),
                    total_unrealized_pnl=Decimal(str(self.risk_state.unrealized_pnl)),
                    total_realized_pnl=Decimal(str(self.risk_state.daily_realized_pnl + self.risk_state.weekly_realized_pnl + self.risk_state.monthly_realized_pnl)),
                    gross_exposure=Decimal(str(self.risk_state.exposure.gross_long_exposure + self.risk_state.exposure.gross_short_exposure)),
                    net_exposure=Decimal(str(self.risk_state.exposure.net_exposure)),
                    long_exposure=Decimal(str(self.risk_state.exposure.gross_long_exposure)),
                    short_exposure=Decimal(str(self.risk_state.exposure.gross_short_exposure)),
                    num_positions=len(self.risk_state.exposure.positions),
                    sector_exposure={},
                    currency_exposure={},
                    drawdown_pct=Decimal("0"),
                    peak_equity=Decimal(str(self.risk_state.peak_equity)),
                )
                self.database.create_snapshot(snapshot)
            else:
                # Fall back to global risk database
                self.risk_db.save_portfolio_snapshot(
                    equity=self.risk_state.equity,
                    peak_equity=self.risk_state.peak_equity,
                    daily_realized_pnl=self.risk_state.daily_realized_pnl,
                    weekly_realized_pnl=self.risk_state.weekly_realized_pnl,
                    monthly_realized_pnl=self.risk_state.monthly_realized_pnl,
                    gross_long_exposure=self.risk_state.exposure.gross_long_exposure,
                    gross_short_exposure=self.risk_state.exposure.gross_short_exposure,
                    net_exposure=self.risk_state.exposure.net_exposure,
                    sector_exposure={},
                    currency_exposure={},
                    status="active",
                    period_peak_equity=self.risk_state.period_peak_equity,
                    period_identifier=self.risk_state.period_identifier,
                    period_reset_period=self.risk_state.period_reset_period,
                    lifetime_halt_acknowledged=self.risk_state.lifetime_halt_acknowledged,
                    period_halt_acknowledged=self.risk_state.period_halt_acknowledged,
                )
        except Exception:
            pass

    def restore_state(self) -> bool:
        """Restore risk state from database."""
        try:
            # Try PaperTradingDatabase first if available
            if self.database is not None:
                restored = self.database.get_risk_state(account_id=self.account.id)
                if restored:
                    self.risk_state = restored
                    # Reinitialize drawdown tracker with restored peak
                    self.drawdown_tracker.peak_equity = restored.peak_equity
                    self.drawdown_tracker.period_peak_equity = restored.period_peak_equity
                    self.drawdown_tracker.period_identifier = restored.period_identifier
                    self.drawdown_tracker.period_reset_period = restored.period_reset_period
                    self.drawdown_tracker.lifetime_status.lifetime_halt_acknowledged = restored.lifetime_halt_acknowledged
                    self.drawdown_tracker.period_status.period_halt_acknowledged = restored.period_halt_acknowledged
                    return True

            # Fall back to RiskDatabase
            restored = self.risk_db.restore_risk_tracking_state()
            if restored:
                self.risk_state = restored
                # Reinitialize drawdown tracker with restored peak
                self.drawdown_tracker.peak_equity = restored.peak_equity
                self.drawdown_tracker.period_peak_equity = restored.period_peak_equity
                self.drawdown_tracker.period_identifier = restored.period_identifier
                self.drawdown_tracker.period_reset_period = restored.period_reset_period
                self.drawdown_tracker.lifetime_status.lifetime_halt_acknowledged = restored.lifetime_halt_acknowledged
                self.drawdown_tracker.period_status.period_halt_acknowledged = restored.period_halt_acknowledged
                return True
        except Exception:
            pass
        return False

    def restore_from_database(self) -> bool:
        """Full state restoration from database including drawdown tracker."""
        success = self.restore_state()
        if success:
            # Also restore drawdown tracker state from PaperTradingDatabase
            if self.database is not None:
                try:
                    drawdown_state = self.database.get_drawdown_tracker_state(account_id=self.account.id)
                    if drawdown_state:
                        self.drawdown_tracker.peak_equity = drawdown_state.get('peak_equity', self.drawdown_tracker.peak_equity)
                        self.drawdown_tracker.period_peak_equity = drawdown_state.get('period_peak_equity', self.drawdown_tracker.period_peak_equity)
                        self.drawdown_tracker.period_identifier = drawdown_state.get('period_identifier', self.drawdown_tracker.period_identifier)
                        self.drawdown_tracker.period_reset_period = drawdown_state.get('period_reset_period', self.drawdown_tracker.period_reset_period)
                        self.drawdown_tracker.lifetime_status.lifetime_halt_acknowledged = drawdown_state.get('lifetime_halt_acknowledged', self.drawdown_tracker.lifetime_status.lifetime_halt_acknowledged)
                        self.drawdown_tracker.period_status.period_halt_acknowledged = drawdown_state.get('period_halt_acknowledged', self.drawdown_tracker.period_status.period_halt_acknowledged)
                        self.drawdown_tracker.lifetime_status.state = drawdown_state.get('lifetime_status', self.drawdown_tracker.lifetime_status.state)
                        self.drawdown_tracker.period_status.state = drawdown_state.get('period_status', self.drawdown_tracker.period_status.state)
                except Exception:
                    pass
        return success


def create_risk_manager(
    account: Account,
    portfolio_manager: PortfolioManager,
    config: PaperTradingConfig,
    risk_config: Optional[RiskConfig] = None,
    database: Optional[PaperTradingDatabase] = None,
) -> PaperTradingRiskManager:
    """Factory function to create risk manager."""
    return PaperTradingRiskManager(account, portfolio_manager, config, risk_config, database)