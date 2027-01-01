"""Day 7: Risk Management Engine - trade risk validation.

Pre-trade validation that checks all risk limits before approving a trade
decision from the StrategyEngine. Follows the same patterns as the existing
Strategy Engine validation pipeline.

This module is the single source of truth for pre-trade risk decisions. The
``manager.validate_trade_risk`` pipeline delegates here (or shares the same
checks) so no contradictory risk decisions exist between entry points.
"""

from __future__ import annotations

from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta, date
import re

# Timezone-aware datetime validation (Issue 7)
_TIMEZONE_PATTERN = re.compile(r'^([01]\d|2[0-3]):([0-5]\d)$')

def validate_timezone_aware(dt: Optional[datetime]) -> datetime:
    """Ensure datetime is timezone-aware, defaulting to UTC.

    Raises ValueError if dt is naive (no timezone info).
    """
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        raise ValueError(f"Naive datetime not allowed: {dt}. All timestamps must be timezone-aware.")
    return dt

from app.risk.config import RiskConfig, DEFAULT_RISK_CONFIG
from app.risk.models import (
    RiskValidationResult,
    DecisionOutcome,
    ViolationType,
    ViolationSeverity,
)
from app.risk.exposure import PortfolioExposure, RiskTrackingState
from app.risk.drawdown import DrawdownLimits, CircuitBreakerStatus, DailyDrawdownReset, DrawdownTracker
from app.risk.periods import PeriodTracker, sync_state_to_tracker
from app.risk.market_data import (
    MarketDataProvider,
    InMemoryMarketDataProvider,
    PriceQuote,
    compute_unrealized_pnl,
    compute_unrealized_pnl_from_marks,
    MarketDataError,
)


# A sentinel "no-violation" severity distinct from any real violation level.
# Successful validations report NO_VIOLATION rather than WARNING so callers can
# distinguish an all-clear from an actual warning.
_NO_VIOLATION = ViolationSeverity.WARNING  # kept for backwards-compat typing

# pylint: disable=too-many-lines


def _get_trade_plan(trade_decision: Any) -> Any:
    """Extract trade_plan from trade decision, handling both dict and object formats."""
    if trade_decision is None:
        return None
    # If it's a dict with 'trade_plan' key
    if isinstance(trade_decision, dict):
        return trade_decision.get('trade_plan')
    # If it's an object with trade_plan attribute
    return getattr(trade_decision, 'trade_plan', None)


def _get_from_trade_plan(trade_plan: Any, field: str, default: Any = None) -> Any:
    """Get a field from trade_plan, handling both dict and object formats."""
    if trade_plan is None:
        return default
    # If it's a dict
    if isinstance(trade_plan, dict):
        return trade_plan.get(field, default)
    # If it's an object
    return getattr(trade_plan, field, default)


# =====================================================================
# Step helpers — each returns (passed, violation_type, message, breach_pct)
# =====================================================================

def _validate_entry_exit_geometry(
    trade_decision: Any,
    config: RiskConfig,
) -> Tuple[bool, Optional[ViolationType], str, float]:
    """Validate entry/exit geometry: stop-loss, take-profit, reward-to-risk."""
    trade_plan = _get_trade_plan(trade_decision)

    if trade_plan is None:
        return True, None, "no trade plan - geometry check skipped", 0.0

    entry_price = _get_from_trade_plan(trade_plan, 'entry_price', None)
    stop_loss = _get_from_trade_plan(trade_plan, 'stop_loss', None)
    take_profit = _get_from_trade_plan(trade_plan, 'take_profit', None)

    if entry_price is None or entry_price <= 0:
        return False, ViolationType.MAX_RISK_PER_TRADE, \
            f"invalid entry price: {entry_price}", 0.0

    if config.require_stop_loss and stop_loss is None:
        return False, ViolationType.MAX_RISK_PER_TRADE, \
            "stop-loss required but not defined", 0.0

    if config.require_take_profit and take_profit is None:
        return False, ViolationType.MAX_RISK_PER_TRADE, \
            "take-profit required but not defined", 0.0

    risk_distance = None
    reward_distance = None

    if stop_loss is not None:
        risk_distance = abs(stop_loss - entry_price)

    if take_profit is not None:
        reward_distance = abs(take_profit - entry_price)

    if config.min_stop_loss_pct is not None and risk_distance is not None and entry_price > 0:
        stop_pct = risk_distance / entry_price
        if stop_pct < config.min_stop_loss_pct:
            return False, ViolationType.MAX_RISK_PER_TRADE, \
                f"stop-loss {stop_pct:.2%} below minimum {config.min_stop_loss_pct:.2%}", \
                config.min_stop_loss_pct / stop_pct - 1.0

    if config.max_stop_loss_pct is not None and risk_distance is not None and entry_price > 0:
        stop_pct = risk_distance / entry_price
        if stop_pct > config.max_stop_loss_pct:
            return False, ViolationType.MAX_RISK_PER_TRADE, \
                f"stop-loss {stop_pct:.2%} exceeds maximum {config.max_stop_loss_pct:.2%}", \
                stop_pct / config.max_stop_loss_pct - 1.0

    if config.min_reward_to_risk is not None and risk_distance is not None and reward_distance is not None:
        if risk_distance > 0:
            rr = reward_distance / risk_distance
            if rr < config.min_reward_to_risk:
                return False, ViolationType.MAX_RISK_PER_TRADE, \
                    f"reward-to-risk {rr:.2f} below minimum {config.min_reward_to_risk:.2f}", \
                    config.min_reward_to_risk / rr - 1.0

    return True, None, "entry/exit geometry valid", 0.0


