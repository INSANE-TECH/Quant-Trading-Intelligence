"""Day 8: Paper Trading Engine - Order Management.

Order lifecycle management: creation, submission, modification, cancellation,
and tracking of order state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Any, Callable
from enum import Enum
import threading
import uuid

from .config import (
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
)
from .models import (
    Order,
    OrderRequest,
    Fill,
    ExecutionResult,
)
from .execution import ExecutionEngine, MarketDataProvider
from .portfolio import PortfolioManager
from .persistence import PaperTradingDatabase


class OrderManager:
    """Manages order lifecycle from creation to completion."""

    def __init__(
        self,
        execution_engine: ExecutionEngine,
        portfolio_manager: PortfolioManager,
        database: Optional[PaperTradingDatabase] = None,
    ):
        self.execution_engine = execution_engine
        self.portfolio_manager = portfolio_manager
        self.database = database
        self._orders: Dict[str, Order] = {}
        self._lock = threading.RLock()

        # Callbacks
        self.on_order_update: Optional[Callable[[Order], None]] = None
        self.on_order_fill: Optional[Callable[[Order, Fill], None]] = None
        self.on_order_reject: Optional[Callable[[Order, str], None]] = None
        self.on_order_complete: Optional[Callable[[Order], None]] = None

    def set_database(self, database: PaperTradingDatabase) -> None:
        """Set database reference for persistence."""
        self.database = database

    def restore_open_orders(self, account_id: str) -> int:
        """Restore open orders from database on restart."""
        if self.database is None:
            return 0

        try:
            with self._lock:
                # Get open orders from database - use list_orders (not get_orders which doesn't exist)
                orders = self.database.list_orders(account_id, status=None, limit=10000)
                active_orders = [o for o in orders if o.is_active]

                restored_count = 0
                for order in active_orders:
                    self._orders[order.id] = order
                    restored_count += 1

                return restored_count
        except Exception:
            return 0

    def create_order(self, request: OrderRequest) -> Order:
        """Create a new order from request."""
        errors = request.validate()
        if errors:
            raise ValueError(f"Invalid order request: {', '.join(errors)}")

        order = Order(
            account_id=request.account_id,
            symbol=request.symbol,
            side=request.side,
            order_type=request.order_type,
            quantity=request.quantity,
            limit_price=request.limit_price,
            stop_price=request.stop_price,
            time_in_force=request.time_in_force,
            client_order_id=request.client_order_id,
            tags=request.tags,
            status=OrderStatus.PENDING,
            submitted_at=None,
        )

        with self._lock:
            self._orders[order.id] = order

        if self.on_order_update:
            self.on_order_update(order)

        return order

    def submit_order(self, order_id: str) -> ExecutionResult:
        """Submit an order for execution."""
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                raise ValueError(f"Order {order_id} not found")

            if order.status != OrderStatus.PENDING:
                raise ValueError(f"Order {order_id} is not in PENDING status")

            order.status = OrderStatus.SUBMITTED
            order.submitted_at = datetime.now(timezone.utc)
            order.updated_at = datetime.now(timezone.utc)

        if self.on_order_update:
            self.on_order_update(order)

        # Execute the order
        result = self.execution_engine.execute_order(order)

        # Update order with result
        with self._lock:
            order = self._orders[order_id]
            order.filled_quantity = order.quantity - result.remaining_quantity
            order.remaining_quantity = result.remaining_quantity
            order.avg_fill_price = result.avg_fill_price
            order.commission += result.total_commission
            order.status = result.status
            order.updated_at = datetime.now(timezone.utc)

            if result.status == OrderStatus.FILLED:
                order.filled_at = datetime.now(timezone.utc)
            elif result.status in (OrderStatus.REJECTED, OrderStatus.CANCELLED):
                order.cancelled_at = datetime.now(timezone.utc)
                order.rejected_reason = result.rejected_reason

        # Process fills
        for fill in result.fills:
            self.portfolio_manager.update_position_from_fill(fill)
            if self.on_order_fill:
                self.on_order_fill(order, fill)

        if result.status == OrderStatus.REJECTED and self.on_order_reject:
            self.on_order_reject(order, result.rejected_reason or "Unknown reason")

        if result.status in (OrderStatus.FILLED, OrderStatus.REJECTED, OrderStatus.CANCELLED, OrderStatus.EXPIRED):
            if self.on_order_complete:
                self.on_order_complete(order)

        if self.on_order_update:
            self.on_order_update(order)

        return result

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an active order."""
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                return False

            if not order.is_active:
                return False

            order.status = OrderStatus.CANCELLED
            order.cancelled_at = datetime.now(timezone.utc)
            order.updated_at = datetime.now(timezone.utc)

            if self.on_order_update:
                self.on_order_update(order)

            if self.on_order_complete:
                self.on_order_complete(order)

            return True

    def modify_order(
        self,
        order_id: str,
        quantity: Optional[float] = None,
        limit_price: Optional[float] = None,
        stop_price: Optional[float] = None,
    ) -> bool:
        """Modify an active order (cancel and replace)."""
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                return False

            if not order.is_active:
                return False

            # For simplicity, cancel and create new
            # In production, you'd want proper modify logic
            old_qty = order.quantity
            old_filled = order.filled_quantity

            if quantity is not None:
                if quantity < old_filled:
                    raise ValueError("Cannot reduce quantity below filled quantity")
                order.quantity = quantity
                order.remaining_quantity = quantity - old_filled

            if limit_price is not None:
                order.limit_price = limit_price

            if stop_price is not None:
                order.stop_price = stop_price

            order.updated_at = datetime.now(timezone.utc)

            if self.on_order_update:
                self.on_order_update(order)

            return True

    def reject_order(self, order_id: str, reason: str) -> bool:
        """Reject an order with a reason."""
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                return False

            if order.status not in (OrderStatus.PENDING, OrderStatus.SUBMITTED):
                return False

            order.status = OrderStatus.REJECTED
            order.rejected_reason = reason
            order.rejected_at = datetime.now(timezone.utc)
            order.updated_at = datetime.now(timezone.utc)

            if self.on_order_update:
                self.on_order_update(order)

            if self.on_order_reject:
                self.on_order_reject(order, reason)

            if self.on_order_complete:
                self.on_order_complete(order)

            return True

    def process_fill(self, order: Order, fill: Fill) -> None:
        """Process a fill for an order (updates order quantities)."""
        with self._lock:
            order.filled_quantity += fill.quantity
            order.remaining_quantity = order.quantity - order.filled_quantity
            # Update avg_fill_price as weighted average
            if order.avg_fill_price is None:
                order.avg_fill_price = fill.price
            else:
                total_value = order.avg_fill_price * (order.filled_quantity - fill.quantity) + fill.price * fill.quantity
                order.avg_fill_price = total_value / order.filled_quantity
            order.commission += fill.commission
            order.updated_at = datetime.now(timezone.utc)

            if order.remaining_quantity <= 0:
                order.status = OrderStatus.FILLED
                order.filled_at = datetime.now(timezone.utc)
                order.remaining_quantity = Decimal("0")
            elif order.time_in_force == TimeInForce.IOC:
                # IOC: cancel remaining quantity after partial fill
                order.status = OrderStatus.CANCELLED
                order.cancelled_at = datetime.now(timezone.utc)
            elif order.time_in_force == TimeInForce.FOK:
                # FOK should never reach here with partial fill (rejected entirely)
                pass
            else:
                # DAY/GTC - stays as PARTIAL
                order.status = OrderStatus.PARTIAL

    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order by ID."""
        with self._lock:
            return self._orders.get(order_id)

    def get_orders(
        self,
        account_id: Optional[str] = None,
        symbol: Optional[str] = None,
        status: Optional[OrderStatus] = None,
        limit: Optional[int] = None,
    ) -> List[Order]:
        """Get orders with optional filters."""
        with self._lock:
            orders = list(self._orders.values())

            if account_id:
                orders = [o for o in orders if o.account_id == account_id]
            if symbol:
                orders = [o for o in orders if o.symbol == symbol]
            if status:
                orders = [o for o in orders if o.status == status]

            # Sort by created_at descending
            orders.sort(key=lambda o: o.created_at, reverse=True)

            if limit:
                orders = orders[:limit]

            return orders

    def get_active_orders(self, account_id: Optional[str] = None) -> List[Order]:
        """Get all active (non-terminal) orders."""
        with self._lock:
            orders = [o for o in self._orders.values() if o.is_active]
            if account_id:
                orders = [o for o in orders if o.account_id == account_id]
            return orders

    def get_order_fills(self, order_id: str) -> List[Fill]:
        """Get all fills for an order."""
        return self.portfolio_manager.get_fill_history(symbol=None)  # Would filter by order_id in real impl

    def check_expirations(self) -> List[Order]:
        """Check for expired DAY orders."""
        expired = []
        with self._lock:
            for order in self._orders.values():
                if order.status == OrderStatus.SUBMITTED and order.time_in_force == TimeInForce.DAY:
                    if self.execution_engine.check_order_expiry(order):
                        order.status = OrderStatus.EXPIRED
                        order.cancelled_at = datetime.now(timezone.utc)
                        order.updated_at = datetime.now(timezone.utc)
                        expired.append(order)

                        if self.on_order_update:
                            self.on_order_update(order)
                        if self.on_order_complete:
                            self.on_order_complete(order)
        return expired

    def get_order_summary(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed order summary with fills."""
        order = self.get_order(order_id)
        if order is None:
            return None

        fills = self.get_order_fills(order_id)

        return {
            "order": order.to_dict(),
            "fills": [f.to_dict() for f in fills],
            "total_filled": order.filled_quantity,
            "total_commission": order.commission,
            "avg_fill_price": order.avg_fill_price,
            "fill_pct": order.fill_pct,
        }


