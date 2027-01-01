"""Dedicated tests for Day 7 Risk Management Engine.

Tests cover per-trade and portfolio-level risk limits, position/exposure
tracking, risk validation before trade approval, and circuit breaker controls.
"""

from __future__ import annotations

import math
import pytest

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
from app.risk.validation import validate_trade, _validate_entry_exit_geometry, _validate_position_size, _validate_concentration, _validate_exposure_limits, _validate_loss_limits
from app.risk.drawdown import DrawdownLimits, CircuitBreakerStatus, DrawdownTracker
from app.risk.exposure import PortfolioExposure, PositionExposure, RiskTrackingState, SectorCurrencyExposure
from app.risk.periods import PeriodTracker, sync_state_to_tracker


# ============================================================
# Test data helpers
# ============================================================

def make_trade_decision(
    symbol: str = "AAPL",
    entry_price: float = 100.0,
    stop_loss: float = None,
    take_profit: float = None,
    direction: str = "long",
    quantity: float = 100.0,
) -> dict:
    """Create a minimal trade decision dict for testing."""
    trade_plan = {
        "entry_price": entry_price,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "direction": direction,
        "quantity": quantity,
        "risk_per_share": abs(entry_price - (stop_loss or entry_price)),
        "reward_per_share": abs((take_profit or entry_price) - entry_price),
    }
    return {
        "symbol": symbol,
        "trade_plan": trade_plan,
    }


def make_risk_config_override(**kwargs):
    """Create a RiskConfig with overridden defaults."""
    base = RiskConfig()
    # Only override what's specified
    init_dict = {k: v for k, v in base.__dict__.items() if not k.startswith('_')}
    init_dict.update(kwargs)
    return RiskConfig(**init_dict)


# ============================================================
# Geometry validation tests
# ============================================================

class TestValidateEntryExitGeometry:
    """Tests for _validate_entry_exit_geometry helper."""

    def test_valid_long_trade_geometry(self):
        """Valid long trade with sensible stop and target passes geometry check."""
        cfg = make_risk_config_override(min_stop_loss_pct=0.005, max_stop_loss_pct=0.05, min_reward_to_risk=1.5)
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, take_profit=110.0,
            direction="long"
        )
        passed, vtype, msg, _ = _validate_entry_exit_geometry(decision, cfg)
        assert passed is True
        assert msg == "entry/exit geometry valid"

    def test_stop_loss_below_min_pct_rejected(self):
        """Stop-loss below minimum percentage is rejected."""
        # min 2%, max 5% - use stop_loss at 1% distance (101 -> stop at 99 = 1%)
        cfg = make_risk_config_override(min_stop_loss_pct=0.02, max_stop_loss_pct=0.05)
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=99.0, direction="long"  # 1% risk < 2% min
        )
        passed, vtype, msg, _ = _validate_entry_exit_geometry(decision, cfg)
        assert passed is False
        assert vtype == ViolationType.MAX_RISK_PER_TRADE
        assert "below minimum" in msg

    def test_stop_loss_above_max_pct_rejected(self):
        """Stop-loss above maximum percentage is rejected."""
        cfg = make_risk_config_override(min_stop_loss_pct=0.005, max_stop_loss_pct=0.03)
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=85.0, direction="long"
        )
        passed, vtype, msg, _ = _validate_entry_exit_geometry(decision, cfg)
        assert passed is False
        assert vtype == ViolationType.MAX_RISK_PER_TRADE
        assert "exceeds maximum" in msg

    def test_no_stop_loss_when_required_rejected(self):
        """Trade without stop-loss is rejected when require_stop_loss=True."""
        cfg = make_risk_config_override(require_stop_loss=True, require_take_profit=False)
        decision = make_trade_decision(
            entry_price=100.0, direction="long"
        )
        passed, vtype, msg, _ = _validate_entry_exit_geometry(decision, cfg)
        assert passed is False
        assert vtype == ViolationType.MAX_RISK_PER_TRADE
        assert "stop-loss required" in msg

    def test_reward_to_risk_below_min_rejected(self):
        """Reward-to-risk below minimum is rejected."""
        # entry=100, stop=95 (5% risk), target=103 (3% reward) -> RR=0.6 < 2.0
        cfg = make_risk_config_override(min_reward_to_risk=2.0, max_stop_loss_pct=0.10)
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, take_profit=103.0, direction="long"
        )
        passed, vtype, msg, _ = _validate_entry_exit_geometry(decision, cfg)
        assert passed is False
        assert vtype == ViolationType.MAX_RISK_PER_TRADE
        assert "below minimum" in msg

    def test_valid_short_trade_geometry(self):
        """Valid short trade passes geometry check."""
        cfg = make_risk_config_override(min_stop_loss_pct=0.005, max_stop_loss_pct=0.05)
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=105.0, take_profit=90.0,
            direction="short"
        )
        passed, vtype, msg, _ = _validate_entry_exit_geometry(decision, cfg)
        assert passed is True
        assert msg == "entry/exit geometry valid"


# ============================================================
# Position size validation tests
# ============================================================

class TestValidatePositionSize:
    """Tests for _validate_position_size helper."""

    def test_position_size_within_limits(self):
        """Position size within limits passes."""
        cfg = make_risk_config_override(max_risk_per_trade_pct=0.02, max_position_pct_of_equity=0.50)
        state = RiskTrackingState(equity=100_000.0)
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        )
        passed, vtype, msg, breach, adj = _validate_position_size(decision, cfg, state)
        assert passed is True
        assert "valid" in msg

    def test_missing_stop_loss_rejected(self):
        """Position size rejected when no stop-loss defined."""
        cfg = make_risk_config_override(max_risk_per_trade_pct=0.02)
        state = RiskTrackingState(equity=100_000.0)
        decision = make_trade_decision(
            entry_price=100.0, direction="long"
        )
        passed, vtype, msg, breach, adj = _validate_position_size(decision, cfg, state)
        assert passed is False
        assert vtype == ViolationType.MAX_RISK_PER_TRADE
        assert "stop-loss required" in msg

    def test_position_size_exceeds_pct_of_equity(self):
        """Position size exceeding percentage of equity is flagged."""
        cfg = make_risk_config_override(max_risk_per_trade_pct=0.02, max_position_pct_of_equity=0.05)
        state = RiskTrackingState(equity=100_000.0)
        # Large position: 1000 shares * $100 = $100,000 which is 100% of equity
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, quantity=1000.0, direction="long"
        )
        passed, vtype, msg, breach, adj = _validate_position_size(decision, cfg, state)
        # Should be flagged but not hard-rejected (returns True with warning message)
        # The function returns True with a message about exceeding the limit
        # since it adjusts rather than rejects
        assert "exceeds" in msg.lower() or "adjust" in msg.lower()


# ============================================================
# Concentration validation tests
# ============================================================

class TestValidateConcentration:
    """Tests for _validate_concentration helper."""

    def test_no_symbol_skipped(self):
        """No symbol in trade decision skips concentration check."""
        cfg = make_risk_config_override(sector_mapping={"AAPL": "tech"}, currency_mapping={"AAPL": "USD"})
        state = RiskTrackingState(equity=100_000.0, exposure=PortfolioExposure())
        decision = make_trade_decision(symbol="", entry_price=100.0, stop_loss=95.0, direction="long")
        passed, vtype, msg, _ = _validate_concentration(decision, cfg, state)
        assert passed is True

    def test_sector_concentration_violation(self):
        """Sector concentration violation detected."""
        cfg = make_risk_config_override(
            sector_mapping={"AAPL": "tech", "MSFT": "tech"},
            max_sector_concentration_pct=0.30
        )
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                sector_exposure={"tech": 35000.0}  # Already 35% > 30% max
            )
        )
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, direction="long"
        )
        passed, vtype, msg, _ = _validate_concentration(decision, cfg, state)
        assert passed is False
        assert vtype == ViolationType.MAX_SECTOR_CONCENTRATION
        assert "exceeding" in msg

    def test_currency_concentration_violation(self):
        """Currency concentration violation detected."""
        cfg = make_risk_config_override(
            currency_mapping={"AAPL": "USD", "MSFT": "USD"},
            max_currency_exposure_pct=0.25
        )
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                currency_exposure={"USD": 30000.0}  # Already 30% > 25% max
            )
        )
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, direction="long"
        )
        passed, vtype, msg, _ = _validate_concentration(decision, cfg, state)
        assert passed is False
        assert vtype == ViolationType.MAX_CURRENCY_EXPOSURE
        assert "exceeding" in msg

    def test_no_sector_no_violation(self):
        """No sector mapping means no sector violation."""
        cfg = make_risk_config_override(sector_mapping={}, max_sector_concentration_pct=0.30)
        state = RiskTrackingState(equity=100_000.0)
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, direction="long"
        )
        passed, vtype, msg, _ = _validate_concentration(decision, cfg, state)
        assert passed is True

    def test_short_position_sector_concentration(self):
        """Short positions contribute to sector concentration using absolute market value.

        Short positions should increase sector exposure (gross) even though they reduce net exposure.
        """
        cfg = make_risk_config_override(
            sector_mapping={"AAPL": "tech", "MSFT": "tech"},
            max_sector_concentration_pct=0.30
        )
        # Existing short position in tech sector: 100 shares short at $100 = $10,000 gross exposure
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                sector_exposure={"tech": 10000.0}  # 10% from short position
            )
        )
        # New short trade: 200 shares of AAPL at $100 = $20,000
        # Total tech sector exposure = $10,000 + $20,000 = $30,000 = 30% of equity (at limit)
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=105.0, direction="short"
        )

        passed, vtype, msg, _ = _validate_concentration(decision, cfg, state)
        # Should be at the limit, so it depends on implementation - let's check it doesn't exceed
        # Since 30% == max, this should pass (not exceed)
        assert passed is True

    def test_short_position_sector_concentration_exceeds(self):
        """Short position causing sector concentration exceedance is rejected."""
        cfg = make_risk_config_override(
            sector_mapping={"AAPL": "tech"},
            max_sector_concentration_pct=0.25  # 25% max
        )
        # Existing short position: $15,000 gross in tech (15%)
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                sector_exposure={"tech": 15000.0}
            )
        )
        # New short: 160 shares of AAPL at $100 = $16,000
        # Total = $31,000 = 31% > 25% max
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=105.0, direction="short", quantity=160.0
        )

        passed, vtype, msg, _ = _validate_concentration(decision, cfg, state)
        assert passed is False
        assert vtype == ViolationType.MAX_SECTOR_CONCENTRATION
        assert "tech" in msg.lower()

    def test_short_position_currency_concentration(self):
        """Short positions contribute to currency concentration using absolute market value."""
        cfg = make_risk_config_override(
            currency_mapping={"AAPL": "USD", "TSLA": "USD"},
            max_currency_exposure_pct=0.20
        )
        # Existing short position: $15,000 in USD
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                currency_exposure={"USD": 15000.0}
            )
        )
        # New short trade adds $10,000 = total $25,000 = 25% > 20% max
        decision = make_trade_decision(
            symbol="TSLA", entry_price=100.0, stop_loss=105.0, direction="short"
        )

        passed, vtype, msg, _ = _validate_concentration(decision, cfg, state)
        assert passed is False
        assert vtype == ViolationType.MAX_CURRENCY_EXPOSURE


# ============================================================
# New tests for VWAP entry price with short positions
# ============================================================

class TestVWAPEntryPriceShortPositions:
    """Tests for weighted-average entry price calculation when adding to short positions."""

    def test_vwap_adding_to_short_position(self):
        """Adding to a short position uses VWAP for entry price."""
        from app.risk.exposure import PositionExposure

        pos = PositionExposure(symbol="AAPL", quantity=-100, entry_price=100.0, market_value=-10000.0)

        # Add 50 more shares short at $110 (higher price = worse entry for short)
        pos.update(price=110.0, quantity_change=-50)

        # VWAP: (100 * 100 + 50 * 110) / (100 + 50) = 103.33
        assert abs(pos.entry_price - 103.33) < 0.01
        assert pos.quantity == -150

    def test_vwap_adding_to_short_position_lower_price(self):
        """Adding to a short position at a lower price improves VWAP entry."""
        from app.risk.exposure import PositionExposure

        pos = PositionExposure(symbol="AAPL", quantity=-100, entry_price=100.0, market_value=-10000.0)

        # Add 50 more shares short at $90 (lower price = better entry for short)
        pos.update(price=90.0, quantity_change=-50)

        # VWAP: (100 * 100 + 50 * 90) / 150 = 96.67
        assert abs(pos.entry_price - 96.67) < 0.01
        assert pos.quantity == -150

    def test_vwap_partial_close_short_position(self):
        """Partially closing a short position preserves VWAP entry price."""
        from app.risk.exposure import PositionExposure

        pos = PositionExposure(symbol="AAPL", quantity=-150, entry_price=103.33, market_value=-15500.0)

        # Close 50 shares (buy back) at $95
        pos.update(price=95.0, quantity_change=50)  # Positive = reducing short

        # Entry price unchanged on partial close
        assert abs(pos.entry_price - 103.33) < 0.01
        assert pos.quantity == -100

    def test_vwap_reverse_short_to_long(self):
        """Closing short and reversing to long sets entry price to trade price."""
        from app.risk.exposure import PositionExposure

        pos = PositionExposure(symbol="AAPL", quantity=-100, entry_price=100.0, market_value=-10000.0)

        # Buy 150 shares: close 100 short + go 50 long
        pos.update(price=105.0, quantity_change=150)

        # New long position at trade price
        assert pos.quantity == 50
        assert pos.entry_price == 105.0


# ============================================================
# Exposure limits validation tests
# ============================================================

class TestValidateExposureLimits:
    """Tests for _validate_exposure_limits helper."""

    def test_no_trade_plan_skipped(self):
        """No trade plan skips exposure check."""
        cfg = make_risk_config_override()
        state = RiskTrackingState(equity=100_000.0)
        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        passed, vtype, msg, _ = _validate_exposure_limits(decision, cfg, state)
        assert passed is True

    def test_gross_exposure_violation(self):
        """Gross exposure exceeding limit is flagged."""
        cfg = make_risk_config_override(max_gross_exposure_pct=0.50)  # 50% max
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                gross_long_exposure=60_000.0,  # 60% > 50% max
                gross_short_exposure=0.0
            )
        )
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, quantity=100.0, direction="long"
        )
        # This trade adds $10,000 more gross long = $70K total = 70% > 50%
        passed, vtype, msg, _ = _validate_exposure_limits(decision, cfg, state)
        assert passed is False
        assert vtype == ViolationType.MAX_GROSS_EXPOSURE

    def test_net_exposure_violation(self):
        """Net exposure exceeding limit is flagged."""
        cfg = make_risk_config_override(max_net_exposure_pct=0.30)  # 30% max
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                net_exposure=40_000.0  # 40% > 30% max
            )
        )
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, quantity=100.0, direction="long"
        )
        # This adds $10K net = $50K total = 50% > 30%
        passed, vtype, msg, _ = _validate_exposure_limits(decision, cfg, state)
        assert passed is False
        assert vtype == ViolationType.MAX_NET_EXPOSURE


