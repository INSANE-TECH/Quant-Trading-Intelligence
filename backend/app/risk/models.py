"""Day 7: Risk Management Data Models.

Day 5-style dataclasses for risk events, risk violations, portfolio state,
and order validation results. All structures mirror existing Day 5 patterns.
"""

from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
from typing import Dict, List, Optional, Any
import json


class ViolationSeverity(str, Enum):
    """Severity of a risk violation."""
    WARNING = "WARNING"
    DANGER = "DANGER"
    CRITICAL = "CRITICAL"


class ViolationType(str, Enum):
    """Types of risk violations."""
    MAX_POSITION_SIZE = "max_position_size"
    MAX_CONCURRENT_POSITIONS = "max_concurrent_positions"
    MAX_SECTOR_CONCENTRATION = "max_sector_concentration"
    MAX_CURRENCY_EXPOSURE = "max_currency_exposure"
    MAX_NET_EXPOSURE = "max_net_exposure"
    MAX_GROSS_EXPOSURE = "max_gross_exposure"
    MAX_DAILY_LOSS = "max_daily_loss"
    MAX_WEEKLY_LOSS = "max_weekly_loss"
    MAX_MONTHLY_LOSS = "max_monthly_loss"
    DRAWDOWN_WARNING = "drawdown_warning"
    DRAWDOWN_REDUCE = "drawdown_reduce"
    DRAWDOWN_HALT = "drawdown_halt"
    MAX_RISK_PER_TRADE = "max_risk_per_trade"
    MAX_LEVERAGE = "max_leverage"
    INSUFFICIENT_MARGIN = "insufficient_margin"
    MARKET_DATA_UNAVAILABLE = "market_data_unavailable"


class DecisionOutcome(str, Enum):
    """Outcome of risk validation."""
    APPROVED = "approved"
    REJECTED = "rejected"
    HALTED = "halted"
    REDUCED = "reduced"


@dataclass
class RiskEvent:
    """A single risk-checking event logged during trade validation."""
    event_id: str
    timestamp: datetime
    instrument_id: Optional[int]
    symbol: str
    decision_outcome: DecisionOutcome
    violation_type: Optional[ViolationType]
    severity: ViolationSeverity
    message: str
    config_snapshot: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "event_id": self.event_id,
            "timestamp": self.timestamp.isoformat() if isinstance(self.timestamp, datetime) else str(self.timestamp),
            "instrument_id": self.instrument_id,
            "symbol": self.symbol,
            "decision_outcome": self.decision_outcome.value,
            "violation_type": self.violation_type.value if self.violation_type else None,
            "severity": self.severity.value,
            "message": self.message,
            "config_snapshot": self.config_snapshot,
            "metadata": self.metadata,
        }
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RiskEvent":
        ts = d["timestamp"]
        if isinstance(ts, str):
            from datetime import datetime
            ts = datetime.fromisoformat(ts)
        return cls(
            event_id=d["event_id"],
            timestamp=ts,
            instrument_id=d.get("instrument_id"),
            symbol=d.get("symbol", ""),
            decision_outcome=DecisionOutcome(d["decision_outcome"]),
            violation_type=ViolationType(d["violation_type"]) if d.get("violation_type") else None,
            severity=ViolationSeverity(d["severity"]),
            message=d.get("message", ""),
            config_snapshot=d.get("config_snapshot", {}),
            metadata=d.get("metadata", {}),
        )


