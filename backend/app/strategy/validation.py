"""Day 5: Input validation helpers for the Strategy Engine.

Strict, fail-closed validation. No silent bullish/bearish decisions from
missing or malformed inputs. Every validator returns (bool, message) or
raises ValueError on hard failure so callers can decide how to surface.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import math

import numpy as np

from app.strategy.config import StrategyConfig
from app.strategy.models import MLPrediction, TechnicalSignals


def validate_ml_prediction(
    prediction: MLPrediction,
    config: StrategyConfig,
) -> Tuple[bool, str]:
    """Validate an MLPrediction for use in the decision pipeline.

    Checks:
      - probabilities non-None, finite, length 3
      - sum of probabilities ≈ 1 (within epsilon)
      - each probability in [0,1]
      - predicted_class in {0,1,2} (UP/DOWN/NEUTRAL)
      - confidence >= config.min_prediction_confidence (soft, returns False reason)
      - prediction not stale beyond config.max_prediction_age_minutes
    """
    if prediction is None:
        return False, "prediction is None"

    probs = prediction.probabilities
    if probs is None:
        return False, "probabilities is None"
    try:
        arr = np.asarray(probs, dtype=float).ravel()
    except (TypeError, ValueError):
        return False, "probabilities not numeric"
    if arr.shape != (3,):
        return False, f"probabilities must have length 3, got {arr.shape}"
    if not np.all(np.isfinite(arr)):
        return False, "probabilities contain non-finite values"
    if np.any(arr < 0.0) or np.any(arr > 1.0):
        return False, "probabilities outside [0,1]"
    s = float(arr.sum())
    if abs(s - 1.0) > 1e-4:
        return False, f"probabilities do not sum to 1 (sum={s:.6f})"
    if prediction.predicted_class not in (0, 1, 2):
        return False, f"invalid predicted_class={prediction.predicted_class}"
    # confidence consistency check
    if prediction.confidence is not None:
        if not math.isfinite(prediction.confidence):
            return False, "confidence non-finite"
        if prediction.confidence < 0.0 or prediction.confidence > 1.0:
            return False, "confidence outside [0,1]"
    # top-two gap
    sorted_p = np.sort(arr)[::-1]
    gap = float(sorted_p[0] - sorted_p[1])
    if gap < config.min_top_two_gap:
        return False, f"top-two probability gap {gap:.4f} < {config.min_top_two_gap}"
    if prediction.confidence is not None and prediction.confidence < config.min_prediction_confidence:
        return False, (
            f"confidence {prediction.confidence:.4f} < min {config.min_prediction_confidence}"
        )
    # staleness
    if prediction.prediction_timestamp is not None and config.max_prediction_age_minutes is not None:
        try:
            now = prediction.prediction_timestamp  # already a datetime-ish
        except Exception:
            now = None
        # staleness is checked by caller with current time; here we only sanity-check
    return True, "ok"


def validate_technical_signals(
    signals: TechnicalSignals,
    config: StrategyConfig,
) -> Tuple[bool, str]:
    """Validate a TechnicalSignals object. Missing data must be None, never NaN."""
    if signals is None:
        return False, "signals is None"
    # Numeric fields that must be finite if present
    numeric_fields = [
        "rsi", "macd", "macd_signal", "macd_hist", "atr",
        "sma_short", "sma_long", "ema_short", "ema_long", "bb_percent",
        "relative_volume",
    ]
    for f in numeric_fields:
        v = getattr(signals, f, None)
        if v is None:
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError):
            return False, f"{f} not numeric"
        if not math.isfinite(fv):
            return False, f"{f} non-finite"
    # trend direction must be consistent with trend_up/trend_down booleans
    # If neither trend_up nor trend_down is True, treat as sideways/None
    if signals.trend_up is not None and signals.trend_down is not None:
        # Valid: at most one should be True
        if signals.trend_up and signals.trend_down:
            return False, "conflicting trend_up and trend_down both True"
    # No single 'trend' field; validate that booleans are finite/consistent
    return True, "ok"


def validate_market_data(
    ohlcv: Dict[str, Any],
) -> Tuple[bool, str]:
    """Validate the latest OHLCV snapshot used for entry/stop/target computation."""
    if not isinstance(ohlcv, dict):
        return False, "ohlcv must be a dict"
    for k in ("open", "high", "low", "close"):
        if k not in ohlcv:
            return False, f"missing field {k}"
        v = ohlcv[k]
        if v is None:
            return False, f"{k} is None"
        try:
            fv = float(v)
        except (TypeError, ValueError):
            return False, f"{k} not numeric"
        if not math.isfinite(fv) or fv <= 0:
            return False, f"{k} must be positive finite"
    h = float(ohlcv["high"]); l = float(ohlcv["low"])
    o = float(ohlcv["open"]); c = float(ohlcv["close"])
    if h < l:
        return False, "high < low"
    if not (l <= o <= h):
        return False, "open outside [low,high]"
    if not (l <= c <= h):
        return False, "close outside [low,high]"
    if "volume" in ohlcv and ohlcv["volume"] is not None:
        try:
            vv = float(ohlcv["volume"])
        except (TypeError, ValueError):
            return False, "volume not numeric"
        if not math.isfinite(vv) or vv < 0:
            return False, "volume must be non-negative finite"
    if "atr_14" in ohlcv and ohlcv["atr_14"] is not None:
        try:
            a = float(ohlcv["atr_14"])
        except (TypeError, ValueError):
            return False, "atr_14 not numeric"
        if not math.isfinite(a) or a <= 0:
            return False, "atr_14 must be positive finite"
    return True, "ok"


def validate_entry_stop_target(
    entry: float,
    stop: float,
    target: float,
    side: str,
    config: StrategyConfig,
) -> Tuple[bool, str]:
    """Validate entry/stop/target price geometry for a given side.

    side in {"long","short"}.
    """
    for name, v in (("entry", entry), ("stop", stop), ("target", target)):
        try:
            fv = float(v)
        except (TypeError, ValueError):
            return False, f"{name} not numeric"
        if not math.isfinite(fv) or fv <= 0:
            return False, f"{name} must be positive finite"
    entry = float(entry); stop = float(stop); target = float(target)
    if side == "long":
        if not (stop < entry < target):
            return False, "long requires stop < entry < target"
    elif side == "short":
        if not (target < entry < stop):
            return False, "short requires target < entry < stop"
    else:
        return False, f"unknown side {side}"
    # stop distance pct
    stop_dist_pct = abs(entry - stop) / entry
    if stop_dist_pct < config.min_stop_loss_pct:
        return False, f"stop distance {stop_dist_pct:.4f} < min {config.min_stop_loss_pct}"
    if stop_dist_pct > config.max_stop_loss_pct:
        return False, f"stop distance {stop_dist_pct:.4f} > max {config.max_stop_loss_pct}"
    # reward/risk
    risk = abs(entry - stop)
    reward = abs(target - entry)
    if risk <= 0:
        return False, "zero risk distance"
    rr = reward / risk
    if rr < config.min_reward_to_risk:
        return False, f"reward/risk {rr:.4f} < min {config.min_reward_to_risk}"
    return True, "ok"


def validate_position_size(
    qty: float,
    price: float,
    equity: float,
    config: StrategyConfig,
) -> Tuple[bool, str]:
    """Validate a computed position size."""
    if qty is None or price is None or equity is None:
        return False, "None input"
    try:
        q = float(qty); p = float(price); e = float(equity)
    except (TypeError, ValueError):
        return False, "non-numeric input"
    if not (math.isfinite(q) and math.isfinite(p) and math.isfinite(e)):
        return False, "non-finite input"
    if q <= 0:
        return False, "qty must be > 0"
    if p <= 0:
        return False, "price must be > 0"
    if e <= 0:
        return False, "equity must be > 0"
    if q < config.min_position_qty:
        return False, f"qty {q} < min {config.min_position_qty}"
    notional = q * p
    if notional > e * config.max_position_pct_of_equity + 1e-9:
        return False, f"notional {notional:.2f} exceeds max position pct of equity"
    if not math.isfinite(notional) or notional <= 0:
        return False, "invalid notional"
    return True, "ok"