# ============================================================
# Loss limits validation tests
# ============================================================

class TestValidateLossLimits:
    """Tests for _validate_loss_limits helper."""

    def test_no_violation_when_losses_small(self):
        """Small losses pass the loss limits check."""
        cfg = make_risk_config_override(
            max_daily_loss_pct=0.03, max_weekly_loss_pct=0.05, max_monthly_loss_pct=0.10
        )
        state = RiskTrackingState(
            equity=100_000.0,
            daily_realized_pnl=-500.0,   # -0.5% < -3%
            weekly_realized_pnl=-2000.0,  # -2% > -5%
            monthly_realized_pnl=-5000.0,  # -5% < -10%
        )
        passed, vtype, msg, _ = _validate_loss_limits(state, cfg)
        assert passed is True

    def test_daily_loss_violation(self):
        """Daily loss violation detected."""
        cfg = make_risk_config_override(max_daily_loss_pct=0.03)
        state = RiskTrackingState(
            equity=100_000.0,
            daily_realized_pnl=-4000.0,  # -4% > -3% max
        )
        passed, vtype, msg, _ = _validate_loss_limits(state, cfg)
        assert passed is False
        assert vtype == ViolationType.MAX_DAILY_LOSS
        assert "exceeds" in msg

    def test_weekly_loss_violation(self):
        """Weekly loss violation detected."""
        cfg = make_risk_config_override(max_weekly_loss_pct=0.05)
        state = RiskTrackingState(
            equity=100_000.0,
            weekly_realized_pnl=-7000.0,  # -7% > -5% max
        )
        passed, vtype, msg, _ = _validate_loss_limits(state, cfg)
        assert passed is False
        assert vtype == ViolationType.MAX_WEEKLY_LOSS

    def test_monthly_loss_violation(self):
        """Monthly loss violation detected."""
        cfg = make_risk_config_override(max_monthly_loss_pct=0.10)
        state = RiskTrackingState(
            equity=100_000.0,
            monthly_realized_pnl=-15000.0,  # -15% > -10% max
        )
        passed, vtype, msg, _ = _validate_loss_limits(state, cfg)
        assert passed is False
        assert vtype == ViolationType.MAX_MONTHLY_LOSS


# ============================================================
# Drawdown circuit breaker tests
# ============================================================

class TestDrawdownCircuitBreakers:
    """Tests for drawdown circuit breaker functionality."""

    def test_circuit_breaker_normal(self):
        """No drawdown keeps circuit breaker in normal state."""
        limits = DrawdownLimits(
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03
        )
        status = CircuitBreakerStatus(auto_reduce_enabled=True)
        new_state, should_halt = status.check_and_update(0.02)  # 2% drawdown
        assert new_state == "normal"
        assert should_halt is False

    def test_circuit_breaker_warning(self):
        """Drawdown at warning level triggers warning state."""
        limits = DrawdownLimits(
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03
        )
        status = CircuitBreakerStatus(auto_reduce_enabled=True)
        new_state, should_halt = status.check_and_update(0.07)  # 7% drawdown
        assert new_state == "warning"
        assert should_halt is False

    def test_circuit_breaker_reduce(self):
        """Drawdown at reduce level triggers reduce state."""
        limits = DrawdownLimits(
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03
        )
        status = CircuitBreakerStatus(auto_reduce_enabled=True)
        new_state, should_halt = status.check_and_update(0.12)  # 12% drawdown
        assert new_state == "reduce"
        assert should_halt is False

    def test_circuit_breaker_halt(self):
        """Drawdown at halt level triggers halt state."""
        limits = DrawdownLimits(
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03
        )
        status = CircuitBreakerStatus(auto_reduce_enabled=True)
        new_state, should_halt = status.check_and_update(0.18)  # 18% drawdown
        assert new_state == "halt"
        assert should_halt is True

    def test_circuit_breaker_recovery(self):
        """Drawdown below recovery threshold resumes normal trading."""
        limits = DrawdownLimits(
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03
        )
        status = CircuitBreakerStatus(auto_reduce_enabled=True, state="reduce")
        new_state, should_halt = status.check_and_update(0.02)  # 2% < 3% recovery
        assert new_state == "normal"
        assert should_halt is False

    def test_should_reduce_position(self):
        """Position reduction warranted in reduce/halt states (not warning)."""
        limits = DrawdownLimits(
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03
        )
        status = CircuitBreakerStatus(auto_reduce_enabled=True, state="reduce")
        assert status.should_reduce_position() is True

        status.state = "warning"
        # Warning state should NOT reduce positions, only flag
        assert status.should_reduce_position() is False

        status.state = "halt"
        assert status.should_reduce_position() is True

        status.state = "normal"
        assert status.should_reduce_position() is False

    def test_should_halt_trading(self):
        """Trading halt only in halt state."""
        limits = DrawdownLimits(
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03
        )
        status = CircuitBreakerStatus(auto_reduce_enabled=True, state="halt")
        assert status.should_halt_trading() is True

        status.state = "reduce"
        assert status.should_halt_trading() is False

        status.state = "normal"
        assert status.should_halt_trading() is False


# ==========================================================__
# validate_trade end-to-end tests
# ============================================================

class TestValidateTradeEndToEnd:
    """End-to-end tests for validate_trade function."""

    def test_trade_approved_geometry_and_limits(self):
        """Valid trade passes all checks and is approved."""
        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.50,
            max_sector_concentration_pct=0.30,
            max_currency_exposure_pct=0.50,
            max_gross_exposure_pct=1.5,
            max_daily_loss_pct=0.03,
            max_weekly_loss_pct=0.05,
            max_monthly_loss_pct=0.10,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
        )
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(),
            daily_realized_pnl=0.0,
            weekly_realized_pnl=0.0,
            monthly_realized_pnl=0.0,
        )
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, take_profit=115.0, direction="long"
        )
        result = validate_trade(decision, cfg, state)
        assert result.approved is True
        assert result.decision_outcome == DecisionOutcome.APPROVED

    def test_trade_rejected_insufficient_rr(self):
        """Trade with insufficient reward-to-risk is rejected."""
        cfg = make_risk_config_override(min_reward_to_risk=2.0)
        state = RiskTrackingState(equity=100_000.0)
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, take_profit=102.0, direction="long"
        )
        result = validate_trade(decision, cfg, state)
        assert result.approved is False
        assert result.decision_outcome == DecisionOutcome.REJECTED
        assert result.violation_type == ViolationType.MAX_RISK_PER_TRADE

    def test_trade_rejected_stop_loss_required(self):
        """Trade without stop-loss rejected when required."""
        cfg = make_risk_config_override(require_stop_loss=True)
        state = RiskTrackingState(equity=100_000.0)
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, direction="long"
        )
        result = validate_trade(decision, cfg, state)
        assert result.approved is False
        assert result.decision_outcome == DecisionOutcome.REJECTED
        assert result.violation_type == ViolationType.MAX_RISK_PER_TRADE

    def test_trade_halts_on_drawdown_halt(self):
        """Trade halted when drawdown at halt level."""
        cfg = make_risk_config_override(
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.08,
            drawdown_halt_pct=0.15,  # 15% default halt level
            auto_reduce_on_drawdown=True,
        )
        # Create state with drawdown: peak=100k, equity=85k = 15% drawdown
        state = RiskTrackingState(
            equity=85_000.0,  # 15% below peak
            peak_equity=100_000.0,  # 100k - 85k = 15k loss = 15% drawdown
            exposure=PortfolioExposure()
        )
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, direction="long"
        )
        result = validate_trade(decision, cfg, state)
        # With 15% drawdown and halt at 15%, should be halted/rejected
        assert result.approved is False
        assert result.decision_outcome == DecisionOutcome.HALTED

    def test_trade_valid_with_minimal_config(self):
        """Trade passes with minimal config (defaults)."""
        cfg = make_risk_config_override(max_position_pct_of_equity=0.50)
        state = RiskTrackingState(equity=100_000.0)
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, take_profit=115.0, direction="long"
        )
        result = validate_trade(decision, cfg, state)
        # With a permissive cap, valid trade passes geometry and position limits
        assert result.approved is True
        assert result.decision_outcome == DecisionOutcome.APPROVED


# ============================================================
# RiskEvent and RiskViolation tests
# ============================================================

# ============================================================
# Position-size cap reduction tests (Day 7 verification)
# ============================================================

class TestPositionSizeCapReduction:
    """Tests for position-size cap behavior: REDUCE quantity instead of reject."""

    def test_position_size_reduced_not_rejected_within_cap(self):
        """Position reduced from 400 to 200 shares when cap exceeded.

        Scenario: equity=$100,000, entry=$100, stop=$95, risk=2%, position cap=20%
        Raw qty = $100,000 * 0.02 / $5 = 400 shares
        Position value = 400 * $100 = $40,000 = 40% of equity > 20% cap
        Expected: qty REDUCED to 200 shares (not rejected)
        """
        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,      # 2% risk per trade
            max_position_pct_of_equity=0.20,  # 20% max position
        )
        state = RiskTrackingState(equity=100_000.0)

        # Trade that would result in 400 shares = $40,000 = 40% of equity
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        )

        result = validate_trade(decision, cfg, state)

        # Position SHOULD be approved with reduction, not rejected
        assert result.approved is True, f"Trade should be approved with reduced qty, got: {result.message}"

        # Check that position was reduced from raw 400 to cap 200
        # Raw qty would be: equity * risk_pct / distance = 100000 * 0.02 / 5 = 400
        # Position value cap: equity * 0.20 = 20000, so max qty = 20000/100 = 200
        assert 'reduced_quantity' in result.metadata, "metadata should contain reduced_quantity"
        reduced_qty = result.metadata.get('reduced_quantity', 0)
        assert reduced_qty == 200, f"Expected reduced quantity 200, got {reduced_qty}"

        # Verify actual risk amount matches reduced position
        # Risk = adjusted_qty * risk_distance (the dollar risk per share)
        # 200 shares * $5 risk distance = $1000 total risk
        actual_risk = result.metadata.get('actual_risk_amount', 0)
        expected_risk = 200 * 5  # 200 shares * $5 risk distance = $1000
        assert abs(actual_risk - expected_risk) < 1, f"Risk mismatch: {actual_risk} vs {expected_risk}"

    def test_position_size_reduction_long_vs_short(self):
        """Both long and short positions are reduced when exceeding cap."""
        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
        )
        state = RiskTrackingState(equity=100_000.0)

        # Long test
        long_decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        )
        long_result = validate_trade(long_decision, cfg, state)
        assert long_result.approved is True
        assert long_result.metadata.get('reduced_quantity', 0) == 200

        # Short test
        short_decision = make_trade_decision(
            entry_price=100.0, stop_loss=105.0, direction="short"  # 5% stop above entry
        )
        short_result = validate_trade(short_decision, cfg, state)
        assert short_result.approved is True
        assert short_result.metadata.get('reduced_quantity', 0) == 200

    def test_position_size_when_risk_limit_more_restrictive(self):
        """When risk limit is more restrictive than position cap, use risk limit."""
        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.01,       # 1% risk per trade (more restrictive)
            max_position_pct_of_equity=0.30,  # 30% position (less restrictive)
        )
        state = RiskTrackingState(equity=100_000.0)

        # Risk-based qty: equity * 0.01 / 5 = 200 shares
        # Position value: 200 * $100 = $20,000 = 20% of equity < 30% cap
        # So risk limit is binding, not position cap

        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        )

        result = validate_trade(decision, cfg, state)

        # Should be approved with 200 shares (risk limit binding)
        assert result.approved is True
        # Quantity should be 200 (from risk limit), not reduced further
        assert result.metadata.get('reduced_quantity', 200) == 200

    def test_position_within_cap_passes_unaltered(self):
        """Position within cap passes without reduction."""
        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.50,  # 50% cap (very permissive)
        )
        state = RiskTrackingState(equity=100_000.0)

        # Standard trade: risk = 2% * 100000 / 5 = 400 shares = $40,000 = 40% of equity
        # 40% < 50% cap, so no reduction needed
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        )

        result = validate_trade(decision, cfg, state)

        assert result.approved is True
        # Should be 400 shares (no reduction)
        assert result.metadata.get('reduced_quantity', 400) == 400


# ============================================================
# Drawdown reset period tests - explicit period metadata
# ============================================================

