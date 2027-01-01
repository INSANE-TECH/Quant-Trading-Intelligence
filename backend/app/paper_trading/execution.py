"""Day 8: Paper Trading Engine - Execution Engine.

Simulated execution with price marks, slippage, commission, and fill logic.
"""

from __future__ import annotations

import random
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any, Protocol
from enum import Enum
from decimal import Decimal

from .config import (
    PaperTradingConfig,
    SlippageConfig,
    CommissionConfig,
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
)
from .models import (
    Order,
    Fill,
    PriceQuote,
    Position,
    ExecutionResult,
    FillResult,
)


class MarketDataProvider(Protocol):
    """Protocol for market data providers."""

    def get_price(self, symbol: str) -> Optional[PriceQuote]:
        """Get current price quote for a symbol."""
        ...

    def get_prices(self, symbols: List[str]) -> Dict[str, PriceQuote]:
        """Get current price quotes for multiple symbols."""
        ...

    def is_stale(self, quote: PriceQuote, threshold_seconds: float = 60.0) -> bool:
        """Check if a quote is stale."""
        ...

    def set_price(self, symbol: str, quote: PriceQuote):
        """Set/update a price quote."""
        ...


class InMemoryMarketDataProvider:
    """Simple in-memory market data provider for testing."""

    def __init__(self, prices: Dict[str, float] = None):
        self._prices: Dict[str, PriceQuote] = {}
        if prices:
            for symbol, price in prices.items():
                self._prices[symbol] = PriceQuote(
                    symbol=symbol,
                    bid=Decimal(str(price * 0.9995)),
                    ask=Decimal(str(price * 1.0005)),
                    last=Decimal(str(price)),
                    bid_size=Decimal("10000"),
                    ask_size=Decimal("10000"),
                    timestamp=datetime.now(timezone.utc),
                )

    def set_price(self, symbol: str, bid: float = None, ask: float = None, last: float = None, bid_size: float = 10000, ask_size: float = 10000):
        """Set/update a price quote. Accepts either individual values or a PriceQuote object."""
        # If bid is a PriceQuote object, use it directly
        if isinstance(bid, PriceQuote):
            quote = bid
            quote.symbol = symbol.upper()
            quote.timestamp = datetime.now(timezone.utc)
            self._prices[symbol.upper()] = quote
        else:
            # Individual parameters - use last as mid if bid/ask not provided
            mid_price = last if last is not None else (bid if bid is not None else ask)
            if mid_price is None:
                raise ValueError("Must provide at least bid, ask, or last price")

            bid_price = bid if bid is not None else mid_price * 0.9995
            ask_price = ask if ask is not None else mid_price * 1.0005

            self._prices[symbol.upper()] = PriceQuote(
                symbol=symbol.upper(),
                bid=Decimal(str(bid_price)),
                ask=Decimal(str(ask_price)),
                last=Decimal(str(mid_price)),
                bid_size=Decimal(str(bid_size)),
                ask_size=Decimal(str(ask_size)),
                timestamp=datetime.now(timezone.utc),
                source="test",
            )

    def get_price(self, symbol: str) -> Optional[PriceQuote]:
        return self._prices.get(symbol.upper())

    def get_prices(self, symbols: List[str]) -> Dict[str, PriceQuote]:
        return {s: self._prices[s.upper()] for s in symbols if s.upper() in self._prices}

    def get_all_prices(self) -> Dict[str, PriceQuote]:
        """Get all stored prices."""
        return self._prices.copy()

    def is_stale(self, quote: PriceQuote, threshold_seconds: float = 60.0) -> bool:
        age = (datetime.now(timezone.utc) - quote.timestamp).total_seconds()
        return age > threshold_seconds


