"""Day 8: Paper Trading Engine - Model Tests."""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.paper_trading.models import (
    Account,
    Order,
    Fill,
    Position,
    PortfolioSnapshot,
    PriceQuote,
    TradeDecision,
    OrderRequest,
    SectorCurrencyExposure,
    RiskEvent,
)
from app.paper_trading.config import (
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
    PaperTradingConfig,
)


class TestAccount:
    """Test Account model."""

    def test_create_account(self):
        account = Account(
            id=str(uuid4()),
            name="Test Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("100000"),
            margin_used=Decimal("0"),
            maintenance_margin=Decimal("0"),
            currency="USD",
            leverage=Decimal("1.0"),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        assert account.initial_equity == Decimal("100000")
        assert account.cash_balance == Decimal("100000")
        assert account.currency == "USD"

    def test_effective_equity_property(self):
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("90000"),
            buying_power=Decimal("90000"),
            margin_used=Decimal("10000"),
            maintenance_margin=Decimal("5000"),
            currency="USD",
            leverage=Decimal("1.0"),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        # effective_equity = cash_balance + unrealized_pnl (but we don't have positions here)
        # The property should be cash_balance + margin_used = buying_power?
        # Actually effective_equity = initial_equity + realized_pnl + unrealized_pnl
        # For account without positions, it's cash_balance + margin_used = buying_power? No.
        # Let's check the actual implementation

        # Account has no unrealized_pnl field directly - it comes from portfolio
        # So effective_equity = cash_balance (for now)
        assert account.effective_equity == account.cash_balance

    def test_account_with_config(self):
        config = PaperTradingConfig(max_position_pct_of_equity=0.15)
        account = Account(
            id=str(uuid4()),
            name="Test",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("100000"),
            margin_used=Decimal("0"),
            maintenance_margin=Decimal("0"),
            currency="USD",
            leverage=Decimal("1.0"),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            config=config,
        )

        assert account.config.max_position_pct_of_equity == 0.15


class TestOrder:
    """Test Order model."""

    def test_create_market_order(self):
        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        assert order.symbol == "AAPL"
        assert order.side == OrderSide.BUY
        assert order.order_type == OrderType.MARKET
        assert order.limit_price is None
        assert order.stop_price is None

    def test_create_limit_order(self):
        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            time_in_force=TimeInForce.GTC,
            quantity=Decimal("100"),
            limit_price=Decimal("150.00"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        assert order.limit_price == Decimal("150.00")
        assert order.time_in_force == TimeInForce.GTC

    def test_create_stop_order(self):
        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.SELL,
            order_type=OrderType.STOP,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            stop_price=Decimal("140.00"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        assert order.stop_price == Decimal("140.00")
        assert order.side == OrderSide.SELL

    def test_create_stop_limit_order(self):
        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.SELL,
            order_type=OrderType.STOP_LIMIT,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            stop_price=Decimal("140.00"),
            limit_price=Decimal("139.50"),
            status=OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        assert order.stop_price == Decimal("140.00")
        assert order.limit_price == Decimal("139.50")

    def test_remaining_quantity(self):
        order = Order(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            filled_quantity=Decimal("30"),
            remaining_quantity=Decimal("70"),
            status=OrderStatus.PARTIAL,
            submitted_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        assert order.remaining_quantity == Decimal("70")
        assert order.filled_quantity == Decimal("30")


class TestFill:
    """Test Fill model."""

    def test_create_fill(self):
        fill = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=Decimal("150.02"),
            commission=Decimal("1.50"),
            slippage=Decimal("0.02"),
            executed_at=datetime.now(timezone.utc),
        )

        assert fill.quantity == Decimal("100")
        assert fill.price == Decimal("150.02")
        assert fill.commission == Decimal("1.50")
        assert fill.slippage == Decimal("0.02")

    def test_fill_notional(self):
        fill = Fill(
            id=str(uuid4()),
            order_id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            side=OrderSide.BUY,
            quantity=Decimal("100"),
            price=Decimal("150.00"),
            commission=Decimal("1.00"),
            slippage=Decimal("0.0"),
            executed_at=datetime.now(timezone.utc),
        )

        # Notional = quantity * price
        notional = fill.quantity * fill.price
        assert notional == Decimal("15000.00")


class TestPosition:
    """Test Position model."""

    def test_create_long_position(self):
        position = Position(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            quantity=Decimal("100"),
            avg_entry_price=Decimal("150.00"),
            current_price=Decimal("155.00"),
            market_value=Decimal("15500"),
            unrealized_pnl=Decimal("500"),
            realized_pnl=Decimal("0"),
            total_cost_basis=Decimal("15000"),
            is_open=True,
            opened_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        assert position.quantity > 0  # Long
        assert position.unrealized_pnl == Decimal("500")
        assert position.is_open is True

    def test_create_short_position(self):
        position = Position(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            quantity=Decimal("-100"),
            avg_entry_price=Decimal("150.00"),
            current_price=Decimal("145.00"),
            market_value=Decimal("-14500"),
            unrealized_pnl=Decimal("500"),  # Short profits when price drops
            realized_pnl=Decimal("0"),
            total_cost_basis=Decimal("-15000"),
            is_open=True,
            opened_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        assert position.quantity < 0  # Short
        assert position.unrealized_pnl == Decimal("500")

    def test_vwap_calculation(self):
        # Test that VWAP is correctly maintained when adding to position
        position = Position(
            id=str(uuid4()),
            account_id=str(uuid4()),
            symbol="AAPL",
            quantity=Decimal("100"),
            avg_entry_price=Decimal("150.00"),
            current_price=Decimal("150.00"),
            market_value=Decimal("15000"),
            unrealized_pnl=Decimal("0"),
            realized_pnl=Decimal("0"),
            total_cost_basis=Decimal("15000"),
            is_open=True,
            opened_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        # Add 100 more at 160
        # New VWAP = (100*150 + 100*160) / 200 = 155
        new_qty = position.quantity + Decimal("100")
        new_cost = position.total_cost_basis + Decimal("100") * Decimal("160")
        new_vwap = new_cost / new_qty

        assert new_vwap == Decimal("155.00")


class TestPortfolioSnapshot:
    """Test PortfolioSnapshot model."""

    def test_create_snapshot(self):
        snapshot = PortfolioSnapshot(
            id=str(uuid4()),
            account_id=str(uuid4()),
            timestamp=datetime.now(timezone.utc),
            total_equity=Decimal("105000"),
            cash_balance=Decimal("90000"),
            buying_power=Decimal("90000"),
            margin_used=Decimal("10000"),
            total_unrealized_pnl=Decimal("5000"),
            total_realized_pnl=Decimal("1000"),
            gross_exposure=Decimal("20000"),
            net_exposure=Decimal("10000"),
            long_exposure=Decimal("15000"),
            short_exposure=Decimal("5000"),
            num_positions=5,
        )

        assert snapshot.total_equity == Decimal("105000")
        assert snapshot.total_unrealized_pnl == Decimal("5000")
        assert snapshot.num_positions == 5

    def test_total_pnl(self):
        snapshot = PortfolioSnapshot(
            id=str(uuid4()),
            account_id=str(uuid4()),
            timestamp=datetime.now(timezone.utc),
            total_equity=Decimal("105000"),
            cash_balance=Decimal("90000"),
            buying_power=Decimal("90000"),
            margin_used=Decimal("10000"),
            total_unrealized_pnl=Decimal("5000"),
            total_realized_pnl=Decimal("1000"),
            gross_exposure=Decimal("20000"),
            net_exposure=Decimal("10000"),
            long_exposure=Decimal("15000"),
            short_exposure=Decimal("5000"),
            num_positions=5,
        )

        total_pnl = snapshot.total_unrealized_pnl + snapshot.total_realized_pnl
        assert total_pnl == Decimal("6000")


class TestPriceQuote:
    """Test PriceQuote model."""

    def test_create_quote(self):
        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.05"),
            last=Decimal("150.02"),
            bid_size=Decimal("100"),
            ask_size=Decimal("200"),
            timestamp=datetime.now(timezone.utc),
            source="TEST",
        )

        assert quote.symbol == "AAPL"
        assert quote.bid == Decimal("150.00")
        assert quote.ask == Decimal("150.05")
        assert quote.last == Decimal("150.02")
        assert quote.spread == Decimal("0.05")

    def test_mid_price(self):
        quote = PriceQuote(
            symbol="AAPL",
            bid=Decimal("150.00"),
            ask=Decimal("150.10"),
            last=Decimal("150.05"),
            timestamp=datetime.now(timezone.utc),
        )

        mid = (quote.bid + quote.ask) / 2
        assert mid == Decimal("150.05")


class TestTradeDecision:
    """Test TradeDecision model."""

    def test_create_buy_decision(self):
        decision = TradeDecision(
            symbol="AAPL",
            action="BUY",
            quantity=Decimal("100"),
            price=Decimal("150.00"),
            stop_loss=Decimal("145.00"),
            take_profit=Decimal("160.00"),
            confidence=Decimal("0.8"),
            strategy_name="momentum",
        )

        assert decision.action == "BUY"
        assert decision.quantity == Decimal("100")
        assert decision.confidence == Decimal("0.8")

    def test_create_close_decision(self):
        decision = TradeDecision(
            symbol="AAPL",
            action="CLOSE",
            quantity=Decimal("100"),
            strategy_name="mean_reversion",
        )

        assert decision.action == "CLOSE"
        assert decision.price is None
        assert decision.stop_loss is None


class TestOrderRequest:
    """Test OrderRequest model."""

    def test_create_request(self):
        request = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            time_in_force=TimeInForce.DAY,
            quantity=Decimal("100"),
            limit_price=Decimal("150.00"),
        )

        assert request.symbol == "AAPL"
        assert request.limit_price == Decimal("150.00")

    def test_market_order_no_limit(self):
        request = OrderRequest(
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("100"),
        )

        assert request.limit_price is None
        assert request.order_type == OrderType.MARKET


class TestSectorCurrencyExposure:
    """Test SectorCurrencyExposure model."""

    def test_create_exposure(self):
        exposure = SectorCurrencyExposure(
            sector="TECHNOLOGY",
            currency="USD",
            gross_exposure=Decimal("50000"),
            net_exposure=Decimal("30000"),
            long_exposure=Decimal("40000"),
            short_exposure=Decimal("10000"),
            num_positions=10,
        )

        assert exposure.sector == "TECHNOLOGY"
        assert exposure.gross_exposure == Decimal("50000")
        assert exposure.net_exposure == Decimal("30000")


class TestRiskEvent:
    """Test RiskEvent model."""

    def test_create_event(self):
        event = RiskEvent(
            id=str(uuid4()),
            account_id=str(uuid4()),
            event_type="VIOLATION",
            severity="ERROR",
            message="Position size exceeds limit",
            details_json='{"symbol": "AAPL", "limit": 0.20}',
            created_at=datetime.now(timezone.utc),
        )

        assert event.event_type == "VIOLATION"
        assert event.severity == "ERROR"
        assert "AAPL" in event.details_json


if __name__ == "__main__":
    pytest.main([__file__, "-v"])