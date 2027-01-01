"""Day 8: Paper Trading Engine - Execution Engine Tests."""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.paper_trading.execution import (
    ExecutionEngine,
    SlippageModel,
    CommissionModel,
    MarketDataProvider,
    InMemoryMarketDataProvider,
    PriceQuote,
)
from app.paper_trading.config import (
    PaperTradingConfig,
    SlippageConfig,
    CommissionConfig,
    OrderType,
    OrderSide,
    OrderStatus,
    TimeInForce,
)
from app.paper_trading.models import Order, ExecutionResult, FillResult


class MockMarketDataProvider(MarketDataProvider):
    """Mock market data provider for testing."""

    def __init__(self):
        self.prices: dict[str, PriceQuote] = {}

    def get_price(self, symbol: str) -> PriceQuote | None:
        return self.prices.get(symbol.upper())

    def set_price(self, symbol: str, quote: PriceQuote):
        self.prices[symbol.upper()] = quote

    def get_all_prices(self) -> dict[str, PriceQuote]:
        return self.prices.copy()


class TestSlippageModel:
    """Test SlippageModel calculations."""

    def test_base_slippage(self):
        config = SlippageConfig(base_slippage_bps=1.0)
        model = SlippageModel(config)

        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.05"),
            last=Decimal("150.02"),
            timestamp=datetime.now(timezone.utc),
        )

        # Buy order - pay ask + slippage
        slippage = model.calculate_slippage(
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            quote=quote,
            volatility=Decimal("0.01"),
            adv=Decimal("1000000"),
        )

        # 1 bp on 150.02 = 0.015002 per share
        expected_per_share = Decimal("150.02") * Decimal("0.0001")
        assert abs(slippage - expected_per_share) < Decimal("0.001")

    def test_sell_slippage(self):
        config = SlippageConfig(base_slippage_bps=1.0)
        model = SlippageModel(config)

        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.05"),
            last=Decimal("150.02"),
            timestamp=datetime.now(timezone.utc),
        )

        # Sell order - receive bid - slippage
        slippage = model.calculate_slippage(
            side=OrderSide.SELL,
            quantity=Decimal("100"),
            quote=quote,
            volatility=Decimal("0.01"),
            adv=Decimal("1000000"),
        )

        expected_per_share = Decimal("150.02") * Decimal("0.0001")
        assert abs(slippage - expected_per_share) < Decimal("0.001")

    def test_volatility_scaling(self):
        config = SlippageConfig(base_slippage_bps=1.0, volatility_scaling=True)
        model = SlippageModel(config)

        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.05"),
            last=Decimal("150.02"),
            timestamp=datetime.now(timezone.utc),
        )

        # High volatility should increase slippage
        slippage_low_vol = model.calculate_slippage(
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            quote=quote,
            volatility=Decimal("0.01"),  # 1%
            adv=Decimal("1000000"),
        )

        slippage_high_vol = model.calculate_slippage(
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            quote=quote,
            volatility=Decimal("0.05"),  # 5%
            adv=Decimal("1000000"),
        )

        assert slippage_high_vol > slippage_low_vol

    def test_volume_impact(self):
        config = SlippageConfig(base_slippage_bps=1.0, volume_impact=True)
        model = SlippageModel(config)

        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.05"),
            last=Decimal("150.02"),
            timestamp=datetime.now(timezone.utc),
        )

        # Large order relative to ADV should have more slippage
        slippage_small = model.calculate_slippage(
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            quote=quote,
            volatility=Decimal("0.02"),
            adv=Decimal("1000000"),
        )

        slippage_large = model.calculate_slippage(
            side=OrderSide.BUY,
            quantity=Decimal("50000"),  # 5% of ADV
            quote=quote,
            volatility=Decimal("0.02"),
            adv=Decimal("1000000"),
        )

        assert slippage_large > slippage_small

    def test_max_slippage_cap(self):
        config = SlippageConfig(base_slippage_bps=1.0, max_slippage_bps=10.0)
        model = SlippageModel(config)

        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.05"),
            last=Decimal("150.02"),
            timestamp=datetime.now(timezone.utc),
        )

        # Extreme volatility and size
        slippage = model.calculate_slippage(
            side=OrderSide.BUY,
            quantity=Decimal("500000"),  # 50% of ADV
            quote=quote,
            volatility=Decimal("1.0"),  # 100%
            adv=Decimal("1000000"),
        )

        # Should be capped at max_slippage_bps
        max_per_share = Decimal("150.02") * Decimal("0.0010")  # 10 bps
        assert slippage <= max_per_share * Decimal("1.01")  # Small tolerance


