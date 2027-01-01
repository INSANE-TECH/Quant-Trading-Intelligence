"""Quant Trading Intelligence - Strategy Data Models.

Day 5: Data structures for trade decisions, ML predictions, technical signals,
opportunity scores, trade plans, and position sizing.
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from enum import Enum
from typing import Dict, List, Optional, Any
import json


class DecisionType(str, Enum):
    """Final trade decision types."""

    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"
    NO_TRADE = "NO_TRADE"


class DecisionReason(str, Enum):
    """Reasons for a decision."""

    ML_CONFIDENCE_LOW = "ML_CONFIDENCE_LOW"
    ML_PROBABILITIES_INVALID = "ML_PROBABILITIES_INVALID"
    STALE_PREDICTION = "STALE_PREDICTION"
    SIGNALS_CONFLICT = "SIGNALS_CONFLICT"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID_STOP_LOSS = "INVALID_STOP_LOSS"
    INVALID_TAKE_PROFIT = "INVALID_TAKE_PROFIT"
    REWARD_RISK_TOO_LOW = "REWARD_RISK_TOO_LOW"
    INVALID_POSITION_SIZE = "INVALID_POSITION_SIZE"
    ML_DIRECTION_DISAGREEMENT = "ML_DIRECTION_DISAGREEMENT"
    TECHNICAL_DIRECTION_DISAGREEMENT = "TECHNICAL_DIRECTION_DISAGREEMENT"
    NO_SIGNAL = "NO_SIGNAL"
    HOLD_POSITION = "HOLD_POSITION"
    OK = "OK"


@dataclass
class MLPrediction:
    """Snapshot of an ML model prediction used for a decision."""

    model_name: str
    probabilities: List[float]  # [P(UP), P(DOWN), P(NEUTRAL)]
    predicted_class: int  # 0=UP, 1=DOWN, 2=NEUTRAL
    confidence: float  # probability of predicted class
    top_two_gap: float  # gap between highest and second-highest
    prediction_timestamp: datetime
    is_valid: bool = True
    validation_message: str = "OK"
    class_labels: List[str] = field(default_factory=lambda: ["UP", "DOWN", "NEUTRAL"])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "probabilities": list(self.probabilities),
            "predicted_class": self.predicted_class,
            "confidence": self.confidence,
            "top_two_gap": self.top_two_gap,
            "prediction_timestamp": self.prediction_timestamp.isoformat()
            if isinstance(self.prediction_timestamp, datetime)
            else self.prediction_timestamp,
            "is_valid": self.is_valid,
            "validation_message": self.validation_message,
            "class_labels": list(self.class_labels),
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MLPrediction":
        ts = d["prediction_timestamp"]
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)
        return cls(
            model_name=d["model_name"],
            probabilities=list(d["probabilities"]),
            predicted_class=int(d["predicted_class"]),
            confidence=float(d["confidence"]),
            top_two_gap=float(d["top_two_gap"]),
            prediction_timestamp=ts,
            is_valid=bool(d.get("is_valid", True)),
            validation_message=d.get("validation_message", "OK"),
            class_labels=list(d.get("class_labels", ["UP", "DOWN", "NEUTRAL"])),
        )


@dataclass
class TechnicalSignals:
    """Computed technical signals for a single instrument/date."""

    trading_date: date
    close: float
    sma_short: Optional[float] = None
    sma_long: Optional[float] = None
    ema_short: Optional[float] = None
    ema_long: Optional[float] = None
    rsi: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_hist: Optional[float] = None
    adx: Optional[float] = None
    bb_upper: Optional[float] = None
    bb_middle: Optional[float] = None
    bb_lower: Optional[float] = None
    bb_percent: Optional[float] = None
    bb_bandwidth: Optional[float] = None
    atr: Optional[float] = None
    volume: Optional[int] = None
    volume_sma: Optional[float] = None
    relative_volume: Optional[float] = None

    # Derived booleans (computed, not raw)
    trend_up: Optional[bool] = None
    trend_down: Optional[bool] = None
    rsi_oversold: Optional[bool] = None
    rsi_overbought: Optional[bool] = None
    macd_bullish: Optional[bool] = None
    macd_bearish: Optional[bool] = None
    bb_squeeze: Optional[bool] = None
    volume_confirmed: Optional[bool] = None
    has_sufficient_data: bool = False

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["trading_date"] = self.trading_date.isoformat() if isinstance(self.trading_date, date) else self.trading_date
        # Convert Optional bools to JSON-safe (None stays None)
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TechnicalSignals":
        td = d["trading_date"]
        if isinstance(td, str):
            td = date.fromisoformat(td)
        return cls(**{**d, "trading_date": td})


@dataclass
class OpportunityScore:
    """Opportunity score breakdown (0-100). Not a probability of profit."""

    total: float
    ml_component: float
    trend_component: float
    momentum_component: float
    volatility_component: float
    volume_component: float
    adx_component: float
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TradePlan:
    """Entry, stop-loss, take-profit plan."""

    entry_price: float
    stop_loss: float
    take_profit: float
    direction: str  # "long" | "short"
    atr_value: float
    reward_to_risk: float
    stop_loss_pct: float
    take_profit_pct: float
    risk_per_share: float = 0.0
    reward_per_share: float = 0.0
    valid: bool = True
    invalid_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PositionSize:
    """Position sizing result."""

    quantity: float
    risk_amount: float
    equity_used: float
    position_value: float
    qty_before_constraints: float
    constraints_applied: List[str] = field(default_factory=list)
    valid: bool = True
    invalid_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TradeDecision:
    """Final decision object produced by the strategy engine."""

    decision: DecisionType
    symbol: str
    exchange: str
    instrument_id: Optional[int]
    trading_date: date
    opportunity_score: Optional[OpportunityScore]
    trade_plan: Optional[TradePlan]
    position_size: Optional[PositionSize]
    ml_prediction: Optional[MLPrediction]
    technical_signals: Optional[TechnicalSignals]
    reasons: List[DecisionReason] = field(default_factory=list)
    explanations: List[str] = field(default_factory=list)
    config_version: str = "1.0.0"
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "decision": self.decision.value if isinstance(self.decision, DecisionType) else self.decision,
            "symbol": self.symbol,
            "exchange": self.exchange,
            "instrument_id": self.instrument_id,
            "trading_date": self.trading_date.isoformat() if isinstance(self.trading_date, date) else self.trading_date,
            "opportunity_score": self.opportunity_score.to_dict() if self.opportunity_score else None,
            "trade_plan": self.trade_plan.to_dict() if self.trade_plan else None,
            "position_size": self.position_size.to_dict() if self.position_size else None,
            "ml_prediction": self.ml_prediction.to_dict() if self.ml_prediction else None,
            "technical_signals": self.technical_signals.to_dict() if self.technical_signals else None,
            "reasons": [r.value if isinstance(r, DecisionReason) else r for r in self.reasons],
            "explanations": list(self.explanations),
            "config_version": self.config_version,
            "timestamp": self.timestamp.isoformat() if isinstance(self.timestamp, datetime) else self.timestamp,
        }
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, default=str)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TradeDecision":
        td = d["trading_date"]
        if isinstance(td, str):
            td = date.fromisoformat(td)
        ts = d.get("timestamp")
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)
        elif ts is None:
            ts = datetime.utcnow()
        decision = d["decision"]
        if isinstance(decision, str):
            decision = DecisionType(decision)
        os_ = d.get("opportunity_score")
        tp = d.get("trade_plan")
        ps = d.get("position_size")
        mp = d.get("ml_prediction")
        tsig = d.get("technical_signals")
        reasons = [DecisionReason(r) if isinstance(r, str) else r for r in d.get("reasons", [])]
        return cls(
            decision=decision,
            symbol=d["symbol"],
            exchange=d.get("exchange", ""),
            instrument_id=d.get("instrument_id"),
            trading_date=td,
            opportunity_score=OpportunityScore(**os_) if os_ else None,
            trade_plan=TradePlan(**tp) if tp else None,
            position_size=PositionSize(**ps) if ps else None,
            ml_prediction=MLPrediction.from_dict(mp) if mp else None,
            technical_signals=TechnicalSignals.from_dict(tsig) if tsig else None,
            reasons=reasons,
            explanations=list(d.get("explanations", [])),
            config_version=d.get("config_version", "1.0.0"),
            timestamp=ts,
        )