"""Day 5: Strategy Engine - orchestrator for trade decisions.

Main pipeline: validate market data -> validate ML prediction -> check
freshness -> interpret technical signals -> score -> directional agreement ->
entry/stop/target -> reward/risk check -> position size -> final decision.

No trade execution, no backtesting, no paper trading. Returns TradeDecision
objects for persistence and audit.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np

from app.strategy.config import DEFAULT_STRATEGY_CONFIG, StrategyConfig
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
from app.strategy.explanations import build_full_explanation, build_audit_line
from app.strategy.persistence import save_decision, init_decisions_table
from app.strategy.position_sizing import compute_position_size
from app.strategy.rules import make_decision, resolve_hold_vs_no_trade
from app.strategy.scoring import score_opportunity
from app.strategy.signals import SignalResult, compute_signals
from app.strategy.validation import (
    validate_entry_stop_target,
    validate_ml_prediction,
    validate_market_data,
    validate_technical_signals,
)


def _build_trade_plan(
    side: str,
    entry_price: float,
    atr: float,
    config: StrategyConfig,
) -> TradePlan:
    """Build entry/stop/target from ATR and multipliers."""
    if side == "long":
        entry = entry_price
        stop = entry - config.stop_loss_atr_multiplier * atr
        target = entry + config.take_profit_atr_multiplier * atr
    else:  # short
        entry = entry_price
        stop = entry + config.stop_loss_atr_multiplier * atr
        target = entry - config.take_profit_atr_multiplier * atr

    risk_per_share = abs(entry - stop)
    reward_per_share = abs(target - entry)
    reward_to_risk = reward_per_share / risk_per_share if risk_per_share > 0 else 0.0
    stop_loss_pct = risk_per_share / entry if entry > 0 else 0.0
    take_profit_pct = reward_per_share / entry if entry > 0 else 0.0

    return TradePlan(
        direction=side,
        entry_price=entry,
        stop_loss=stop,
        take_profit=target,
        atr_value=atr,
        reward_to_risk=reward_to_risk,
        stop_loss_pct=stop_loss_pct,
        take_profit_pct=take_profit_pct,
        risk_per_share=risk_per_share,
        reward_per_share=reward_per_share,
    )


def _extract_latest_ohlcv(candles: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Extract the latest OHLCV from candles, with ATR if available."""
    if not candles:
        return None
    # candles already sorted by trading_date ascending
    latest = candles[-1]
    return {
        "open": latest.get("open"),
        "high": latest.get("high"),
        "low": latest.get("low"),
        "close": latest.get("close"),
        "volume": latest.get("volume"),
        "atr": latest.get("atr"),
    }


def _extract_latest_feature_set(
    feature_set: Optional[Any],
) -> Optional[Any]:
    """Pass through feature set (already latest-date)."""
    return feature_set


