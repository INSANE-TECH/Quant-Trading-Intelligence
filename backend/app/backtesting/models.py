"""Day 6: Backtesting Engine - Data Models."""

from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from enum import Enum
from typing import List, Optional, Dict, Any
import json


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class TradeDirection(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class TradeStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


@dataclass
class Order:
    order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    price: Optional[float] = None
    status: OrderStatus = OrderStatus.PENDING
    timestamp: datetime = field(default_factory=datetime.utcnow)
    filled_price: Optional[float] = None
    filled_qty: float = 0.0
    commission: float = 0.0
    slippage: float = 0.0
    rejection_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["side"] = self.side.value
        d["order_type"] = self.order_type.value
        d["status"] = self.status.value
        d["timestamp"] = self.timestamp.isoformat()
        return d


@dataclass
class Fill:
    fill_id: str
    order_id: str
    symbol: str
    side: OrderSide
    quantity: float
    price: float
    commission: float
    slippage: float
    timestamp: datetime

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["side"] = self.side.value
        d["timestamp"] = self.timestamp.isoformat()
        return d


@dataclass
class Position:
    symbol: str
    direction: TradeDirection
    quantity: float
    entry_price: float
    entry_time: datetime
    stop_loss: float
    take_profit: float
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["direction"] = self.direction.value
        d["entry_time"] = self.entry_time.isoformat()
        return d


@dataclass
class Trade:
    trade_id: str
    symbol: str
    direction: TradeDirection
    quantity: float
    entry_price: float
    entry_time: datetime
    exit_price: Optional[float] = None
    exit_time: Optional[datetime] = None
    exit_reason: Optional[str] = None
    pnl: float = 0.0
    commission: float = 0.0
    slippage: float = 0.0
    status: TradeStatus = TradeStatus.OPEN

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["direction"] = self.direction.value
        d["status"] = self.status.value
        d["entry_time"] = self.entry_time.isoformat()
        d["exit_time"] = self.exit_time.isoformat() if self.exit_time else None
        return d


@dataclass
class EquityPoint:
    timestamp: datetime
    cash: float
    equity: float
    positions_value: float
    drawdown: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["timestamp"] = self.timestamp.isoformat()
        return d


@dataclass
class BacktestResult:
    backtest_id: str
    start_date: date
    end_date: date
    initial_equity: float
    final_equity: float
    total_return: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    profit_factor: float
    max_drawdown: float
    sharpe_ratio: Optional[float] = None
    sortino_ratio: Optional[float] = None
    calmar_ratio: Optional[float] = None
    total_commission: float = 0.0
    total_slippage: float = 0.0
    trades: List[Trade] = field(default_factory=list)
    equity_curve: List[EquityPoint] = field(default_factory=list)
    benchmark_return: Optional[float] = None
    benchmark_equity: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["start_date"] = self.start_date.isoformat()
        d["end_date"] = self.end_date.isoformat()
        d["trades"] = [t.to_dict() for t in self.trades]
        d["equity_curve"] = [e.to_dict() for e in self.equity_curve]
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, default=str)