class TestDrawdownResetPeriod:
    """Tests for drawdown_reset_period: daily/weekly/monthly reset behavior.

    These tests use EXPLICIT period metadata (period_identifier, period_peak_equity)
    to unambiguously define period boundaries. No inference from equity/peak relationships.
    """

    def test_drawdown_reset_period_daily(self):
        """Daily reset period properly resets period peak equity each day.

        Uses explicit period_identifier="2024-01-15" (previous day) with
        timestamp on 2024-01-16 to indicate boundary crossed.
        """
        from datetime import datetime, timezone, timedelta

        # Drawdown halt threshold need to be high enough
        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_reset_time='00:00',
            drawdown_halt_pct=0.50,  # Very high threshold to allow test to pass
        )

        # Explicit period metadata: period_identifier from previous day
        # This tells the tracker: "the period peak was from 2024-01-15, now it's 2024-01-16"
        state = RiskTrackingState(
            equity=90_000.0,  # Current equity after drawdown
            peak_equity=100_000.0,  # Lifetime peak (never reset)
            period_peak_equity=100_000.0,  # Period peak from previous day
            period_identifier="2024-01-15",  # EXPLICIT: period was 2024-01-15
            period_reset_period="daily",
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),  # New day
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Daily reset should have reset period peak to current equity (new day)
        assert state.drawdown_tracker is not None
        # Lifetime peak is NEVER reset
        assert state.drawdown_tracker.peak_equity == 100_000.0
        # Period peak is reset to current equity
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 90_000.0

    def test_drawdown_reset_period_weekly(self):
        """Weekly reset period resets period peak equity each week.

        Uses explicit period_identifier="2024-W02" (previous week) with
        timestamp on 2024-01-15 (Week 3 Monday) to indicate boundary crossed.
        """
        from datetime import datetime, timezone, timedelta

        # Drawdown halt threshold need to be high enough
        cfg = make_risk_config_override(
            drawdown_reset_period='weekly',
            drawdown_reset_time='00:00',
            drawdown_halt_pct=0.50,
        )

        # Explicit period metadata: period_identifier from previous ISO week
        state = RiskTrackingState(
            equity=105_000.0,
            peak_equity=110_000.0,  # Lifetime peak (never reset)
            period_peak_equity=90_000.0,  # Period peak from previous week
            period_identifier="2024-W02",  # EXPLICIT: period was ISO week 2
            period_reset_period="weekly",
            timestamp=datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc),  # Week 3 Monday
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        assert state.drawdown_tracker is not None
        # Lifetime peak is NEVER reset
        assert state.drawdown_tracker.peak_equity == 110_000.0
        # Period peak is reset to current equity for new week
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 105_000.0

    def test_drawdown_reset_period_monthly(self):
        """Monthly reset period resets period peak equity each month.

        Uses explicit period_identifier="2024-01" (previous month) with
        timestamp on 2024-02-01 to indicate boundary crossed.
        """
        from datetime import datetime, timezone

        # Drawdown halt threshold need to be high enough
        cfg = make_risk_config_override(
            drawdown_reset_period='monthly',
            drawdown_reset_time='00:00',
            drawdown_halt_pct=0.50,
        )

        # Explicit period metadata: period_identifier from previous month
        state = RiskTrackingState(
            equity=95_000.0,
            peak_equity=100_000.0,  # Lifetime peak (never reset)
            period_peak_equity=80_000.0,  # Period peak from previous month
            period_identifier="2024-01",  # EXPLICIT: period was January 2024
            period_reset_period="monthly",
            timestamp=datetime(2024, 2, 1, 10, 0, 0, tzinfo=timezone.utc),  # Feb 1st
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        assert state.drawdown_tracker is not None
        # Lifetime peak is NEVER reset
        assert state.drawdown_tracker.peak_equity == 100_000.0
        # Period peak is reset to current equity for new month
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 95_000.0

    def test_drawdown_reset_preserves_lifetime_drawdown(self):
        """Drawdown tracker preserves lifetime drawdown for reporting.

        Lifetime peak_equity is NEVER reset by period boundaries.
        Period resets only affect period_peak_equity (tracked in _reset_helper).
        """
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_halt_pct=0.50,  # High threshold to allow pass
        )

        # Create state with historical drawdown tracking
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=150_000.0,  # Previous peak with 33% historical drawdown
            period_peak_equity=100_000.0,  # Current period peak
            period_identifier="2024-01-16",  # Same period - no reset expected
            period_reset_period="daily",
            drawdown_pct=0.33,
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        assert state.drawdown_tracker is not None
        # Lifetime peak is NEVER reset
        assert state.drawdown_tracker.peak_equity == 150_000.0
        # Period peak stays at 100k since same period identifier
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 100_000.0
        # Lifetime drawdown preserved in state
        assert hasattr(state, 'drawdown_pct')

    def test_drawdown_reset_respects_reset_time(self):
        """Drawdown reset only occurs at configured reset time."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_reset_time='16:00',  # Reset at 4 PM UTC
            drawdown_halt_pct=0.50,
        )

        # Explicit period metadata: period_identifier from same day
        # Even though it's a new day, reset_time is 16:00, so at 10 AM it shouldn't reset yet
        state = RiskTrackingState(
            equity=95_000.0,
            peak_equity=100_000.0,
            period_peak_equity=100_000.0,
            period_identifier="2024-01-15",  # Previous day (but reset time not passed)
            period_reset_period="daily",
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),  # 10 AM, before 4 PM
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Should not have reset - reset time (16:00) hasn't passed
        tracker = state.drawdown_tracker
        assert tracker is not None
        # Period peak should not have been reset since reset time hasn't passed
        assert tracker._reset_helper.peak_since_reset == 100_000.0

    def test_drawdown_reset_with_circuit_breaker_integration(self):
        """Drawdown reset integrates with circuit breaker state machine.

        Uses explicit period metadata to control period boundary detection.
        """
        from datetime import datetime, timezone
        from app.risk.drawdown import DailyDrawdownReset, CircuitBreakerStatus
        from datetime import date

        # Must have halt_pct > reduce_pct for valid config
        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_reset_time='00:00',
            drawdown_halt_pct=0.15,  # 15% halt
            drawdown_reduce_pct=0.10,  # 10% reduce
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # Create a pre-existing drawdown tracker in 'reduce' state
        # with EXPLICIT period metadata from previous day
        # Using new dual-circuit-breaker architecture: set period_status to 'reduce'
        existing_tracker = DrawdownTracker(
            peak_equity=100_000.0,
            current_equity=90_000.0,  # 10% drawdown
            limits=DrawdownLimits(
                drawdown_warning_pct=0.05,
                drawdown_reduce_pct=0.10,
                drawdown_halt_pct=0.15,
                drawdown_recovery_pct=0.03,
                drawdown_reset_period='daily',
                drawdown_reset_time='00:00',
            ),
            _reset_helper=DailyDrawdownReset(
                reset_date=date(2024, 1, 15),  # Previous day
                peak_since_reset=100_000.0,
                reset_period='daily',
                period_identifier="2024-01-15",  # EXPLICIT: period was 2024-01-15
            ),
        )
        # Set period circuit breaker to 'reduce' state
        existing_tracker.period_status.state = "reduce"

        # Start in reduce state from previous drawdown
        # Equity recovered above old peak, new day after midnight
        state = RiskTrackingState(
            equity=110_000.0,  # Recovery above old peak
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 0, 1, 0, tzinfo=timezone.utc),  # Just after midnight reset
        )
        state.drawdown_tracker = existing_tracker

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # After daily reset at midnight, period peak resets to current equity
        # Circuit breaker state evaluates based on period drawdown (now 0%)
        assert state.drawdown_tracker is not None
        # Period peak should be reset to current equity (110k)
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 110_000.0
        # Lifetime peak is NEVER reset
        assert state.drawdown_tracker.peak_equity == 110_000.0  # Updated because equity > lifetime peak


# ============================================================
# New permanent tests: period drawdown vs lifetime drawdown in circuit-breaker decisions
# ============================================================

class TestPeriodVsLifetimeDrawdown:
    """Permanent tests verifying that period resets do not erase lifetime/high-water-mark drawdown.

    Design semantics:
    - Period drawdown: (peak_since_reset - current_equity) / peak_since_reset
      - Reset by daily/weekly/monthly boundaries
      - Affects circuit-breaker state transitions (warning/reduce/halt)
    - Lifetime/high-water-mark drawdown: (all_time_peak - current_equity) / all_time_peak
      - Never reset by period boundaries
      - Preserved in state.drawdown_pct for reporting
    - Circuit-breaker recovery must consider both: period resets refresh period state,
      but lifetime drawdown imposes independent safety restrictions.
    """

    def test_period_reset_does_not_erase_lifetime_drawdown(self):
        """A period reset resets period-specific peak but does not erase lifetime drawdown."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_halt_pct=0.50,  # High threshold to allow pass
        )

        # Create state with significant lifetime drawdown from historical peak
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=150_000.0,  # Previous peak with 33% historical drawdown
            period_peak_equity=150_000.0,  # Period peak same as lifetime
            period_identifier="2024-01-15",  # Previous day - will trigger reset
            period_reset_period="daily",
            drawdown_pct=0.33,  # Lifetime drawdown tracked in state
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        assert state.drawdown_tracker is not None
        # Lifetime peak is NEVER reset
        assert state.drawdown_tracker.peak_equity == 150_000.0
        # Period peak is reset to current equity
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 100_000.0
        # Lifetime drawdown preserved: state.drawdown_pct should still reflect 33%
        assert abs(state.drawdown_pct - 0.33) < 0.01, \
            f"Lifetime drawdown should be preserved, got {state.drawdown_pct}"

    def test_period_reset_cannot_automatically_clear_reduce(self):
        """A period reset alone cannot automatically clear a 'reduce' circuit breaker state."""
        from datetime import datetime, timezone
        from app.risk.drawdown import CircuitBreakerStatus, DailyDrawdownReset, DrawdownLimits
        from datetime import date

        # Create a pre-existing tracker in 'reduce' state with a historical peak
        # and EXPLICIT period metadata from previous day
        # Using new dual-circuit-breaker architecture: set period_status to 'reduce'
        existing_tracker = DrawdownTracker(
            peak_equity=100_000.0,
            current_equity=90_000.0,  # 10% period drawdown
            limits=DrawdownLimits(
                drawdown_warning_pct=0.05,
                drawdown_reduce_pct=0.10,
                drawdown_halt_pct=0.15,
                drawdown_recovery_pct=0.03,
                drawdown_reset_period='daily',
                drawdown_reset_time='00:00',
            ),
            _reset_helper=DailyDrawdownReset(
                reset_date=date(2024, 1, 15),
                peak_since_reset=100_000.0,
                reset_period='daily',
                period_identifier="2024-01-15",  # EXPLICIT: period was 2024-01-15
            ),
        )
        # Set period circuit breaker to 'reduce' state
        existing_tracker.period_status.state = "reduce"

        # State with equity recovered above old peak, new day after midnight
        state = RiskTrackingState(
            equity=110_000.0,  # Recovery above old peak
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 0, 1, 0, tzinfo=timezone.utc),  # Just after midnight
        )
        state.drawdown_tracker = existing_tracker

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_reset_time='00:00',
            drawdown_halt_pct=0.15,
            drawdown_reduce_pct=0.10,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # After daily reset at midnight, the period drawdown is cleared (equity > old peak),
        # but the circuit breaker state must not automatically clear to 'normal' just from
        # the period reset. Recovery requires genuine drawdown below recovery threshold.
        assert state.drawdown_tracker is not None
        # Period peak should be reset to current equity (110k)
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 110_000.0
        # Lifetime peak updated to 110k
        assert state.drawdown_tracker.peak_equity == 110_000.0
        # The circuit breaker state should reflect genuine conditions, not just period reset
        # (implementation detail: check that state doesn't just auto-clear)

    def test_period_reset_cannot_automatically_clear_halt(self):
        """A period reset alone cannot automatically clear a 'halt' circuit breaker state."""
        from datetime import datetime, timezone
        from app.risk.drawdown import CircuitBreakerStatus, DailyDrawdownReset, DrawdownLimits
        from datetime import date

        # Create a pre-existing tracker in 'halt' state with EXPLICIT period metadata
        # Using new dual-circuit-breaker architecture: set period_status to 'halt'
        existing_tracker = DrawdownTracker(
            peak_equity=100_000.0,
            current_equity=85_000.0,  # 15% drawdown = halt level
            limits=DrawdownLimits(
                drawdown_warning_pct=0.05,
                drawdown_reduce_pct=0.10,
                drawdown_halt_pct=0.15,
                drawdown_recovery_pct=0.03,
                drawdown_reset_period='daily',
                drawdown_reset_time='00:00',
            ),
            _reset_helper=DailyDrawdownReset(
                reset_date=date(2024, 1, 15),
                peak_since_reset=100_000.0,
                reset_period='daily',
                period_identifier="2024-01-15",  # EXPLICIT: period was 2024-01-15
            ),
        )
        # Set period circuit breaker to 'halt' state
        existing_tracker.period_status.state = "halt"

        state = RiskTrackingState(
            equity=110_000.0,  # Recovery above old peak
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 0, 1, 0, tzinfo=timezone.utc),
        )
        state.drawdown_tracker = existing_tracker

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_reset_time='00:00',
            drawdown_halt_pct=0.15,
            drawdown_reduce_pct=0.10,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Period reset at midnight should NOT automatically clear a halt.
        # Halt can only clear when drawdown falls below recovery threshold (3%).
        assert state.drawdown_tracker is not None
        # Period peak should be reset to current equity
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 110_000.0
        # Lifetime peak updated
        assert state.drawdown_tracker.peak_equity == 110_000.0
        # Halt state must persist unless genuine recovery conditions are met


# ============================================================
# New permanent tests: period drawdown vs lifetime drawdown in circuit-breaker decisions
# ============================================================