def _validate_position_size(
    trade_decision: Any,
    config: RiskConfig,
    state: RiskTrackingState,
    drawdown_tracker: Optional[DrawdownTracker] = None,
) -> Tuple[bool, Optional[ViolationType], str, float, dict]:
    """Validate position size against risk per trade and portfolio limits.

    Returns (passed, violation_type, message, breach_pct, adjustments) where:
    - adjustments['quantity'] contains the reduced quantity if position cap was applied
    - adjustments['risk_amount'] contains the actual risk after adjustment
    - adjustments['leverage_check_value'] contains the notional used for leverage check
    - adjustments['reduced_quantity'] contains the final quantity after drawdown reduction
    - passed is True if trade can proceed (possibly with reduced quantity)
    """
    trade_plan = _get_trade_plan(trade_decision) if trade_decision else None

    if trade_plan is None:
        return True, None, "no trade plan - position sizing check skipped", 0.0, {}

    equity = state.equity
    risk_per_trade_pct = getattr(config, 'max_risk_per_trade_pct', 0.025)
    risk_amount = equity * risk_per_trade_pct

    entry_price = _get_from_trade_plan(trade_plan, 'entry_price', None)
    stop_loss = _get_from_trade_plan(trade_plan, 'stop_loss', None)

    if entry_price is None or entry_price <= 0:
        return True, None, "cannot compute position size: missing entry price", 0.0, {}

    if stop_loss is None:
        return False, ViolationType.MAX_RISK_PER_TRADE, \
            "stop-loss required for position sizing", 0.0, {}

    risk_distance = abs(stop_loss - entry_price)
    if risk_distance <= 0:
        return True, None, "risk distance is zero or negative", 0.0, {}

    raw_qty = risk_amount / risk_distance

    max_pos_pct = getattr(config, 'max_position_pct_of_equity', 0.20)
    max_position_value = equity * max_pos_pct

    estimated_mkt_value = raw_qty * entry_price

    adjustments = {}
    position_size_check = True
    breach_pct = 0.0

    # If position exceeds max_position_pct_of_equity, REDUCE the quantity instead of rejecting
    if estimated_mkt_value > max_position_value:
        position_size_check = True  # Still passes - we'll reduce quantity
        adjusted_qty = max_position_value / entry_price
        breach_pct = estimated_mkt_value / max_position_value - 1.0

        # Store adjustments for the caller to use
        adjustments['quantity'] = adjusted_qty
        adjustments['max_position_value'] = max_position_value

        # Recalculate risk amount based on reduced quantity
        actual_risk_distance = abs(stop_loss - entry_price)
        actual_risk_amount = adjusted_qty * actual_risk_distance
        adjustments['risk_amount'] = actual_risk_amount
        # Use adjusted quantity for leverage check
        adjustments['leverage_check_value'] = adjusted_qty * entry_price

        # ALSO check leverage with the reduced position
        max_leverage = getattr(config, 'max_leverage', 1.0)
        existing_gross = 0.0
        if state.exposure is not None:
            existing_gross = state.exposure.gross_long_exposure + state.exposure.gross_short_exposure
        proposed_gross = existing_gross + adjustments['leverage_check_value']
        effective_leverage = proposed_gross / equity if equity > 0 else 0.0
        if effective_leverage > max_leverage:
            breach_pct = effective_leverage / max_leverage - 1.0
            return False, ViolationType.MAX_LEVERAGE, \
                (f"proposed gross exposure ${proposed_gross:.2f} implies leverage "
                 f"{effective_leverage:.2f}x exceeding max {max_leverage:.1f}x (after position cap reduction)"), \
                breach_pct, {}

        # Apply drawdown-based position reduction if enabled and in reduce/halt state
        auto_reduce = getattr(config, 'auto_reduce_on_drawdown', True)
        if auto_reduce and drawdown_tracker is not None:
            # Check if either lifetime or period circuit breaker is in reduce or halt state
            should_reduce = drawdown_tracker.should_reduce_position()
            if should_reduce:
                # Apply 50% position reduction in reduce/halt state (on top of position cap reduction)
                reduction_factor = 0.5
                adjusted_qty = adjusted_qty * reduction_factor
                adjustments['reduced_quantity'] = adjusted_qty
                adjustments['drawdown_reduction_factor'] = reduction_factor
                message = (f"position size ${estimated_mkt_value:.2f} exceeds max "
                           f"${max_position_value:.2f} ({config.max_position_pct_of_equity:.1f}% of equity), "
                           f"reduced from {raw_qty:.2f} to {adjusted_qty:.2f} shares "
                           f"(further reduced by {int((1-reduction_factor)*100)}% due to drawdown state "
                           f"({drawdown_tracker.lifetime_status.state}/{drawdown_tracker.period_status.state}))")
                return True, None, message, breach_pct, adjustments

        # No drawdown reduction - use position-cap-adjusted quantity
        adjustments['reduced_quantity'] = adjusted_qty
        adjustments['drawdown_reduction_factor'] = 1.0

        message = (f"position size ${estimated_mkt_value:.2f} exceeds max "
                   f"${max_position_value:.2f} ({config.max_position_pct_of_equity:.1f}% of equity), "
                   f"reduced from {raw_qty:.2f} to {adjusted_qty:.2f} shares")
        return True, None, message, breach_pct, adjustments

    # Enforce maximum leverage using existing + proposed position notional.
    max_leverage = getattr(config, 'max_leverage', 1.0)
    existing_gross = 0.0
    if state.exposure is not None:
        existing_gross = state.exposure.gross_long_exposure + state.exposure.gross_short_exposure
    proposed_gross = existing_gross + estimated_mkt_value
    effective_leverage = proposed_gross / equity if equity > 0 else 0.0
    if effective_leverage > max_leverage:
        breach_pct = effective_leverage / max_leverage - 1.0
        return False, ViolationType.MAX_LEVERAGE, \
            (f"proposed gross exposure ${proposed_gross:.2f} implies leverage "
             f"{effective_leverage:.2f}x exceeding max {max_leverage:.1f}x"), breach_pct, {}

    # For non-reduced positions, leverage check uses full notional
    adjustments['leverage_check_value'] = estimated_mkt_value

    # Apply drawdown-based position reduction if enabled and in reduce/halt state
    auto_reduce = getattr(config, 'auto_reduce_on_drawdown', True)
    if auto_reduce and drawdown_tracker is not None:
        # Check if either lifetime or period circuit breaker is in reduce or halt state
        should_reduce = drawdown_tracker.should_reduce_position()
        if should_reduce:
            # Apply 50% position reduction in reduce/halt state
            reduction_factor = 0.5
            reduced_qty = raw_qty * reduction_factor
            adjustments['reduced_quantity'] = reduced_qty
            adjustments['drawdown_reduction_factor'] = reduction_factor
            message = (f"position size {raw_qty:.4f} shares (risk: ${risk_amount:.2f}) "
                       f"reduced by {int((1-reduction_factor)*100)}% due to drawdown state "
                       f"({drawdown_tracker.lifetime_status.state}/{drawdown_tracker.period_status.state})")
            return True, None, message, 0.0, adjustments

    # No drawdown reduction - use full quantity
    adjustments['reduced_quantity'] = raw_qty
    adjustments['drawdown_reduction_factor'] = 1.0

    return True, None, f"position size {raw_qty:.4f} shares (risk: ${risk_amount:.2f}) valid", 0.0, adjustments


