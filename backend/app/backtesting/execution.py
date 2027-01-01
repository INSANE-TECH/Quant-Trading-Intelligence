"""Day 6: Execution simulation for backtesting."""

from __future__ import annotations

from typing import Optional, Dict, Any
from datetime import datetime

from app.backtesting.config import BacktestConfig
from app.backtesting.models import Order, OrderSide, OrderType, OrderStatus, Fill


def simulate_market_order(
    order: Order,
    bar: Dict[str, Any],
    config: BacktestConfig,
) -> Optional[Fill]:
    """Simulate a market order fill against a bar.

    Applies slippage and commission. Returns None if order rejected.
    """
    price = float(bar["close"])
    qty = order.quantity
    if qty <= 0:
        order.status = OrderStatus.REJECTED
        order.rejection_reason = "non-positive quantity"
        return None
    if qty < config.min_order_qty:
        order.status = OrderStatus.REJECTED
        order.rejection_reason = "below min order qty"
        return None
    # slippage
    if order.side == OrderSide.BUY:
        fill_price = price * (1 + config.slippage_pct)
    else:
        fill_price = price * (1 - config.slippage_pct)
    commission = fill_price * qty * config.commission_rate
    slippage_cost = abs(fill_price - price) * qty
    fill = Fill(
        fill_id=f"fill_{order.order_id}",
        order_id=order.order_id,
        symbol=order.symbol,
        side=order.side,
        quantity=qty,
        price=fill_price,
        commission=commission,
        slippage=slippage_cost,
        timestamp=datetime.fromisoformat(str(bar["trading_date"])) if not isinstance(bar["trading_date"], datetime) else bar["trading_date"],
    )
    order.status = OrderStatus.FILLED
    order.filled_price = fill_price
    order.filled_qty = qty
    order.commission = commission
    order.slippage = slippage_cost
    return fill


def check_stop_take_profit(
    position_side: str,
    bar: Dict[str, Any],
    stop_loss: float,
    take_profit: float,
) -> Optional[str]:
    """Check if bar triggers stop-loss or take-profit.

    Conservative: if both triggered in same bar, stop-loss wins.
    Returns 'stop' or 'target' or None.
    """
    high = float(bar["high"])
    low = float(bar["low"])
    if position_side == "LONG":
        stop_hit = low <= stop_loss
        target_hit = high >= take_profit
    else:
        stop_hit = high >= stop_loss
        target_hit = low <= take_profit
    if stop_hit and target_hit:
        return "stop"  # conservative
    if stop_hit:
        return "stop"
    if target_hit:
        return "target"
    return None
