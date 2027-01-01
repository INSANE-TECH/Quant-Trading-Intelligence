"""Day 8: Paper Trading Engine - Data Models.

Core data structures for accounts, orders, fills, positions, and portfolio state.
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, date, timezone
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional, Any
import json
import uuid


# Re-export enums from config for convenience
from .config import (
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
    PaperTradingConfig,
)

# Define FillResult here for ExecutionResult compatibility
from enum import Enum

class FillResult(Enum):
    """Result of a fill attempt."""
    FILLED = "FILLED"
    PARTIAL = "PARTIAL"
    REJECTED = "REJECTED"
    PENDING = "PENDING"
    EXPIRED = "EXPIRED"


@dataclass
class PriceQuote:
    """Market price quote with metadata."""
    symbol: str
    bid: Decimal
    ask: Decimal
    last: Decimal
    timestamp: datetime
    bid_size: Optional[Decimal] = None
    ask_size: Optional[Decimal] = None
    volume: Optional[int] = None
    source: str = "TEST"

    def __post_init__(self):
        """Convert numeric fields to Decimal to ensure type consistency."""
        if not isinstance(self.bid, Decimal):
            self.bid = Decimal(str(self.bid))
        if not isinstance(self.ask, Decimal):
            self.ask = Decimal(str(self.ask))
        if not isinstance(self.last, Decimal):
            self.last = Decimal(str(self.last))
        if self.bid_size is not None and not isinstance(self.bid_size, Decimal):
            self.bid_size = Decimal(str(self.bid_size))
        if self.ask_size is not None and not isinstance(self.ask_size, Decimal):
            self.ask_size = Decimal(str(self.ask_size))

    @property
    def mid(self) -> Decimal:
        """Mid price."""
        return (self.bid + self.ask) / 2

    @property
    def mid_price(self) -> Decimal:
        """Mid price (alias for compatibility)."""
        return self.mid

    @property
    def spread(self) -> Decimal:
        """Bid-ask spread."""
        return self.ask - self.bid

    @property
    def spread_bps(self) -> Decimal:
        """Spread in basis points."""
        if self.mid > 0:
            return (self.spread / self.mid) * 10000
        return Decimal("0")

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["timestamp"] = self.timestamp.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PriceQuote":
        ts = d["timestamp"]
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)
        return cls(**{**d, "timestamp": ts})


@dataclass
class Account:
    """Paper trading account."""
    id: str
    name: str
    initial_equity: Decimal = Decimal("100000")
    cash_balance: Decimal = Decimal("100000")
    buying_power: Decimal = Decimal("100000")
    margin_used: Decimal = Decimal("0")
    maintenance_margin: Decimal = Decimal("0")
    currency: str = "USD"
    leverage: Decimal = Decimal("1.0")
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    config: Optional[PaperTradingConfig] = None
    unrealized_pnl: Decimal = Decimal("0")
    realized_pnl: Decimal = Decimal("0")
    peak_equity: Decimal = Decimal("100000")
    is_active: bool = True

    @property
    def equity(self) -> Decimal:
        """Current equity (cash + unrealized P&L)."""
        return self.cash_balance + self.unrealized_pnl

    @property
    def effective_equity(self) -> Decimal:
        """Equity including unrealized P&L."""
        return self.cash_balance + self.unrealized_pnl

    @property
    def total_return_pct(self) -> Decimal:
        """Total return percentage."""
        if self.initial_equity > 0:
            return ((self.effective_equity - self.initial_equity) / self.initial_equity) * 100
        return Decimal("0")

    @property
    def daily_pnl(self) -> Decimal:
        """Daily P&L (unrealized + realized)."""
        return self.unrealized_pnl + self.realized_pnl

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["created_at"] = self.created_at.isoformat()
        d["updated_at"] = self.updated_at.isoformat()
        d["effective_equity"] = str(self.effective_equity)
        d["total_return_pct"] = str(self.total_return_pct)
        d["daily_pnl"] = str(self.daily_pnl)
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Account":
        for key in ["created_at", "updated_at"]:
            if key in d and isinstance(d[key], str):
                d[key] = datetime.fromisoformat(d[key])
        # Remove computed fields
        d.pop("effective_equity", None)
        d.pop("total_return_pct", None)
        d.pop("daily_pnl", None)
        d.pop("equity", None)
        # Convert Decimal fields
        for key in ["initial_equity", "cash_balance", "buying_power", "margin_used", "maintenance_margin", "leverage", "unrealized_pnl", "realized_pnl", "peak_equity"]:
            if key in d and isinstance(d[key], str):
                d[key] = Decimal(d[key])
        return cls(**d)


@dataclass
class Order:
    """Paper trading order."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    account_id: str = ""
    symbol: str = ""
    side: OrderSide = OrderSide.BUY
    order_type: OrderType = OrderType.MARKET
    quantity: Decimal = Decimal("0")
    filled_quantity: Decimal = Decimal("0")
    remaining_quantity: Decimal = Decimal("0")
    limit_price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None
    time_in_force: TimeInForce = TimeInForce.DAY
    status: OrderStatus = OrderStatus.PENDING
    avg_fill_price: Decimal = Decimal("0")
    commission: Decimal = Decimal("0")
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    submitted_at: Optional[datetime] = None
    filled_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    rejected_reason: Optional[str] = None
    client_order_id: Optional[str] = None
    parent_order_id: Optional[str] = None
    tags: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def tags_json(self) -> Optional[str]:
        """Serialize tags to JSON."""
        import json
        return json.dumps(self.tags) if self.tags else None

    @property
    def metadata_json(self) -> Optional[str]:
        """Serialize metadata to JSON."""
        import json
        return json.dumps(self.metadata) if self.metadata else None

    def __post_init__(self):
        self.remaining_quantity = self.quantity - self.filled_quantity

    @property
    def is_active(self) -> bool:
        """Check if order is still active (can be filled)."""
        return self.status in (OrderStatus.PENDING, OrderStatus.SUBMITTED, OrderStatus.PARTIAL)

    @property
    def is_complete(self) -> bool:
        """Check if order is in a terminal state."""
        return self.status in (OrderStatus.FILLED, OrderStatus.REJECTED, OrderStatus.CANCELLED, OrderStatus.EXPIRED)

    @property
    def fill_pct(self) -> Decimal:
        """Fill percentage."""
        if self.quantity > 0:
            return (self.filled_quantity / self.quantity) * 100
        return Decimal("0")

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["side"] = self.side.value
        d["order_type"] = self.order_type.value
        d["time_in_force"] = self.time_in_force.value
        d["status"] = self.status.value
        d["created_at"] = self.created_at.isoformat()
        d["updated_at"] = self.updated_at.isoformat()
        for key in ["submitted_at", "filled_at", "cancelled_at"]:
            if d[key] is not None:
                d[key] = d[key].isoformat()
        # Convert Decimal fields to string for JSON serialization
        for key in ["quantity", "filled_quantity", "remaining_quantity", "limit_price", "stop_price", "avg_fill_price", "commission"]:
            if d[key] is not None and isinstance(d[key], Decimal):
                d[key] = str(d[key])
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Order":
        for key in ["created_at", "updated_at", "submitted_at", "filled_at", "cancelled_at"]:
            if key in d and d[key] is not None and isinstance(d[key], str):
                d[key] = datetime.fromisoformat(d[key])
        d["side"] = OrderSide(d["side"])
        d["order_type"] = OrderType(d["order_type"])
        d["time_in_force"] = TimeInForce(d["time_in_force"])
        d["status"] = OrderStatus(d["status"])
        # Convert string fields back to Decimal
        for key in ["quantity", "filled_quantity", "remaining_quantity", "limit_price", "stop_price", "avg_fill_price", "commission"]:
            if key in d and d[key] is not None and isinstance(d[key], str):
                d[key] = Decimal(d[key])
        return cls(**d)