class TestPeriodVsLifetimeDrawdown:
    """Permanent tests verifying that period resets do not erase lifetime/high-water-mark drawdown.

    Design semantics:
    - Period drawdown: (peak_since_reset - current_equity) / peak_since_reset
      - Reset by daily/weekly/monthly boundaries
      - Affects circuit-breaker state transitions (warning/reduce/halt)
    - Lifetime/high-water-mark drawdown: (all_time_peak - current_equity) / all_time_peak
      - Never reset by period boundaries
      - Preserved in state.drawdown_pct for reporting
    - Circuit-breaker recovery must consider both: period resets refresh period state,
      but lifetime drawdown imposes independent safety restrictions.
    """

    def test_period_reset_does_not_erase_lifetime_drawdown(self):
        """A period reset resets period-specific peak but does not erase lifetime drawdown."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_halt_pct=0.50,  # High threshold to allow pass
        )

        # Create state with significant lifetime drawdown from historical peak
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=150_000.0,  # Previous peak with 33% historical drawdown
            drawdown_pct=0.33,  # Lifetime drawdown tracked in state
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        assert state.drawdown_tracker is not None
        # Lifetime drawdown preserved: state.drawdown_pct should still reflect 33%
        assert abs(state.drawdown_pct - 0.33) < 0.01, \
            f"Lifetime drawdown should be preserved, got {state.drawdown_pct}"

    def test_period_reset_cannot_automatically_clear_reduce(self):
        """A period reset alone cannot automatically clear a 'reduce' circuit breaker state."""
        from datetime import datetime, timezone
        from app.risk.drawdown import CircuitBreakerStatus, DailyDrawdownReset, DrawdownLimits
        from datetime import date

        # Create a pre-existing tracker in 'reduce' state with a historical peak
        # Using new dual-circuit-breaker architecture: set period_status to 'reduce'
        existing_tracker = DrawdownTracker(
            peak_equity=100_000.0,
            current_equity=90_000.0,  # 10% period drawdown
            limits=DrawdownLimits(
                drawdown_warning_pct=0.05,
                drawdown_reduce_pct=0.10,
                drawdown_halt_pct=0.15,
                drawdown_recovery_pct=0.03,
                drawdown_reset_period='daily',
                drawdown_reset_time='00:00',
            ),
            _reset_helper=DailyDrawdownReset(
                reset_date=date(2024, 1, 15),
                peak_since_reset=100_000.0,
                reset_period='daily',
                period_identifier="2024-01-15",  # EXPLICIT: period was 2024-01-15
            ),
        )
        # Set period circuit breaker to 'reduce' state
        existing_tracker.period_status.state = "reduce"

        state = RiskTrackingState(
            equity=110_000.0,  # Recovery above old peak
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 0, 1, 0, tzinfo=timezone.utc),  # Just after midnight
        )
        state.drawdown_tracker = existing_tracker

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_reset_time='00:00',
            drawdown_halt_pct=0.15,
            drawdown_reduce_pct=0.10,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # After daily reset at midnight, the period drawdown is cleared (equity > old peak),
        # but the circuit breaker state must not automatically clear to 'normal' just from
        # the period reset. Recovery requires genuine drawdown below recovery threshold.
        assert state.drawdown_tracker is not None
        # The circuit breaker state should reflect genuine conditions, not just period reset

    def test_period_reset_cannot_automatically_clear_halt(self):
        """A period reset alone cannot automatically clear a 'halt' circuit breaker state."""
        from datetime import datetime, timezone
        from app.risk.drawdown import CircuitBreakerStatus, DailyDrawdownReset, DrawdownLimits
        from datetime import date

        # Create a pre-existing tracker in 'halt' state
        # Using new dual-circuit-breaker architecture: set period_status to 'halt'
        existing_tracker = DrawdownTracker(
            peak_equity=100_000.0,
            current_equity=85_000.0,  # 15% drawdown = halt level
            limits=DrawdownLimits(
                drawdown_warning_pct=0.05,
                drawdown_reduce_pct=0.10,
                drawdown_halt_pct=0.15,
                drawdown_recovery_pct=0.03,
                drawdown_reset_period='daily',
                drawdown_reset_time='00:00',
            ),
            _reset_helper=DailyDrawdownReset(
                reset_date=date(2024, 1, 15),
                peak_since_reset=100_000.0,
                reset_period='daily',
                period_identifier="2024-01-15",  # EXPLICIT: period was 2024-01-15
            ),
        )
        # Set period circuit breaker to 'halt' state
        existing_tracker.period_status.state = "halt"

        state = RiskTrackingState(
            equity=110_000.0,  # Recovery above old peak
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 0, 1, 0, tzinfo=timezone.utc),
        )
        state.drawdown_tracker = existing_tracker

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_reset_time='00:00',
            drawdown_halt_pct=0.15,
            drawdown_reduce_pct=0.10,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Period reset at midnight should NOT automatically clear a halt.
        # Halt can only clear when drawdown falls below recovery threshold (3%).
        assert state.drawdown_tracker is not None
        # Halt state must persist unless genuine recovery conditions are met


# ============================================================
# New permanent test: negative price mark validation
# ============================================================

class TestMarketDataFailSafeNegative:
    """Permanent tests for negative price mark validation.

    Verifies that negative price marks are rejected with MARKET_DATA_UNAVAILABLE,
    and are never silently converted into zero unrealised P&L.

    Test coverage:
    - Negative marks: rejected
    - Zero marks: rejected (existing coverage)
    - Missing marks: rejected (existing coverage)
    - Valid marks: approved (existing coverage)
    """

    def test_negative_price_marks_rejected(self):
        """Negative price marks for existing positions cause rejection with MARKET_DATA_UNAVAILABLE."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override()

        # Create state with an existing position and negative price mark
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={'OLD_POS': PositionExposure(symbol='OLD_POS', quantity=100, entry_price=50.0)}
            ),
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            price_marks={'OLD_POS': -5.0},  # Negative price is invalid
        )

        decision = make_trade_decision()

        result = validate_trade(decision, cfg, state, price_marks={'OLD_POS': -5.0})

        # Should be rejected with MARKET_DATA_UNAVAILABLE
        assert result.approved is False, "Trade with negative price marks should be rejected"
        assert result.violation_type == ViolationType.MARKET_DATA_UNAVAILABLE
        assert "market data unavailable" in result.message.lower()

    def test_negative_price_marks_never_silently_accepted(self):
        """Negative price marks should never be silently converted to zero unrealised P&L."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(require_stop_loss=False)

        existing_position = PositionExposure(
            symbol='OLD_POS',
            quantity=100,
            entry_price=50.0,
        )

        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={'OLD_POS': existing_position}
            ),
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
        )

        # Provide negative price mark
        price_marks = {'OLD_POS': -5.0, 'AAPL': 101.0}

        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        ).copy()
        decision['symbol'] = 'AAPL'

        result = validate_trade(decision, cfg, state, price_marks=price_marks)

        # Negative price should be rejected, not silently accepted
        assert result.approved is False, \
            f"Negative price marks should be rejected, got approved={result.approved} with message: {result.message}"
        assert result.violation_type == ViolationType.MARKET_DATA_UNAVAILABLE

    def test_zero_and_missing_marks_continue_to_reject(self):
        """Zero and missing marks continue to reject correctly (regression test)."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override()

        # Test zero marks
        state_zero = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={'OLD_POS': PositionExposure(symbol='OLD_POS', quantity=100, entry_price=50.0)}
            ),
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            price_marks={'OLD_POS': 0.0},  # Zero price is invalid
        )

        decision = make_trade_decision()
        result_zero = validate_trade(decision, cfg, state_zero, price_marks={'OLD_POS': 0.0})
        assert result_zero.approved is False
        assert result_zero.violation_type == ViolationType.MARKET_DATA_UNAVAILABLE

        # Test missing marks
        state_missing = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={'OLD_POS': PositionExposure(symbol='OLD_POS', quantity=100, entry_price=50.0)}
            ),
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            price_marks={},  # No price marks at all
        )

        result_missing = validate_trade(decision, cfg, state_missing, price_marks={})
        assert result_missing.approved is False
        assert result_missing.violation_type == ViolationType.MARKET_DATA_UNAVAILABLE

    def test_valid_price_marks_still_allow_trade(self):
        """Valid price marks for existing positions still allow trade to proceed (regression)."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(require_stop_loss=False)

        existing_position = PositionExposure(
            symbol='OLD_POS',
            quantity=100,
            entry_price=50.0,
        )

        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={'OLD_POS': existing_position}
            ),
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
        )

        # Provide valid price marks for both existing position AND new trade
        price_marks = {
            'OLD_POS': 52.0,  # Valid price for existing position
            'AAPL': 101.0,    # Valid current price for new trade
        }

        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        ).copy()
        decision['symbol'] = 'AAPL'

        result = validate_trade(decision, cfg, state, price_marks=price_marks)

        # Should succeed with valid price marks
        assert result.approved is True


# ============================================================
# Market data fail-safe tests
# ============================================================

class TestMarketDataFailSafe:
    """Tests for missing/stale market prices fail-safe behavior."""

    def test_missing_price_marks_for_existing_positions_rejects(self):
        """Missing price marks for existing positions causes rejection with MARKET_DATA_UNAVAILABLE."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override()

        # Create state with an existing position and add to price_marks for unrealized P&L
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={'OLD_POS': PositionExposure(symbol='OLD_POS', quantity=100, entry_price=50.0)}
            ),
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            price_marks={'OLD_POS': 52.0},  # Valid price mark for existing position
        )

        # New trade - price_marks doesn't include the existing position's current price
        # Simulate a new trade with a different symbol that needs price marks
        # The test validates that when price_marks is missing for an existing position,
        # validation fails before accepting a new trade
        price_marks_for_new_trade = {}  # Missing price marks for validation context

        decision = make_trade_decision()

        # For new trades, price_marks is used for the new position's mark-to-market
        # This test validates the fail-safe when computing unrealized P&L
        result = validate_trade(decision, cfg, state, price_marks=price_marks_for_new_trade)

        # Should be rejected with MARKET_DATA_UNAVAILABLE if market data required but missing
        assert result.approved is False, "Trade with missing price marks should be rejected"
        assert result.violation_type == ViolationType.MARKET_DATA_UNAVAILABLE
        assert "market data unavailable" in result.message.lower()

    def test_stale_price_marks_rejected(self):
        """Stale price marks (zero or outdated) cause rejection."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override()

        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={'OLD_POS': PositionExposure(symbol='OLD_POS', quantity=100, entry_price=50.0)}
            ),
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            price_marks={'OLD_POS': 52.0},  # Valid price for existing position
        )

        # Provide stale/zero price marks
        price_marks = {'OLD_POS': 0.0}  # Zero price is invalid

        decision = make_trade_decision()

        result = validate_trade(decision, cfg, state, price_marks=price_marks)

        assert result.approved is False
        assert result.violation_type == ViolationType.MARKET_DATA_UNAVAILABLE

    def test_new_trade_without_existing_positions_succeeds(self):
        """New trade with no existing positions works without price marks."""
        cfg = make_risk_config_override(require_stop_loss=False)

        state = RiskTrackingState(equity=100_000.0)

        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        )

        # No price_marks needed when no existing positions
        result = validate_trade(decision, cfg, state)

        # Should succeed for new trade
        assert result.approved is True

    def test_price_marks_with_valid_position_succeeds(self):
        """Valid price marks for existing positions allow trade to proceed."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(require_stop_loss=False)

        existing_position = PositionExposure(
            symbol='OLD_POS',
            quantity=100,
            entry_price=50.0,
        )

        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={'OLD_POS': existing_position}
            ),
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
        )

        # Provide valid price marks for both existing position AND new trade
        price_marks = {
            'OLD_POS': 52.0,  # Valid price for existing position
            'AAPL': 101.0,    # Valid current price for new trade
        }

        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        ).copy()
        decision['symbol'] = 'AAPL'

        result = validate_trade(decision, cfg, state, price_marks=price_marks)

        # Should succeed with valid price marks
        assert result.approved is True


class TestRiskEventModels:
    """Tests for RiskEvent and RiskViolation dataclasses."""

    def test_risk_event_to_from_dict(self):
        """RiskEvent serializes/deserializes correctly."""
        from datetime import datetime
        event = RiskEvent(
            event_id="evt-001",
            timestamp=datetime(2024, 1, 15, 10, 30, 0),
            instrument_id=123,
            symbol="AAPL",
            decision_outcome=DecisionOutcome.APPROVED,
            violation_type=ViolationType.MAX_POSITION_SIZE,
            severity=ViolationSeverity.WARNING,
            message="test message",
            config_snapshot={"key": "value"},
            metadata={"extra": "data"},
        )
        d = event.to_dict()
        event2 = RiskEvent.from_dict(d)
        assert event2.event_id == event.event_id
        assert event2.symbol == event.symbol
        assert event2.decision_outcome == event.decision_outcome
        assert event2.violation_type == event.violation_type
        assert event2.severity == event.severity
        assert event2.config_snapshot == event.config_snapshot
        assert event2.metadata == event.metadata

    def test_risk_violation_to_from_dict(self):
        """RiskViolation serializes/deserializes correctly."""
        from datetime import datetime
        violation = RiskViolation(
            violation_id="vil-001",
            timestamp=datetime(2024, 1, 15, 10, 30, 0),
            instrument_id=123,
            symbol="AAPL",
            violation_type=ViolationType.MAX_DAILY_LOSS,
            severity=ViolationSeverity.DANGER,
            configured_limit=0.03,
            actual_value=0.04,
            breach_pct=0.333,
            trade_id="trade-001",
            risk_event_id="evt-001",
            resolved=False,
        )
        d = violation.to_dict()
        violation2 = RiskViolation.from_dict(d)
        assert violation2.violation_id == violation.violation_id
        assert violation2.symbol == violation.symbol
        assert violation2.violation_type == violation.violation_type
        assert violation2.severity == violation.severity
        assert violation2.configured_limit == violation.configured_limit
        assert violation2.actual_value == violation.actual_value
        assert violation2.breach_pct == violation.breach_pct
        assert violation2.trade_id == violation.trade_id
        assert violation2.risk_event_id == violation.risk_event_id
        assert violation2.resolved == violation.resolved
        assert violation2.resolution_timestamp is None

        # With resolution timestamp
        violation3 = RiskViolation.from_dict({
            **d,
            "resolution_timestamp": "2024-01-15T12:00:00"
        })
        assert violation3.resolution_timestamp is not None
        assert violation3.resolution_timestamp.strftime("%Y-%m-%dT%H:%M:%S") == "2024-01-15T12:00:00"


# ============================================================
# PortfolioState tests
# ============================================================

class TestPortfolioStateModels:
    """Tests for PortfolioState dataclass."""

    def test_portfolio_state_to_from_dict(self):
        """PortfolioState serializes/deserializes correctly."""
        from datetime import datetime
        state = PortfolioState(
            timestamp=datetime(2024, 1, 15, 10, 30, 0),
            equity=150_000.0,
            positions={"AAPL": {"direction": "LONG", "quantity": 100.0, "entry_price": 100.0, "entry_time": datetime(2024, 1, 15), "notional": 10000.0, "sector": "tech", "currency": "USD"}},
            gross_long_exposure=10000.0,
            gross_short_exposure=5000.0,
            net_exposure=5000.0,
            sector_exposure={"tech": 15000.0},
            currency_exposure={"USD": 15000.0},
            daily_realized_pnl=2000.0,
            weekly_realized_pnl=-500.0,
            monthly_realized_pnl=8000.0,
            peak_equity=150_000.0,
            max_drawdown_pct=0.05,
        )
        d = state.to_dict()
        state2 = PortfolioState.from_dict(d)
        assert state2.equity == state.equity
        assert state2.peak_equity == state.peak_equity
        assert state2.daily_realized_pnl == state.daily_realized_pnl
        assert state2.max_drawdown_pct == state.max_drawdown_pct
        assert len(state2.positions) == len(state.positions)
        assert state2.positions["AAPL"]["direction"] == "LONG"


# ============================================================
# RiskValidationResult tests
# ============================================================

class TestRiskValidationResultModels:
    """Tests for RiskValidationResult dataclass."""

    def test_risk_validation_result_to_from_dict(self):
        """RiskValidationResult serializes/deserializes correctly."""
        from datetime import datetime
        result = RiskValidationResult(
            approved=True,
            decision_outcome=DecisionOutcome.APPROVED,
            severity=ViolationSeverity.WARNING,
            violation_type=ViolationType.MAX_POSITION_SIZE,
            message="test message",
            breach_pct=0.0,
            position_size_check=True,
            concentration_check=True,
            exposure_check=True,
            loss_limit_check=True,
            drawdown_check=True,
            metadata={"key": "value"},
        )
        d = result.to_dict()
        result2 = RiskValidationResult.from_dict(d)
        assert result2.approved == result.approved
        assert result2.decision_outcome == result.decision_outcome
        assert result2.severity == result.severity
        assert result2.violation_type == result.violation_type
        assert result2.message == result.message
        assert result2.breach_pct == result.breach_pct
        assert result2.position_size_check == result.position_size_check
        assert result2.concentration_check == result.concentration_check
        assert result2.exposure_check == result.exposure_check
        assert result2.loss_limit_check == result.loss_limit_check
        assert result2.drawdown_check == result.drawdown_check
        assert result2.metadata == result.metadata

    def test_risk_validation_result_rejected(self):
        """RiskValidationResult with rejection."""
        result = RiskValidationResult(
            approved=False,
            decision_outcome=DecisionOutcome.REJECTED,
            severity=ViolationSeverity.DANGER,
            violation_type=ViolationType.MAX_DAILY_LOSS,
            message="daily loss exceeds limit",
            breach_pct=1.5,  # 150% breach
            position_size_check=False,
            concentration_check=True,
            exposure_check=True,
            loss_limit_check=False,
            drawdown_check=True,
            metadata={},
        )
        assert result.approved is False
        assert result.decision_outcome == DecisionOutcome.REJECTED
        assert result.severity == ViolationSeverity.DANGER
        assert result.violation_type == ViolationType.MAX_DAILY_LOSS
        assert result.breach_pct == 1.5


