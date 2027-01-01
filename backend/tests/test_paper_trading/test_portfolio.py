"""Day 8: Paper Trading Engine - Portfolio Manager Tests."""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.paper_trading.portfolio import PortfolioManager, create_portfolio_manager
from app.paper_trading.config import (
    OrderSide,
)
from app.paper_trading.models import (
    Account,
    Position,
    PriceQuote,
    Fill,
)
from app.paper_trading.execution import InMemoryMarketDataProvider


class TestPortfolioManager:
    """Test PortfolioManager functionality."""

    def setup_method(self):
        self.market_data = InMemoryMarketDataProvider()
        self.account = Account(
            id=str(uuid4()),
            name="Test Account",
            currency="USD",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("100000"),
            margin_used=Decimal("0"),
            maintenance_margin=Decimal("0"),
            unrealized_pnl=Decimal("0"),
            realized_pnl=Decimal("0"),
        )

        self.portfolio = create_portfolio_manager(account=self.account, market_data=self.market_data)

    def _set_price(self, symbol: str, bid: float, ask: float, last: float):
        from app.paper_trading.models import PriceQuote
        quote = PriceQuote(
            symbol=symbol,
            bid=Decimal(str(bid)),
            ask=Decimal(str(ask)),
            last=Decimal(str(last)),
            timestamp=datetime.now(timezone.utc),
        )
        self.market_data.set_price(symbol, quote)

    def _create_fill(self, symbol: str, side: OrderSide, quantity: float, price: float, commission: float = 1.0) -> Fill:
        return Fill(
            order_id=str(uuid4()),
            account_id=self.account.id,
            symbol=symbol,
            side=side,
            quantity=Decimal(str(quantity)),
            price=Decimal(str(price)),
            commission=Decimal(str(commission)),
            slippage_bps=Decimal("0"),
            executed_at=datetime.now(timezone.utc),
        )

    def test_initialize_account(self):
        assert self.portfolio.account.id == self.account.id
        assert self.portfolio.account.cash_balance == 100000.0

    def test_open_long_position(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.BUY, 100, 150.02)
        position = self.portfolio.update_position_from_fill(fill)

        assert position is not None
        assert position.quantity == Decimal("100")
        assert position.avg_entry_price == Decimal("150.02")
        assert position.is_long is True

    def test_open_short_position(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.SELL, 100, 150.02)
        position = self.portfolio.update_position_from_fill(fill)

        assert position is not None
        assert position.quantity == Decimal("-100")
        assert position.avg_entry_price == Decimal("150.02")
        assert position.is_short is True

    def test_add_to_long_position_vwap(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # First fill: 100 @ 150.00
        fill1 = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill1)

        # Second fill: 100 @ 160.00
        self._set_price("AAPL", 160.00, 160.05, 160.02)
        fill2 = self._create_fill("AAPL", OrderSide.BUY, 100, 160.00)
        self.portfolio.update_position_from_fill(fill2)

        position = self.portfolio.get_position("AAPL")
        assert position.quantity == Decimal("200")
        # VWAP = (100*150 + 100*160) / 200 = 155
        assert abs(float(position.avg_entry_price) - 155.0) < 0.01

    def test_add_to_short_position_vwap(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # First fill: -100 @ 150.00
        fill1 = self._create_fill("AAPL", OrderSide.SELL, 100, 150.00)
        self.portfolio.update_position_from_fill(fill1)

        # Second fill: -100 @ 140.00
        self._set_price("AAPL", 140.00, 140.05, 140.02)
        fill2 = self._create_fill("AAPL", OrderSide.SELL, 100, 140.00)
        self.portfolio.update_position_from_fill(fill2)

        position = self.portfolio.get_position("AAPL")
        assert position.quantity == Decimal("-200")
        # VWAP for short = (100*150 + 100*140) / 200 = 145
        assert abs(float(position.avg_entry_price) - 145.0) < 0.01

    def test_reduce_long_position(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # Open long 100
        fill1 = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill1)

        # Sell 50 to reduce
        fill2 = self._create_fill("AAPL", OrderSide.SELL, 50, 155.00, 0.50)
        self.portfolio.update_position_from_fill(fill2)

        position = self.portfolio.get_position("AAPL")
        assert position.quantity == Decimal("50")
        # VWAP unchanged for remaining
        assert position.avg_entry_price == Decimal("150.00")
        # Realized P&L = 50 * (155 - 150) - commission = 250 - 1.50 = 248.50
        assert abs(float(position.realized_pnl) - 248.50) < 0.01

    def test_close_long_position(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # Open long 100
        fill1 = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill1)

        # Close at 155
        fill2 = self._create_fill("AAPL", OrderSide.SELL, 100, 155.00)
        self.portfolio.update_position_from_fill(fill2)

        position = self.portfolio.get_position("AAPL")
        assert position.quantity == Decimal("0")
        assert position.is_flat is True
        # Realized P&L = 100 * (155 - 150) - 2 = 498
        assert abs(float(position.realized_pnl) - 498.0) < 0.01

    def test_close_short_position(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # Open short 100
        fill1 = self._create_fill("AAPL", OrderSide.SELL, 100, 150.00)
        self.portfolio.update_position_from_fill(fill1)

        # Cover at 145
        fill2 = self._create_fill("AAPL", OrderSide.BUY, 100, 145.00)
        self.portfolio.update_position_from_fill(fill2)

        position = self.portfolio.get_position("AAPL")
        assert position.quantity == Decimal("0")
        assert position.is_flat is True
        # Realized P&L = 100 * (150 - 145) - 2 = 498
        assert abs(float(position.realized_pnl) - 498.0) < 0.01

    def test_flip_long_to_short(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        # Open long 100
        fill1 = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill1)

        # Sell 200 (close long 100, open short 100)
        fill2 = self._create_fill("AAPL", OrderSide.SELL, 200, 148.00, 2.0)
        self.portfolio.update_position_from_fill(fill2)

        position = self.portfolio.get_position("AAPL")
        assert position.quantity == Decimal("-100")
        assert position.is_short is True
        # Realized on long: 100 * (148 - 150) = -200
        # Commission: fill1 (1.0) + fill2 (2.0) = 3.0
        # Total realized = -200 - 3.0 = -203
        assert abs(float(position.realized_pnl) - (-203.0)) < 0.01
        # New short VWAP = 148
        assert position.avg_entry_price == Decimal("148.0")

    def test_unrealized_pnl_long(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill)

        # Price moves to 155
        self._set_price("AAPL", 155.00, 155.05, 155.02)
        self.portfolio.mark_to_market()

        position = self.portfolio.get_position("AAPL")
        # Unrealized = 100 * (155.02 - 150.00) = 502
        assert abs(float(position.unrealized_pnl) - 502.0) < 0.1

    def test_unrealized_pnl_short(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.SELL, 100, 150.00)
        self.portfolio.update_position_from_fill(fill)

        # Price moves to 145
        self._set_price("AAPL", 145.00, 145.05, 145.02)
        self.portfolio.mark_to_market()

        position = self.portfolio.get_position("AAPL")
        # Unrealized = 100 * (150.00 - 145.02) = 498
        assert abs(float(position.unrealized_pnl) - 498.0) < 0.1

    def test_update_all_marks(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)
        self._set_price("GOOGL", 2500.00, 2500.05, 2500.02)

        fill1 = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill1)

        fill2 = self._create_fill("GOOGL", OrderSide.SELL, 10, 2500.00)
        self.portfolio.update_position_from_fill(fill2)

        # Update prices
        self._set_price("AAPL", 155.00, 155.05, 155.02)
        self._set_price("GOOGL", 2450.00, 2450.05, 2450.02)

        self.portfolio.mark_to_market()

        aapl_pos = self.portfolio.get_position("AAPL")
        googl_pos = self.portfolio.get_position("GOOGL")

        assert abs(float(aapl_pos.unrealized_pnl) - 502.0) < 0.1
        # GOOGL short: 10 * (2500 - 2450.02) = 499.8
        assert abs(float(googl_pos.unrealized_pnl) - 499.8) < 0.1

    def test_get_cash_balance(self):
        initial_cash = self.portfolio.account.cash_balance
        assert initial_cash == Decimal("100000")

        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill)

        # Cash reduced by 15000 + 1 = 15001 (but this is handled outside portfolio)
        # Portfolio doesn't manage cash directly - that's done by order manager
        cash = self.portfolio.account.cash_balance
        assert cash == Decimal("100000")  # Unchanged in portfolio

    def test_get_portfolio_summary(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill)

        self._set_price("AAPL", 155.00, 155.05, 155.02)
        summary = self.portfolio.get_portfolio_summary()

        assert summary["account_id"] == self.account.id
        assert float(summary["unrealized_pnl"]) > 0
        assert summary["num_positions"] == 1

    def test_create_snapshot(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill)

        self._set_price("AAPL", 155.00, 155.05, 155.02)

        snapshot = self.portfolio.create_snapshot()

        assert snapshot.account_id == self.account.id
        # Effective equity (equity + unrealized) should show profit
        effective_equity = float(snapshot.equity + snapshot.unrealized_pnl)
        assert effective_equity > 100000.0  # Profit
        assert abs(float(snapshot.unrealized_pnl) - 502.0) < 0.1
        assert snapshot.num_positions == 1
        assert abs(float(snapshot.gross_exposure) - 15502.0) < 0.1

    def test_get_exposure_by_sector(self):
        portfolio = create_portfolio_manager(
            self.account,
            self.market_data,
            sector_map={"AAPL": "TECH", "GOOGL": "TECH"},
            currency_map={"AAPL": "USD", "GOOGL": "USD"},
        )

        self._set_price("AAPL", 150.00, 150.05, 150.02)
        self._set_price("GOOGL", 2500.00, 2500.05, 2500.02)

        fill1 = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        portfolio.update_position_from_fill(fill1)

        fill2 = self._create_fill("GOOGL", OrderSide.SELL, 10, 2500.00)
        portfolio.update_position_from_fill(fill2)

        sector_exp = portfolio.get_exposure_by_sector()

        assert "TECH" in sector_exp
        # AAPL long: 15002, GOOGL short: -25000 = -9998 net
        assert abs(float(sector_exp["TECH"]) - (-9998.0)) < 10

    def test_get_exposure_by_currency(self):
        portfolio = create_portfolio_manager(
            self.account,
            self.market_data,
            sector_map={},
            currency_map={"AAPL": "USD", "EURUSD": "EUR"},
        )

        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        portfolio.update_position_from_fill(fill)

        currency_exp = portfolio.get_exposure_by_currency()

        assert "USD" in currency_exp
        assert abs(float(currency_exp["USD"]) - 15002.0) < 10

    def test_get_concentration(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill)

        self._set_price("AAPL", 155.00, 155.05, 155.02)
        self.portfolio.mark_to_market()

        concentration = self.portfolio.get_concentration("AAPL")

        # 15502 / 100502 * 100 ≈ 15.4%
        assert 15.0 < concentration < 16.0

    def test_margin_status(self):
        self._set_price("AAPL", 150.00, 150.05, 150.02)

        fill = self._create_fill("AAPL", OrderSide.BUY, 100, 150.00)
        self.portfolio.update_position_from_fill(fill)

        class MockMarginConfig:
            enabled = True
            maintenance_margin = Decimal("0.25")
            initial_margin = Decimal("0.5")
            max_leverage = Decimal("2.0")

        margin_config = MockMarginConfig()
        status = self.portfolio.get_margin_status(margin_config)

        assert "equity" in status
        assert "gross_exposure" in status
        assert "margin_call" in status
        assert status["margin_call"] is False  # 100000 equity > 25% of 15002


if __name__ == "__main__":
    pytest.main([__file__, "-v"])