@dataclass
class RiskViolation:
    """A detected risk violation during trade validation."""
    violation_id: str
    timestamp: datetime
    instrument_id: Optional[int]
    symbol: str
    violation_type: ViolationType
    severity: ViolationSeverity
    configured_limit: float
    actual_value: float
    breach_pct: float  # percentage by which limit was breached
    trade_id: Optional[str] = None
    risk_event_id: Optional[str] = None
    resolved: bool = False
    resolution_timestamp: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "violation_id": self.violation_id,
            "timestamp": self.timestamp.isoformat() if isinstance(self.timestamp, datetime) else str(self.timestamp),
            "instrument_id": self.instrument_id,
            "symbol": self.symbol,
            "violation_type": self.violation_type.value,
            "severity": self.severity.value,
            "configured_limit": self.configured_limit,
            "actual_value": self.actual_value,
            "breach_pct": self.breach_pct,
            "trade_id": self.trade_id,
            "risk_event_id": self.risk_event_id,
            "resolved": self.resolved,
        }
        if self.resolution_timestamp:
            d["resolution_timestamp"] = self.resolution_timestamp.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RiskViolation":
        ts = d["timestamp"]
        if isinstance(ts, str):
            from datetime import datetime
            ts = datetime.fromisoformat(ts)
        return cls(
            violation_id=d["violation_id"],
            timestamp=ts,
            instrument_id=d.get("instrument_id"),
            symbol=d.get("symbol", ""),
            violation_type=ViolationType(d["violation_type"]),
            severity=ViolationSeverity(d["severity"]),
            configured_limit=d.get("configured_limit", 0.0),
            actual_value=d.get("actual_value", 0.0),
            breach_pct=d.get("breach_pct", 0.0),
            trade_id=d.get("trade_id"),
            risk_event_id=d.get("risk_event_id"),
            resolved=bool(d.get("resolved", False)),
            resolution_timestamp=(datetime.fromisoformat(d["resolution_timestamp"]) if d.get("resolution_timestamp") else None),
        )


@dataclass
class PortfolioState:
    """Current portfolio risk state for exposure and loss tracking."""
    timestamp: datetime
    equity: float
    positions: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    # Key: symbol, Value: {direction: LONG/SHORT, quantity, entry_price, notional, sector, currency}
    gross_long_exposure: float = 0.0
    gross_short_exposure: float = 0.0
    net_exposure: float = 0.0
    sector_exposure: Dict[str, float] = field(default_factory=dict)
    # Key: sector, Value: exposure amount
    currency_exposure: Dict[str, float] = field(default_factory=dict)
    # Key: currency, Value: exposure amount
    daily_realized_pnl: float = 0.0
    weekly_realized_pnl: float = 0.0
    monthly_realized_pnl: float = 0.0
    peak_equity: float = 0.0
    max_drawdown_pct: float = 0.0
    unrealized_pnl: float = 0.0
    # price_marks: symbol -> current mark price (supplied by market data feed).
    price_marks: Dict[str, float] = field(default_factory=dict)

    # Period-based drawdown tracking fields (explicit period metadata)
    # These fields enable unambiguous period-boundary detection without inference
    period_peak_equity: float = 0.0         # Peak equity for the current period
    period_identifier: str = ""             # Period identifier: "YYYY-MM-DD", "YYYY-WWW", or "YYYY-MM"
    period_reset_period: str = "daily"      # "daily", "weekly", or "monthly"

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "timestamp": self.timestamp.isoformat() if isinstance(self.timestamp, datetime) else str(self.timestamp),
            "equity": self.equity,
            "gross_long_exposure": self.gross_long_exposure,
            "gross_short_exposure": self.gross_short_exposure,
            "net_exposure": self.net_exposure,
            "daily_realized_pnl": self.daily_realized_pnl,
            "weekly_realized_pnl": self.weekly_realized_pnl,
            "monthly_realized_pnl": self.monthly_realized_pnl,
            "peak_equity": self.peak_equity,
            "max_drawdown_pct": self.max_drawdown_pct,
            "unrealized_pnl": self.unrealized_pnl,
            "price_marks": dict(self.price_marks),
            # Period-based drawdown tracking fields
            "period_peak_equity": self.period_peak_equity,
            "period_identifier": self.period_identifier,
            "period_reset_period": self.period_reset_period,
        }
        d.update({
            "sector_exposure": dict(self.sector_exposure),
            "currency_exposure": dict(self.currency_exposure),
        })
        # Serialize positions (they have non-serializable datetime fields)
        pos_dict = {}
        for sym, pos in self.positions.items():
            pos_copy = dict(pos)
            pos_copy["entry_time"] = pos["entry_time"].isoformat() if isinstance(pos["entry_time"], datetime) else str(pos["entry_time"])
            pos_dict[sym] = pos_copy
        d["positions"] = pos_dict
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PortfolioState":
        ts = d["timestamp"]
        if isinstance(ts, str):
            from datetime import datetime
            ts = datetime.fromisoformat(ts)
        pos_dict = d.get("positions", {})
        positions = {}
        for sym, pos in pos_dict.items():
            entry_time = pos.get("entry_time")
            if isinstance(entry_time, str):
                entry_time = datetime.fromisoformat(entry_time)
            positions[sym] = {
                "direction": pos.get("direction", "LONG"),
                "quantity": pos.get("quantity", 0.0),
                "entry_price": pos.get("entry_price", 0.0),
                "entry_time": entry_time,
                "notional": pos.get("notional", 0.0),
                "sector": pos.get("sector", ""),
                "currency": pos.get("currency", ""),
            }
        return cls(
            timestamp=ts,
            equity=d.get("equity", 100000.0),
            positions=positions,
            gross_long_exposure=d.get("gross_long_exposure", 0.0),
            gross_short_exposure=d.get("gross_short_exposure", 0.0),
            net_exposure=d.get("net_exposure", 0.0),
            sector_exposure=d.get("sector_exposure", {}),
            currency_exposure=d.get("currency_exposure", {}),
            daily_realized_pnl=d.get("daily_realized_pnl", 0.0),
            weekly_realized_pnl=d.get("weekly_realized_pnl", 0.0),
            monthly_realized_pnl=d.get("monthly_realized_pnl", 0.0),
            peak_equity=d.get("peak_equity", 0.0),
            max_drawdown_pct=d.get("max_drawdown_pct", 0.0),
            unrealized_pnl=d.get("unrealized_pnl", 0.0),
            price_marks=dict(d.get("price_marks") or {}),
            # Period-based drawdown tracking fields
            period_peak_equity=d.get("period_peak_equity", 0.0),
            period_identifier=d.get("period_identifier", ""),
            period_reset_period=d.get("period_reset_period", "daily"),
        )