@dataclass
class Fill:
    """Execution fill record."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    order_id: str = ""
    account_id: str = ""
    symbol: str = ""
    side: OrderSide = OrderSide.BUY
    quantity: Decimal = Decimal("0")
    price: Decimal = Decimal("0")
    commission: Decimal = Decimal("0")
    slippage: Decimal = Decimal("0")
    slippage_bps: Decimal = Decimal("0")
    executed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    liquidity_flag: str = ""  # "MAKER" or "TAKER"
    trade_id: Optional[str] = None

    @property
    def timestamp(self) -> datetime:
        """Alias for executed_at for backward compatibility."""
        return self.executed_at

    @property
    def notional(self) -> Decimal:
        """Trade notional value."""
        return self.quantity * self.price

    @property
    def total_cost(self) -> Decimal:
        """Total cost including commission."""
        if self.side == OrderSide.BUY:
            return self.notional + self.commission
        else:
            return self.notional - self.commission

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["side"] = self.side.value
        d["executed_at"] = self.executed_at.isoformat()
        # Convert Decimal fields to string for JSON serialization
        for key in ["quantity", "price", "commission", "slippage", "slippage_bps"]:
            if d[key] is not None and isinstance(d[key], Decimal):
                d[key] = str(d[key])
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Fill":
        if isinstance(d["executed_at"], str):
            d["executed_at"] = datetime.fromisoformat(d["executed_at"])
        d["side"] = OrderSide(d["side"])
        # Convert string fields back to Decimal
        for key in ["quantity", "price", "commission", "slippage", "slippage_bps"]:
            if key in d and d[key] is not None and isinstance(d[key], str):
                d[key] = Decimal(d[key])
        return cls(**d)


@dataclass
class Position:
    """Position in a single instrument."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    account_id: str = ""
    symbol: str = ""
    quantity: Decimal = Decimal("0")  # positive = long, negative = short
    avg_entry_price: Decimal = Decimal("0")  # VWAP entry price
    current_price: Decimal = Decimal("0")
    unrealized_pnl: Decimal = Decimal("0")
    realized_pnl: Decimal = Decimal("0")
    market_value: Decimal = Decimal("0")
    cost_basis: Decimal = Decimal("0")
    total_cost_basis: Decimal = Decimal("0")  # Alias for cost_basis for test compatibility
    is_open: bool = True
    opened_at: Optional[datetime] = None
    first_entry_at: Optional[datetime] = None
    last_update_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))  # Alias for test compatibility
    closed_at: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        # Sync total_cost_basis with cost_basis
        if self.total_cost_basis != Decimal("0"):
            self.cost_basis = self.total_cost_basis
        elif self.cost_basis != Decimal("0"):
            self.total_cost_basis = self.cost_basis
        # Sync updated_at with last_update_at
        self.updated_at = self.last_update_at

    @property
    def is_long(self) -> bool:
        return self.quantity > 0

    @property
    def is_short(self) -> bool:
        return self.quantity < 0

    @property
    def is_flat(self) -> bool:
        return abs(self.quantity) < Decimal("1e-10")

    @property
    def direction(self) -> str:
        if self.is_long:
            return "LONG"
        elif self.is_short:
            return "SHORT"
        return "FLAT"

    def update_price(self, price: Decimal) -> None:
        """Update current price and recalculate unrealized P&L."""
        self.current_price = price
        self.last_update_at = datetime.now(timezone.utc)
        if not self.is_flat:
            self.unrealized_pnl = (price - self.avg_entry_price) * self.quantity
            self.market_value = price * abs(self.quantity)

    def add_fill(self, fill: Fill) -> None:
        """Add a fill to this position, updating VWAP and realized P&L."""
        old_quantity = self.quantity
        old_avg_entry = self.avg_entry_price

        if fill.side == OrderSide.BUY:
            new_qty = self.quantity + fill.quantity

            # Closing a short position (BUY when quantity is negative)
            if self.quantity < 0 and new_qty >= 0:
                # Realize P&L on the short being closed
                closed_qty = min(abs(self.quantity), fill.quantity)
                self.realized_pnl += (old_avg_entry - fill.price) * closed_qty

                if new_qty > 0:
                    # Flipped to long - remaining qty goes long at fill price
                    self.avg_entry_price = fill.price
                    self.quantity = new_qty
                else:
                    # Exactly closed
                    self.quantity = Decimal("0")
                    self.avg_entry_price = Decimal("0")
            # Reducing a short position (but not closing) - BUY reduces short
            elif self.quantity < 0 and new_qty < 0:
                # Realize P&L on the reduced portion
                reduced_qty = fill.quantity  # Amount we're buying back
                self.realized_pnl += (old_avg_entry - fill.price) * reduced_qty
                # VWAP stays same for remaining short
                self.quantity = new_qty
            else:
                # Normal BUY: adding to long or opening long from flat
                if new_qty != 0:
                    # VWAP calculation
                    self.avg_entry_price = (
                        (self.avg_entry_price * self.quantity) + (fill.price * fill.quantity)
                    ) / new_qty
                self.quantity = new_qty

        else:  # SELL
            new_qty = self.quantity - fill.quantity

            # Closing a long position (SELL when quantity is positive)
            if self.quantity > 0 and new_qty <= 0:
                # Realize P&L on the long being closed
                closed_qty = min(self.quantity, fill.quantity)
                self.realized_pnl += (fill.price - old_avg_entry) * closed_qty

                if new_qty < 0:
                    # Flipped to short - remaining qty goes short at fill price
                    self.avg_entry_price = fill.price
                    self.quantity = new_qty
                else:
                    # Exactly closed
                    self.quantity = Decimal("0")
                    self.avg_entry_price = Decimal("0")
            # Reducing a long position (but not closing) - SELL reduces long
            elif self.quantity > 0 and new_qty > 0:
                # Realize P&L on the reduced portion
                reduced_qty = fill.quantity  # Amount we're selling
                self.realized_pnl += (fill.price - old_avg_entry) * reduced_qty
                # VWAP stays same for remaining long
                self.quantity = new_qty
            # Opening a new short position (SELL when flat)
            elif self.quantity == 0 and new_qty < 0:
                # Opening short - set VWAP
                self.avg_entry_price = fill.price
                self.quantity = new_qty
            # Adding to existing short position - update VWAP
            elif self.quantity < 0 and new_qty < 0:
                # VWAP for adding to short
                self.avg_entry_price = (
                    (self.avg_entry_price * abs(self.quantity)) + (fill.price * fill.quantity)
                ) / abs(new_qty)
                self.quantity = new_qty
            else:
                # Should not reach here
                self.quantity = new_qty

        # Subtract commission from realized P&L
        self.realized_pnl -= fill.commission

        self.last_update_at = fill.timestamp
        if self.first_entry_at is None and not self.is_flat:
            self.first_entry_at = fill.timestamp
        if self.opened_at is None and not self.is_flat:
            self.opened_at = fill.timestamp

        self.cost_basis = self.avg_entry_price * abs(self.quantity)
        self.market_value = self.current_price * abs(self.quantity) if self.current_price > 0 else Decimal("0")
        self.is_open = not self.is_flat

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.first_entry_at:
            d["first_entry_at"] = self.first_entry_at.isoformat()
        if self.opened_at:
            d["opened_at"] = self.opened_at.isoformat()
        d["last_update_at"] = self.last_update_at.isoformat()
        d["direction"] = self.direction
        # Convert Decimal fields to string for JSON serialization
        for key in ["quantity", "avg_entry_price", "current_price", "unrealized_pnl", "realized_pnl", "market_value", "cost_basis"]:
            if d[key] is not None and isinstance(d[key], Decimal):
                d[key] = str(d[key])
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Position":
        for key in ["first_entry_at", "last_update_at", "opened_at"]:
            if key in d and d[key] is not None and isinstance(d[key], str):
                d[key] = datetime.fromisoformat(d[key])
        # Convert string fields back to Decimal
        for key in ["quantity", "avg_entry_price", "current_price", "unrealized_pnl", "realized_pnl", "market_value", "cost_basis"]:
            if key in d and d[key] is not None and isinstance(d[key], str):
                d[key] = Decimal(d[key])
        return cls(**d)


