"""Day 5: Decision rules / decision types for the Strategy Engine.

Encodes: BUY, SELL, HOLD, NO_TRADE with clear HOLD vs NO_TRADE
distinction. HOLD = existing position stays open; NO_TRADE = no new
position due to insufficient/unsuitable conditions. Returns (DecisionType, reason).
"""

from __future__ import annotations

from typing import Optional

from app.strategy.config import StrategyConfig
from app.strategy.models import (
    DecisionReason,
    DecisionType,
    MLPrediction,
    OpportunityScore,
    TechnicalSignals,
    TradePlan,
)


def _infer_side_from_ml(pred: MLPrediction) -> Optional[str]:
    """Map predicted class to side: 0=UP→long, 1=DOWN→short, 2=NEUTRAL→None."""
    if pred.predicted_class == 0:
        return "long"
    if pred.predicted_class == 1:
        return "short"
    return None


def _infer_side_from_technical(signals: TechnicalSignals) -> Optional[str]:
    """Map technical trend to side."""
    if signals.trend_up:
        return "long"
    if signals.trend_down:
        return "short"
    return None


def check_directional_agreement(
    ml_side: Optional[str],
    technical_side: Optional[str],
) -> tuple[bool, Optional[DecisionReason]]:
    """Check ML and technical direction agree. Returns (agree, reason_if_not)."""
    if ml_side is None or technical_side is None:
        return False, DecisionReason.INSUFFICIENT_DATA
    if ml_side != technical_side:
        return False, DecisionReason.TECHNICAL_DIRECTION_DISAGREEMENT
    return True, None


def check_reward_risk(
    plan: TradePlan,
    config: StrategyConfig,
) -> tuple[bool, Optional[DecisionReason]]:
    """Validate reward/risk meets minimum."""
    if plan.risk_per_share <= 0:
        return False, DecisionReason.INVALID_STOP_LOSS
    rr = plan.reward_per_share / plan.risk_per_share
    if rr < config.min_reward_to_risk:
        return False, DecisionReason.REWARD_RISK_TOO_LOW
    return True, None


def check_opportunity_score(
    score: OpportunityScore,
    config: StrategyConfig,
) -> tuple[bool, Optional[DecisionReason]]:
    """Validate opportunity score meets minimum (configurable threshold)."""
    min_score = getattr(config, "min_opportunity_score", 35.0)
    if score.total < min_score:
        return False, DecisionReason.NO_SIGNAL
    return True, None


def make_decision(
    prediction: MLPrediction,
    signals: TechnicalSignals,
    plan: TradePlan,
    score: OpportunityScore,
    has_existing_position: bool = False,
    config: Optional[StrategyConfig] = None,
) -> tuple[DecisionType, DecisionReason]:
    """Final decision logic.

    Decision hierarchy:
      1. Validate ML prediction (confidence, freshness, top-two gap)
      2. Validate technical signals (no missing critical data)
      3. Check directional agreement (ML vs technical)
      4. Check reward/risk
      5. Check opportunity score threshold
      6. If all pass → BUY/SELL (new position)
      7. If has_existing_position and no new signal → HOLD
      8. Else → NO_TRADE

    HOLD means keep existing position; NO_TRADE means don't open new.
    """
    cfg = config or StrategyConfig()

    # 1. ML prediction confidence and freshness already validated upstream,
    # but check class is actionable
    ml_side = _infer_side_from_ml(prediction)
    if ml_side is None:
        return DecisionType.NO_TRADE, DecisionReason.ML_DIRECTION_DISAGREEMENT

    # 2. Technical side
    tech_side = _infer_side_from_technical(signals)
    if tech_side is None:
        return DecisionType.NO_TRADE, DecisionReason.INSUFFICIENT_DATA

    # 3. Directional agreement
    agree, reason = check_directional_agreement(ml_side, tech_side)
    if not agree:
        return DecisionType.NO_TRADE, reason

    # 4. Reward/risk
    ok, reason = check_reward_risk(plan, cfg)
    if not ok:
        return DecisionType.NO_TRADE, reason

    # 5. Opportunity score
    ok, reason = check_opportunity_score(score, cfg)
    if not ok:
        return DecisionType.NO_TRADE, reason

    # 6. All checks passed → new trade in agreed direction
    if ml_side == "long":
        return DecisionType.BUY, DecisionReason.OK
    else:
        return DecisionType.SELL, DecisionReason.OK


def resolve_hold_vs_no_trade(
    decision: DecisionType,
    has_existing_position: bool,
) -> DecisionType:
    """Convert NO_TRADE to HOLD if we have an existing position to manage.

    Note: This is a helper; the actual decision pipeline in engine.py applies
    this logic after initial decision. HOLD means "maintain current position",
    NO_TRADE means "do nothing (no position to manage)".
    """
    if decision == DecisionType.NO_TRADE and has_existing_position:
        return DecisionType.HOLD
    return decision