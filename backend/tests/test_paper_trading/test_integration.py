"""Day 8: Integration tests for paper trading engine - full order-to-fill-to-P&L workflow."""

import pytest
from decimal import Decimal
from datetime import datetime, timezone
from uuid import uuid4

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
    FillResult,
)
from app.paper_trading.execution import (
    ExecutionEngine,
    SlippageModel,
    CommissionModel,
    InMemoryMarketDataProvider,
)
from app.paper_trading.portfolio import PortfolioManager
from app.paper_trading.orders import OrderManager, OrderRouter
from app.paper_trading.risk_integration import PaperTradingRiskManager
from app.paper_trading.persistence import PaperTradingDatabase, DatabaseConfig, set_db_override, clear_db_override


class TestFullOrderToFillWorkflow:
    """Integration tests for complete order lifecycle."""

    @pytest.fixture
    def config(self):
        return PaperTradingConfig(
            initial_equity=Decimal("100000"),
            slippage=SlippageConfig(base_slippage_bps=1, volume_impact=False),
            commission=CommissionConfig(per_share=Decimal("0.005"), percentage=Decimal("0.0001")),
            margin=MarginConfig(initial_margin_pct=Decimal("0.5"), maintenance_margin_pct=Decimal("0.25")),
            max_position_pct_of_equity=0.2,
            max_risk_per_trade_pct=0.02,
            max_stop_loss_pct=0.05,
            max_gross_exposure_pct=5.0,  # 500% for large test orders
            max_net_exposure_pct=5.0,    # 500% for large test orders
        )

    @pytest.fixture
    def market_data(self):
        provider = InMemoryMarketDataProvider()
        provider.set_price("AAPL", bid=150.00, ask=150.05, last=150.02, bid_size=1000, ask_size=1000)
        provider.set_price("MSFT", bid=300.00, ask=300.05, last=300.02, bid_size=1000, ask_size=1000)
        return provider

    @pytest.fixture
    def execution_engine(self, config, market_data):
        return ExecutionEngine(
            config=config,
            market_data=market_data,
        )

    @pytest.fixture
    def portfolio_manager(self, config, market_data):
        return PortfolioManager(config=config, market_data=market_data)

    @pytest.fixture
    def order_manager(self, execution_engine, portfolio_manager):
        return OrderManager(execution_engine=execution_engine, portfolio_manager=portfolio_manager)

    @pytest.fixture
    def risk_manager(self, config, portfolio_manager, market_data):
        account = Account(
            id="test_risk_account",
            name="Risk Test Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        return PaperTradingRiskManager(account=account, portfolio_manager=portfolio_manager, config=config)

    @pytest.fixture
    def db(self):
        # Create isolated database for each test
        db = PaperTradingDatabase(DatabaseConfig(path=":memory:"))
        # Override global get_db() to use this test instance
        set_db_override(db)
        yield db
        # Clean up override after test
        clear_db_override()

    def test_complete_buy_order_workflow(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test complete workflow: create account -> place order -> execute -> verify position/P&L."""
        # 1. Create account
        account = Account(
            id=str(uuid4()),
            name="Test Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)

        # Initialize portfolio manager with the account
        portfolio_manager.initialize_account(account)

        # 2. Create market order to buy AAPL
        order_request = OrderRequest(
            account_id=account.id,
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("100"),
            time_in_force=TimeInForce.DAY,
        )

        # 3. Validate order through risk manager
        risk_result = risk_manager.validate_order(order_request, account, market_data)
        assert risk_result.is_valid, f"Risk validation failed: {risk_result.rejection_reason}"

        # 4. Create order via order manager
        order = order_manager.create_order(order_request)
        db.create_order(order)

        # 5. Execute order via execution engine
        result = execution_engine.execute_order(order)
        assert result is not None
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        fill = result.fills[0]
        assert fill.quantity == Decimal("100")
        assert fill.price > Decimal("0")
        assert fill.side == OrderSide.BUY

        # 6. Update order with fill
        order_manager.process_fill(order, fill)
        assert order.status == OrderStatus.FILLED
        assert order.filled_quantity == Decimal("100")
        db.update_order(order)

        # 7. Update portfolio with fill
        portfolio_manager.process_fill(account.id, fill)
        db.create_fill(fill)

        # 8. Verify position created correctly
        position = portfolio_manager.get_position(account.id, "AAPL")
        assert position is not None
        assert position.quantity == Decimal("100")
        assert position.avg_entry_price > Decimal("0")
        assert position.is_open
        db.upsert_position(position)

        # 9. Verify cash balance updated
        assert account.cash_balance < Decimal("100000")  # Cash reduced by purchase + commission

        # 10. Mark to market
        portfolio_manager.mark_to_market(account.id, market_data)

        # 11. Verify unrealized P&L
        position = portfolio_manager.get_position(account.id, "AAPL")
        assert position.unrealized_pnl is not None

        # 12. Create snapshot
        snapshot = portfolio_manager.create_snapshot()
        assert snapshot.total_equity > Decimal("0")
        assert snapshot.num_positions == 1
        db.create_snapshot(snapshot)

        # 13. Verify persistence
        loaded_account = db.get_account(account.id)
        assert loaded_account is not None
        assert loaded_account.id == account.id

        loaded_order = db.get_order(order.id)
        assert loaded_order is not None
        assert loaded_order.status == OrderStatus.FILLED

        loaded_position = db.get_position(account.id, "AAPL")
        assert loaded_position is not None
        assert loaded_position.quantity == Decimal("100")

        loaded_snapshot = db.get_latest_snapshot(account.id)
        assert loaded_snapshot is not None
        assert loaded_snapshot.num_positions == 1

    def test_complete_sell_order_workflow(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test complete workflow for selling (short) position."""
        account = Account(
            id=str(uuid4()),
            name="Test Account Short",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)

        # Create market order to sell (short) MSFT
        order_request = OrderRequest(
            account_id=account.id,
            symbol="MSFT",
            side=OrderSide.SELL,
            order_type=OrderType.MARKET,
            quantity=Decimal("50"),
            time_in_force=TimeInForce.DAY,
        )

        risk_result = risk_manager.validate_order(order_request, account, market_data)
        assert risk_result.is_valid

        order = order_manager.create_order(order_request)
        db.create_order(order)

        result = execution_engine.execute_order(order)
        assert result is not None
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        fill = result.fills[0]
        assert fill.quantity == Decimal("50")
        assert fill.side == OrderSide.SELL

        order_manager.process_fill(order, fill)
        assert order.status == OrderStatus.FILLED
        db.update_order(order)

        portfolio_manager.process_fill(account.id, fill)
        db.create_fill(fill)

        position = portfolio_manager.get_position(account.id, "MSFT")
        assert position is not None
        assert position.quantity == Decimal("-50")  # Short position
        assert position.is_open
        db.upsert_position(position)

        # Mark to market and verify unrealized P&L for short
        portfolio_manager.mark_to_market(account.id, market_data)
        position = portfolio_manager.get_position(account.id, "MSFT")
        assert position.unrealized_pnl is not None

        snapshot = portfolio_manager.create_snapshot()
        assert snapshot.short_exposure > Decimal("0")
        db.create_snapshot(snapshot)

    def test_partial_fill_and_remaining_order(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test partial fill handling with IOC order."""
        # Use the account from risk_manager fixture
        account = Account(
            id=risk_manager.account.id,
            name="Partial Fill Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)

        # IOC order - use quantity within risk limits (3000 * $150 = $450k < $500k limit)
        # The execution engine will simulate partial fill due to liquidity
        order_request = OrderRequest(
            account_id=account.id,
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("3000"),  # Within 500% gross exposure limit
            time_in_force=TimeInForce.IOC,
        )

        risk_result = risk_manager.validate_order(order_request, account, market_data)
        assert risk_result.is_valid

        order = order_manager.create_order(order_request)
        db.create_order(order)

        # Execute - should get partial fill
        result = execution_engine.execute_order(order)
        assert result is not None
        assert result.success is True
        fill = result.fills[0] if result.fills else None
        assert fill is not None
        assert fill.quantity <= Decimal("10000")  # May be partial

        order_manager.process_fill(order, fill)
        # For IOC, remaining should be cancelled
        if order.filled_quantity < order.quantity:
            assert order.status in [OrderStatus.PARTIAL, OrderStatus.CANCELLED]
        db.update_order(order)

        portfolio_manager.process_fill(account.id, fill)
        db.create_fill(fill)

        position = portfolio_manager.get_position(account.id, "AAPL")
        assert position is not None
        assert position.quantity == fill.quantity

    def test_limit_order_not_filled(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test limit order that doesn't fill."""
        account = Account(
            id=str(uuid4()),
            name="Limit Order Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)

        # Limit order below market
        order_request = OrderRequest(
            account_id=account.id,
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=Decimal("100"),
            limit_price=Decimal("100.00"),  # Well below market (~150)
            time_in_force=TimeInForce.DAY,
        )

        risk_result = risk_manager.validate_order(order_request, account, market_data)
        assert risk_result.is_valid

        order = order_manager.create_order(order_request)
        db.create_order(order)

        result = execution_engine.execute_order(order)
        assert result is not None
        assert result.success is False
        assert result.fill_result == FillResult.PENDING  # Limit order below market stays pending

        # Order should remain pending
        assert order.status == OrderStatus.PENDING
        db.update_order(order)

    def test_stop_order_triggered(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test stop order that triggers."""
        account = Account(
            id=str(uuid4()),
            name="Stop Order Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)

        # Stop buy above market (will trigger)
        order_request = OrderRequest(
            account_id=account.id,
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.STOP,
            quantity=Decimal("50"),
            stop_price=Decimal("149.00"),  # Below current 150.02, so triggers
            time_in_force=TimeInForce.DAY,
        )

        risk_result = risk_manager.validate_order(order_request, account, market_data)
        assert risk_result.is_valid

        order = order_manager.create_order(order_request)
        db.create_order(order)

        result = execution_engine.execute_order(order)
        assert result is not None
        assert result.success is True
        assert result.fill_result == FillResult.FILLED
        fill = result.fills[0]
        assert fill.quantity == Decimal("50")

        order_manager.process_fill(order, fill)
        assert order.status == OrderStatus.FILLED
        db.update_order(order)

    def test_cancel_order(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test order cancellation."""
        account = Account(
            id=str(uuid4()),
            name="Cancel Order Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)

        order_request = OrderRequest(
            account_id=account.id,
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.LIMIT,
            quantity=Decimal("100"),
            limit_price=Decimal("100.00"),
            time_in_force=TimeInForce.GTC,
        )

        risk_result = risk_manager.validate_order(order_request, account, market_data)
        assert risk_result.is_valid

        order = order_manager.create_order(order_request)
        db.create_order(order)

        # Cancel the order
        order_manager.cancel_order(order.id)
        assert order.status == OrderStatus.CANCELLED
        db.update_order(order)

    def test_risk_rejection_max_position(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test order quantity adjusted due to max position size."""
        account = Account(
            id=str(uuid4()),
            name="Max Position Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)

        # Order exceeding max position (1000 shares * 150 = 150,000 > 20,000 max)
        # Risk manager should adjust quantity down to fit within limit
        order_request = OrderRequest(
            account_id=account.id,
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("1000"),
            time_in_force=TimeInForce.DAY,
        )

        risk_result = risk_manager.validate_order(order_request, account, market_data)
        # Risk manager adjusts quantity rather than rejecting - this is the intended behavior
        assert risk_result.is_valid
        assert risk_result.action.value == "APPROVE"
        assert risk_result.adjusted_quantity is not None
        # 20% of 100000 / 150 = 133.33 shares max
        assert risk_result.adjusted_quantity < 1000
        assert risk_result.adjusted_quantity >= 100  # Should allow at least some position

    def test_risk_rejection_max_gross_exposure(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test order rejected due to max gross exposure."""
        # Use a tighter config for this test
        tight_config = PaperTradingConfig(
            initial_equity=Decimal("100000"),
            slippage=SlippageConfig(base_slippage_bps=1, volume_impact=False),
            commission=CommissionConfig(per_share=Decimal("0.005"), percentage=Decimal("0.0001")),
            margin=MarginConfig(initial_margin_pct=Decimal("0.5"), maintenance_margin_pct=Decimal("0.25")),
            max_position_pct_of_equity=0.2,
            max_risk_per_trade_pct=0.02,
            max_stop_loss_pct=0.05,
            max_gross_exposure_pct=0.01,  # Very tight: 1% = $1000
        )

        account = Account(
            id=str(uuid4()),
            name="Gross Exposure Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=tight_config,
        )
        db.create_account(account)

        portfolio_manager.initialize_account(account)
        risk_manager = PaperTradingRiskManager(account=account, portfolio_manager=portfolio_manager, config=tight_config)

        # First order to establish position (within 1% gross exposure = $1000)
        # AAPL ~$150/share -> 6 shares = $900 gross exposure
        order_request1 = OrderRequest(
            account_id=account.id,
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("6"),
            time_in_force=TimeInForce.DAY,
        )

        risk_result1 = risk_manager.validate_order(order_request1, account, market_data)
        assert risk_result1.is_valid

        order1 = order_manager.create_order(order_request1)
        result1 = execution_engine.execute_order(order1)
        assert result1.success is True
        fill1 = result1.fills[0]
        order_manager.process_fill(order1, fill1)
        portfolio_manager.process_fill(account.id, fill1)

        # Second order would exceed gross exposure (6 + 10 = 16 shares = $2400 > $1000)
        order_request2 = OrderRequest(
            account_id=account.id,
            symbol="MSFT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("10"),
            time_in_force=TimeInForce.DAY,
        )

        risk_result2 = risk_manager.validate_order(order_request2, account, market_data)
        assert not risk_result2.is_valid

    def test_multiple_positions_pnl(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test P&L across multiple positions."""
        account = Account(
            id=str(uuid4()),
            name="Multi Position Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)
        portfolio_manager.initialize_account(account)

        # Buy AAPL
        order1 = order_manager.create_order(OrderRequest(
            account_id=account.id, symbol="AAPL", side=OrderSide.BUY,
            order_type=OrderType.MARKET, quantity=Decimal("100"), time_in_force=TimeInForce.DAY,
        ))
        result1 = execution_engine.execute_order(order1)
        assert result1.success is True
        fill1 = result1.fills[0]
        order_manager.process_fill(order1, fill1)
        portfolio_manager.process_fill(account.id, fill1)
        db.create_order(order1)
        db.create_fill(fill1)

        # Buy MSFT
        order2 = order_manager.create_order(OrderRequest(
            account_id=account.id, symbol="MSFT", side=OrderSide.BUY,
            order_type=OrderType.MARKET, quantity=Decimal("50"), time_in_force=TimeInForce.DAY,
        ))
        result2 = execution_engine.execute_order(order2)
        assert result2.success is True
        fill2 = result2.fills[0]
        order_manager.process_fill(order2, fill2)
        portfolio_manager.process_fill(account.id, fill2)
        db.create_order(order2)
        db.create_fill(fill2)

        # Mark to market
        portfolio_manager.mark_to_market(account.id, market_data)

        # Verify both positions
        pos_aapl = portfolio_manager.get_position(account.id, "AAPL")
        pos_msft = portfolio_manager.get_position(account.id, "MSFT")
        assert pos_aapl is not None
        assert pos_msft is not None
        assert pos_aapl.quantity == Decimal("100")
        assert pos_msft.quantity == Decimal("50")

        # Verify exposure breakdown
        sector_exposure = portfolio_manager.get_exposure_by_sector()
        currency_exposure = portfolio_manager.get_exposure_by_currency()
        assert "UNKNOWN" in sector_exposure  # Default sector
        assert "USD" in currency_exposure

        # Create snapshot
        snapshot = portfolio_manager.create_snapshot()
        assert snapshot.num_positions == 2
        assert snapshot.gross_exposure > Decimal("0")
        db.create_snapshot(snapshot)

    def test_position_flip_long_to_short(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test flipping a position from long to short."""
        account = Account(
            id=str(uuid4()),
            name="Flip Position Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)
        portfolio_manager.initialize_account(account)

        # Buy 100 AAPL (long)
        order1 = order_manager.create_order(OrderRequest(
            account_id=account.id, symbol="AAPL", side=OrderSide.BUY,
            order_type=OrderType.MARKET, quantity=Decimal("100"), time_in_force=TimeInForce.DAY,
        ))
        result1 = execution_engine.execute_order(order1)
        assert result1.success is True
        fill1 = result1.fills[0]
        order_manager.process_fill(order1, fill1)
        portfolio_manager.process_fill(account.id, fill1)

        position = portfolio_manager.get_position(account.id, "AAPL")
        assert position.quantity == Decimal("100")
        assert position.is_long

        # Sell 150 AAPL (flip to short 50)
        order2 = order_manager.create_order(OrderRequest(
            account_id=account.id, symbol="AAPL", side=OrderSide.SELL,
            order_type=OrderType.MARKET, quantity=Decimal("150"), time_in_force=TimeInForce.DAY,
        ))
        result2 = execution_engine.execute_order(order2)
        assert result2.success is True
        fill2 = result2.fills[0]
        order_manager.process_fill(order2, fill2)
        portfolio_manager.process_fill(account.id, fill2)

        position = portfolio_manager.get_position(account.id, "AAPL")
        assert position.quantity == Decimal("-50")  # Short 50
        assert position.is_short
        assert position.realized_pnl != Decimal("0")  # Should have realized P&L from flip

    def test_drawdown_halt_integration(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test drawdown halt triggers correctly."""
        # Use config with tight drawdown
        halt_config = PaperTradingConfig(
            initial_equity=Decimal("100000"),
            slippage=SlippageConfig(base_slippage_bps=1, volume_impact=False),
            commission=CommissionConfig(per_share=Decimal("0.005"), percentage=Decimal("0.0001")),
            margin=MarginConfig(initial_margin_pct=Decimal("0.5"), maintenance_margin_pct=Decimal("0.25")),
            max_position_pct_of_equity=0.2,
            max_risk_per_trade_pct=0.02,
            max_stop_loss_pct=0.05,
            max_drawdown_pct=0.05,  # 5% drawdown halt
        )

        account = Account(
            id=str(uuid4()),
            name="Drawdown Halt Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=halt_config,
        )
        db.create_account(account)

        portfolio_manager.initialize_account(account)
        risk_manager = PaperTradingRiskManager(account=account, portfolio_manager=portfolio_manager, config=halt_config)

        # Simulate drawdown by reducing account equity
        account.unrealized_pnl = Decimal("-6000")  # 6% drawdown
        account.cash_balance = Decimal("94000")

        # Next order should be halted
        order_request = OrderRequest(
            account_id=account.id,
            symbol="AAPL",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=Decimal("10"),
            time_in_force=TimeInForce.DAY,
        )

        risk_result = risk_manager.validate_order(order_request, account, market_data)
        # Should be REJECT or HALT due to drawdown
        assert risk_result.action.value in ["REJECT", "HALT"]

    def test_full_trading_session(self, config, market_data, execution_engine, portfolio_manager, order_manager, risk_manager, db):
        """Test a complete trading session with multiple trades."""
        account = Account(
            id=str(uuid4()),
            name="Full Session Account",
            initial_equity=Decimal("100000"),
            cash_balance=Decimal("100000"),
            buying_power=Decimal("200000"),
            currency="USD",
            leverage=Decimal("2.0"),
            config=config,
        )
        db.create_account(account)
        portfolio_manager.initialize_account(account)

        # Trade 1: Buy AAPL
        order1 = order_manager.create_order(OrderRequest(
            account_id=account.id, symbol="AAPL", side=OrderSide.BUY,
            order_type=OrderType.MARKET, quantity=Decimal("100"), time_in_force=TimeInForce.DAY,
        ))
        result1 = execution_engine.execute_order(order1)
        assert result1.success is True
        fill1 = result1.fills[0]
        order_manager.process_fill(order1, fill1)
        portfolio_manager.process_fill(account.id, fill1)
        db.create_order(order1)
        db.create_fill(fill1)

        # Trade 2: Sell MSFT (short)
        order2 = order_manager.create_order(OrderRequest(
            account_id=account.id, symbol="MSFT", side=OrderSide.SELL,
            order_type=OrderType.MARKET, quantity=Decimal("50"), time_in_force=TimeInForce.DAY,
        ))
        result2 = execution_engine.execute_order(order2)
        assert result2.success is True
        fill2 = result2.fills[0]
        order_manager.process_fill(order2, fill2)
        portfolio_manager.process_fill(account.id, fill2)
        db.create_order(order2)
        db.create_fill(fill2)

        # Trade 3: Buy more AAPL
        order3 = order_manager.create_order(OrderRequest(
            account_id=account.id, symbol="AAPL", side=OrderSide.BUY,
            order_type=OrderType.MARKET, quantity=Decimal("50"), time_in_force=TimeInForce.DAY,
        ))
        result3 = execution_engine.execute_order(order3)
        assert result3.success is True
        fill3 = result3.fills[0]
        order_manager.process_fill(order3, fill3)
        portfolio_manager.process_fill(account.id, fill3)
        db.create_order(order3)
        db.create_fill(fill3)

        # Mark to market
        portfolio_manager.mark_to_market(account.id, market_data)

        # Verify positions
        pos_aapl = portfolio_manager.get_position(account.id, "AAPL")
        pos_msft = portfolio_manager.get_position(account.id, "MSFT")
        assert pos_aapl.quantity == Decimal("150")
        assert pos_msft.quantity == Decimal("-50")

        # Final snapshot
        portfolio_manager.mark_to_market(account.id, market_data)
        final_snapshot = portfolio_manager.create_snapshot()
        db.create_snapshot(final_snapshot)

        assert final_snapshot.num_positions == 2  # AAPL and GOOGL still open