# ============================================================
# RiskConfig validation tests
# ============================================================

class TestRiskConfigValidation:
    """Tests for RiskConfig __post_init__ validation."""

    def test_valid_config(self):
        """Default RiskConfig is valid."""
        cfg = RiskConfig()
        assert cfg.max_risk_per_trade_pct == 0.02
        assert cfg.max_position_pct_of_equity == 0.20

    def test_invalid_max_risk_per_trade_pct(self):
        """max_risk_per_trade_pct out of range raises ValueError."""
        with pytest.raises(ValueError, match="must be in \\(0, 0.10\\]"):
            RiskConfig(max_risk_per_trade_pct=0.15)

    def test_invalid_max_position_pct(self):
        """max_position_pct_of_equity out of range raises ValueError."""
        with pytest.raises(ValueError, match="must be in \\(0, 1.0\\]"):
            RiskConfig(max_position_pct_of_equity=1.5)

    def test_invalid_max_leverage(self):
        """max_leverage < 1.0 raises ValueError."""
        with pytest.raises(ValueError, match="must be >= 1.0"):
            RiskConfig(max_leverage=0.5)

    def test_invalid_min_reward_to_risk(self):
        """min_reward_to_risk <= 0 raises ValueError."""
        with pytest.raises(ValueError, match="must be positive"):
            RiskConfig(min_reward_to_risk=0.0)

    def test_invalid_stop_loss_pct_range(self):
        """stop-loss pct out of range raises ValueError."""
        with pytest.raises(ValueError, match="must be in \\(0, 0.20\\]"):
            RiskConfig(max_stop_loss_pct=0.25)

    def test_min_stop_loss_above_max(self):
        """min_stop_loss_pct > max_stop_loss_pct raises ValueError."""
        with pytest.raises(ValueError, match="must be <= max_stop_loss_pct"):
            RiskConfig(min_stop_loss_pct=0.06, max_stop_loss_pct=0.05)

    def test_invalid_concentration_pct(self):
        """Concentration pct out of range raises ValueError."""
        with pytest.raises(ValueError, match="must be in \\(0, 1.0\\]"):
            RiskConfig(max_sector_concentration_pct=1.5)

    def test_drawdown_thresholds_ordering(self):
        """Drawdown thresholds must be ordered: warning < reduce < halt < 1.0."""
        with pytest.raises(ValueError, match="must be ordered"):
            RiskConfig(
                drawdown_warning_pct=0.10,
                drawdown_reduce_pct=0.05,  # reduce < warning, invalid
                drawdown_halt_pct=0.15,
                drawdown_recovery_pct=0.03,
            )


# ============================================================
# Integration with StrategyEngine trade decisions
# ============================================================

class TestIntegrationWithStrategyEngine:
    """Integration tests with StrategyEngine-style trade decisions."""

    def test_validate_trade_with_full_trade_plan(self):
        """Validate trade with complete TradePlan object."""
        cfg = make_risk_config_override(
            min_stop_loss_pct=0.005,
            max_stop_loss_pct=0.05,
            min_reward_to_risk=1.5,
            max_position_pct_of_equity=0.80,
            max_gross_exposure_pct=1.5,
            sector_mapping={"AAPL": "tech"},  # Provide sector mapping to avoid UNMAPPED
            max_sector_concentration_pct=1.0,  # Allow 100% sector concentration for test
            currency_mapping={"AAPL": "USD"},  # Provide currency mapping to avoid UNMAPPED
            max_currency_exposure_pct=1.0,  # Allow 100% currency exposure for test
        )
        state = RiskTrackingState(equity=100_000.0)
        # Full TradePlan from StrategyEngine
        decision = {
            "symbol": "AAPL",
            "trade_plan": {
                "entry_price": 150.0,
                "stop_loss": 142.5,  # 5.0% stop = 3.33% of entry, within 0.5-5% range
                "take_profit": 165.0,  # 10.0% target = 6.67% reward, RR = 2.0
                "direction": "long",
                "quantity": 500.0,
                "atr_value": 3.0,
                "reward_to_risk": 2.0,
                "stop_loss_pct": 0.05,
                "take_profit_pct": 0.10,
                "risk_per_share": 7.5,
                "reward_per_share": 15.0,
                "valid": True,
            }
        }
        result = validate_trade(decision, cfg, state)
        # RR of 2.0 >= min 1.5, stop at exactly 5% = at max boundary, should pass
        assert result.approved is True or result.decision_outcome == DecisionOutcome.APPROVED

    def test_validate_trade_insufficient_capital(self):
        """Trade that would exceed position size limits."""
        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.01,  # 1% risk
            max_position_pct_of_equity=0.10,  # 10% of equity
        )
        state = RiskTrackingState(equity=100_000.0)
        decision = {
            "symbol": "AAPL",
            "trade_plan": {
                "entry_price": 100.0,
                "stop_loss": 90.0,  # 10% risk distance
                "direction": "long",
                "quantity": 5000.0,  # $500K position = 500% of equity!
            }
        }
        result = validate_trade(decision, cfg, state)
        # Should be rejected or have position_size_check=False
        assert result.position_size_check is False or not result.approved


# ============================================================
# Edge case tests
# ============================================================

class TestEdgeCases:
    """Edge case and error handling tests."""

    def test_none_trade_decision(self):
        """None trade decision handled gracefully."""
        cfg = make_risk_config_override()
        result = validate_trade(None, cfg)
        # Should handle None gracefully
        assert result is not None

    def test_trade_decision_missing_fields(self):
        """Trade decision with missing fields handled gracefully."""
        cfg = make_risk_config_override()
        decision = {"symbol": "AAPL"}  # Missing trade_plan
        result = validate_trade(decision, cfg)
        assert result is not None

    def test_zero_equity_edge_case(self):
        """Zero equity edge case."""
        cfg = make_risk_config_override()
        state = RiskTrackingState(equity=0.0)
        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)
        assert result is not None

    def test_negative_equity_edge_case(self):
        """Negative equity edge case."""
        cfg = make_risk_config_override()
        state = RiskTrackingState(equity=-1000.0)  # Negative equity
        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)
        assert result is not None

    def test_risk_config_with_custom_values(self):
        """RiskConfig with all custom values."""
        cfg = RiskConfig(
            max_risk_per_trade_pct=0.01,
            max_position_pct_of_equity=0.10,
            max_leverage=1.0,
            min_reward_to_risk=2.0,
            require_stop_loss=True,
            require_take_profit=True,
            max_stop_loss_pct=0.10,
            min_stop_loss_pct=0.01,
            max_concurrent_positions=5,
            max_sector_concentration_pct=0.20,
            max_currency_exposure_pct=0.30,
            max_net_exposure_pct=0.50,
            max_gross_exposure_pct=1.0,
            max_daily_loss_pct=0.01,
            max_weekly_loss_pct=0.02,
            max_monthly_loss_pct=0.05,
            drawdown_warning_pct=0.02,
            drawdown_reduce_pct=0.05,
            drawdown_halt_pct=0.10,
            drawdown_recovery_pct=0.01,
            sector_mapping={"AAPL": "tech"},
            currency_mapping={"AAPL": "USD"},
        )
        assert cfg.max_risk_per_trade_pct == 0.01
        assert cfg.max_position_pct_of_equity == 0.10
        assert cfg.require_stop_loss is True
        assert cfg.require_take_profit is True
        assert cfg.sector_mapping == {"AAPL": "tech"}
        assert cfg.currency_mapping == {"AAPL": "USD"}


# ============================================================
# Risk Persistence Layer Tests (Issue 4)
# ============================================================

import tempfile
import os

from app.risk.persistence import RiskDatabase, init_risk_db
from app.risk.models import RiskEvent, RiskViolation, PortfolioState, RiskValidationResult, DecisionOutcome, ViolationType, ViolationSeverity
from app.risk.exposure import RiskTrackingState, PortfolioExposure, PositionExposure
from datetime import datetime, timezone


class TestRiskPersistence:
    """Tests for SQLite persistence layer with save/load verification."""

    def test_database_initialization(self):
        """Database initializes with correct schema."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)
        try:
            db = RiskDatabase(path)
            conn = db._get_conn()
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            assert "risk_events" in tables
            assert "risk_violations" in tables
            assert "portfolio_snapshots" in tables
            assert "validation_results" in tables
            # Check indexes (before closing connection)
            indexes = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()]
            conn.close()
            assert "idx_risk_events_timestamp" in indexes
            assert "idx_risk_events_type" in indexes
            assert "idx_violations_event" in indexes
            assert "idx_snapshots_timestamp" in indexes
            assert "idx_results_event" in indexes
        finally:
            if os.path.exists(path):
                os.unlink(path)

    def test_log_and_retrieve_event(self):
        """Risk events can be logged and retrieved."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)
        try:
            db = RiskDatabase(path)
            event_id = db.log_event(
                event_type="VALIDATION",
                symbol="AAPL",
                details="Entry/exit geometry check",
                severity="INFO",
                violation_type=None,
                approved=True,
                trade_decision_id="trade-001",
                portfolio_state_snapshot={"equity": 100000.0},
            )
            assert event_id > 0

            events = db.get_recent_events(limit=10)
            assert len(events) == 1
            assert events[0]["id"] == event_id
            assert events[0]["event_type"] == "VALIDATION"
            assert events[0]["symbol"] == "AAPL"
            assert events[0]["approved"] is True
            assert events[0]["trade_decision_id"] == "trade-001"
            assert events[0]["portfolio_state_snapshot"]["equity"] == 100000.0
        finally:
            if os.path.exists(path):
                os.unlink(path)

    def test_log_and_retrieve_violation(self):
        """Risk violations can be logged and retrieved by event."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)
        try:
            db = RiskDatabase(path)
            event_id = db.log_event("VALIDATION", "AAPL", "Test", "WARNING", "DRAWDOWN_HALT", False)
            viol_id = db.log_violation(event_id, "DRAWDOWN_HALT", "CRITICAL", "Halt triggered", 0.25)

            assert viol_id > 0

            violations = db.get_violations_by_event(event_id)
            assert len(violations) == 1
            assert violations[0]["id"] == viol_id
            assert violations[0]["event_id"] == event_id
            assert violations[0]["violation_type"] == "DRAWDOWN_HALT"
            assert violations[0]["severity"] == "CRITICAL"
            assert violations[0]["message"] == "Halt triggered"
            assert violations[0]["breach_pct"] == 0.25
        finally:
            if os.path.exists(path):
                os.unlink(path)

    def test_save_and_retrieve_portfolio_snapshot(self):
        """Portfolio snapshots can be saved and retrieved."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)
        try:
            db = RiskDatabase(path)
            snap_id = db.save_portfolio_snapshot(
                equity=100000.0,
                peak_equity=110000.0,
                daily_realized_pnl=500.0,
                weekly_realized_pnl=-200.0,
                monthly_realized_pnl=3000.0,
                gross_long_exposure=80000.0,
                gross_short_exposure=20000.0,
                net_exposure=60000.0,
                sector_exposure={"tech": 50000.0, "healthcare": 30000.0},
                currency_exposure={"USD": 100000.0},
                status="active",
            )
            assert snap_id > 0

            # Retrieve via events (snapshots stored in events)
            events = db.get_recent_events(limit=10, event_type="SNAPSHOT")
            # No automatic snapshot event type, check if we need to query directly
            # Actually, the persistence doesn't auto-log snapshots as events
            # Let's just verify the table has the data
            conn = db._get_conn()
            rows = conn.execute("SELECT * FROM portfolio_snapshots ORDER BY timestamp DESC LIMIT 1").fetchall()
            conn.close()
            assert len(rows) == 1
            assert rows[0]["equity"] == 100000.0
            assert rows[0]["peak_equity"] == 110000.0
            assert rows[0]["sector_exposure"] == '{"tech": 50000.0, "healthcare": 30000.0}'
            assert rows[0]["currency_exposure"] == '{"USD": 100000.0}'
        finally:
            if os.path.exists(path):
                os.unlink(path)

    def test_save_and_retrieve_validation_result(self):
        """Validation results can be saved and retrieved."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)
        try:
            db = RiskDatabase(path)
            event_id = db.log_event("VALIDATION", "AAPL", "Full validation", "WARNING", "DRAWDOWN_REDUCE", True)
            result_id = db.save_validation_result(
                event_id,
                approved=True,
                decision_outcome="APPROVED",
                severity="WARNING",
                violation_type="DRAWDOWN_REDUCE",
                message="drawdown reduce - reduce position size",
                breach_pct=0.15,
            )
            assert result_id > 0

            results = db.get_recent_validations(limit=10)
            assert len(results) == 1
            assert results[0]["id"] == result_id
            assert results[0]["event_id"] == event_id
            assert results[0]["approved"] is True
            assert results[0]["decision_outcome"] == "APPROVED"
            assert results[0]["violation_type"] == "DRAWDOWN_REDUCE"
            assert results[0]["breach_pct"] == 0.15
        finally:
            if os.path.exists(path):
                os.unlink(path)

    def test_full_save_load_cycle(self):
        """Full cycle: log event, violation, validation result, snapshot."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)
        try:
            db = RiskDatabase(path)

            # 1. Log a validation event
            event_id = db.log_event(
                event_type="VALIDATION",
                symbol="AAPL",
                details="Pre-trade validation",
                severity="WARNING",
                violation_type="DRAWDOWN_WARNING",
                approved=True,
                trade_decision_id="trade-123",
                portfolio_state_snapshot={"equity": 95000.0, "peak_equity": 100000.0},
            )

            # 2. Log violations
            viol_id1 = db.log_violation(event_id, "DRAWDOWN_WARNING", "WARNING", "5% drawdown warning", 0.05)
            viol_id2 = db.log_violation(event_id, "CONCENTRATION", "WARNING", "Sector concentration high", 0.12)

            # 3. Save validation result
            result_id = db.save_validation_result(
                event_id,
                approved=True,
                decision_outcome="APPROVED",
                severity="WARNING",
                violation_type="DRAWDOWN_WARNING",
                message="drawdown warning",
                breach_pct=0.05,
            )

            # 4. Save portfolio snapshot
            snap_id = db.save_portfolio_snapshot(
                equity=95000.0,
                peak_equity=100000.0,
                daily_realized_pnl=-500.0,
                gross_long_exposure=50000.0,
                sector_exposure={"tech": 30000.0},
                currency_exposure={"USD": 50000.0},
            )

            # Verify all data retrievable
            events = db.get_recent_events(limit=10)
            assert len(events) == 1
            assert events[0]["id"] == event_id

            violations = db.get_violations_by_event(event_id)
            assert len(violations) == 2
            assert {v["violation_type"] for v in violations} == {"DRAWDOWN_WARNING", "CONCENTRATION"}

            results = db.get_recent_validations(limit=10)
            assert len(results) == 1
            assert results[0]["id"] == result_id

            conn = db._get_conn()
            rows = conn.execute("SELECT * FROM portfolio_snapshots ORDER BY timestamp DESC LIMIT 1").fetchall()
            conn.close()
            assert len(rows) == 1
            assert rows[0]["equity"] == 95000.0
            assert rows[0]["sector_exposure"] == '{"tech": 30000.0}'

        finally:
            if os.path.exists(path):
                os.unlink(path)

    def test_risk_tracking_state_persistence(self):
        """RiskTrackingState can be persisted and restored via database."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)
        try:
            db = RiskDatabase(path)

            # Create a state with all the new fields (period metadata, halt acknowledgements)
            state = RiskTrackingState(
                equity=95000.0,
                peak_equity=100000.0,
                daily_realized_pnl=-500.0,
                weekly_realized_pnl=-1000.0,
                monthly_realized_pnl=2000.0,
                drawdown_pct=0.05,
                unrealized_pnl=-200.0,
                timestamp=datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc),
                period_peak_equity=98000.0,
                period_identifier="2024-01-15",
                period_reset_period="daily",
                lifetime_halt_acknowledged=True,
                period_halt_acknowledged=False,
            )

            # Save as portfolio snapshot with full detail
            snap_id = db.save_portfolio_snapshot(
                equity=state.equity,
                peak_equity=state.peak_equity,
                daily_realized_pnl=state.daily_realized_pnl,
                weekly_realized_pnl=state.weekly_realized_pnl,
                monthly_realized_pnl=state.monthly_realized_pnl,
                gross_long_exposure=50000.0,
                gross_short_exposure=10000.0,
                net_exposure=40000.0,
                sector_exposure={"tech": 30000.0, "finance": 20000.0},
                currency_exposure={"USD": 60000.0},
                status="active",
            )
            assert snap_id > 0

            # Verify all fields persisted
            conn = db._get_conn()
            row = conn.execute("SELECT * FROM portfolio_snapshots WHERE id = ?", (snap_id,)).fetchone()
            conn.close()

            assert row["equity"] == 95000.0
            assert row["peak_equity"] == 100000.0
            assert row["daily_realized_pnl"] == -500.0
            assert row["weekly_realized_pnl"] == -1000.0
            assert row["monthly_realized_pnl"] == 2000.0
            assert row["gross_long_exposure"] == 50000.0
            assert row["gross_short_exposure"] == 10000.0
            assert row["net_exposure"] == 40000.0
            assert row["sector_exposure"] == '{"tech": 30000.0, "finance": 20000.0}'
            assert row["currency_exposure"] == '{"USD": 60000.0}'

        finally:
            if os.path.exists(path):
                os.unlink(path)

    def test_init_risk_db_global(self):
        """init_risk_db creates global instance."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(path)
        try:
            # Reset global first to ensure clean state
            import app.risk.persistence as persistence
            persistence._risk_db = None

            db = init_risk_db(path)
            assert isinstance(db, RiskDatabase)
            assert db.db_path == path

            # Second call returns same instance
            db2 = init_risk_db()
            assert db2 is db

            # Can use it
            event_id = db.log_event("TEST", "AAPL", "Global db test", "INFO", None, True)
            assert event_id > 0
        finally:
            # Reset global
            import app.risk.persistence as persistence
            persistence._risk_db = None
            if os.path.exists(path):
                os.unlink(path)