class TestCommissionModel:
    """Test CommissionModel calculations."""

    def test_per_share_commission(self):
        config = CommissionConfig(per_share=0.005, per_trade=1.0, minimum=1.0)
        model = CommissionModel(config)

        commission = model.calculate_commission(
            quantity=Decimal("100"),
            price=Decimal("150.00"),
        )

        # max(per_share * qty, per_trade, minimum) = max(0.50, 1.0, 1.0) = 1.0
        assert commission == Decimal("1.00")

    def test_per_share_dominates(self):
        config = CommissionConfig(per_share=0.02, per_trade=1.0, minimum=1.0)
        model = CommissionModel(config)

        commission = model.calculate_commission(
            quantity=Decimal("500"),
            price=Decimal("100.00"),
        )

        # 0.02 * 500 = 10.0 > 1.0
        assert commission == Decimal("10.00")

    def test_percentage_commission(self):
        config = CommissionConfig(per_share=0.0, per_trade=0.0, percentage=0.001, minimum=1.0)
        model = CommissionModel(config)

        commission = model.calculate_commission(
            quantity=Decimal("1000"),
            price=Decimal("100.00"),
        )

        # 0.1% of 100,000 = 100, but minimum is 1.0
        expected = Decimal("100000") * Decimal("0.001")
        assert commission == expected

    def test_minimum_commission(self):
        config = CommissionConfig(per_share=0.001, per_trade=0.50, minimum=1.0)
        model = CommissionModel(config)

        commission = model.calculate_commission(
            quantity=Decimal("10"),
            price=Decimal("10.00"),
        )

        # max(0.01, 0.50, 1.0) = 1.0
        assert commission == Decimal("1.00")


class TestInMemoryMarketDataProvider:
    """Test InMemoryMarketDataProvider."""

    def test_set_and_get_price(self):
        provider = InMemoryMarketDataProvider()

        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.05"),
            last=Decimal("150.02"),
            timestamp=datetime.now(timezone.utc),
        )

        provider.set_price("AAPL", quote)
        retrieved = provider.get_price("AAPL")

        assert retrieved is not None
        assert retrieved.symbol == "AAPL"
        assert retrieved.bid == Decimal("150.00")
        assert retrieved.ask == Decimal("150.05")

    def test_case_insensitive(self):
        provider = InMemoryMarketDataProvider()

        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.05"),
            last=Decimal("150.02"),
            timestamp=datetime.now(timezone.utc),
        )

        provider.set_price("aapl", quote)
        retrieved = provider.get_price("AAPL")

        assert retrieved is not None

    def test_missing_symbol(self):
        provider = InMemoryMarketDataProvider()
        retrieved = provider.get_price("NONEXISTENT")
        assert retrieved is None

    def test_get_all_prices(self):
        provider = InMemoryMarketDataProvider()

        quote1 = PriceQuote(symbol="AAPL", bid=Decimal("150"), ask=Decimal("151"), last=Decimal("150.5"), timestamp=datetime.now(timezone.utc))
        quote2 = PriceQuote(symbol="GOOGL", bid=Decimal("2500"), ask=Decimal("2505"), last=Decimal("2502"), timestamp=datetime.now(timezone.utc))

        provider.set_price("AAPL", quote1)
        provider.set_price("GOOGL", quote2)

        all_prices = provider.get_all_prices()
        assert len(all_prices) == 2
        assert "AAPL" in all_prices
        assert "GOOGL" in all_prices


