"""Day 8: Paper Trading Engine - Restart Recovery Tests.

Tests for genuine restart recovery: position/order restoration, fill idempotency,
atomic updates, and reconciliation.
"""

from __future__ import annotations

import tempfile
import os
import time
import gc
import sqlite3
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.paper_trading.config import (
    PaperTradingConfig,
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
    SlippageConfig,
    CommissionConfig,
    MarginConfig,
)
from app.paper_trading.models import (
    Account,
    Order,
    Fill,
    Position,
    PortfolioSnapshot,
    PriceQuote,
    OrderRequest,
    SectorCurrencyExposure,
)
from app.paper_trading.execution import (
    ExecutionEngine,
    SlippageModel,
    CommissionModel,
    InMemoryMarketDataProvider,
)
from app.paper_trading.portfolio import PortfolioManager
from app.paper_trading.orders import OrderManager, OrderRouter
from app.paper_trading.risk_integration import (
    PaperTradingRiskManager,
    create_risk_manager,
)
from app.paper_trading.persistence import (
    PaperTradingDatabase,
    DatabaseConfig,
    set_db_override,
    clear_db_override,
)


def cleanup_db_file(db_path: str, db_obj: PaperTradingDatabase = None):
    """Clean up database file with proper connection closing."""
    try:
        if db_obj is not None:
            # Try to close thread-local connections
            if hasattr(db_obj, 'close'):
                db_obj.close()
    except Exception:
        pass

    # Force garbage collection and wait for Windows file handles to release
    gc.collect()
    gc.collect()  # Run twice for good measure
    time.sleep(0.5)

    if os.path.exists(db_path):
        try:
            os.unlink(db_path)
        except PermissionError:
            # On Windows, file might still be locked; ignore for temp files
            pass


