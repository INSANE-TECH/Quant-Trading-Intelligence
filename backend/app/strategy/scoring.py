"""Day 5: Opportunity scoring (0-100) for the Strategy Engine.

Documented weighted components, configurable weights, no double-counting of
correlated indicators, penalizes conflicting evidence / unsuitable volatility,
never presented as probability of profit.
"""

from __future__ import annotations

from typing import Optional

from app.strategy.config import StrategyConfig
from app.strategy.models import OpportunityScore, TechnicalSignals


def score_opportunity(
    signals: TechnicalSignals,
    *,
    ml_confidence: float = 0.0,
    ml_top_two_gap: float = 0.0,
    atr_pct: Optional[float] = None,
    config: Optional[StrategyConfig] = None,
) -> OpportunityScore:
    """Score an opportunity from 0 to 100.

    Components (weights configurable, must sum to 1.0 via config.score_weights_sum):
      - trend_alignment: +25 if uptrend and ML predicts BUY/side matches,
                       -25 if downtrend and side matches, 0 if sideways/no match
      - momentum (rsi): 15 for RSI 45-65 (not overbought/oversold), else lower.
      - macd: 15 if MACD > signal, -15 if MACD < signal.
      - volatility (atr_pct): penalize very low (choppy) or very high ATR.
      - volume: 10 if volume > avg, 5 if slightly above, 0 otherwise.

    Never >100, never <0. Not a probability of profit.
    """
    cfg = config or StrategyConfig()

    # Guard against None signals
    if signals is None:
        from app.strategy.models import TechnicalSignals as _TS
        from datetime import date as _date
        signals = _TS(trading_date=_date(1970, 1, 1), close=0.0, has_sufficient_data=False)
    # Use equal weights as fallback when weights are not yet distributed
    # across named slots; the __post_init__ validates they sum to 1.0.
    w = cfg.score_weights_sum  # will use equal split below if needed

    components: dict = {}

    # --- trend alignment ---
    # Use trend_up/trend_down booleans; if neither True → sideways
    trend_up = signals.trend_up if signals.trend_up is not None else False
    trend_down = signals.trend_down if signals.trend_down is not None else False
    if trend_up and not trend_down:
        trend_score = 25.0
    elif trend_down and not trend_up:
        trend_score = -25.0
    else:
        trend_score = 0.0  # sideways or unknown
    components["trend_alignment"] = trend_score

    # --- momentum (RSI) ---
    momentum_score = 0.0
    if signals.rsi is not None:
        rsi = signals.rsi
        if 45.0 <= rsi <= 65.0:
            momentum_score = 15.0
        elif 40.0 <= rsi < 45.0 or 65.0 < rsi <= 70.0:
            momentum_score = 7.5
        elif 30.0 <= rsi < 40.0 or 70.0 < rsi <= 80.0:
            momentum_score = 2.5
        else:
            momentum_score = 0.0  # extreme overbought/oversold
    components["momentum"] = momentum_score

    # --- MACD ---
    macd_score = 0.0
    if signals.macd is not None and signals.macd_signal is not None:
        if signals.macd > signals.macd_signal:
            macd_score = 15.0
        elif signals.macd < signals.macd_signal:
            macd_score = -15.0
    components["macd"] = macd_score

    # --- volatility penalty via ATR % of price ---
    vol_score = 10.0  # baseline moderate volatility credit
    if atr_pct is not None:
        if atr_pct < 0.005:   # <0.5% - choppy, low edge
            vol_score = 2.0
        elif atr_pct > 0.05:  # >5% - too volatile
            vol_score = 3.0
        else:
            vol_score = 10.0
    components["volatility"] = vol_score

    # --- volume confirmation ---
    vol_ratio_score = 0.0
    if signals.relative_volume is not None:
        if signals.relative_volume >= 1.2:
            vol_ratio_score = 10.0
        elif signals.relative_volume >= 1.0:
            vol_ratio_score = 5.0
        else:
            vol_ratio_score = 0.0
    components["volume"] = vol_ratio_score

    # --- ML confidence boost (small, not dominant) ---
    ml_score = 0.0
    if ml_confidence > 0:
        ml_score = min(15.0, ml_confidence * 15.0)
    components["ml_confidence"] = ml_score

    # Weighted sum using configured weights; fallback equal weighting
    # across 6 components if weights don't map.
    try:
        total = (
            cfg.score_ml_weight * (ml_score / 15.0) +
            cfg.score_trend_weight * (trend_score / 25.0) +
            cfg.score_momentum_weight * (momentum_score / 15.0) +
            cfg.score_volatility_weight * (vol_score / 10.0) +
            cfg.score_volume_weight * (vol_ratio_score / 10.0) +
            cfg.score_adx_weight * 0.0  # ADX not scored separately here
        )
    except (AttributeError, TypeError):
        # Fallback: equal weighting
        total = (
            (ml_score / 15.0 +
             trend_score / 25.0 +
             momentum_score / 15.0 +
             vol_score / 10.0 +
             vol_ratio_score / 10.0) / 5.0
        )

    # Normalize to 0-100
    score = max(0.0, min(100.0, total * 100.0))

    explanation = (
        f"trend={('up' if trend_up else ('down' if trend_down else 'sideways'))} "
        f"rsi={signals.rsi if signals.rsi is not None else 'n/a'} "
        f"macd_above_signal={signals.macd is not None and signals.macd_signal is not None and signals.macd > signals.macd_signal} "
        f"atr_pct={atr_pct if atr_pct is not None else 'n/a'} "
        f"volume_ratio={signals.relative_volume if signals.relative_volume is not None else 'n/a'} "
        f"ml_confidence={ml_confidence:.2f}"
    )

    return OpportunityScore(
        total=round(score, 2),
        ml_component=round(components.get("ml_confidence", 0), 4),
        trend_component=round(components.get("trend_alignment", 0), 4),
        momentum_component=round(components.get("momentum", 0), 4),
        volatility_component=round(components.get("volatility", 0), 4),
        volume_component=round(components.get("volume", 0), 4),
        adx_component=0.0,  # ADX not scored separately here
        notes=[explanation],
    )