@dataclass
class PortfolioSnapshot:
    """Daily portfolio snapshot for performance tracking."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    account_id: str = ""
    date: date = field(default_factory=date.today)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    total_equity: Decimal = Decimal("0")
    cash_balance: Decimal = Decimal("0")
    buying_power: Decimal = Decimal("0")
    margin_used: Decimal = Decimal("0")
    total_unrealized_pnl: Decimal = Decimal("0")
    total_realized_pnl: Decimal = Decimal("0")
    gross_exposure: Decimal = Decimal("0")
    net_exposure: Decimal = Decimal("0")
    long_exposure: Decimal = Decimal("0")
    short_exposure: Decimal = Decimal("0")
    num_positions: int = 0
    sector_exposure: Dict[str, Decimal] = field(default_factory=dict)
    currency_exposure: Dict[str, Decimal] = field(default_factory=dict)
    drawdown_pct: Decimal = Decimal("0")
    peak_equity: Decimal = Decimal("0")

    @property
    def equity(self) -> Decimal:
        return self.total_equity

    @property
    def cash(self) -> Decimal:
        return self.cash_balance

    @property
    def total_market_value(self) -> Decimal:
        return self.gross_exposure

    @property
    def unrealized_pnl(self) -> Decimal:
        return self.total_unrealized_pnl

    @property
    def realized_pnl(self) -> Decimal:
        return self.total_realized_pnl

    @property
    def daily_pnl(self) -> Decimal:
        return self.total_unrealized_pnl + self.total_realized_pnl

    @property
    def num_trades(self) -> int:
        return 0

    @property
    def commission_paid(self) -> Decimal:
        return Decimal("0")

    @property
    def slippage_cost(self) -> Decimal:
        return Decimal("0")

    @property
    def total_pnl(self) -> Decimal:
        return self.total_unrealized_pnl + self.total_realized_pnl

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["date"] = self.date.isoformat()
        d["timestamp"] = self.timestamp.isoformat()
        # Convert Decimal fields to string for JSON serialization
        for key in ["total_equity", "cash_balance", "buying_power", "margin_used", "total_unrealized_pnl", "total_realized_pnl", "gross_exposure", "net_exposure", "long_exposure", "short_exposure"]:
            if key in d and isinstance(d[key], Decimal):
                d[key] = str(d[key])
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PortfolioSnapshot":
        if isinstance(d["date"], str):
            d["date"] = date.fromisoformat(d["date"])
        if isinstance(d["timestamp"], str):
            d["timestamp"] = datetime.fromisoformat(d["timestamp"])
        # Convert string fields back to Decimal
        for key in ["total_equity", "cash_balance", "buying_power", "margin_used", "total_unrealized_pnl", "total_realized_pnl", "gross_exposure", "net_exposure", "long_exposure", "short_exposure"]:
            if key in d and d[key] is not None and isinstance(d[key], str):
                d[key] = Decimal(d[key])
        return cls(**d)


@dataclass
class RiskEvent:
    """Risk event recorded during paper trading."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    account_id: str = ""
    event_type: str = ""  # "VALIDATION", "VIOLATION", "HALT", "REDUCE", "ACKNOWLEDGE"
    severity: str = "INFO"  # INFO, WARNING, ERROR, CRITICAL
    message: str = ""
    details_json: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    acknowledged: bool = False
    acknowledged_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = None

    @property
    def details(self) -> Dict[str, Any]:
        if self.details_json:
            try:
                return json.loads(self.details_json)
            except json.JSONDecodeError:
                return {}
        return {}

    @details.setter
    def details(self, value: Dict[str, Any]):
        self.details_json = json.dumps(value)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["created_at"] = self.created_at.isoformat()
        if self.acknowledged_at:
            d["acknowledged_at"] = self.acknowledged_at.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RiskEvent":
        if isinstance(d["created_at"], str):
            d["created_at"] = datetime.fromisoformat(d["created_at"])
        if d.get("acknowledged_at") and isinstance(d["acknowledged_at"], str):
            d["acknowledged_at"] = datetime.fromisoformat(d["acknowledged_at"])
        return cls(**d)