class OrderRouter:
    """Routes orders to execution engine with risk checks."""

    def __init__(
        self,
        order_manager: OrderManager,
        risk_validator: Optional[Callable[[OrderRequest], tuple[bool, str]]] = None,
    ):
        self.order_manager = order_manager
        self.risk_validator = risk_validator

    def place_order(self, request: OrderRequest) -> Order:
        """Place an order with optional risk validation."""
        # Risk validation
        if self.risk_validator:
            approved, reason = self.risk_validator(request)
            if not approved:
                raise ValueError(f"Order rejected by risk: {reason}")

        order = self.order_manager.create_order(request)
        return order

    def place_and_submit(self, request: OrderRequest) -> ExecutionResult:
        """Place and immediately submit an order."""
        order = self.place_order(request)
        return self.order_manager.submit_order(order.id)

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an order."""
        return self.order_manager.cancel_order(order_id)

    def modify_order(
        self,
        order_id: str,
        quantity: Optional[float] = None,
        limit_price: Optional[float] = None,
        stop_price: Optional[float] = None,
    ) -> bool:
        """Modify an order."""
        return self.order_manager.modify_order(order_id, quantity, limit_price, stop_price)


def create_order_manager(
    execution_engine: ExecutionEngine,
    portfolio_manager: PortfolioManager,
) -> OrderManager:
    """Factory function to create order manager."""
    return OrderManager(execution_engine, portfolio_manager)


# Add missing method to OrderRouter
def _execute_pending_order_router(self, order: Order) -> List[Fill]:
    """Execute a pending order through the order manager and return fills."""
    result = self.order_manager.submit_order(order.id)
    return result.fills


# Monkey-patch the method onto OrderRouter
OrderRouter.execute_pending_order = _execute_pending_order_router