@dataclass
class RiskValidationResult:
    """Result of validating a trade against risk limits."""
    approved: bool
    decision_outcome: DecisionOutcome
    severity: ViolationSeverity
    violation_type: Optional[ViolationType]
    message: str
    breach_pct: float  # percentage breach; 0 if no violation
    position_size_check: bool = True
    concentration_check: bool = True
    exposure_check: bool = True
    loss_limit_check: bool = True
    drawdown_check: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "approved": self.approved,
            "decision_outcome": self.decision_outcome.value,
            "severity": self.severity.value,
            "violation_type": self.violation_type.value if self.violation_type else None,
            "message": self.message,
            "breach_pct": self.breach_pct,
            "position_size_check": self.position_size_check,
            "concentration_check": self.concentration_check,
            "exposure_check": self.exposure_check,
            "loss_limit_check": self.loss_limit_check,
            "drawdown_check": self.drawdown_check,
            "metadata": self.metadata,
        }
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RiskValidationResult":
        return cls(
            approved=bool(d.get("approved", True)),
            decision_outcome=DecisionOutcome(d.get("decision_outcome", "approved")),
            severity=ViolationSeverity(d.get("severity", "WARNING")),
            violation_type=ViolationType(d["violation_type"]) if d.get("violation_type") else None,
            message=d.get("message", ""),
            breach_pct=float(d.get("breach_pct", 0.0)),
            position_size_check=bool(d.get("position_size_check", True)),
            concentration_check=bool(d.get("concentration_check", True)),
            exposure_check=bool(d.get("exposure_check", True)),
            loss_limit_check=bool(d.get("loss_limit_check", True)),
            drawdown_check=bool(d.get("drawdown_check", True)),
            metadata=d.get("metadata", {}),
        )