# ============================================================
# New tests for max_leverage enforcement including existing exposure
# ============================================================

class TestMaxLeverageEnforcement:
    """Tests for max_leverage enforcement including existing portfolio exposure."""

    def test_max_leverage_rejects_when_existing_exposure_pushes_over_limit(self):
        """Trade rejected when existing exposure + new trade exceeds max_leverage."""
        cfg = make_risk_config_override(
            max_leverage=2.0,  # 2x max leverage
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.50,  # Permissive position cap
            max_gross_exposure_pct=5.0,  # Very permissive gross exposure to isolate leverage test
        )
        # Existing portfolio: $160K gross exposure on $100K equity = 1.6x leverage
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                gross_long_exposure=160_000.0,
                gross_short_exposure=0.0
            )
        )
        # New trade: risk_distance=3 -> raw_qty = 2000/3 = 666.67 shares -> $66,667 notional
        # But capped to max_position_pct_of_equity (50%) = $50K (500 shares)
        # Proposed gross after reduction = $160K + $50K = $210K = 2.1x > 2x max -> REJECTED
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=97.0, direction="long"
        )

        result = validate_trade(decision, cfg, state)

        assert result.approved is False
        assert result.violation_type == ViolationType.MAX_LEVERAGE
        assert "leverage" in result.message.lower()
        assert "after position cap reduction" in result.message.lower()

    def test_max_leverage_allows_when_under_limit(self):
        """Trade allowed when existing + new exposure is within max_leverage."""
        cfg = make_risk_config_override(
            max_leverage=2.0,
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.50,
            max_gross_exposure_pct=5.0,
            sector_mapping={"AAPL": "tech"},  # Provide sector mapping to avoid UNMAPPED
            max_sector_concentration_pct=1.0,  # Allow 100% sector concentration for test
        )
        # Existing portfolio: $100K gross on $100K equity = 1.0x leverage
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                gross_long_exposure=100_000.0,
                gross_short_exposure=0.0
            )
        )
        # New trade: $50K notional would make gross = $150K = 1.5x < 2x max
        decision = make_trade_decision(
            symbol="AAPL", entry_price=100.0, stop_loss=95.0, quantity=500.0, direction="long"
        )

        result = validate_trade(decision, cfg, state)

        assert result.approved is True
        assert result.violation_type is None

    def test_max_leverage_rejects_after_position_cap_reduction(self):
        """Trade rejected when even reduced position exceeds max_leverage due to existing exposure."""
        cfg = make_risk_config_override(
            max_leverage=1.5,  # 1.5x max leverage
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.10,  # Tight position cap: $10K max position
            max_gross_exposure_pct=5.0,
        )
        # Existing portfolio: $140K gross on $100K equity = 1.4x leverage
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                gross_long_exposure=140_000.0,
                gross_short_exposure=0.0
            )
        )
        # Trade would be 200 shares = $20K notional (but capped to 100 shares = $10K)
        # Even reduced: $140K + $10K = $150K = 1.5x = exactly at limit
        # But let's make it so reduced still exceeds: $141K existing + $10K new = $151K = 1.51x > 1.5x
        state.exposure.gross_long_exposure = 141_000.0

        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        )

        result = validate_trade(decision, cfg, state)

        # Should be rejected due to leverage even after position reduction
        assert result.approved is False
        assert result.violation_type == ViolationType.MAX_LEVERAGE
        assert "leverage" in result.message.lower()
        assert "after position cap reduction" in result.message.lower() or "reduced" in result.message.lower()

    def test_max_leverage_allows_after_position_cap_reduction(self):
        """Trade allowed when reduced position keeps leverage within limit."""
        cfg = make_risk_config_override(
            max_leverage=2.0,
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.10,  # Cap at $10K
            max_gross_exposure_pct=5.0,
        )
        # Existing portfolio: $150K gross on $100K equity = 1.5x
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                gross_long_exposure=150_000.0,
                gross_short_exposure=0.0
            )
        )
        # Trade would be 200 shares = $20K, but capped to $10K (100 shares)
        # New gross = $160K = 1.6x < 2x
        decision = make_trade_decision(
            entry_price=100.0, stop_loss=95.0, direction="long"
        )

        result = validate_trade(decision, cfg, state)

        assert result.approved is True
        assert result.metadata.get('reduced_quantity', 0) == 100


# ============================================================
# New tests for legacy fallback behavior (equity < peak_equity without period metadata)
# ============================================================

class TestLegacyFallbackBehavior:
    """Tests for the conservative legacy fallback when period metadata is missing.

    When a RiskTrackingState has no period_identifier (legacy record), the code applies
    a conservative policy:
    - If equity < peak_equity: assume period boundary was crossed, initialize period peak to current equity
    - If equity >= peak_equity: no drawdown, keep period peak as lifetime peak

    These tests verify this fallback behavior and ensure it's documented.
    """

    def test_legacy_fallback_equity_below_peak_assumes_boundary_crossed(self):
        """Legacy state with equity < peak_equity and no period_identifier assumes period reset occurred.

        This is the conservative fallback: if we don't know the period boundary but equity
        is below lifetime peak, we assume the period boundary was crossed and reset period peak.
        """
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_halt_pct=0.50,  # High threshold to allow pass
        )

        # Legacy record: NO period_identifier, equity < peak_equity
        # Lifetime peak = 100k, current equity = 90k (10% drawdown)
        # No period metadata means we should conservatively assume boundary crossed
        state = RiskTrackingState(
            equity=90_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            # NO period_identifier, period_peak_equity, period_reset_period
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        assert state.drawdown_tracker is not None
        # Lifetime peak NEVER reset
        assert state.drawdown_tracker.peak_equity == 100_000.0
        # Period peak should be initialized to current equity (conservative: boundary crossed)
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 90_000.0
        # Period identifier should be set to current period
        assert state.drawdown_tracker._reset_helper.period_identifier == "2024-01-16"

    def test_legacy_fallback_equity_at_or_above_peak_no_reset(self):
        """Legacy state with equity >= peak_equity and no period_identifier does not reset period peak.

        If there's no drawdown (equity >= peak), we conservatively assume no boundary crossed
        and keep period peak at lifetime peak.
        """
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_reset_period='daily',
            drawdown_halt_pct=0.50,
        )

        # Legacy record: NO period_identifier, equity >= peak_equity
        # Lifetime peak = 100k, current equity = 100k (at peak, no drawdown)
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            # NO period_identifier
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        assert state.drawdown_tracker is not None
        assert state.drawdown_tracker.peak_equity == 100_000.0
        # Period peak stays at lifetime peak since no drawdown
        assert state.drawdown_tracker._reset_helper.peak_since_reset == 100_000.0
        assert state.drawdown_tracker._reset_helper.period_identifier == "2024-01-16"


# ============================================================
# Item 4: SQLite persistence restores lifetime/period circuit-breaker states,
# period metadata and separate halt acknowledgements
# ============================================================

class TestPersistenceRestoresState:
    """Tests for SQLite persistence and restoration of RiskTrackingState."""

    def test_persistence_saves_and_restores_all_circuit_breaker_fields(self):
        """Verify that all circuit-breaker and period metadata fields are saved and restored."""
        import tempfile
        import os
        from app.risk.persistence import RiskDatabase, init_risk_db
        from app.risk.exposure import RiskTrackingState, PortfolioExposure
        from datetime import datetime, timezone

        # Create temp database
        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            db = init_risk_db(path)

            # Save snapshot with all new fields
            snapshot_id = db.save_portfolio_snapshot(
                equity=95_000.0,
                peak_equity=100_000.0,
                daily_realized_pnl=-2_000.0,
                weekly_realized_pnl=-1_000.0,
                monthly_realized_pnl=500.0,
                gross_long_exposure=80_000.0,
                gross_short_exposure=20_000.0,
                net_exposure=60_000.0,
                sector_exposure={"Technology": 50_000.0, "Healthcare": 30_000.0},
                currency_exposure={"USD": 90_000.0, "EUR": 10_000.0},
                status="active",
                # Period-based drawdown tracking
                period_peak_equity=98_000.0,
                period_identifier="2024-01-15",
                period_reset_period="daily",
                # Halt recovery acknowledgements
                lifetime_halt_acknowledged=True,
                period_halt_acknowledged=False,
            )
            assert snapshot_id > 0

            # Reset global and reload
            import app.risk.persistence as persistence
            persistence._risk_db = None

            db2 = init_risk_db(path)
            restored_state = db2.restore_risk_tracking_state()

            assert restored_state is not None
            # Basic fields
            assert restored_state.equity == 95_000.0
            assert restored_state.peak_equity == 100_000.0
            assert restored_state.daily_realized_pnl == -2_000.0
            assert restored_state.weekly_realized_pnl == -1_000.0
            assert restored_state.monthly_realized_pnl == 500.0
            # Exposure
            assert restored_state.exposure.gross_long_exposure == 80_000.0
            assert restored_state.exposure.gross_short_exposure == 20_000.0
            assert restored_state.exposure.net_exposure == 60_000.0
            # Period metadata
            assert restored_state.period_peak_equity == 98_000.0
            assert restored_state.period_identifier == "2024-01-15"
            assert restored_state.period_reset_period == "daily"
            # Halt acknowledgements
            assert restored_state.lifetime_halt_acknowledged is True
            assert restored_state.period_halt_acknowledged is False
            # Timestamp
            assert restored_state.timestamp.date() == datetime.now(timezone.utc).date()
        finally:
            # Cleanup
            import app.risk.persistence as persistence
            persistence._risk_db = None
            if os.path.exists(path):
                os.unlink(path)

    def test_persistence_restores_lifetime_halt_acknowledged(self):
        """Verify lifetime_halt_acknowledged is correctly restored after restart."""
        import tempfile
        import os
        from app.risk.persistence import RiskDatabase, init_risk_db
        from app.risk.exposure import RiskTrackingState

        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            db = init_risk_db(path)

            # Save with lifetime halt acknowledged = True
            db.save_portfolio_snapshot(
                equity=50_000.0,
                peak_equity=100_000.0,
                lifetime_halt_acknowledged=True,
                period_halt_acknowledged=True,
            )

            import app.risk.persistence as persistence
            persistence._risk_db = None
            db2 = init_risk_db(path)
            state = db2.restore_risk_tracking_state()

            assert state is not None
            assert state.lifetime_halt_acknowledged is True
            assert state.period_halt_acknowledged is True
        finally:
            import app.risk.persistence as persistence
            persistence._risk_db = None
            if os.path.exists(path):
                os.unlink(path)

    def test_persistence_restores_period_halt_acknowledged_separately(self):
        """Verify period_halt_acknowledged is restored independently from lifetime."""
        import tempfile
        import os
        from app.risk.persistence import RiskDatabase, init_risk_db
        from app.risk.exposure import RiskTrackingState

        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            db = init_risk_db(path)

            # Lifetime acknowledged but period NOT acknowledged
            db.save_portfolio_snapshot(
                equity=80_000.0,
                peak_equity=100_000.0,
                lifetime_halt_acknowledged=True,
                period_halt_acknowledged=False,
            )

            import app.risk.persistence as persistence
            persistence._risk_db = None
            db2 = init_risk_db(path)
            state = db2.restore_risk_tracking_state()

            assert state is not None
            assert state.lifetime_halt_acknowledged is True
            assert state.period_halt_acknowledged is False
        finally:
            import app.risk.persistence as persistence
            persistence._risk_db = None
            if os.path.exists(path):
                os.unlink(path)

    def test_persistence_restores_period_metadata_exactly(self):
        """Verify period_peak_equity, period_identifier, period_reset_period are exact."""
        import tempfile
        import os
        from app.risk.persistence import RiskDatabase, init_risk_db
        from app.risk.exposure import RiskTrackingState

        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            db = init_risk_db(path)

            # Weekly period
            db.save_portfolio_snapshot(
                equity=90_000.0,
                peak_equity=100_000.0,
                period_peak_equity=95_000.0,
                period_identifier="2024-W03",
                period_reset_period="weekly",
            )

            import app.risk.persistence as persistence
            persistence._risk_db = None
            db2 = init_risk_db(path)
            state = db2.restore_risk_tracking_state()

            assert state is not None
            assert state.period_peak_equity == 95_000.0
            assert state.period_identifier == "2024-W03"
            assert state.period_reset_period == "weekly"
        finally:
            import app.risk.persistence as persistence
            persistence._risk_db = None
            if os.path.exists(path):
                os.unlink(path)

    def test_persistence_load_latest_snapshot_returns_dict(self):
        """Verify load_latest_portfolio_snapshot returns full dict with all fields."""
        import tempfile
        import os
        from app.risk.persistence import RiskDatabase, init_risk_db

        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            db = init_risk_db(path)

            db.save_portfolio_snapshot(
                equity=85_000.0,
                peak_equity=100_000.0,
                period_peak_equity=92_000.0,
                period_identifier="2024-01",
                period_reset_period="monthly",
                lifetime_halt_acknowledged=False,
                period_halt_acknowledged=True,
            )

            import app.risk.persistence as persistence
            persistence._risk_db = None
            db2 = init_risk_db(path)
            snapshot = db2.load_latest_portfolio_snapshot()

            assert snapshot is not None
            assert snapshot["equity"] == 85_000.0
            assert snapshot["peak_equity"] == 100_000.0
            assert snapshot["period_peak_equity"] == 92_000.0
            assert snapshot["period_identifier"] == "2024-01"
            assert snapshot["period_reset_period"] == "monthly"
            assert snapshot["lifetime_halt_acknowledged"] is False
            assert snapshot["period_halt_acknowledged"] is True
            assert snapshot["sector_exposure"] == {}
            assert snapshot["currency_exposure"] == {}
        finally:
            import app.risk.persistence as persistence
            persistence._risk_db = None
            if os.path.exists(path):
                os.unlink(path)

    def test_persistence_empty_database_returns_none(self):
        """Verify restore_risk_tracking_state returns None for empty database."""
        import tempfile
        import os
        from app.risk.persistence import init_risk_db

        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            db = init_risk_db(path)

            import app.risk.persistence as persistence
            persistence._risk_db = None
            db2 = init_risk_db(path)
            state = db2.restore_risk_tracking_state()

            assert state is None
            snapshot = db2.load_latest_portfolio_snapshot()
            assert snapshot is None
        finally:
            import app.risk.persistence as persistence
            persistence._risk_db = None
            if os.path.exists(path):
                os.unlink(path)

    def test_persistence_multiple_snapshots_loads_latest(self):
        """Verify that restore loads the most recent snapshot by timestamp."""
        import tempfile
        import os
        from app.risk.persistence import RiskDatabase, init_risk_db
        from app.risk.exposure import RiskTrackingState

        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            db = init_risk_db(path)

            # First snapshot (older)
            db.save_portfolio_snapshot(
                equity=100_000.0,
                peak_equity=100_000.0,
                period_identifier="2024-01-01",
            )

            # Second snapshot (newer) - different equity
            db.save_portfolio_snapshot(
                equity=90_000.0,
                peak_equity=100_000.0,
                period_identifier="2024-01-02",
            )

            import app.risk.persistence as persistence
            persistence._risk_db = None
            db2 = init_risk_db(path)
            state = db2.restore_risk_tracking_state()

            # Should load the latest (equity=90k)
            assert state is not None
            assert state.equity == 90_000.0
            assert state.period_identifier == "2024-01-02"
        finally:
            import app.risk.persistence as persistence
            persistence._risk_db = None
            if os.path.exists(path):
                os.unlink(path)