class TestExecutionEngine:
    """Test ExecutionEngine fill logic."""

    def setup_method(self):
        self.config = PaperTradingConfig()
        self.market_data = MockMarketDataProvider()
        self.slippage_model = SlippageModel(self.config.slippage)
        self.commission_model = CommissionModel(self.config.commission)
        self.engine = ExecutionEngine(
            market_data=self.market_data,
            slippage_model=self.slippage_model,
            commission_model=self.commission_model,
        )

    def _set_price(self, symbol: str, bid: float, ask: float, last: float):
        quote = PriceQuote(
            symbol=symbol,
            bid=Decimal(str(bid)),
            ask=Decimal(str(ask)),
            last=Decimal(str(last)),
            timestamp=datetime.now(timezone.utc),
        )
        self.market_data.set_price(symbol, quote)

    def test_market_buy_fill(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("100"),
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        assert isinstance(result, ExecutionResult)
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        assert len(result.fills) == 1
        fill = result.fills[0]
        assert fill.symbol == "AAPL"
        assert fill.side == OrderSide.BUY
        assert fill.quantity == Decimal("100")
        # Fill price should be near ask + slippage
        assert fill.price >= Decimal("150.05")
        assert fill.commission > 0

    def test_market_sell_fill(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.SELL,
            order_type=OrderType.MARKET,
            quantity=Decimal("100"),
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        assert isinstance(result, ExecutionResult)
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        assert len(result.fills) == 1
        fill = result.fills[0]
        assert fill.side == OrderSide.SELL
        # Fill price should be near bid - slippage
        assert fill.price <= Decimal("150.00")

    def test_limit_buy_filled(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=Decimal("100"),
            limit_price=Decimal("150.10"),  # Above ask
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        assert isinstance(result, ExecutionResult)
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        assert len(result.fills) == 1
        fill = result.fills[0]
        # Should fill at limit price or better (ask)
        assert fill.price <= Decimal("150.10")

    def test_limit_buy_not_filled(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=Decimal("100"),
            limit_price=Decimal("149.90"),  # Below bid
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        # Limit order not fillable - should return ExecutionResult with success=False
        assert isinstance(result, ExecutionResult)
        assert result.success is False
        assert result.fill_result in (FillResult.REJECTED, FillResult.PENDING)
        assert result.status == OrderStatus.PENDING

    def test_stop_order_triggered(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # Stop sell at 149 - should trigger since last (150.02) > stop (149)?
        # Actually stop sell triggers when price FALLS to stop
        # So with last at 150.02 and stop at 149, not triggered

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.SELL,
            order_type=OrderType.STOP,
            quantity=Decimal("100"),
            stop_price=Decimal("151.00"),  # Above current - will trigger
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        # Stop triggered - becomes market order
        assert isinstance(result, ExecutionResult)
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        assert len(result.fills) == 1

    def test_stop_order_not_triggered(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.SELL,
            order_type=OrderType.STOP,
            quantity=Decimal("100"),
            stop_price=Decimal("149.00"),  # Below current - not triggered
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        assert isinstance(result, ExecutionResult)
        assert result.success is False
        assert result.fill_result in (FillResult.REJECTED, FillResult.PENDING)
        assert result.status == OrderStatus.PENDING

    def test_stop_limit_order(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # SELL STOP_LIMIT: stop above current price to trigger (price falls to stop), limit <= bid to fill
        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.SELL,
            order_type=OrderType.STOP_LIMIT,
            quantity=Decimal("100"),
            stop_price=Decimal("151.00"),  # Above current last=150.02 - triggers when price falls
            limit_price=Decimal("149.50"),  # Below current bid=150.00 - fillable
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        assert isinstance(result, ExecutionResult)
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        assert len(result.fills) == 1
        fill = result.fills[0]
        # Should fill at limit or better (higher for sell)
        assert fill.price >= Decimal("149.50")

    def test_no_market_data(self):
        # No price set for AAPL
        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("100"),
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        assert isinstance(result, ExecutionResult)
        assert result.success is False
        assert result.fill_result == FillResult.REJECTED
        assert "No market data" in result.rejected_reason

    def test_fill_has_correct_fields(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("100"),
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        assert isinstance(result, ExecutionResult)
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        assert len(result.fills) == 1
        fill = result.fills[0]
        assert fill.id is not None
        assert fill.order_id == order.id
        assert fill.account_id == order.account_id
        assert fill.symbol == "AAPL"
        assert fill.side == OrderSide.BUY
        assert fill.quantity == Decimal("100")
        assert fill.price > 0
        assert fill.commission >= 0
        assert fill.slippage >= 0
        assert fill.executed_at is not None

    def test_ioc_partial_fill(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # IOC - would need special handling in engine
        # For now just test regular fill
        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("100"),
            time_in_force=TimeInForce.IOC,
            status=OrderStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        result = self.engine.execute_order(order)

        assert isinstance(result, ExecutionResult)
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        assert len(result.fills) == 1
        fill = result.fills[0]
        assert fill.quantity == Decimal("100")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])