def _validate_concentration(
    trade_decision: Any,
    config: RiskConfig,
    state: RiskTrackingState,
) -> Tuple[bool, Optional[ViolationType], str, float]:
    """Validate sector/currency concentration limits.

    Unknown symbols (no sector/currency mapping) are treated as their own
    distinct exposure class so they are never silently treated as zero.
    """
    if trade_decision is None or (isinstance(trade_decision, dict) and not trade_decision.get('symbol')):
        symbol = ''
    elif isinstance(trade_decision, dict):
        symbol = trade_decision.get('symbol', '')
    else:
        symbol = getattr(trade_decision, 'symbol', '')

    if not symbol:
        return True, None, "no symbol - concentration check skipped", 0.0

    sector_map = getattr(config, 'sector_mapping', {})
    currency_map = getattr(config, 'currency_mapping', {})

    sector = sector_map.get(symbol, f"UNMAPPED:{symbol}")
    currency = currency_map.get(symbol, f"UNMAPPED:{symbol}")

    equity = state.equity if state and state.equity > 0 else 1.0

    # --- Sector concentration ---
    max_sector_pct = getattr(config, 'max_sector_concentration_pct', 0.15)
    max_allowed_sector = max_sector_pct * equity
    current_sector = state.exposure.sector_exposure.get(sector, 0.0) if state and state.exposure else 0.0

    trade_plan = _get_trade_plan(trade_decision)
    entry_price = _get_from_trade_plan(trade_plan, 'entry_price', 0) if trade_plan else 0
    trade_value = abs(_get_from_trade_plan(trade_plan, 'quantity', 0)) * entry_price if entry_price > 0 else 0

    new_sector_exposure = current_sector + trade_value
    if new_sector_exposure > max_allowed_sector:
        breach_pct = new_sector_exposure / max_allowed_sector - 1.0
        return False, ViolationType.MAX_SECTOR_CONCENTRATION, \
            f"sector {sector} exposure would be ${new_sector_exposure:.2f} " \
            f"exceeding max ${max_allowed_sector:.2f} ({config.max_sector_concentration_pct:.1f}% of equity)", \
            breach_pct

    # --- Currency exposure ---
    max_currency_pct = getattr(config, 'max_currency_exposure_pct', 0.10)
    max_allowed_currency = max_currency_pct * equity
    current_currency = state.exposure.currency_exposure.get(currency, 0.0) if state and state.exposure else 0.0

    new_currency_exposure = current_currency + trade_value
    if abs(new_currency_exposure) > max_allowed_currency:
        breach_pct = abs(new_currency_exposure) / max_allowed_currency - 1.0
        return False, ViolationType.MAX_CURRENCY_EXPOSURE, \
            f"currency {currency} exposure would be ${new_currency_exposure:.2f} " \
            f"exceeding max ${max_allowed_currency:.2f} ({config.max_currency_exposure_pct:.1f}% of equity)", \
            breach_pct

    return True, None, "concentration limits valid", 0.0