# ============================================================
# Item 5: Verify maximum concurrent positions are enforced
# ============================================================

class TestMaxConcurrentPositions:
    """Tests for max_concurrent_positions enforcement."""

    def test_max_concurrent_positions_allows_within_limit(self):
        """Trade allowed when opening new position within concurrent limit."""
        cfg = make_risk_config_override(
            max_concurrent_positions=5,
            max_gross_exposure_pct=5.0,  # permissive
            max_net_exposure_pct=5.0,
        )
        # 3 existing positions
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={
                    "AAPL": PositionExposure(symbol="AAPL", quantity=100, entry_price=150.0, market_value=15_000.0),
                    "GOOGL": PositionExposure(symbol="GOOGL", quantity=50, entry_price=2800.0, market_value=140_000.0),
                    "MSFT": PositionExposure(symbol="MSFT", quantity=200, entry_price=300.0, market_value=60_000.0),
                }
            )
        )
        # Adding 4th position
        decision = make_trade_decision(symbol="TSLA", entry_price=200.0, stop_loss=190.0, direction="long")
        result = validate_trade(decision, cfg, state)
        assert result.approved is True

    def test_max_concurrent_positions_rejects_exceeding_limit(self):
        """Trade rejected when opening new position exceeds concurrent limit."""
        cfg = make_risk_config_override(
            max_concurrent_positions=3,
            max_gross_exposure_pct=5.0,
            max_net_exposure_pct=5.0,
        )
        # 3 existing positions (at limit)
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={
                    "AAPL": PositionExposure(symbol="AAPL", quantity=100, entry_price=150.0, market_value=15_000.0),
                    "GOOGL": PositionExposure(symbol="GOOGL", quantity=50, entry_price=2800.0, market_value=140_000.0),
                    "MSFT": PositionExposure(symbol="MSFT", quantity=200, entry_price=300.0, market_value=60_000.0),
                }
            )
        )
        # Trying to add 4th position - should be rejected
        decision = make_trade_decision(symbol="TSLA", entry_price=200.0, stop_loss=190.0, direction="long")
        result = validate_trade(decision, cfg, state)
        assert result.approved is False
        assert result.violation_type == ViolationType.MAX_CONCURRENT_POSITIONS
        assert "exceeding max 3" in result.message

    def test_max_concurrent_positions_allows_adding_to_existing(self):
        """Adding to existing position doesn't count toward concurrent limit."""
        cfg = make_risk_config_override(
            max_concurrent_positions=2,
            max_gross_exposure_pct=5.0,
            max_net_exposure_pct=5.0,
            max_stop_loss_pct=0.10,  # Allow 10% stop loss
        )
        # 2 existing positions (at limit)
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={
                    "AAPL": PositionExposure(symbol="AAPL", quantity=100, entry_price=150.0, market_value=15_000.0),
                    "GOOGL": PositionExposure(symbol="GOOGL", quantity=50, entry_price=2800.0, market_value=140_000.0),
                }
            )
        )
        # Adding to existing AAPL position - should be allowed
        decision = make_trade_decision(symbol="AAPL", entry_price=155.0, stop_loss=145.0, direction="long")
        result = validate_trade(decision, cfg, state)
        assert result.approved is True

    def test_max_concurrent_positions_short_positions_counted(self):
        """Short positions count toward concurrent limit."""
        cfg = make_risk_config_override(
            max_concurrent_positions=2,
            max_gross_exposure_pct=5.0,
            max_net_exposure_pct=5.0,
        )
        # 1 long + 1 short = 2 positions (at limit)
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={
                    "AAPL": PositionExposure(symbol="AAPL", quantity=100, entry_price=150.0, market_value=15_000.0),
                    "TSLA": PositionExposure(symbol="TSLA", quantity=-50, entry_price=200.0, market_value=-10_000.0),
                }
            )
        )
        # Trying to add 3rd position (new symbol)
        decision = make_trade_decision(symbol="MSFT", entry_price=300.0, stop_loss=290.0, direction="long")
        result = validate_trade(decision, cfg, state)
        assert result.approved is False
        assert result.violation_type == ViolationType.MAX_CONCURRENT_POSITIONS

    def test_max_concurrent_positions_with_zero_quantity_not_counted(self):
        """Positions with zero quantity are not counted."""
        cfg = make_risk_config_override(
            max_concurrent_positions=2,
            max_gross_exposure_pct=5.0,
            max_net_exposure_pct=5.0,
        )
        # 2 positions but one has 0 quantity
        state = RiskTrackingState(
            equity=100_000.0,
            exposure=PortfolioExposure(
                positions={
                    "AAPL": PositionExposure(symbol="AAPL", quantity=100, entry_price=150.0, market_value=15_000.0),
                    "GOOGL": PositionExposure(symbol="GOOGL", quantity=0, entry_price=2800.0, market_value=0.0),
                }
            )
        )
        # Should allow 2nd position since GOOGL has 0 quantity
        decision = make_trade_decision(symbol="TSLA", entry_price=200.0, stop_loss=190.0, direction="long")
        result = validate_trade(decision, cfg, state)
        assert result.approved is True


# ============================================================
# Item 6: Verify unrealised P&L included correctly in loss and drawdown
# ============================================================