class StrategyEngine:
    """Main orchestrator for generating trade decisions."""

    def __init__(self, config: Optional[StrategyConfig] = None):
        self.config = config or DEFAULT_STRATEGY_CONFIG
        init_decisions_table(self.config.db_path)

    def generate_decision(
        self,
        instrument_id: int,
        symbol: str,
        exchange: str,
        candles: List[Dict[str, Any]],
        ml_prediction: Optional[MLPrediction] = None,
        feature_set: Optional[Any] = None,
        has_existing_position: bool = False,
        decision_date: Optional[datetime] = None,
    ) -> TradeDecision:
        """Generate a complete trade decision for one instrument.

        Parameters
        ----------
        instrument_id : int
            Instrument identifier from registry.
        symbol : str
            Ticker symbol (for logging/audit).
        exchange : str
            Exchange name (for logging/audit).
        candles : List[Dict]
            OHLCV candles sorted ascending by trading_date. Must include
            latest candle at or before decision_date.
        ml_prediction : MLPrediction, optional
            ML model prediction. If None, decision will be NO_TRADE with
            INSUFFICIENT_DATA reason.
        feature_set : FeatureSet, optional
            Precomputed features for the decision date.
        has_existing_position : bool
            Whether we currently hold a position in this instrument.
        decision_date : datetime, optional
            Decision timestamp (defaults to now).

        Returns
        -------
        TradeDecision
            Complete decision with all intermediate objects for audit.
        """
        ts = decision_date or datetime.now()
        reason = DecisionReason.INSUFFICIENT_DATA
        decision = DecisionType.NO_TRADE
        pipeline_ok = False
        # signals initialized; will be populated after compute_signals below
        signals: Optional[TechnicalSignals] = None
        score = OpportunityScore(
            total=0.0,
            ml_component=0.0,
            trend_component=0.0,
            momentum_component=0.0,
            volatility_component=0.0,
            volume_component=0.0,
            adx_component=0.0,
            notes=["no data"],
        )
        plan = None
        position_size = PositionSize(
            0.0, 0.0, 0.0, 0.0, 0.0, valid=False,
        )

        # --- 1. Validate market data ---
        ohlcv = _extract_latest_ohlcv(candles)
        ok, msg = validate_market_data(ohlcv)
        if not ok:
            reason = DecisionReason.INSUFFICIENT_DATA
            decision = DecisionType.NO_TRADE
            pipeline_ok = False
        else:
            pipeline_ok = True
            # --- 2. Compute technical signals ---
            sig_result: SignalResult = compute_signals(
                candles=candles,
                feature_set=feature_set,
                config=self.config,
                decision_date=decision_date,
            )
            signals = sig_result.signals
            ok, msg = validate_technical_signals(signals, self.config)
            if not ok:
                reason = DecisionReason.INSUFFICIENT_DATA
                decision = DecisionType.NO_TRADE
                pipeline_ok = False

        # --- 3. Validate ML prediction ---
        if pipeline_ok:
            if ml_prediction is None:
                reason = DecisionReason.INSUFFICIENT_DATA
                decision = DecisionType.NO_TRADE
                pipeline_ok = False
            else:
                ok, msg = validate_ml_prediction(ml_prediction, self.config)
                if not ok:
                    # Map validation failure to appropriate reason
                    if "confidence" in msg.lower():
                        reason = DecisionReason.ML_CONFIDENCE_LOW
                    elif "stale" in msg.lower() or "age" in msg.lower():
                        reason = DecisionReason.STALE_PREDICTION
                    elif "gap" in msg.lower():
                        reason = DecisionReason.ML_DIRECTION_DISAGREEMENT
                    elif "sum" in msg.lower() or "probab" in msg.lower():
                        reason = DecisionReason.ML_PROBABILITIES_INVALID
                    else:
                        reason = DecisionReason.ML_PROBABILITIES_INVALID
                    decision = DecisionType.NO_TRADE
                    pipeline_ok = False

        # --- 4. Opportunity scoring (even if we'll reject, for audit) ---
        ml_conf = ml_prediction.confidence if ml_prediction else 0.0
        ml_gap = 0.0
        if ml_prediction and ml_prediction.probabilities:
            sorted_p = sorted(ml_prediction.probabilities, reverse=True)
            ml_gap = sorted_p[0] - sorted_p[1]
        atr_pct = None
        if signals is not None and signals.atr is not None and ohlcv and ohlcv.get("close"):
            atr_pct = signals.atr / float(ohlcv["close"])
        score = score_opportunity(
            signals,
            ml_confidence=ml_conf,
            ml_top_two_gap=ml_gap,
            atr_pct=atr_pct,
            config=self.config,
        )

        # --- 5. Build trade plan if we have a candidate direction ---
        # Only proceed to plan/position sizing if upstream validations passed.
        if pipeline_ok and ml_prediction is not None:
            # Infer side from ML (validated to be actionable)
            if ml_prediction.predicted_class == 0:  # UP
                side = "long"
            elif ml_prediction.predicted_class == 1:  # DOWN
                side = "short"
            else:
                side = None
                reason = DecisionReason.ML_DIRECTION_DISAGREEMENT
                decision = DecisionType.NO_TRADE
                pipeline_ok = False

            if side is not None:
                atr = signals.atr if signals is not None and signals.atr is not None else None
                if atr is None or atr <= 0:
                    # fallback: use ATR from market data or config minimum
                    atr = ohlcv.get("atr") if ohlcv else None
                    if atr is None or atr <= 0:
                        # estimate from price * 0.01 as absolute minimum
                        atr = float(ohlcv["close"]) * 0.01 if ohlcv else 0.0

                entry_price = float(ohlcv["close"]) if ohlcv else 0.0
                if atr > 0 and entry_price > 0:
                    plan = _build_trade_plan(side, entry_price, atr, self.config)
                    ok, msg = validate_entry_stop_target(
                        plan.entry_price, plan.stop_loss, plan.take_profit,
                        side, self.config
                    )
                    if not ok:
                        if "stop" in msg.lower():
                            reason = DecisionReason.INVALID_STOP_LOSS
                        elif "reward" in msg.lower() or "risk" in msg.lower():
                            reason = DecisionReason.REWARD_RISK_TOO_LOW
                        else:
                            reason = DecisionReason.INVALID_STOP_LOSS
                        decision = DecisionType.NO_TRADE
                        plan = None
                        pipeline_ok = False
                else:
                    reason = DecisionReason.INVALID_STOP_LOSS
                    decision = DecisionType.NO_TRADE

        # --- 6. Position sizing ---
        if pipeline_ok and plan is not None:
            position_size = compute_position_size(
                entry_price=plan.entry_price,
                stop_loss=plan.stop_loss,
                equity=self.config.default_equity,
                config=self.config,
            )
            if not position_size.valid:
                reason = DecisionReason.INVALID_POSITION_SIZE
                decision = DecisionType.NO_TRADE
                pipeline_ok = False

        # --- 7. Final decision via rules ---
        if pipeline_ok:
            decision, reason = make_decision(
                prediction=ml_prediction,
                signals=signals,
                plan=plan,
                score=score,
                has_existing_position=has_existing_position,
                config=self.config,
            )
        # Always resolve NO_TRADE → HOLD when an existing position exists,
        # even if upstream validation failed (pipeline_ok is False).
        decision = resolve_hold_vs_no_trade(decision, has_existing_position)

        # --- 8. Build explanation ---
        explanation_text = build_full_explanation(
            TradeDecision(
                instrument_id=instrument_id,
                decision=decision,
                symbol=symbol,
                exchange=exchange,
                trading_date=ts.date() if hasattr(ts, 'date') else ts,
                reasons=[reason],
                ml_prediction=ml_prediction,
                technical_signals=signals,
                opportunity_score=score,
                trade_plan=plan,
                position_size=position_size,
                explanations=[],
                config_version=self.config.config_version,
                timestamp=ts,
            )
        )
        trade_decision = TradeDecision(
            instrument_id=instrument_id,
            decision=decision,
            symbol=symbol,
            exchange=exchange,
            trading_date=ts.date() if hasattr(ts, 'date') else ts,
            reasons=[reason],
            ml_prediction=ml_prediction,
            technical_signals=signals,
            opportunity_score=score,
            trade_plan=plan,
            position_size=position_size,
            explanations=[explanation_text],
            config_version=self.config.config_version,
            timestamp=ts,
        )

        # --- 9. Persist ---
        try:
            save_decision(trade_decision, self.config.db_path)
        except Exception:
            pass  # persistence failure should not block decision return

        return trade_decision

    def generate_decisions_for_instruments(
        self,
        instrument_data: List[Dict[str, Any]],
        ml_predictions: Optional[Dict[int, MLPrediction]] = None,
        feature_sets: Optional[Dict[int, Any]] = None,
        existing_positions: Optional[Dict[int, bool]] = None,
        decision_date: Optional[datetime] = None,
    ) -> List[TradeDecision]:
        """Batch generate decisions for multiple instruments.

        instrument_data: list of dicts with keys:
            instrument_id, symbol, exchange, candles (list of OHLCV dicts)
        """
        decisions = []
        for inst in instrument_data:
            iid = inst["instrument_id"]
            dec = self.generate_decision(
                instrument_id=iid,
                symbol=inst.get("symbol", ""),
                exchange=inst.get("exchange", ""),
                candles=inst.get("candles", []),
                ml_prediction=ml_predictions.get(iid) if ml_predictions else None,
                feature_set=feature_sets.get(iid) if feature_sets else None,
                has_existing_position=existing_positions.get(iid, False) if existing_positions else False,
                decision_date=decision_date,
            )
            decisions.append(dec)
        return decisions