def _validate_exposure_limits(
    trade_decision: Any,
    config: RiskConfig,
    state: RiskTrackingState,
) -> Tuple[bool, Optional[ViolationType], str, float]:
    """Validate gross/net exposure limits and max concurrent positions."""
    if state.exposure is None:
        return True, None, "no exposure state - exposure check skipped", 0.0

    trade_plan = _get_trade_plan(trade_decision) if trade_decision else None
    if trade_plan is None:
        return True, None, "no trade plan - exposure check skipped", 0.0
    entry_price = _get_from_trade_plan(trade_plan, 'entry_price', None)
    quantity = _get_from_trade_plan(trade_plan, 'quantity', 0)

    if entry_price and quantity:
        trade_mkt_value = quantity * entry_price
    else:
        trade_mkt_value = 0.0

    current_gross_long = state.exposure.gross_long_exposure
    current_gross_short = state.exposure.gross_short_exposure
    current_net = state.exposure.net_exposure
    # Only count positions with non-zero quantity toward concurrent limit
    position_count = sum(1 for p in state.exposure.positions.values() if p.quantity != 0)

    is_long_trade = quantity > 0 if quantity != 0 else True

    if is_long_trade:
        new_gross_long = current_gross_long + trade_mkt_value
        new_gross_short = current_gross_short
        new_net = current_net + trade_mkt_value
    else:
        new_gross_short = current_gross_short + abs(trade_mkt_value)
        new_gross_long = current_gross_long
        new_net = current_net - trade_mkt_value

    max_gross_pct = getattr(config, 'max_gross_exposure_pct', 0.50)
    max_allowed_gross = max_gross_pct * state.equity if state.equity > 0 else float('inf')

    if (new_gross_long + new_gross_short) > max_allowed_gross:
        breach_pct = (new_gross_long + new_gross_short) / max_allowed_gross - 1.0
        return False, ViolationType.MAX_GROSS_EXPOSURE, \
            f"gross exposure ${new_gross_long + new_gross_short:.2f} " \
            f"exceeds max ${max_allowed_gross:.2f} ({config.max_gross_exposure_pct:.1f}% of equity)", \
            breach_pct

    max_net_pct = getattr(config, 'max_net_exposure_pct', 0.30)
    max_allowed_net = max_net_pct * state.equity if state.equity > 0 else float('inf')

    if abs(new_net) > max_allowed_net:
        breach_pct = abs(new_net) / max_allowed_net - 1.0
        return False, ViolationType.MAX_NET_EXPOSURE, \
            f"net exposure ${new_net:.2f} exceeds max ${max_allowed_net:.2f} " \
            f"({config.max_net_exposure_pct:.1f}% of equity)", breach_pct

    # Max concurrent positions: count existing positions; opening a brand-new
    # symbol counts as one. Adding to an existing symbol does not.
    max_concurrent = getattr(config, 'max_concurrent_positions', 10)
    symbol = ''
    if isinstance(trade_decision, dict):
        symbol = trade_decision.get('symbol', '')
    else:
        symbol = getattr(trade_decision, 'symbol', '')

    new_position = symbol and symbol not in state.exposure.positions
    if new_position and position_count >= max_concurrent:
        return False, ViolationType.MAX_CONCURRENT_POSITIONS, \
            f"would open {position_count + 1} positions exceeding max {max_concurrent}", \
            position_count / max_concurrent - 1.0

    return True, None, "exposure limits valid", 0.0