@dataclass
class TradeDecision:
    """Bridge from Strategy Engine to Paper Trading."""
    # Test-compatible fields
    action: str = ""  # BUY, SELL, CLOSE, HOLD
    symbol: str = ""
    quantity: Decimal = Decimal("0")
    price: Optional[Decimal] = None
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    confidence: Optional[Decimal] = None
    strategy_name: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Strategy Engine compatibility fields
    decision: str = ""  # BUY, SELL, HOLD, NO_TRADE
    instrument_id: Optional[int] = None
    trade_plan: Optional[Dict[str, Any]] = None
    position_size: Optional[Dict[str, Any]] = None
    ml_prediction: Optional[Dict[str, Any]] = None
    reasons: List[str] = field(default_factory=list)

    def __post_init__(self):
        # Sync action and decision
        if self.action and not self.decision:
            self.decision = self.action
        elif self.decision and not self.action:
            self.action = self.decision

    def to_order_request(self, account_id: str) -> Optional["OrderRequest"]:
        """Convert to order request if actionable."""
        action = self.action or self.decision
        if action not in ("BUY", "SELL"):
            return None

        if not self.trade_plan or not self.position_size:
            return None

        plan = self.trade_plan
        size = self.position_size

        return OrderRequest(
            account_id=account_id,
            symbol=self.symbol,
            side=OrderSide.BUY if action == "BUY" else OrderSide.SELL,
            order_type=OrderType.MARKET,
            quantity=size.get("quantity", 0),
            limit_price=plan.get("entry_price") if plan.get("entry_price") != plan.get("stop_loss") else None,
            stop_price=plan.get("stop_loss"),
            time_in_force=TimeInForce.DAY,
            client_order_id=str(uuid.uuid4()),
            tags={
                "strategy_reasons": self.reasons,
                "ml_prediction": self.ml_prediction,
                "trade_plan": self.trade_plan,
            }
        )