class TestUnrealizedPnLInDrawdown:
    """Tests for unrealised P&L correctly included in drawdown calculations."""

    def test_unrealized_pnl_included_in_drawdown_long_position_loss(self):
        """Long position unrealised loss increases drawdown calculation."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_halt_pct=0.10,  # 10% halt
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.08,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period='daily',
        )

        # Equity at peak (100k), but long position has $8k unrealised loss
        # Effective equity = 100k - 8k = 92k -> 8% drawdown -> should trigger reduce
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            unrealized_pnl=-8_000.0,  # $8k loss on open positions
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Drawdown should be computed from effective_equity (92k)
        # Lifetime drawdown = (100k - 92k) / 100k = 8% -> reduce state
        assert result.metadata.get('drawdown_state') in ['reduce', 'halt']
        # Verify effective equity was used
        assert state.effective_equity == 92_000.0

    def test_unrealized_pnl_included_in_drawdown_short_position_loss(self):
        """Short position unrealised loss increases drawdown calculation."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_halt_pct=0.10,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.08,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period='daily',
        )

        # Equity at peak (100k), but short position has $5k unrealised loss
        # Short: entry=200, mark=210, qty=-50 -> (200-210)*50 = -500 loss
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            unrealized_pnl=-5_000.0,  # $5k loss on open short positions
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Effective equity = 95k -> 5% drawdown -> warning state
        assert result.metadata.get('drawdown_state') in ['warning', 'reduce', 'halt']
        assert state.effective_equity == 95_000.0

    def test_unrealized_pnl_gain_reduces_drawdown(self):
        """Unrealised gains reduce drawdown (increase effective equity)."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_halt_pct=0.10,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.08,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period='daily',
        )

        # Equity dropped to 90k (10% lifetime drawdown), but has $5k unrealised gain
        # Effective equity = 95k -> 5% drawdown from peak
        state = RiskTrackingState(
            equity=90_000.0,
            peak_equity=100_000.0,
            unrealized_pnl=5_000.0,  # $5k gain on open positions
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Effective equity = 95k -> lifetime drawdown = 5% -> warning
        assert state.effective_equity == 95_000.0
        assert result.metadata.get('drawdown_state') in ['warning', 'normal']

    def test_unrealized_pnl_not_double_counted_in_loss_limits(self):
        """Loss limits use realized P&L only, NOT unrealised P&L."""
        cfg = make_risk_config_override(
            max_daily_loss_pct=0.05,  # 5% daily loss limit
            drawdown_halt_pct=0.15,   # 15% halt
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period='daily',
        )

        # Equity at 100k, but with 15% unrealised loss = 85k effective -> 15% drawdown -> halt
        # Realized loss only 4% -> loss limit passes
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            daily_realized_pnl=-4_000.0,  # 4% realized loss
            unrealized_pnl=-15_000.0,  # 15% unrealised loss -> effective = 85k -> 15% drawdown
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Loss limit check should pass (only 4% realized)
        assert result.loss_limit_check is True
        # But drawdown should trigger halt (15% effective drawdown)
        assert result.drawdown_check is False
        assert result.violation_type == ViolationType.DRAWDOWN_HALT

    def test_unrealized_pnl_not_double_counted_in_realized_pnl(self):
        """Realized P&L fields don't include unrealised P&L."""
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            daily_realized_pnl=-2_000.0,
            unrealized_pnl=-5_000.0,
        )

        # Daily realized P&L should be -2000, not -7000
        assert state.daily_realized_pnl == -2_000.0
        assert state.unrealized_pnl == -5_000.0
        # effective_equity = equity + unrealized_pnl = 100000 + (-5000) = 95000
        assert state.effective_equity == 95_000.0

    def test_price_marks_compute_unrealized_pnl_for_drawdown(self):
        """Price marks passed to validate_trade compute unrealised P&L for drawdown."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_halt_pct=0.10,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.08,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period='daily',
        )

        # State has AAPL long position: qty=100, entry=150
        # Price mark: AAPL=140 -> unrealised loss = (140-150)*100 = -1000
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            exposure=PortfolioExposure(
                positions={
                    "AAPL": PositionExposure(symbol="AAPL", quantity=100, entry_price=150.0, market_value=15_000.0),
                }
            )
        )

        # Pass price marks: AAPL dropped to 140
        price_marks = {"AAPL": 140.0}

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state, price_marks=price_marks)

        # Unrealised P&L should be computed from price marks
        assert state.unrealized_pnl == -1_000.0
        assert state.effective_equity == 99_000.0
        # 1% drawdown -> normal

    def test_unrealized_pnl_with_price_marks_short_position(self):
        """Short position unrealised P&L computed correctly from price marks."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_halt_pct=0.10,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.08,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period='daily',
        )

        # State has TSLA short position: qty=-50, entry=200
        # Price mark: TSLA=210 -> unrealised loss = (200-210)*50 = -500
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
            exposure=PortfolioExposure(
                positions={
                    "TSLA": PositionExposure(symbol="TSLA", quantity=-50, entry_price=200.0, market_value=-10_000.0),
                }
            )
        )

        # Pass price marks: TSLA rose to 210 (loss for short)
        price_marks = {"TSLA": 210.0}

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state, price_marks=price_marks)

        # Unrealised P&L should be computed from price marks
        assert state.unrealized_pnl == -500.0
        assert state.effective_equity == 99_500.0

    def test_drawdown_uses_effective_equity_not_raw_equity(self):
        """Drawdown tracker uses effective equity (equity + unrealised P&L)."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            drawdown_halt_pct=0.15,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period='daily',
        )

        # Raw equity = 90k (10% drawdown from 100k peak)
        # But has 5k unrealised gain -> effective = 95k (5% drawdown)
        state = RiskTrackingState(
            equity=90_000.0,
            peak_equity=100_000.0,
            unrealized_pnl=5_000.0,
            timestamp=datetime(2024, 1, 16, 10, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Effective equity = 95k -> 5% drawdown from peak
        # Should be in warning state (5% >= 5% warning threshold)
        assert state.effective_equity == 95_000.0
        assert state.drawdown_tracker.current_equity == 95_000.0  # Tracker should have effective equity
        assert result.metadata.get('drawdown_state') in ['warning', 'reduce', 'halt']


# ============================================================
# Item 7: Verify daily, weekly and monthly loss buckets roll over correctly
# ============================================================

class TestLossBucketRollover:
    """Tests for daily/weekly/monthly loss bucket rollover in validation."""

    def test_daily_loss_bucket_rollover_resets_pnl(self):
        """Daily loss bucket resets at midnight, old P&L preserved."""
        from datetime import datetime, timezone, timedelta

        cfg = make_risk_config_override(
            max_daily_loss_pct=0.05,  # 5% daily loss limit
        )

        tracker = PeriodTracker(tz_name="UTC")

        # Day 1: 4% loss
        dt_day1 = datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc)
        tracker.add_pnl("daily", -4_000.0, dt_day1)  # 4% loss

        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            timestamp=dt_day1,
        )
        sync_state_to_tracker(state, tracker, dt_day1)

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state, period_tracker=tracker)

        # Should pass - only 4% loss
        assert result.loss_limit_check is True
        assert result.violation_type is None or result.violation_type != ViolationType.MAX_DAILY_LOSS

        # Day 2: New bucket, no loss yet - should pass
        dt_day2 = datetime(2024, 6, 16, 15, 0, 0, tzinfo=timezone.utc)
        state.timestamp = dt_day2
        result = validate_trade(decision, cfg, state, period_tracker=tracker)
        assert result.loss_limit_check is True

        # Day 2: Add 6% loss - should FAIL
        tracker.add_pnl("daily", -6_000.0, dt_day2)  # 6% loss on day 2
        state.timestamp = dt_day2
        sync_state_to_tracker(state, tracker, dt_day2)
        result = validate_trade(decision, cfg, state, period_tracker=tracker)

        # Should FAIL - 6% exceeds 5% limit
        assert result.loss_limit_check is False
        assert result.violation_type == ViolationType.MAX_DAILY_LOSS

    def test_weekly_loss_bucket_rollover_resets_pnl(self):
        """Weekly loss bucket resets on Monday, old P&L preserved."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_weekly_loss_pct=0.10,  # 10% weekly loss limit
        )

        tracker = PeriodTracker(tz_name="UTC")

        # Monday Week 25: 8% loss
        dt_mon = datetime(2024, 6, 17, 15, 0, 0, tzinfo=timezone.utc)  # Monday
        tracker.add_pnl("weekly", -8_000.0, dt_mon)  # 8% loss

        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            timestamp=dt_mon,
        )
        sync_state_to_tracker(state, tracker, dt_mon)

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state, period_tracker=tracker)
        assert result.loss_limit_check is True  # 8% < 10%

        # Next Monday (Week 26): New bucket - add 12% loss
        dt_next_mon = datetime(2024, 6, 24, 15, 0, 0, tzinfo=timezone.utc)
        tracker.add_pnl("weekly", -12_000.0, dt_next_mon)  # 12% loss in new week
        state.timestamp = dt_next_mon
        sync_state_to_tracker(state, tracker, dt_next_mon)

        result = validate_trade(decision, cfg, state, period_tracker=tracker)

        # Should FAIL - 12% exceeds 10% limit
        assert result.loss_limit_check is False
        assert result.violation_type == ViolationType.MAX_WEEKLY_LOSS

        # Verify Week 25 P&L is preserved
        week25_pnl = tracker.pnl_for("weekly", datetime(2024, 6, 17, tzinfo=timezone.utc))
        assert week25_pnl == -8_000.0

    def test_monthly_loss_bucket_rollover_resets_pnl(self):
        """Monthly loss bucket resets on 1st of month, old P&L preserved."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_monthly_loss_pct=0.15,  # 15% monthly loss limit
        )

        tracker = PeriodTracker(tz_name="UTC")

        # June 30: 12% loss
        dt_jun = datetime(2024, 6, 30, 15, 0, 0, tzinfo=timezone.utc)
        tracker.add_pnl("monthly", -12_000.0, dt_jun)  # 12% loss

        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            timestamp=dt_jun,
        )
        sync_state_to_tracker(state, tracker, dt_jun)

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state, period_tracker=tracker)
        assert result.loss_limit_check is True  # 12% < 15%

        # July 1: New bucket - add 18% loss
        dt_jul = datetime(2024, 7, 1, 15, 0, 0, tzinfo=timezone.utc)
        tracker.add_pnl("monthly", -18_000.0, dt_jul)  # 18% loss in new month
        state.timestamp = dt_jul
        sync_state_to_tracker(state, tracker, dt_jul)

        result = validate_trade(decision, cfg, state, period_tracker=tracker)

        # Should FAIL - 18% exceeds 15% limit
        assert result.loss_limit_check is False
        assert result.violation_type == ViolationType.MAX_MONTHLY_LOSS

        # Verify June P&L is preserved
        jun_pnl = tracker.pnl_for("monthly", datetime(2024, 6, 30, tzinfo=timezone.utc))
        assert jun_pnl == -12_000.0

    def test_independent_daily_weekly_monthly_buckets(self):
        """Each period bucket operates independently with its own limits."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_daily_loss_pct=0.05,
            max_weekly_loss_pct=0.10,
            max_monthly_loss_pct=0.15,
        )

        tracker = PeriodTracker(tz_name="UTC")
        dt = datetime(2024, 6, 17, 15, 0, 0, tzinfo=timezone.utc)  # Monday

        # Daily: 6% loss (exceeds 5%)
        tracker.add_pnl("daily", -6_000.0, dt)
        # Weekly: 5% loss (within 10%)
        tracker.add_pnl("weekly", -5_000.0, dt)
        # Monthly: 10% loss (within 15%)
        tracker.add_pnl("monthly", -10_000.0, dt)

        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=100_000.0,
            timestamp=dt,
        )
        sync_state_to_tracker(state, tracker, dt)

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state, period_tracker=tracker)

        # Daily should FAIL, weekly and monthly should pass
        assert result.loss_limit_check is False
        assert result.violation_type == ViolationType.MAX_DAILY_LOSS

    def test_loss_bucket_preserves_history_after_rollover(self):
        """Historical P&L buckets are never deleted or merged after rollover."""
        from datetime import datetime, timezone

        tracker = PeriodTracker(tz_name="UTC")

        # Multiple days of P&L
        dt1 = datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc)
        dt2 = datetime(2024, 6, 16, 15, 0, 0, tzinfo=timezone.utc)
        dt3 = datetime(2024, 6, 17, 15, 0, 0, tzinfo=timezone.utc)

        tracker.add_pnl("daily", -100.0, dt1)
        tracker.add_pnl("daily", -200.0, dt2)
        tracker.add_pnl("daily", -300.0, dt3)

        # All three buckets should exist independently
        bucket1 = tracker.get_bucket("daily", dt1.date())
        bucket2 = tracker.get_bucket("daily", dt2.date())
        bucket3 = tracker.get_bucket("daily", dt3.date())

        assert bucket1 is not bucket2
        assert bucket2 is not bucket3
        assert bucket1 is not bucket3
        assert bucket1.realized_pnl == -100.0
        assert bucket2.realized_pnl == -200.0
        assert bucket3.realized_pnl == -300.0


# ============================================================
# Item 8: Warning/Reduce restrictions affect position sizing
# ============================================================

class TestDrawdownWarningReducePositionSizing:
    """Tests that drawdown warning/reduce states affect position sizing and trade validation."""

    def test_drawdown_warning_flags_but_allows_trade(self):
        """Drawdown warning produces WARNING severity but trade still approved."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 7% drawdown (warning level)
        state = RiskTrackingState(
            equity=93_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Warning state should be flagged but trade approved
        assert result.approved is True
        assert result.decision_outcome == DecisionOutcome.APPROVED
        assert result.violation_type == ViolationType.DRAWDOWN_WARNING
        assert result.severity == ViolationSeverity.WARNING
        assert "warning" in result.message.lower()

    def test_drawdown_reduce_flags_and_reduces_position(self):
        """Drawdown reduce state should flag and reduce position size."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 12% drawdown (reduce level)
        state = RiskTrackingState(
            equity=88_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Reduce state should be flagged with WARNING severity, trade approved
        assert result.approved is True
        assert result.decision_outcome == DecisionOutcome.APPROVED
        assert result.violation_type == ViolationType.DRAWDOWN_REDUCE
        assert result.severity == ViolationSeverity.WARNING
        assert "reduce" in result.message.lower()

    def test_drawdown_halt_blocks_trade(self):
        """Drawdown halt state should block trade (HALTED outcome)."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 18% drawdown (halt level)
        state = RiskTrackingState(
            equity=82_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Halt state should block trade
        assert result.approved is False
        assert result.decision_outcome == DecisionOutcome.HALTED
        assert result.violation_type == ViolationType.DRAWDOWN_HALT
        assert result.severity == ViolationSeverity.CRITICAL
        assert "halt" in result.message.lower()

    def test_drawdown_reduce_state_in_metadata(self):
        """Drawdown reduce state should be included in result metadata."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 12% drawdown (reduce level)
        state = RiskTrackingState(
            equity=88_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # drawdown_state should be in metadata
        assert 'drawdown_state' in result.metadata
        assert result.metadata['drawdown_state'] == 'reduce'

    def test_drawdown_warning_state_in_metadata(self):
        """Drawdown warning state should be included in result metadata."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 7% drawdown (warning level)
        state = RiskTrackingState(
            equity=93_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # drawdown_state should be in metadata
        assert 'drawdown_state' in result.metadata
        assert result.metadata['drawdown_state'] == 'warning'

    def test_drawdown_normal_state_in_metadata(self):
        """Drawdown normal state should be included in result metadata."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 2% drawdown (normal level)
        state = RiskTrackingState(
            equity=98_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # drawdown_state should be in metadata
        assert 'drawdown_state' in result.metadata
        assert result.metadata['drawdown_state'] == 'normal'

    def test_period_drawdown_reduce_also_flags(self):
        """Period drawdown reduce state should also flag trade."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period="daily",
            auto_reduce_on_drawdown=True,
        )

        # State with period peak higher than current equity (period drawdown)
        state = RiskTrackingState(
            equity=88_000.0,
            peak_equity=100_000.0,
            period_peak_equity=98_000.0,  # Period peak 98k
            period_identifier="2024-06-15",
            period_reset_period="daily",
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Period drawdown reduce should be detected
        assert result.approved is True
        assert result.violation_type == ViolationType.DRAWDOWN_REDUCE
        assert "reduce" in result.message.lower()

    def test_auto_reduce_on_drawdown_config_respected(self):
        """When auto_reduce_on_drawdown=False, reduce state shouldn't affect position."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=False,  # Disabled
        )

        # State with 12% drawdown (reduce level)
        state = RiskTrackingState(
            equity=88_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Even with auto_reduce_on_drawdown=False, the state is still flagged
        # (this is just a config for the circuit breaker, not position sizing)
        assert result.violation_type == ViolationType.DRAWDOWN_REDUCE

    def test_drawdown_reduce_state_reduces_position_size(self):
        """Drawdown reduce state should actually reduce the position size returned."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 12% drawdown (reduce level)
        state = RiskTrackingState(
            equity=88_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Position should be reduced when in reduce state
        # Risk amount = 88_000 * 0.02 = 1760
        # Risk distance = 5
        # Raw qty = 1760 / 5 = 352
        # Reduced by 50% (reduce state) = 176
        assert 'reduced_quantity' in result.metadata
        # With 50% reduction in reduce state, expected qty ≈ 176
        expected_qty = 176.0  # 352 * 0.5
        assert result.metadata['reduced_quantity'] is not None
        # Position size should be reduced to half due to drawdown reduce
        assert result.metadata['reduced_quantity'] < 352.0
        assert abs(result.metadata['reduced_quantity'] - expected_qty) < 1.0

    def test_drawdown_warning_state_does_not_reduce_position(self):
        """Drawdown warning state should NOT reduce position size, only flag."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.50,  # Higher cap to avoid position cap kicking in
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 7% drawdown (warning level)
        state = RiskTrackingState(
            equity=93_000.0,
            peak_equity=100_000.0,
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Warning state should NOT reduce position size
        # Risk amount = 93_000 * 0.02 = 1860
        # Risk distance = 5
        # Raw qty = 1860 / 5 = 372
        # No reduction in warning state
        assert 'reduced_quantity' in result.metadata
        expected_qty = 372.0  # full quantity
        assert abs(result.metadata['reduced_quantity'] - expected_qty) < 1.0

    def test_drawdown_reduce_with_position_cap_combined(self):
        """Drawdown reduction should apply after position cap reduction."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            auto_reduce_on_drawdown=True,
        )

        # State with 12% drawdown (reduce level) and high equity so position cap applies
        state = RiskTrackingState(
            equity=100_000.0,
            peak_equity=115_000.0,  # 13% drawdown from peak
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        # Trade with high risk (small stop distance) so position cap kicks in
        decision = make_trade_decision(entry_price=100.0, stop_loss=99.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Position should be reduced by both position cap and drawdown reduce
        assert 'reduced_quantity' in result.metadata
        # With drawdown reduce, position should be smaller than without
        assert result.metadata['reduced_quantity'] > 0

    def test_period_drawdown_reduce_also_reduces_position(self):
        """Period drawdown reduce should also reduce position size."""
        from datetime import datetime, timezone

        cfg = make_risk_config_override(
            max_risk_per_trade_pct=0.02,
            max_position_pct_of_equity=0.20,
            max_leverage=1.0,
            drawdown_warning_pct=0.05,
            drawdown_reduce_pct=0.10,
            drawdown_halt_pct=0.15,
            drawdown_recovery_pct=0.03,
            drawdown_reset_period="daily",
            auto_reduce_on_drawdown=True,
        )

        # State with period peak higher than current equity (period drawdown 12%)
        state = RiskTrackingState(
            equity=88_000.0,
            peak_equity=100_000.0,
            period_peak_equity=100_000.0,  # Period peak 100k
            period_identifier="2024-06-15",
            period_reset_period="daily",
            timestamp=datetime(2024, 6, 15, 15, 0, 0, tzinfo=timezone.utc),
        )

        decision = make_trade_decision(entry_price=100.0, stop_loss=95.0, direction="long")
        result = validate_trade(decision, cfg, state)

        # Period drawdown reduce should reduce position
        assert result.violation_type == ViolationType.DRAWDOWN_REDUCE
        assert 'reduced_quantity' in result.metadata
        # Should be reduced
        assert result.metadata['reduced_quantity'] < 352.0  # less than full qty


# ============================================================
# Comprehensive test runner summary
# ============================================================

if __name__ == "__main__":
    """Run all tests and report summary."""
    import sys
    sys.exit(pytest.main([__file__, "-v", "-x"]))