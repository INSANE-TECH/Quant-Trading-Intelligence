"""Day 5: Human-readable explanations for the Strategy Engine.

Generates structured explanation strings for logging, auditing, and
debugging. Not a "why" engine; records what was evaluated and the result.
"""

from __future__ import annotations

from typing import Optional

from app.strategy.config import StrategyConfig
from app.strategy.models import (
    DecisionReason,
    DecisionType,
    MLPrediction,
    OpportunityScore,
    PositionSize,
    TechnicalSignals,
    TradeDecision,
    TradePlan,
)


def explain_ml_prediction(pred: MLPrediction) -> str:
    """Explain the ML prediction used."""
    cls_names = ["UP", "DOWN", "NEUTRAL"]
    cls = cls_names[pred.predicted_class] if 0 <= pred.predicted_class < 3 else "?"
    probs = ", ".join(f"{p:.3f}" for p in pred.probabilities)
    gap = sorted(pred.probabilities, reverse=True)
    gap_str = f"{gap[0]:.3f} - {gap[1]:.3f} = {gap[0]-gap[1]:.3f}"
    return (
        f"ML: class={cls} ({pred.predicted_class}), "
        f"probs=[{probs}], top2_gap={gap_str}, "
        f"confidence={pred.confidence:.3f}, "
        f"timestamp={pred.prediction_timestamp}"
    )


def explain_technical_signals(signals: TechnicalSignals) -> str:
    """Explain the technical signals used."""
    trend_str = "up" if signals.trend_up else ("down" if signals.trend_down else "sideways/unknown")
    parts = [f"trend={trend_str}"]
    if signals.rsi is not None:
        parts.append(f"RSI={signals.rsi:.1f}")
    if signals.macd is not None and signals.macd_signal is not None:
        hist = signals.macd_hist if signals.macd_hist is not None else 0.0
        parts.append(f"MACD={signals.macd:.4f} signal={signals.macd_signal:.4f} hist={hist:.4f}")
    if signals.sma_short is not None and signals.sma_long is not None:
        parts.append(f"SMA_short={signals.sma_short:.2f} SMA_long={signals.sma_long:.2f}")
    if signals.ema_short is not None:
        parts.append(f"EMA_short={signals.ema_short:.2f}")
    if signals.atr is not None:
        parts.append(f"ATR={signals.atr:.4f}")
    if signals.bb_percent is not None:
        parts.append(f"BB%={signals.bb_percent:.3f}")
    if signals.relative_volume is not None:
        parts.append(f"vol_ratio={signals.relative_volume:.2f}")
    return "Tech: " + ", ".join(parts)


def explain_opportunity_score(score: OpportunityScore) -> str:
    """Explain the opportunity score."""
    comps = f"ml={score.ml_component:.2f} trend={score.trend_component:.2f} momentum={score.momentum_component:.2f} volatility={score.volatility_component:.2f} volume={score.volume_component:.2f} adx={score.adx_component:.2f}"
    return f"Score: {score.total:.1f}/100 [{comps}]"


def explain_trade_plan(plan: TradePlan) -> str:
    """Explain the trade plan."""
    if plan is None:
        return "Plan: none"
    return (
        f"Plan: side={plan.direction} entry={plan.entry_price:.4f} "
        f"stop={plan.stop_loss:.4f} target={plan.take_profit:.4f} "
        f"risk/share={plan.risk_per_share:.4f} reward/share={plan.reward_per_share:.4f} "
        f"R:R={plan.reward_to_risk:.2f}"
    )


def explain_position_size(ps: PositionSize) -> str:
    """Explain the position sizing."""
    if not ps.valid:
        return f"Size: invalid ({ps.invalid_reason})"
    return (
        f"Size: qty={ps.quantity:.6f} notional={ps.position_value:.2f} "
        f"risk_amount={ps.risk_amount:.2f} "
        f"equity_used={ps.equity_used:.2f}"
    )


def explain_decision_reason(reason: DecisionReason) -> str:
    """Map DecisionReason to human text."""
    mapping = {
        DecisionReason.OK: "All checks passed",
        DecisionReason.ML_CONFIDENCE_LOW: "ML prediction confidence below threshold",
        DecisionReason.ML_PROBABILITIES_INVALID: "ML probabilities invalid (NaN, sum != 1, etc.)",
        DecisionReason.STALE_PREDICTION: "ML prediction too old",
        DecisionReason.SIGNALS_CONFLICT: "Technical signals conflict internally",
        DecisionReason.INSUFFICIENT_DATA: "Insufficient market data for indicators",
        DecisionReason.INVALID_STOP_LOSS: "Stop loss invalid (zero/negative distance or pct bounds)",
        DecisionReason.INVALID_TAKE_PROFIT: "Take profit invalid",
        DecisionReason.REWARD_RISK_TOO_LOW: "Reward/risk ratio below minimum",
        DecisionReason.INVALID_POSITION_SIZE: "Computed position size invalid",
        DecisionReason.ML_DIRECTION_DISAGREEMENT: "ML predicted neutral or non-actionable class",
        DecisionReason.TECHNICAL_DIRECTION_DISAGREEMENT: "ML and technical direction disagree",
        DecisionReason.NO_SIGNAL: "Opportunity score below threshold",
        DecisionReason.HOLD_POSITION: "Holding existing position",
    }
    return mapping.get(reason, f"Unknown reason: {reason}")


def build_full_explanation(decision: TradeDecision) -> str:
    """Build the complete explanation string for a TradeDecision."""
    parts = []
    reason_str = decision.reasons[0] if decision.reasons else "UNKNOWN"
    parts.append(f"Decision: {decision.decision.value} — {explain_decision_reason(reason_str)}")
    if decision.ml_prediction:
        parts.append(explain_ml_prediction(decision.ml_prediction))
    if decision.technical_signals:
        parts.append(explain_technical_signals(decision.technical_signals))
    if decision.opportunity_score:
        parts.append(explain_opportunity_score(decision.opportunity_score))
    if decision.trade_plan:
        parts.append(explain_trade_plan(decision.trade_plan))
    if decision.position_size:
        parts.append(explain_position_size(decision.position_size))
    return " | ".join(parts)


def build_audit_line(decision: TradeDecision, config: Optional[StrategyConfig] = None) -> str:
    """Build a compact audit line for logging."""
    cfg = config or StrategyConfig()
    ml_class = "?"
    if decision.ml_prediction:
        cls_names = ["UP", "DOWN", "NEUTRAL"]
        ml_class = cls_names[decision.ml_prediction.predicted_class] if 0 <= decision.ml_prediction.predicted_class < 3 else "?"
    tech_trend = "up" if decision.technical_signals and decision.technical_signals.trend_up else ("down" if decision.technical_signals and decision.technical_signals.trend_down else "sideways/unknown")
    score = f"{decision.opportunity_score.total:.1f}" if decision.opportunity_score else "n/a"
    plan = "none"
    if decision.trade_plan:
        plan = f"{decision.trade_plan.direction}@{decision.trade_plan.entry_price:.2f}"
    qty = f"{decision.position_size.quantity:.6f}" if decision.position_size and decision.position_size.valid else "0"
    reason_str = decision.reasons[0] if decision.reasons else "UNKNOWN"
    return (
        f"[{decision.instrument_id}] {decision.decision.value} "
        f"reason={reason_str} "
        f"ml={ml_class} tech={tech_trend} score={score} plan={plan} qty={qty} "
        f"config_v={cfg.config_version} ts={decision.timestamp.isoformat()}"
    )