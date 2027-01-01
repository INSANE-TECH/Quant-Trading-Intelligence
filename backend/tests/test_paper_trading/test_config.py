"""Day 8: Paper Trading Engine - Config Tests."""

from __future__ import annotations

import pytest
from decimal import Decimal

from app.paper_trading.config import (
    PaperTradingConfig,
    SlippageConfig,
    CommissionConfig,
    MarginConfig,
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
)


class TestOrderType:
    """Test OrderType enum."""

    def test_values(self):
        assert OrderType.MARKET.value == "MARKET"
        assert OrderType.LIMIT.value == "LIMIT"
        assert OrderType.STOP.value == "STOP"
        assert OrderType.STOP_LIMIT.value == "STOP_LIMIT"

    def test_from_string(self):
        assert OrderType("MARKET") == OrderType.MARKET
        assert OrderType("limit") == OrderType.LIMIT  # Case insensitive?

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            OrderType("INVALID")


class TestTimeInForce:
    """Test TimeInForce enum."""

    def test_values(self):
        assert TimeInForce.DAY.value == "DAY"
        assert TimeInForce.GTC.value == "GTC"
        assert TimeInForce.IOC.value == "IOC"
        assert TimeInForce.FOK.value == "FOK"


class TestOrderSide:
    """Test OrderSide enum."""

    def test_values(self):
        assert OrderSide.BUY.value == "BUY"
        assert OrderSide.SELL.value == "SELL"


class TestOrderStatus:
    """Test OrderStatus enum."""

    def test_values(self):
        assert OrderStatus.PENDING.value == "PENDING"
        assert OrderStatus.SUBMITTED.value == "SUBMITTED"
        assert OrderStatus.PARTIAL.value == "PARTIAL"
        assert OrderStatus.FILLED.value == "FILLED"
        assert OrderStatus.CANCELLED.value == "CANCELLED"
        assert OrderStatus.REJECTED.value == "REJECTED"
        assert OrderStatus.EXPIRED.value == "EXPIRED"


class TestSlippageConfig:
    """Test SlippageConfig defaults and validation."""

    def test_defaults(self):
        config = SlippageConfig()
        assert config.base_slippage_bps == 1.0
        assert config.volatility_scaling is True
        assert config.volume_impact is False
        assert config.max_slippage_bps == 50.0

    def test_custom_values(self):
        config = SlippageConfig(
            base_slippage_bps=2.0,
            volatility_scaling=False,
            volume_impact=False,
            max_slippage_bps=100.0,
        )
        assert config.base_slippage_bps == 2.0
        assert config.volatility_scaling is False
        assert config.volume_impact is False
        assert config.max_slippage_bps == 100.0


class TestCommissionConfig:
    """Test CommissionConfig defaults and validation."""

    def test_defaults(self):
        config = CommissionConfig()
        assert config.per_share == 0.005
        assert config.per_trade == 1.0
        assert config.percentage == 0.0
        assert config.minimum == 1.0

    def test_custom_values(self):
        config = CommissionConfig(
            per_share=0.01,
            per_trade=2.0,
            percentage=0.001,
            minimum=0.50,
        )
        assert config.per_share == 0.01
        assert config.per_trade == 2.0
        assert config.percentage == 0.001
        assert config.minimum == 0.50


class TestMarginConfig:
    """Test MarginConfig defaults and validation."""

    def test_defaults(self):
        config = MarginConfig()
        assert config.initial_margin_pct == 0.50
        assert config.maintenance_margin_pct == 0.25
        assert config.leverage == 1.0

    def test_custom_values(self):
        config = MarginConfig(
            initial_margin_pct=0.40,
            maintenance_margin_pct=0.20,
            leverage=2.0,
        )
        assert config.initial_margin_pct == 0.40
        assert config.maintenance_margin_pct == 0.20
        assert config.leverage == 2.0


class TestPaperTradingConfig:
    """Test PaperTradingConfig defaults and serialization."""

    def test_defaults(self):
        config = PaperTradingConfig()

        # Slippage
        assert isinstance(config.slippage, SlippageConfig)
        assert config.slippage.base_slippage_bps == 1.0

        # Commission
        assert isinstance(config.commission, CommissionConfig)
        assert config.commission.per_share == 0.005

        # Margin
        assert isinstance(config.margin, MarginConfig)
        assert config.margin.leverage == 1.0

        # Risk limits
        assert config.max_position_pct_of_equity == 0.20
        assert config.max_risk_per_trade_pct == 0.02
        assert config.max_stop_loss_pct == 0.05
        assert config.max_gross_exposure_pct == 1.50
        assert config.max_net_exposure_pct == 1.00
        assert config.max_sector_exposure_pct == 0.30
        assert config.max_single_position_pct == 0.10
        assert config.max_concurrent_positions == 20
        assert config.daily_loss_limit_pct == 0.03
        assert config.weekly_loss_limit_pct == 0.05
        assert config.monthly_loss_limit_pct == 0.10
        assert config.max_drawdown_pct == 0.15
        assert config.max_leverage == 2.0
        assert config.loss_limit_period == "daily"
        assert config.auto_reduce_on_drawdown is True

    def test_to_json(self):
        config = PaperTradingConfig()
        json_str = config.to_json()
        assert isinstance(json_str, str)
        assert "max_position_pct_of_equity" in json_str

    def test_from_json(self):
        config = PaperTradingConfig()
        json_str = config.to_json()
        restored = PaperTradingConfig.from_json(json_str)

        assert restored.max_position_pct_of_equity == config.max_position_pct_of_equity
        assert restored.max_risk_per_trade_pct == config.max_risk_per_trade_pct
        assert restored.slippage.base_slippage_bps == config.slippage.base_slippage_bps
        assert restored.commission.per_share == config.commission.per_share
        assert restored.margin.leverage == config.margin.leverage

    def test_custom_risk_limits(self):
        config = PaperTradingConfig(
            max_position_pct_of_equity=0.15,
            max_risk_per_trade_pct=0.01,
            max_concurrent_positions=10,
        )
        assert config.max_position_pct_of_equity == 0.15
        assert config.max_risk_per_trade_pct == 0.01
        assert config.max_concurrent_positions == 10


if __name__ == "__main__":
    pytest.main([__file__, "-v"])