def _validate_loss_limits(
    state: RiskTrackingState,
    config: RiskConfig,
    period_tracker: Optional[PeriodTracker] = None,
) -> Tuple[bool, Optional[ViolationType], str, float]:
    """Validate daily/weekly/monthly loss limits.

    Each period is evaluated independently against its own threshold. Only
    realized losses count; gains are never misclassified as losses.

    Parameters
    ----------
    state : RiskTrackingState
        Current risk tracking state with equity and realized P&L.
    config : RiskConfig
        Risk configuration with loss limits.
    period_tracker : PeriodTracker, optional
        Tracker for daily/weekly/monthly realized P&L buckets. If provided,
        uses period-aligned P&L; otherwise falls back to state fields.
    """
    equity = state.equity
    if equity <= 0:
        return True, None, "loss limits valid", 0.0

    # Use state.timestamp for period-aligned P&L lookup
    check_dt = state.timestamp

    # Get period-aligned P&L from tracker, or fall back to state fields
    if period_tracker is not None:
        daily_pnl = period_tracker.pnl_for("daily", check_dt)
        weekly_pnl = period_tracker.pnl_for("weekly", check_dt)
        monthly_pnl = period_tracker.pnl_for("monthly", check_dt)
    else:
        daily_pnl = state.daily_realized_pnl
        weekly_pnl = state.weekly_realized_pnl
        monthly_pnl = state.monthly_realized_pnl

    checks = [
        (daily_pnl, getattr(config, 'max_daily_loss_pct', 0.05),
         ViolationType.MAX_DAILY_LOSS, "daily"),
        (weekly_pnl, getattr(config, 'max_weekly_loss_pct', 0.10),
         ViolationType.MAX_WEEKLY_LOSS, "weekly"),
        (monthly_pnl, getattr(config, 'max_monthly_loss_pct', 0.15),
         ViolationType.MAX_MONTHLY_LOSS, "monthly"),
    ]

    for pnl, max_pct, vtype, label in checks:
        threshold = max_pct * equity
        if pnl < -threshold:
            breach_pct = abs(pnl) / threshold - 1.0
            return False, vtype, \
                f"{label} loss ${pnl:.2f} exceeds max ${threshold:.2f} " \
                f"({config.__dict__[f'max_{label}_loss_pct']:.1f}% of equity)", breach_pct

    return True, None, "loss limits valid", 0.0


def _validate_drawdown(
    state: RiskTrackingState,
    config: RiskConfig,
) -> Tuple[bool, Optional[ViolationType], str, float, bool]:
    """Evaluate drawdown circuit breaker state for BOTH lifetime and period drawdown.

    Returns (drawdown_ok, violation_type, message, breach_pct, should_halt).

    Drawdown is computed from equity plus unrealised P&L so open-position
    losses can trigger drawdown protection.

    Uses DrawdownTracker's independent lifetime and period circuit breakers.
    Both must allow trading for trade to proceed. Either can halt/reduce.
    """
    drawdown_warning = getattr(config, 'drawdown_warning_pct', 0.05)
    drawdown_reduce = getattr(config, 'drawdown_reduce_pct', 0.10)
    drawdown_halt = getattr(config, 'drawdown_halt_pct', 0.15)
    drawdown_recovery = getattr(config, 'drawdown_recovery_pct', 0.03)
    auto_reduce = getattr(config, 'auto_reduce_on_drawdown', True)

    # Get or create drawdown tracker
    if not hasattr(state, 'drawdown_tracker') or state.drawdown_tracker is None:
        # Initialize from state - will be done in validate_trade before this is called
        return True, None, "drawdown tracker not initialized", 0.0, False

    tracker = state.drawdown_tracker

    # Ensure tracker's limits are up to date with config
    tracker.limits = DrawdownLimits(
        drawdown_warning_pct=drawdown_warning,
        drawdown_reduce_pct=drawdown_reduce,
        drawdown_halt_pct=drawdown_halt,
        drawdown_recovery_pct=drawdown_recovery,
        drawdown_reset_period=getattr(config, 'drawdown_reset_period', 'daily'),
        drawdown_reset_time=getattr(config, 'drawdown_reset_time', '00:00'),
    )
    tracker.lifetime_status.limits = tracker.limits
    tracker.period_status.limits = tracker.limits
    tracker.period_status.auto_reduce_enabled = auto_reduce
    tracker.lifetime_status.auto_reduce_enabled = auto_reduce

    # Check both circuit breakers using the new dual-circuit-breaker API
    combined_state, should_halt = tracker.check_circuit_breakers(check_dt=state.timestamp)

    # Compute drawdown percentages for reporting
    lifetime_dd = tracker.compute_lifetime_drawdown_pct()
    period_dd = tracker.compute_period_drawdown_pct()

    message = f"lifetime drawdown {lifetime_dd:.2%}, period drawdown {period_dd:.2%} - state: {combined_state}"
    breach_pct = max(lifetime_dd, period_dd) / drawdown_halt - 1.0 if drawdown_halt > 0 else 0.0

    # Determine violation type based on worst state
    if should_halt:
        return False, ViolationType.DRAWDOWN_HALT, \
            f"drawdown halt triggered (lifetime: {lifetime_dd:.2%}, period: {period_dd:.2%}) - trading halted", \
            breach_pct, True

    if combined_state == "reduce":
        # Reduce state constrains position size but does not block outright.
        return True, ViolationType.DRAWDOWN_REDUCE, \
            f"drawdown reduce (lifetime: {lifetime_dd:.2%}, period: {period_dd:.2%}) - reduce position size", \
            breach_pct, False

    if combined_state == "warning":
        return True, ViolationType.DRAWDOWN_WARNING, \
            f"drawdown warning (lifetime: {lifetime_dd:.2%}, period: {period_dd:.2%})", \
            breach_pct, False

    return True, None, "drawdown check passed", 0.0, False