class TestFillIdempotency:
    """Tests for fill idempotency - same fill inserted twice should not duplicate."""

    def test_create_fill_atomic_idempotent(self):
        """Creating the same fill twice should be idempotent."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id=str(uuid4()),
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Create order first
            order = Order(
                id=str(uuid4()),
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("100"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order)

            # Create fill
            fill = Fill(
                id=str(uuid4()),
                order_id=order.id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=datetime.now(timezone.utc),
            )

            # Insert first time
            result1 = db.create_fill_atomic(fill, order)
            assert result1[1] is True  # is_new_fill = True

            # Insert second time (should be idempotent - no error, no duplicate)
            result2 = db.create_fill_atomic(fill, order)
            assert result2[1] is False  # is_new_fill = False

            # Verify only one fill exists
            fills = db.get_fills_for_account(account.id, limit=100)
            assert len(fills) == 1
            assert fills[0].id == fill.id

        finally:
            # Close connections before deleting
            gc.collect()
            time.sleep(0.2)
            # Force close any remaining sqlite connections
            try:
                if 'db' in locals():
                    # The database uses thread-local connections, we can't easily close them
                    # but gc and sleep should be enough
                    pass
            except Exception:
                pass
            if os.path.exists(db_path):
                try:
                    os.unlink(db_path)
                except PermissionError:
                    # On Windows, file might still be locked; ignore for temp files
                    pass

    def test_fill_unique_constraint_enforced(self):
        """fill_id (primary key) is now the only unique constraint - two fills with different fill_ids but same other fields are both accepted."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id=str(uuid4()),
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            order_id = str(uuid4())

            # Create order
            order = Order(
                id=order_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("100"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order)

            # Create two fills with same composite key (order_id, symbol, side, quantity, price, executed_at)
            # but DIFFERENT fill_ids - both should be accepted now (fill_id is the only unique constraint)
            executed_at = datetime.now(timezone.utc)
            fill1 = Fill(
                id=str(uuid4()),
                order_id=order_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=executed_at,
            )

            fill2 = Fill(
                id=str(uuid4()),  # Different fill_id - this is the stable identity key
                order_id=order_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=executed_at,  # Same timestamp
            )

            # First insert should succeed
            result1 = db.create_fill_atomic(fill1, order)
            assert result1[1] is True

            # Second insert with different fill_id but same composite fields should ALSO succeed
            # (composite index was removed, only fill_id primary key is unique)
            result2 = db.create_fill_atomic(fill2, order)
            assert result2[1] is True  # Both fills accepted

            # Both fills should exist
            fills = db.get_fills_for_account(account.id, limit=100)
            assert len(fills) == 2
            fill_ids = {f.id for f in fills}
            assert fill1.id in fill_ids
            assert fill2.id in fill_ids

        finally:
            cleanup_db_file(db_path, db)

    def test_duplicate_fill_id_rejected_no_side_effects(self):
        """Duplicate fill_id must be rejected without changing cash, positions, order quantities, or P&L."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id=str(uuid4()),
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            order_id = str(uuid4())
            order = Order(
                id=order_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("100"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order)

            # Create position
            position = Position(
                id=str(uuid4()),
                account_id=account.id,
                symbol="AAPL",
                quantity=Decimal("0"),
                avg_entry_price=Decimal("0"),
                current_price=Decimal("150.00"),
                market_value=Decimal("0"),
                unrealized_pnl=Decimal("0"),
                realized_pnl=Decimal("0"),
                total_cost_basis=Decimal("0"),
                is_open=False,
                opened_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                closed_at=None,
            )
            db.upsert_position(position)

            # First fill with specific fill_id
            fill_id = str(uuid4())
            executed_at = datetime.now(timezone.utc)
            fill1 = Fill(
                id=fill_id,
                order_id=order_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=executed_at,
            )

            # Update order with fill info
            order.filled_quantity = Decimal("100")
            order.remaining_quantity = Decimal("0")
            order.avg_fill_price = Decimal("150.00")
            order.commission = Decimal("1.00")
            order.status = OrderStatus.FILLED
            order.filled_at = executed_at
            order.updated_at = executed_at

            # Update position with fill
            position.quantity = Decimal("100")
            position.avg_entry_price = Decimal("150.00")
            position.total_cost_basis = Decimal("15000")
            position.market_value = Decimal("15000")
            position.is_open = True
            position.updated_at = executed_at

            # First insert - should succeed
            result1 = db.create_fill_atomic(fill1, order, position)
            assert result1[1] is True  # is_new_fill = True

            # Capture state after first fill
            account_after_first = db.get_account(account.id)
            cash_after_first = account_after_first.cash_balance
            fills_after_first = db.get_fills_for_account(account.id, limit=100)
            order_after_first = db.get_order(order_id)
            position_after_first = db.get_position(account.id, "AAPL")

            # Second insert with SAME fill_id (should be rejected as duplicate)
            fill2 = Fill(
                id=fill_id,  # SAME fill_id - this is the duplicate
                order_id=order_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=executed_at,
            )

            # Try to insert duplicate - should be idempotent (return is_new_fill=False)
            result2 = db.create_fill_atomic(fill2, order, position)
            assert result2[1] is False  # is_new_fill = False

            # Verify NO side effects - state unchanged
            account_after_second = db.get_account(account.id)
            assert account_after_second.cash_balance == cash_after_first, "Cash should not change on duplicate fill_id"

            fills_after_second = db.get_fills_for_account(account.id, limit=100)
            assert len(fills_after_second) == len(fills_after_first) == 1, "Fill count should not change"
            assert fills_after_second[0].id == fill_id, "Fill ID should remain the same"

            order_after_second = db.get_order(order_id)
            assert order_after_second.filled_quantity == order_after_first.filled_quantity, "Order filled_quantity should not change"
            assert order_after_second.remaining_quantity == order_after_first.remaining_quantity, "Order remaining_quantity should not change"
            assert order_after_second.status == order_after_first.status, "Order status should not change"

            position_after_second = db.get_position(account.id, "AAPL")
            assert position_after_second.quantity == position_after_first.quantity, "Position quantity should not change"
            assert position_after_second.avg_entry_price == position_after_first.avg_entry_price, "Position avg_entry_price should not change"
            assert position_after_second.realized_pnl == position_after_first.realized_pnl, "Realized P&L should not change"

        finally:
            cleanup_db_file(db_path, db)

    def test_different_fill_ids_same_fields_both_accepted(self):
        """Two legitimate fills with different fill_ids but identical other fields must both be accepted."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id=str(uuid4()),
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Two different orders (can be same symbol, side, quantity, price)
            order_id_1 = str(uuid4())
            order_id_2 = str(uuid4())

            order1 = Order(
                id=order_id_1,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("100"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            order2 = Order(
                id=order_id_2,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("100"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order1)
            db.create_order(order2)

            # Create two fills with DIFFERENT fill_ids but IDENTICAL other fields
            # (same order_id, symbol, side, quantity, price, executed_at - but we use different orders)
            executed_at = datetime.now(timezone.utc)
            fill_id_1 = str(uuid4())
            fill_id_2 = str(uuid4())

            fill1 = Fill(
                id=fill_id_1,
                order_id=order_id_1,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=executed_at,
            )

            fill2 = Fill(
                id=fill_id_2,  # DIFFERENT fill_id
                order_id=order_id_2,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=executed_at,  # Same timestamp
            )

            # Update orders
            for order in [order1, order2]:
                order.filled_quantity = Decimal("100")
                order.remaining_quantity = Decimal("0")
                order.avg_fill_price = Decimal("150.00")
                order.commission = Decimal("1.00")
                order.status = OrderStatus.FILLED
                order.filled_at = executed_at
                order.updated_at = executed_at

            # Insert first fill
            result1 = db.create_fill_atomic(fill1, order1)
            assert result1[1] is True, "First fill should be accepted"

            # Insert second fill with DIFFERENT fill_id but same other fields
            result2 = db.create_fill_atomic(fill2, order2)
            assert result2[1] is True, "Second fill with different fill_id should also be accepted"

            # Verify both fills exist
            fills = db.get_fills_for_account(account.id, limit=100)
            assert len(fills) == 2, "Both fills should exist"
            fill_ids = {f.id for f in fills}
            assert fill_ids == {fill_id_1, fill_id_2}, "Both fill_ids should be present"

            # Verify both orders updated
            updated_order1 = db.get_order(order_id_1)
            updated_order2 = db.get_order(order_id_2)
            assert updated_order1.status == OrderStatus.FILLED
            assert updated_order2.status == OrderStatus.FILLED

        finally:
            cleanup_db_file(db_path, db)


class TestPositionOrderRestoration:
    """Tests for restoring positions and orders from database on restart."""

    def test_portfolio_restore_from_database(self):
        """PortfolioManager should restore positions from database."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id="test-account-1",
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("90000"),
                buying_power=Decimal("180000"),
                margin_used=Decimal("10000"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Create and persist positions
            pos1 = Position(
                id=str(uuid4()),
                account_id=account.id,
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
                closed_at=None,
            )
            pos2 = Position(
                id=str(uuid4()),
                account_id=account.id,
                symbol="GOOGL",
                quantity=Decimal("50"),
                avg_entry_price=Decimal("2800.00"),
                current_price=Decimal("2850.00"),
                market_value=Decimal("142500"),
                unrealized_pnl=Decimal("2500"),
                realized_pnl=Decimal("0"),
                total_cost_basis=Decimal("140000"),
                is_open=True,
                opened_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                closed_at=None,
            )
            db.upsert_position(pos1)
            db.upsert_position(pos2)

            # Create market data provider
            market_data = InMemoryMarketDataProvider()
            market_data.set_price("AAPL", PriceQuote(
                symbol="AAPL",
                bid=Decimal("154.90"),
                ask=Decimal("155.10"),
                last=Decimal("155.00"),
                timestamp=datetime.now(timezone.utc),
            ))
            market_data.set_price("GOOGL", PriceQuote(
                symbol="GOOGL",
                bid=Decimal("2849.00"),
                ask=Decimal("2851.00"),
                last=Decimal("2850.00"),
                timestamp=datetime.now(timezone.utc),
            ))

            # Create portfolio manager and restore
            pm = PortfolioManager(market_data=market_data)
            pm.set_database(db)
            success = pm.restore_from_database(account.id)

            assert success is True
            positions = pm.get_all_positions()
            assert len(positions) == 2
            assert "AAPL" in positions
            assert "GOOGL" in positions
            assert positions["AAPL"].quantity == Decimal("100")
            assert positions["GOOGL"].quantity == Decimal("50")

        finally:
            cleanup_db_file(db_path, db)

    def test_order_manager_restore_open_orders(self):
        """OrderManager should restore open orders from database."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id="test-account-2",
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Create and persist open orders
            order1 = Order(
                id=str(uuid4()),
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.LIMIT,
                quantity=Decimal("100"),
                limit_price=Decimal("145.00"),
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("100"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            order2 = Order(
                id=str(uuid4()),
                account_id=account.id,
                symbol="GOOGL",
                side=OrderSide.SELL,
                order_type=OrderType.MARKET,
                quantity=Decimal("10"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.GTC,
                status=OrderStatus.PENDING,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("10"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=None,
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order1)
            db.create_order(order2)

            # Create execution engine and order manager
            market_data = InMemoryMarketDataProvider()
            slippage_model = SlippageModel(SlippageConfig())
            commission_model = CommissionModel(CommissionConfig())
            execution_engine = ExecutionEngine(
                market_data=market_data,
                slippage_model=slippage_model,
                commission_model=commission_model,
            )

            pm = PortfolioManager(market_data=market_data)
            om = OrderManager(execution_engine, pm, db)

            # Restore open orders
            restored_count = om.restore_open_orders(account.id)

            assert restored_count == 2
            orders = om.get_orders(account_id=account.id)
            assert len(orders) == 2

            # Verify order details
            symbols = {o.symbol for o in orders}
            assert symbols == {"AAPL", "GOOGL"}

            # Verify only active orders restored (not filled/cancelled)
            statuses = {o.status for o in orders}
            assert all(s in (OrderStatus.PENDING, OrderStatus.SUBMITTED) for s in statuses)

        finally:
            cleanup_db_file(db_path, db)

    def test_risk_manager_restore_state(self):
        """PaperTradingRiskManager should restore state from database."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id="test-account-3",
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Create market data and components
            market_data = InMemoryMarketDataProvider()
            pm = PortfolioManager(market_data=market_data)
            pm.initialize_account(account)

            # Create risk manager and save state
            trading_config = PaperTradingConfig()
            rm = create_risk_manager(account, pm, trading_config, database=db)

            # Update drawdown to create state
            rm.update_drawdown()
            rm.save_state()

            # Create new risk manager and restore
            pm2 = PortfolioManager(market_data=market_data)
            pm2.initialize_account(account)
            rm2 = create_risk_manager(account, pm2, trading_config, database=db)

            success = rm2.restore_from_database()

            assert success is True
            # Verify state was restored
            assert rm2.risk_state.equity == rm.risk_state.equity
            assert rm2.risk_state.peak_equity == rm.risk_state.peak_equity

        finally:
            cleanup_db_file(db_path, db)


class TestAtomicUpdates:
    """Tests for atomic database updates during order execution."""

    def test_create_fill_atomic_updates_order_and_position(self):
        """create_fill_atomic should atomically update fill, order, and position."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id="test-account-4",
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Create and persist order
            order = Order(
                id="test-order-1",
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("100"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order)

            # Create fill
            fill = Fill(
                id="test-fill-1",
                order_id=order.id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=datetime.now(timezone.utc),
            )

            # Create position for atomic update
            position = Position(
                id=str(uuid4()),
                account_id=account.id,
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
                closed_at=None,
            )

            # Update order with fill info before atomic insert (as OrderManager.process_fill would do)
            order.filled_quantity = Decimal("100")
            order.remaining_quantity = Decimal("0")
            order.avg_fill_price = Decimal("150.00")
            order.commission = Decimal("1.00")
            order.status = OrderStatus.FILLED
            order.filled_at = datetime.now(timezone.utc)
            order.updated_at = datetime.now(timezone.utc)

            # Atomically create fill and update order/position
            result = db.create_fill_atomic(fill, order, position)

            assert result[1] is True  # is_new_fill

            # Verify fill was created
            fills = db.get_fills_for_account(account.id, limit=100)
            assert len(fills) == 1
            assert fills[0].id == fill.id

            # Verify order was updated
            updated_order = db.get_order(order.id)
            assert updated_order is not None
            assert updated_order.filled_quantity == Decimal("100")
            assert updated_order.remaining_quantity == Decimal("0")
            assert updated_order.status == OrderStatus.FILLED
            assert updated_order.avg_fill_price == Decimal("150.00")
            assert updated_order.commission == Decimal("1.00")

            # Verify position was created/updated
            pos = db.get_position(account.id, "AAPL")
            assert pos is not None
            assert pos.quantity == Decimal("100")
            assert pos.avg_entry_price == Decimal("150.00")
            assert pos.is_open is True

        finally:
            cleanup_db_file(db_path, db)


class TestReconciliation:
    """Tests for fill reconciliation with external sources."""

    def test_reconcile_fills_with_external(self):
        """Reconcile local fills with external broker records."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id="test-account-5",
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Create local fills with orders
            order1_id = str(uuid4())
            order2_id = str(uuid4())

            order1 = Order(
                id=order1_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.FILLED,
                filled_quantity=Decimal("100"),
                remaining_quantity=Decimal("0"),
                avg_fill_price=Decimal("150.00"),
                commission=Decimal("1.00"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=datetime.now(timezone.utc),
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            order2 = Order(
                id=order2_id,
                account_id=account.id,
                symbol="GOOGL",
                side=OrderSide.SELL,
                order_type=OrderType.MARKET,
                quantity=Decimal("10"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.FILLED,
                filled_quantity=Decimal("10"),
                remaining_quantity=Decimal("0"),
                avg_fill_price=Decimal("2800.00"),
                commission=Decimal("0.50"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=datetime.now(timezone.utc),
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order1)
            db.create_order(order2)

            fill1 = Fill(
                id=str(uuid4()),
                order_id=order1_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=datetime.now(timezone.utc),
            )
            fill2 = Fill(
                id=str(uuid4()),
                order_id=order2_id,
                account_id=account.id,
                symbol="GOOGL",
                side=OrderSide.SELL,
                quantity=Decimal("10"),
                price=Decimal("2800.00"),
                commission=Decimal("0.50"),
                executed_at=datetime.now(timezone.utc),
            )
            db.create_fill(fill1)
            db.create_fill(fill2)

            # External broker records (matching)
            external_fills = [
                {
                    "order_id": order1_id,
                    "symbol": "AAPL",
                    "side": "BUY",
                    "quantity": "100",
                    "price": "150.00",
                    "commission": "1.00",
                    "executed_at": fill1.executed_at.isoformat() if isinstance(fill1.executed_at, datetime) else fill1.executed_at,
                },
                {
                    "order_id": order2_id,
                    "symbol": "GOOGL",
                    "side": "SELL",
                    "quantity": "10",
                    "price": "2800.00",
                    "commission": "0.50",
                    "executed_at": fill2.executed_at.isoformat() if isinstance(fill2.executed_at, datetime) else fill2.executed_at,
                },
            ]

            result = db.reconcile_fills_with_external(account.id, external_fills)

            # Should have no discrepancies
            assert len(result["discrepancies"]) == 0
            assert len(result["matched"]) == 2

            # Now test with mismatched external data
            external_fills_mismatch = [
                {
                    "order_id": fill1.order_id,
                    "symbol": "AAPL",
                    "side": "BUY",
                    "quantity": "50",  # Different quantity
                    "price": "150.00",
                    "commission": "1.00",
                    "executed_at": fill1.executed_at.isoformat() if isinstance(fill1.executed_at, datetime) else fill1.executed_at,
                },
            ]

            result = db.reconcile_fills_with_external(account.id, external_fills_mismatch)

            assert len(result["discrepancies"]) == 1
            assert result["discrepancies"][0]["type"] == "value_mismatch"

        finally:
            cleanup_db_file(db_path, db)

    def test_get_recent_fills_for_reconciliation(self):
        """Get recent fills for reconciliation."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id="test-account-6",
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Create multiple fills with valid orders
            base_time = datetime.now(timezone.utc)
            for i in range(5):
                order_id = str(uuid4())
                # Create order first
                order = Order(
                    id=order_id,
                    account_id=account.id,
                    symbol="AAPL",
                    side=OrderSide.BUY,
                    order_type=OrderType.MARKET,
                    quantity=Decimal(str(10 * (i + 1))),
                    limit_price=None,
                    stop_price=None,
                    time_in_force=TimeInForce.DAY,
                    status=OrderStatus.SUBMITTED,
                    filled_quantity=Decimal("0"),
                    remaining_quantity=Decimal(str(10 * (i + 1))),
                    avg_fill_price=None,
                    commission=Decimal("0"),
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                    submitted_at=datetime.now(timezone.utc),
                    filled_at=None,
                    cancelled_at=None,
                    rejected_at=None,
                    rejected_reason=None,
                    client_order_id=None,
                    tags=None,
                )
                db.create_order(order)

                fill = Fill(
                    id=str(uuid4()),
                    order_id=order_id,
                    account_id=account.id,
                    symbol="AAPL",
                    side=OrderSide.BUY,
                    quantity=Decimal(str(10 * (i + 1))),
                    price=Decimal("150.00"),
                    commission=Decimal("1.00"),
                    executed_at=base_time,
                )
                db.create_fill(fill)

            # Get recent fills (since 1 day ago)
            since = base_time - timedelta(days=1)
            recent = db.get_recent_fills(account.id, since=since, limit=3)

            assert len(recent) == 3
            # Should be ordered by executed_at desc
            for i in range(len(recent) - 1):
                assert recent[i].executed_at >= recent[i + 1].executed_at

        finally:
            cleanup_db_file(db_path, db)


class TestRecoveryTransactions:
    """Tests for recovery transaction management."""

    def test_recovery_transaction_lifecycle(self):
        """Begin, commit, and rollback recovery transactions."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Create account
            account = Account(
                id="test-account-7",
                name="Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("100000"),
                buying_power=Decimal("200000"),
                margin_used=Decimal("0"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            # Create orders first (required for FK constraint)
            order_id = str(uuid4())
            order = Order(
                id=order_id,
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("100"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order)

            order_id2 = str(uuid4())
            order2 = Order(
                id=order_id2,
                account_id=account.id,
                symbol="GOOGL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("10"),
                limit_price=None,
                stop_price=None,
                time_in_force=TimeInForce.DAY,
                status=OrderStatus.SUBMITTED,
                filled_quantity=Decimal("0"),
                remaining_quantity=Decimal("10"),
                avg_fill_price=None,
                commission=Decimal("0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                submitted_at=datetime.now(timezone.utc),
                filled_at=None,
                cancelled_at=None,
                rejected_at=None,
                rejected_reason=None,
                client_order_id=None,
                tags=None,
            )
            db.create_order(order2)

            # Test 1: Begin recovery transaction, insert directly via connection, commit
            conn = db.begin_recovery_transaction()
            fill_id_1 = str(uuid4())
            executed_at = datetime.now(timezone.utc).isoformat()
            conn.execute("""
                INSERT INTO fills (id, order_id, account_id, symbol, side, quantity, price, commission, slippage, trade_id, executed_at, liquidity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (fill_id_1, order_id, account.id, "AAPL", "BUY", 100.0, 150.0, 1.0, 0.0, None, executed_at, ""))
            db.commit_recovery_transaction(conn)

            # Verify fill persisted
            fills = db.get_fills_for_account(account.id, limit=100)
            assert len(fills) == 1
            assert fills[0].symbol == "AAPL"

            # Test 2: Rollback - begin transaction, insert, rollback
            conn2 = db.begin_recovery_transaction()
            fill_id_2 = str(uuid4())
            executed_at2 = datetime.now(timezone.utc).isoformat()
            conn2.execute("""
                INSERT INTO fills (id, order_id, account_id, symbol, side, quantity, price, commission, slippage, trade_id, executed_at, liquidity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (fill_id_2, order_id2, account.id, "GOOGL", "BUY", 10.0, 2800.0, 0.5, 0.0, None, executed_at2, ""))
            db.rollback_recovery_transaction(conn2)

            # Verify fill2 not persisted (only first fill should exist)
            fills = db.get_fills_for_account(account.id, limit=100)
            assert len(fills) == 1
            assert fills[0].symbol == "AAPL"

        finally:
            cleanup_db_file(db_path, db)


class TestFullRestartRecoveryIntegration:
    """Integration test for full restart recovery scenario."""

    def test_complete_restart_recovery(self):
        """Simulate complete restart: create state, shutdown, restart, verify recovery."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # ===== SESSION 1: Normal trading =====
            account = Account(
                id="test-account-full",
                name="Full Test Account",
                initial_equity=Decimal("100000"),
                cash_balance=Decimal("85000"),
                buying_power=Decimal("170000"),
                margin_used=Decimal("15000"),
                maintenance_margin=Decimal("0"),
                currency="USD",
                leverage=Decimal("1.0"),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                is_active=True,
            )
            db.create_account(account)

            market_data = InMemoryMarketDataProvider()
            market_data.set_price("AAPL", PriceQuote(
                symbol="AAPL", bid=Decimal("154.90"), ask=Decimal("155.10"),
                last=Decimal("155.00"), timestamp=datetime.now(timezone.utc),
            ))

            slippage_model = SlippageModel(SlippageConfig())
            commission_model = CommissionModel(CommissionConfig())
            execution_engine = ExecutionEngine(
                market_data=market_data,
                slippage_model=slippage_model,
                commission_model=commission_model,
            )

            pm = PortfolioManager(market_data=market_data)
            pm.initialize_account(account)

            om = OrderManager(execution_engine, pm, db)
            om.on_order_update = lambda o: db.update_order(o) if o and o.status != OrderStatus.PENDING else (db.create_order(o) if o else None)
            om.on_order_fill = lambda order, fill: db.create_fill_atomic(fill, order, pm.get_position(symbol=fill.symbol))

            trading_config = PaperTradingConfig()
            rm = create_risk_manager(account, pm, trading_config, database=db)

            # Place and fill an order
            order = om.create_order(OrderRequest(
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.BUY,
                order_type=OrderType.MARKET,
                quantity=Decimal("100"),
                time_in_force=TimeInForce.DAY,
            ))
            result = om.submit_order(order.id)

            # Verify state before "restart"
            assert result.status == OrderStatus.FILLED
            positions_before = pm.get_all_positions()
            assert len(positions_before) == 1
            assert positions_before["AAPL"].quantity == Decimal("100")

            fills_before = db.get_fills_for_account(account.id, limit=100)
            assert len(fills_before) == 1

            orders_before = db.list_orders(account.id, status=None, limit=100)
            assert len(orders_before) == 1

            # Save risk state
            rm.update_drawdown()
            rm.save_state()

            # ===== SESSION 2: Restart (new objects, same DB) =====
            market_data2 = InMemoryMarketDataProvider()
            market_data2.set_price("AAPL", PriceQuote(
                symbol="AAPL", bid=Decimal("154.90"), ask=Decimal("155.10"),
                last=Decimal("155.00"), timestamp=datetime.now(timezone.utc),
            ))

            execution_engine2 = ExecutionEngine(
                market_data=market_data2,
                slippage_model=SlippageModel(SlippageConfig()),
                commission_model=CommissionModel(CommissionConfig()),
            )

            pm2 = PortfolioManager(market_data=market_data2)
            pm2.set_database(db)

            # Restore portfolio
            pm2.restore_from_database(account.id)

            om2 = OrderManager(execution_engine2, pm2, db)

            # Restore orders (only active/open orders - filled orders are terminal)
            om2.restore_open_orders(account.id)

            rm2 = create_risk_manager(account, pm2, trading_config, database=db)
            rm2.restore_from_database()

            # Verify recovery
            positions_after = pm2.get_all_positions()
            assert len(positions_after) == 1
            assert positions_after["AAPL"].quantity == Decimal("100")
            # avg_entry_price includes slippage, so it's close to 155.00 but not exact
            assert positions_after["AAPL"].avg_entry_price > Decimal("154.00")
            assert positions_after["AAPL"].avg_entry_price < Decimal("156.00")

            # Filled orders are terminal and not restored to order manager's active orders
            # They exist in the database for audit trail
            orders_after = om2.get_orders(account_id=account.id)
            # The in-memory order manager only has active (open) orders restored
            # Filled orders are not "open" so they won't be in the active orders dict
            # But we can verify the fill exists in the database
            fills_restored = db.get_fills_for_account(account.id, limit=100)
            assert len(fills_restored) == 1
            assert fills_restored[0].symbol == "AAPL"

            # Verify risk state restored
            assert rm2.risk_state.equity == rm.risk_state.equity
            assert rm2.risk_state.peak_equity == rm.risk_state.peak_equity

            # Continue trading after recovery
            order2 = om2.create_order(OrderRequest(
                account_id=account.id,
                symbol="AAPL",
                side=OrderSide.SELL,
                order_type=OrderType.MARKET,
                quantity=Decimal("50"),
                time_in_force=TimeInForce.DAY,
            ))
            result2 = om2.submit_order(order2.id)

            assert result2.status == OrderStatus.FILLED

            # Verify position updated
            final_positions = pm2.get_all_positions()
            assert final_positions["AAPL"].quantity == Decimal("50")

        finally:
            cleanup_db_file(db_path, db)


class TestMigrationFromOldSchema:
    """Test migration from old schema with composite unique index."""

    def test_migration_drops_composite_index_and_allows_different_uuids_same_fields(self):
        """Verify that opening an old-schema DB drops the composite index and accepts different UUIDs with same fields."""
        import sqlite3
        import tempfile
        import os
        from datetime import datetime, timezone
        from decimal import Decimal
        from uuid import uuid4

        # Step 1: Create database with OLD schema (with composite unique index)
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name

        try:
            conn = sqlite3.connect(db_path)

            # Create tables with old schema (composite index)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    initial_equity REAL NOT NULL,
                    cash_balance REAL NOT NULL,
                    buying_power REAL NOT NULL,
                    margin_used REAL NOT NULL DEFAULT 0,
                    maintenance_margin REAL NOT NULL DEFAULT 0,
                    currency TEXT NOT NULL DEFAULT 'USD',
                    leverage REAL NOT NULL DEFAULT 1.0,
                    created_at TIMESTAMP NOT NULL,
                    updated_at TIMESTAMP NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    order_type TEXT NOT NULL,
                    time_in_force TEXT NOT NULL DEFAULT 'DAY',
                    quantity REAL NOT NULL,
                    filled_quantity REAL NOT NULL DEFAULT 0,
                    remaining_quantity REAL NOT NULL,
                    limit_price REAL,
                    stop_price REAL,
                    avg_fill_price REAL,
                    commission REAL NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    submitted_at TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL,
                    filled_at TIMESTAMP,
                    cancelled_at TIMESTAMP,
                    rejected_at TIMESTAMP,
                    rejection_reason TEXT,
                    parent_order_id TEXT,
                    tags_json TEXT,
                    metadata_json TEXT,
                    FOREIGN KEY (account_id) REFERENCES accounts(id),
                    FOREIGN KEY (parent_order_id) REFERENCES orders(id)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS fills (
                    id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    price REAL NOT NULL,
                    commission REAL NOT NULL DEFAULT 0,
                    slippage REAL NOT NULL DEFAULT 0,
                    trade_id TEXT,
                    executed_at TIMESTAMP NOT NULL,
                    liquidity TEXT,
                    FOREIGN KEY (order_id) REFERENCES orders(id),
                    FOREIGN KEY (account_id) REFERENCES accounts(id)
                )
            """)

            # OLD composite unique index
            conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_fills_idempotency
                ON fills (order_id, symbol, side, quantity, price, executed_at)
            """)

            conn.commit()

            # Insert account and order
            account_id = str(uuid4())
            order_id = str(uuid4())
            executed_at = datetime.now(timezone.utc).isoformat()

            now = datetime.now(timezone.utc).isoformat()
            conn.execute("INSERT INTO accounts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (account_id, "Test", 100000, 100000, 200000, 0, 0, "USD", 1.0, now, now, 1))

            conn.execute("""INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (order_id, account_id, "AAPL", "BUY", "MARKET", "DAY", 100, 0, 100, None, None, None, 0, "SUBMITTED",
                 now, now, None, None, None, None, None, None, None))

            conn.commit()

            # Insert first fill
            fill_id_1 = str(uuid4())
            conn.execute("""INSERT INTO fills VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (fill_id_1, order_id, account_id, "AAPL", "BUY", 100, 150.0, 1.0, 0.0, None, executed_at, ""))

            conn.commit()

            # Verify old index exists
            idx = conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='idx_fills_idempotency'").fetchone()
            assert idx is not None, "Old composite index should exist initially"

            conn.close()

            # Step 2: Now open with NEW PaperTradingDatabase code (should drop index on init)
            from app.paper_trading.persistence import PaperTradingDatabase, DatabaseConfig
            from app.paper_trading.models import Fill, Order, OrderSide

            config = DatabaseConfig(path=db_path)
            db = PaperTradingDatabase(config)

            # Verify old index is dropped
            conn2 = sqlite3.connect(db_path)
            idx2 = conn2.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='idx_fills_idempotency'").fetchone()
            conn2.close()
            assert idx2 is None, "Old composite index should be dropped after migration"

            # Step 3: Insert a fill with DIFFERENT fill_id but SAME composite fields via new code
            fill_id_3 = str(uuid4())
            fill3 = Fill(
                id=fill_id_3,
                order_id=order_id,
                account_id=account_id,
                symbol="AAPL",
                side=OrderSide.BUY,
                quantity=Decimal("100"),
                price=Decimal("150.00"),
                commission=Decimal("1.00"),
                executed_at=datetime.now(timezone.utc),
            )

            result = db.create_fill(fill3)
            assert result == fill_id_3, "Third fill should be accepted"

            # Step 4: Verify both fills exist
            fills = db.get_fills_for_account(account_id, limit=100)
            assert len(fills) == 2, "Both fills should exist after migration"

            fill_ids = {f.id for f in fills}
            assert fill_id_1 in fill_ids, "Original fill should exist"
            assert fill_id_3 in fill_ids, "New fill with different UUID should exist"

        finally:
            if os.path.exists(db_path):
                try:
                    os.unlink(db_path)
                except PermissionError:
                    pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])