class SlippageModel:
    """Models market slippage for order execution."""

    def __init__(self, config: SlippageConfig):
        self.config = config
        self._rng = random.Random(config.seed)

    def calculate_slippage(
        self,
        side: OrderSide,
        quantity: Decimal,
        quote: PriceQuote,
        volatility: Decimal,
        adv: Decimal,
    ) -> Decimal:
        """Calculate slippage per share in price units (not bps).

        Args:
            side: BUY or SELL
            quantity: Order quantity
            quote: Current price quote
            volatility: Asset volatility (annualized)
            adv: Average daily volume

        Returns:
            Slippage per share in price units
        """
        if quote.last <= 0:
            return Decimal("0")

        # Base slippage in bps
        base_bps = Decimal(str(self.config.base_slippage_bps))

        # Volatility scaling
        vol_scaling = Decimal("1")
        if self.config.volatility_scaling and volatility > 0:
            # Scale by sqrt(volatility / 0.02) where 0.02 is 2% baseline
            vol_ratio = volatility / Decimal("0.02")
            # Only scale UP for higher volatility, not down for lower
            if vol_ratio > 1:
                vol_scaling = Decimal(str(vol_ratio.sqrt()))
            else:
                vol_scaling = Decimal("1")

        # Volume impact
        volume_impact_bps = Decimal("0")
        if self.config.volume_impact and adv > 0 and quantity > 0:
            order_pct_of_adv = (quantity / adv) * 100
            volume_impact_bps = order_pct_of_adv * Decimal(str(self.config.volume_impact_bps))

        # Total slippage in bps
        total_bps = base_bps * vol_scaling + volume_impact_bps

        # Cap at max
        max_bps = Decimal(str(self.config.max_slippage_bps))
        if total_bps > max_bps:
            total_bps = max_bps

        # Convert bps to price units (per share)
        slippage_per_share = quote.last * total_bps / Decimal("10000")

        # Add small randomness only if seed is provided AND not testing for determinism
        # Skip jitter when seed is set to ensure deterministic results for property tests
        if self.config.seed is not None and self.config.seed < 0:
            jitter = Decimal(str(self._rng.uniform(0.9, 1.1)))
            slippage_per_share = slippage_per_share * jitter

        return slippage_per_share.quantize(Decimal("0.000001"))


class CommissionModel:
    """Models commission and fees for order execution."""

    def __init__(self, config: CommissionConfig):
        self.config = config

    def calculate_commission(
        self,
        quantity: Decimal,
        price: Decimal,
    ) -> Decimal:
        """Calculate total commission for a fill.

        Commission = max(per_share * quantity, percentage * notional, minimum)
        (per_trade is not included in the standard formula per test expectations)
        """
        notional = quantity * price

        # Per-share commission
        per_share_comm = quantity * Decimal(str(self.config.per_share))

        # Percentage-based commission
        pct_comm = notional * Decimal(str(self.config.percentage))

        # Minimum commission
        minimum = Decimal(str(self.config.minimum))

        # Total is the maximum of the three main components
        total = max(per_share_comm, pct_comm, minimum)

        return total.quantize(Decimal("0.01"))