@dataclass
class ExecutionResult:
    """Result of order execution attempt."""
    order_id: str
    success: bool
    fills: List[Fill] = field(default_factory=list)
    rejected_reason: Optional[str] = None
    remaining_quantity: Decimal = Decimal("0")
    avg_fill_price: Decimal = Decimal("0")
    total_commission: Decimal = Decimal("0")
    total_slippage_bps: Decimal = Decimal("0")
    status: OrderStatus = OrderStatus.PENDING
    fill_result: FillResult = FillResult.REJECTED


@dataclass
class SectorCurrencyExposure:
    """Sector and currency exposure tracking."""
    sector: str
    currency: str
    gross_exposure: Decimal = Decimal("0")
    net_exposure: Decimal = Decimal("0")
    long_exposure: Decimal = Decimal("0")
    short_exposure: Decimal = Decimal("0")
    num_positions: int = 0

    @property
    def gross_exposure_total(self) -> Decimal:
        return self.gross_long_exposure + self.gross_short_exposure if hasattr(self, 'gross_long_exposure') else self.gross_exposure


@dataclass
class OrderRequest:
    """Request to create an order."""
    account_id: str = ""
    symbol: str = ""
    side: OrderSide = OrderSide.BUY
    order_type: OrderType = OrderType.MARKET
    quantity: Decimal = Decimal("0")
    limit_price: Optional[Decimal] = None
    stop_price: Optional[Decimal] = None
    time_in_force: TimeInForce = TimeInForce.DAY
    client_order_id: Optional[str] = None
    tags: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> List[str]:
        """Validate order request."""
        errors = []
        if not self.account_id:
            errors.append("account_id is required")
        if not self.symbol:
            errors.append("symbol is required")
        if self.quantity <= 0:
            errors.append("quantity must be positive")
        if self.order_type == OrderType.LIMIT and self.limit_price is None:
            errors.append("limit_price required for LIMIT order")
        if self.order_type == OrderType.STOP and self.stop_price is None:
            errors.append("stop_price required for STOP order")
        if self.order_type == OrderType.STOP_LIMIT and (self.limit_price is None or self.stop_price is None):
            errors.append("both limit_price and stop_price required for STOP_LIMIT order")
        return errors