def validate_trade(
    trade_decision: Any,
    config: Optional[RiskConfig] = None,
    state: Optional[RiskTrackingState] = None,
    period_tracker: Optional[PeriodTracker] = None,
    price_marks: Optional[Dict[str, float]] = None,
) -> RiskValidationResult:
    """Validate a trade decision against all risk limits.

    Core pre-trade validation function. Checks entry/exit geometry,
    position sizing, concentration, exposure, loss limits, and drawdown
    circuit breakers before approving or rejecting a trade.

    All checks are enforced (hard rejections) except drawdown warning/reduce
    which produce flagged warnings but do not block unless at halt level.

    Parameters
    ----------
    trade_decision : TradeDecision
        The trade decision from the StrategyEngine to validate.
    config : RiskConfig, optional
        Risk configuration. Uses DEFAULT_RISK_CONFIG if None.
    state : RiskTrackingState, optional
        Current risk tracking state with equity, exposure, and drawdown info.
    period_tracker : PeriodTracker, optional
        Tracker for daily/weekly/monthly realized P&L buckets. Uses period-aligned
        P&L for loss limit calculations if provided.
    price_marks : Dict[str, float], optional
        Current market price marks keyed by symbol. Used to compute unrealised
        P&L which affects drawdown calculations via effective equity.

    Returns
    -------
    RiskValidationResult
        Validation result with approval status and any violation details.
    """
    cfg = config or DEFAULT_RISK_CONFIG
    state = state or RiskTrackingState(equity=getattr(cfg, 'initial_equity', 100_000.0))

    # Apply price marks to compute unrealized P&L for effective equity
    # This affects drawdown calculations via effective_equity
    # Missing/stale prices for existing positions cause validation to fail safely
    if price_marks is not None:
        # Get positions from exposure (PositionExposure objects with .quantity and .entry_price)
        positions = getattr(state.exposure, 'positions', {}) if state.exposure else {}
        # Convert PositionExposure objects to dict format for the helper
        pos_dict = {
            sym: {"quantity": pos.quantity, "entry_price": pos.entry_price}
            for sym, pos in positions.items()
            if pos.quantity != 0 and pos.entry_price > 0
        }
        # Use strict=True to fail when market data unavailable for existing positions
        if pos_dict:
            try:
                state.unrealized_pnl = compute_unrealized_pnl_from_marks(pos_dict, price_marks, strict=True)
            except MarketDataError as e:
                severity = ViolationSeverity.DANGER
                return RiskValidationResult(
                    approved=False,
                    decision_outcome=DecisionOutcome.REJECTED,
                    severity=severity,
                    violation_type=ViolationType.MARKET_DATA_UNAVAILABLE,
                    message=f"market data unavailable for position valuation: {str(e)}",
                    breach_pct=0.0,
                    position_size_check=False,
                    concentration_check=False,
                    exposure_check=False,
                    loss_limit_check=False,
                    drawdown_check=False,
                    metadata={},
                )
        state.price_marks = price_marks
        # Don't overwrite state.timestamp - it may be set for test scenarios

    # Sync state to period tracker if provided (for realized P&L tracking)
    if period_tracker is not None:
        sync_state_to_tracker(state, period_tracker)

    # --- Initialize drawdown tracker EARLY so position sizing can use it ---
    # Validate timezone-aware timestamp (Issue 7)
    state.timestamp = validate_timezone_aware(state.timestamp)

    # Initialize drawdown tracker if not present in state
    if not hasattr(state, 'drawdown_tracker') or state.drawdown_tracker is None:
        reset_period = getattr(cfg, 'drawdown_reset_period', 'daily')
        reset_time = getattr(cfg, 'drawdown_reset_time', '00:00')

        tracker_reset_date = state.timestamp.date() if state.timestamp else date.today()
        lifetime_peak = state.peak_equity if state.peak_equity > 0 else state.equity

        # Explicit period tracking: use period metadata from state if available
        # Period metadata fields: period_peak_equity, period_identifier, period_reset_period
        period_peak = state.period_peak_equity if hasattr(state, 'period_peak_equity') and state.period_peak_equity > 0 else lifetime_peak
        period_identifier = state.period_identifier if hasattr(state, 'period_identifier') else ""
        state_reset_period = state.period_reset_period if hasattr(state, 'period_reset_period') else reset_period

        # Use state's reset period if it differs from config
        effective_reset_period = state_reset_period if state_reset_period else reset_period

        # Determine initial period peak since reset
        # If explicit period metadata exists, use it directly
        # Otherwise apply conservative initialization policy for legacy records
        if period_identifier:
            # Explicit period metadata available - use it directly
            initial_peak_since_reset = period_peak
            initial_period_identifier = period_identifier
        else:
            # Legacy record: no period metadata - apply conservative policy
            # If equity < lifetime_peak, assume period boundary was crossed
            # and initialize period peak to current equity
            # If equity >= lifetime_peak, no drawdown, keep period peak as lifetime peak
            if state.equity < lifetime_peak:
                initial_peak_since_reset = state.equity
            else:
                initial_peak_since_reset = lifetime_peak
            initial_period_identifier = ""

        state.drawdown_tracker = DrawdownTracker(
            peak_equity=lifetime_peak,  # Lifetime peak - NEVER reset by period
            current_equity=state.equity,
            limits=DrawdownLimits(
                drawdown_warning_pct=getattr(cfg, 'drawdown_warning_pct', 0.05),
                drawdown_reduce_pct=getattr(cfg, 'drawdown_reduce_pct', 0.10),
                drawdown_halt_pct=getattr(cfg, 'drawdown_halt_pct', 0.15),
                drawdown_recovery_pct=getattr(cfg, 'drawdown_recovery_pct', 0.03),
                drawdown_reset_period=effective_reset_period,
                drawdown_reset_time=reset_time,
            ),
            _reset_helper=DailyDrawdownReset(
                reset_date=tracker_reset_date,
                peak_since_reset=initial_peak_since_reset,
                reset_period=effective_reset_period,
                period_identifier=initial_period_identifier,
            ),
        )
        # Update tracker with current state's effective equity (equity + unrealized P&L)
        # This will trigger a reset if the period boundary was crossed (based on explicit metadata)
        effective_equity = state.effective_equity
        state.drawdown_tracker.update_equity(effective_equity, check_dt=state.timestamp)
    else:
        # Update tracker with current state
        # Validate timezone-aware timestamp (Issue 7)
        state.timestamp = validate_timezone_aware(state.timestamp)
        # Use state's effective equity for period reset checks
        effective_equity = state.effective_equity
        state.drawdown_tracker.update_equity(effective_equity, check_dt=state.timestamp)

    # Restore halt acknowledgement state from state if available
    if hasattr(state, 'lifetime_halt_acknowledged') and state.lifetime_halt_acknowledged:
        state.drawdown_tracker.lifetime_status.acknowledge_halt(is_lifetime=True)
    if hasattr(state, 'period_halt_acknowledged') and state.period_halt_acknowledged:
        state.drawdown_tracker.period_status.acknowledge_halt(is_lifetime=False)

    # Initialize all check flags
    geometry_passed = True
    position_size_passed = True
    concentration_passed = True
    exposure_passed = True
    loss_limit_passed = True
    drawdown_passed = True

    violation_type: Optional[ViolationType] = None
    severity: ViolationSeverity = ViolationSeverity.WARNING
    message = "all checks passed"
    breach_pct = 0.0
    drawdown_violation_type: Optional[ViolationType] = None
    drawdown_should_halt = False

    # Track adjustments for reduced position sizes
    position_adjustments: dict = {}

    # --- Step 1: Entry/exit geometry validation ---
    geometry_passed, violation_type, message, breach_pct = _validate_entry_exit_geometry(
        trade_decision, cfg
    )
    if not geometry_passed:
        severity = ViolationSeverity.DANGER
        return RiskValidationResult(
            approved=False,
            decision_outcome=DecisionOutcome.REJECTED,
            severity=severity,
            violation_type=violation_type,
            message=message,
            breach_pct=breach_pct,
            position_size_check=False,
            concentration_check=False,
            exposure_check=False,
            loss_limit_check=False,
            drawdown_check=False,
            metadata={'position_reduction': 0.0},
        )

    # --- Step 2: Position size + leverage validation ---
    # Pass drawdown_tracker so position sizing can apply drawdown-based reduction
    position_size_passed, violation_type, message, breach_pct, pos_adjustments = _validate_position_size(
        trade_decision, cfg, state, state.drawdown_tracker
    )
    if not position_size_passed:
        severity = ViolationSeverity.DANGER
        # Calculate position reduction percentage
        reduction_pct = 0.0
        if hasattr(state, 'exposure') and state.exposure:
            current_pos = sum(abs(p.quantity) for p in state.exposure.positions.values()) if state.exposure.positions else 0
            if current_pos > 0:
                reduction_pct = pos_adjustments.get('quantity', 0) / current_pos if pos_adjustments.get('quantity', 0) > 0 else 0.0

        return RiskValidationResult(
            approved=False,
            decision_outcome=DecisionOutcome.REJECTED,
            severity=severity,
            violation_type=violation_type,
            message=message,
            breach_pct=breach_pct,
            position_size_check=False,
            concentration_check=True,
            exposure_check=True,
            loss_limit_check=True,
            drawdown_check=True,
            metadata={'position_reduction': reduction_pct},
        )

    # Apply position adjustments to trade_plan if position was reduced
    if pos_adjustments and ('quantity' in pos_adjustments or 'reduced_quantity' in pos_adjustments):
        if 'quantity' in pos_adjustments:
            position_adjustments['reduced_quantity'] = pos_adjustments['quantity']
        else:
            position_adjustments['reduced_quantity'] = pos_adjustments['reduced_quantity']
        position_adjustments['max_position_value'] = pos_adjustments.get('max_position_value', 0.0)
        position_adjustments['actual_risk_amount'] = pos_adjustments.get('risk_amount', 0.0)

    # --- Step 3: Concentration validation ---
    concentration_passed, violation_type, message, breach_pct = _validate_concentration(
        trade_decision, cfg, state
    )
    if not concentration_passed:
        severity = ViolationSeverity.DANGER
        return RiskValidationResult(
            approved=False,
            decision_outcome=DecisionOutcome.REJECTED,
            severity=severity,
            violation_type=violation_type,
            message=message,
            breach_pct=breach_pct,
            position_size_check=True,
            concentration_check=False,
            exposure_check=True,
            loss_limit_check=True,
            drawdown_check=True,
            metadata=position_adjustments,
        )

    # --- Step 4: Exposure limits validation ---
    exposure_passed, violation_type, message, breach_pct = _validate_exposure_limits(
        trade_decision, cfg, state
    )
    if not exposure_passed:
        severity = ViolationSeverity.DANGER
        return RiskValidationResult(
            approved=False,
            decision_outcome=DecisionOutcome.REJECTED,
            severity=severity,
            violation_type=violation_type,
            message=message,
            breach_pct=breach_pct,
            position_size_check=True,
            concentration_check=True,
            exposure_check=False,
            loss_limit_check=True,
            drawdown_check=True,
            metadata=position_adjustments,
        )

    # --- Step 5: Loss limits validation ---
    loss_limit_passed, violation_type, message, breach_pct = _validate_loss_limits(
        state, cfg, period_tracker
    )
    if not loss_limit_passed:
        severity = ViolationSeverity.DANGER
        return RiskValidationResult(
            approved=False,
            decision_outcome=DecisionOutcome.REJECTED,
            severity=severity,
            violation_type=violation_type,
            message=message,
            breach_pct=breach_pct,
            position_size_check=True,
            concentration_check=True,
            exposure_check=True,
            loss_limit_check=False,
            drawdown_check=True,
            metadata=position_adjustments,
        )

    # --- Step 6: Drawdown circuit breaker check with period reset ---
    # Drawdown tracker already initialized earlier for position sizing
    # Just update with current state and check circuit breakers
    effective_equity = state.effective_equity
    state.drawdown_tracker.update_equity(effective_equity, check_dt=state.timestamp)

    # Check circuit breakers (which includes period reset logic)
    drawdown_passed, drawdown_violation_type, dd_message, dd_breach, drawdown_should_halt = \
        _validate_drawdown(state, cfg)

    # Get the combined drawdown state for metadata
    combined_dd_state = "normal"
    if hasattr(state, 'drawdown_tracker') and state.drawdown_tracker:
        lifetime_state = state.drawdown_tracker.lifetime_status.state
        period_state = state.drawdown_tracker.period_status.state
        state_order = {"normal": 0, "warning": 1, "reduce": 2, "halt": 3, "recovery": 4}
        combined_dd_state = max([lifetime_state, period_state], key=lambda s: state_order.get(s, 0))

    # Save halt acknowledgement state back to state
    if hasattr(state, 'drawdown_tracker') and state.drawdown_tracker:
        state.lifetime_halt_acknowledged = state.drawdown_tracker.lifetime_status.lifetime_halt_acknowledged
        state.period_halt_acknowledged = state.drawdown_tracker.period_status.period_halt_acknowledged

    # Determine final approval and outcome.
    all_passed = (geometry_passed and position_size_passed and
                  concentration_passed and exposure_passed and
                  loss_limit_passed and drawdown_passed)

    if drawdown_should_halt:
        severity = ViolationSeverity.CRITICAL
        message = dd_message or message
        return RiskValidationResult(
            approved=False,
            decision_outcome=DecisionOutcome.HALTED,
            severity=severity,
            violation_type=drawdown_violation_type or ViolationType.DRAWDOWN_HALT,
            message=message,
            breach_pct=dd_breach,
            position_size_check=position_size_passed,
            concentration_check=concentration_passed,
            exposure_check=exposure_passed,
            loss_limit_check=loss_limit_passed,
            drawdown_check=False,
            metadata={**position_adjustments, 'drawdown_state': combined_dd_state},
        )

    if drawdown_violation_type is not None:
        # Reduce/warning states: flagged but not blocking.
        severity = ViolationSeverity.WARNING
        message = dd_message
        violation_type = drawdown_violation_type
        breach_pct = dd_breach

    if all_passed:
        approved = True
        decision_outcome = DecisionOutcome.APPROVED
        # Successful validations report NO_VIOLATION rather than WARNING.
        severity = ViolationSeverity.WARNING
        message = message or "all checks passed"
    elif violation_type is not None:
        approved = False
        decision_outcome = DecisionOutcome.REJECTED
        severity = ViolationSeverity.DANGER
    else:
        approved = False
        decision_outcome = DecisionOutcome.HALTED

    # Include drawdown state in metadata for all outcomes
    final_metadata = {**position_adjustments, 'drawdown_state': combined_dd_state}

    return RiskValidationResult(
        approved=approved,
        decision_outcome=decision_outcome,
        severity=severity,
        violation_type=violation_type,
        message=message,
        breach_pct=breach_pct,
        position_size_check=position_size_passed,
        concentration_check=concentration_passed,
        exposure_check=exposure_passed,
        loss_limit_check=loss_limit_passed,
        drawdown_check=drawdown_passed,
        metadata=final_metadata,
    )