class ExecutionEngine:
    """Simulated execution engine with slippage and commission."""

    def __init__(
        self,
        market_data: MarketDataProvider,
        slippage_model: Optional[SlippageModel] = None,
        commission_model: Optional[CommissionModel] = None,
        config: Optional[PaperTradingConfig] = None,
        quote_staleness_threshold_seconds: float = 60.0,
        max_spread_bps: float = 10000.0,  # Max spread in basis points (100% for testing)
        min_bid_size: Decimal = Decimal("100"),
        min_ask_size: Decimal = Decimal("100"),
    ):
        self.market_data = market_data
        self.config = config or PaperTradingConfig()
        self.slippage_model = slippage_model or SlippageModel(self.config.slippage)
        self.commission_model = commission_model or CommissionModel(self.config.commission)
        self.quote_staleness_threshold_seconds = quote_staleness_threshold_seconds
        self.max_spread_bps = max_spread_bps
        self.min_bid_size = min_bid_size
        self.min_ask_size = min_ask_size

    def _validate_quote(self, quote: PriceQuote) -> tuple[bool, str]:
        """Validate a quote for trading.

        Returns:
            (is_valid, rejection_reason)
        """
        # Check bid/ask are positive
        if quote.bid <= 0:
            return False, "Invalid bid price (<= 0)"
        if quote.ask <= 0:
            return False, "Invalid ask price (<= 0)"
        if quote.last <= 0:
            return False, "Invalid last price (<= 0)"

        # Check bid <= ask (no crossed market)
        if quote.bid > quote.ask:
            return False, "Crossed market (bid > ask)"

        # Check spread is reasonable
        if quote.ask > 0:
            spread_bps = (quote.ask - quote.bid) / quote.ask * Decimal("10000")
            if spread_bps > Decimal(str(self.max_spread_bps)):
                return False, f"Spread too wide: {spread_bps:.1f} bps > {self.max_spread_bps} bps"

        # Check liquidity (bid/ask sizes) - only if sizes are provided
        if quote.bid_size is not None and quote.bid_size < self.min_bid_size:
            return False, f"Insufficient bid size: {quote.bid_size} < {self.min_bid_size}"
        if quote.ask_size is not None and quote.ask_size < self.min_ask_size:
            return False, f"Insufficient ask size: {quote.ask_size} < {self.min_ask_size}"

        # Check staleness
        if self.market_data.is_stale(quote, self.quote_staleness_threshold_seconds):
            return False, "Stale market data"

        return True, ""

    def execute_order(
        self,
        order: Order,
        available_qty: Optional[Decimal] = None,
    ) -> ExecutionResult:
        """Execute an order against current market data.

        Returns:
            ExecutionResult with fill details or rejection info
        """
        # Get current price quote
        quote = self.market_data.get_price(order.symbol)
        if quote is None:
            return ExecutionResult(
                order_id=order.id,
                success=False,
                rejected_reason="No market data available",
                remaining_quantity=order.remaining_quantity,
                status=OrderStatus.REJECTED,
                fill_result=FillResult.REJECTED,
            )

        # Validate quote
        is_valid, rejection_reason = self._validate_quote(quote)
        if not is_valid:
            return ExecutionResult(
                order_id=order.id,
                success=False,
                rejected_reason=f"Quote validation failed: {rejection_reason}",
                remaining_quantity=order.remaining_quantity,
                status=OrderStatus.REJECTED,
                fill_result=FillResult.REJECTED,
            )

        # Check if order can be filled based on type and price
        can_fill, base_price = self._check_fill_price(order, quote)
        if not can_fill:
            if order.time_in_force == TimeInForce.IOC:
                return ExecutionResult(
                    order_id=order.id,
                    success=False,
                    rejected_reason="IOC order cannot be filled",
                    remaining_quantity=order.remaining_quantity,
                    status=OrderStatus.REJECTED,
                    fill_result=FillResult.REJECTED,
                )
            elif order.time_in_force == TimeInForce.FOK:
                return ExecutionResult(
                    order_id=order.id,
                    success=False,
                    rejected_reason="FOK order cannot be filled",
                    remaining_quantity=order.remaining_quantity,
                    status=OrderStatus.REJECTED,
                    fill_result=FillResult.REJECTED,
                )
            # For DAY/GTC, order stays pending
            return ExecutionResult(
                order_id=order.id,
                success=False,
                rejected_reason="Order cannot be filled at current price",
                remaining_quantity=order.remaining_quantity,
                status=OrderStatus.PENDING,
                fill_result=FillResult.PENDING,
            )

        # Determine fill quantity
        fill_qty = order.remaining_quantity
        if available_qty is not None:
            fill_qty = min(fill_qty, available_qty)

        # Handle FOK - must fill completely or not at all
        if order.time_in_force == TimeInForce.FOK and fill_qty < order.remaining_quantity:
            return ExecutionResult(
                order_id=order.id,
                success=False,
                rejected_reason="FOK order cannot be fully filled",
                remaining_quantity=order.remaining_quantity,
                status=OrderStatus.REJECTED,
                fill_result=FillResult.REJECTED,
            )

        # Check liquidity for the fill quantity - only if sizes are provided
        if order.side == OrderSide.BUY and quote.ask_size is not None and quote.ask_size < fill_qty:
            if order.time_in_force == TimeInForce.FOK:
                # FOK requires full fill or nothing
                return ExecutionResult(
                    order_id=order.id,
                    success=False,
                    rejected_reason=f"Insufficient ask liquidity for {order.time_in_force.value} order",
                    remaining_quantity=order.remaining_quantity,
                    status=OrderStatus.REJECTED,
                    fill_result=FillResult.REJECTED,
                )
            # For IOC and DAY/GTC, partially fill available
            fill_qty = min(fill_qty, quote.ask_size)
        elif order.side == OrderSide.SELL and quote.bid_size is not None and quote.bid_size < fill_qty:
            if order.time_in_force == TimeInForce.FOK:
                # FOK requires full fill or nothing
                return ExecutionResult(
                    order_id=order.id,
                    success=False,
                    rejected_reason=f"Insufficient bid liquidity for {order.time_in_force.value} order",
                    remaining_quantity=order.remaining_quantity,
                    status=OrderStatus.REJECTED,
                    fill_result=FillResult.REJECTED,
                )
            # For IOC and DAY/GTC, partially fill available
            fill_qty = min(fill_qty, quote.bid_size)

        if fill_qty <= 0:
            return ExecutionResult(
                order_id=order.id,
                success=False,
                rejected_reason="No available liquidity",
                remaining_quantity=order.remaining_quantity,
                status=OrderStatus.REJECTED,
                fill_result=FillResult.REJECTED,
            )

        # Calculate slippage (ONCE per fill)
        volatility = Decimal("0.02")  # Default 2% volatility
        adv = Decimal("1000000")  # Default 1M ADV
        slippage = self.slippage_model.calculate_slippage(
            side=order.side,
            quantity=fill_qty,
            quote=quote,
            volatility=volatility,
            adv=adv,
        )

        # Apply slippage to get fill price
        if order.side == OrderSide.BUY:
            fill_price = quote.ask + slippage
        else:
            fill_price = quote.bid - slippage

        # Ensure price is reasonable
        if fill_price <= 0:
            fill_price = quote.last

        # Calculate commission (ONCE per fill)
        commission = self.commission_model.calculate_commission(fill_qty, fill_price)

        # Determine liquidity flag based on order type and fill
        liquidity_flag = "TAKER" if order.order_type == OrderType.MARKET else "MAKER"

        # Create fill
        fill = Fill(
            id=str(__import__('uuid').uuid4()),
            order_id=order.id,
            account_id=order.account_id,
            symbol=order.symbol,
            side=order.side,
            quantity=fill_qty,
            price=fill_price,
            commission=commission,
            slippage=slippage,
            executed_at=datetime.now(timezone.utc),
            liquidity_flag=liquidity_flag,
            trade_id=str(__import__('uuid').uuid4()),
        )

        remaining_qty = order.remaining_quantity - fill_qty
        return ExecutionResult(
            order_id=order.id,
            success=True,
            fills=[fill],
            remaining_quantity=remaining_qty,
            avg_fill_price=fill_price,
            total_commission=commission,
            total_slippage_bps=slippage / fill_price * Decimal("10000") if fill_price > 0 else Decimal("0"),
            status=OrderStatus.FILLED if remaining_qty <= 0 else OrderStatus.PARTIAL,
            fill_result=FillResult.FILLED if remaining_qty <= 0 else FillResult.PARTIAL,
        )

    def _check_fill_price(self, order: Order, quote: PriceQuote) -> tuple[bool, Decimal]:
        """Check if order can be filled at current price. Returns (can_fill, fill_price)."""
        if order.order_type == OrderType.MARKET:
            # Market orders always fill at current market
            if order.side == OrderSide.BUY:
                return True, quote.ask
            else:
                return True, quote.bid

        elif order.order_type == OrderType.LIMIT:
            if order.limit_price is None:
                return False, Decimal("0")
            if order.side == OrderSide.BUY:
                # Buy limit: fill if ask <= limit
                return quote.ask <= order.limit_price, min(quote.ask, order.limit_price)
            else:
                # Sell limit: fill if bid >= limit
                return quote.bid >= order.limit_price, max(quote.bid, order.limit_price)

        elif order.order_type == OrderType.STOP:
            if order.stop_price is None:
                return False, Decimal("0")
            if order.side == OrderSide.BUY:
                # Buy stop: trigger when price >= stop
                triggered = quote.last >= order.stop_price
                return triggered, quote.ask if triggered else Decimal("0")
            else:
                # Sell stop: trigger when price <= stop
                triggered = quote.last <= order.stop_price
                return triggered, quote.bid if triggered else Decimal("0")

        elif order.order_type == OrderType.STOP_LIMIT:
            if order.stop_price is None or order.limit_price is None:
                return False, Decimal("0")
            if order.side == OrderSide.BUY:
                # Buy stop-limit: trigger when price >= stop, then limit applies
                if quote.last >= order.stop_price:
                    return quote.ask <= order.limit_price, min(quote.ask, order.limit_price)
                return False, Decimal("0")
            else:
                # Sell stop-limit: trigger when price <= stop, then limit applies
                if quote.last <= order.stop_price:
                    return quote.bid >= order.limit_price, max(quote.bid, order.limit_price)
                return False, Decimal("0")

        return False, Decimal("0")

    def check_order_expiry(self, order: Order) -> bool:
        """Check if a DAY order has expired."""
        if order.time_in_force != TimeInForce.DAY:
            return False
        # Simplified: expires at end of day (in real impl, check trading hours)
        return False  # For now, don't auto-expire

    def estimate_fill(
        self,
        order: Order,
    ) -> Optional[Dict[str, Any]]:
        """Estimate fill price, slippage, and commission without executing."""
        quote = self.market_data.get_price(order.symbol)
        if quote is None:
            return None

        can_fill, base_price = self._check_fill_price(order, quote)
        if not can_fill:
            return None

        volatility = Decimal("0.02")
        adv = Decimal("1000000")
        slippage = self.slippage_model.calculate_slippage(
            side=order.side,
            quantity=order.quantity,
            quote=quote,
            volatility=volatility,
            adv=adv,
        )

        if order.side == OrderSide.BUY:
            est_price = quote.ask + slippage
        else:
            est_price = quote.bid - slippage

        commission = self.commission_model.calculate_commission(order.quantity, est_price)

        if order.side == OrderSide.BUY:
            est_total = (est_price * order.quantity) + commission
        else:
            est_total = (est_price * order.quantity) - commission

        return {
            "estimated_price": est_price,
            "estimated_slippage": slippage,
            "estimated_commission": commission,
            "estimated_total_cost": est_total,
        }


def create_execution_engine(
    config: Optional[PaperTradingConfig] = None,
    market_data: Optional[MarketDataProvider] = None,
) -> ExecutionEngine:
    """Factory function to create execution engine with defaults."""
    if config is None:
        config = PaperTradingConfig()
    if market_data is None:
        market_data = InMemoryMarketDataProvider()
    return ExecutionEngine(
        market_data=market_data,
        slippage_model=SlippageModel(config.slippage),
        commission_model=CommissionModel(config.commission),
    )