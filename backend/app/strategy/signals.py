"""Day 5: Technical signal computation for the Strategy Engine.

Computes interpretable technical signals from OHLCV candles plus a FeatureSet,
without look-ahead (only data at or before the decision date). Missing data is
None, never silently bullish/bearish.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import math

import numpy as np
import pandas as pd

from app.strategy.config import StrategyConfig
from app.strategy.models import TechnicalSignals


@dataclass
class SignalResult:
    """Result of computing technical signals."""
    signals: TechnicalSignals
    missing: List[str]  # fields that were unavailable


def _safe_float(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        v = float(x)
        if math.isnan(v) or math.isinf(v):
            return None
        return v
    except (TypeError, ValueError):
        return None


def compute_signals(
    candles: List[Dict[str, Any]],
    feature_set: Optional[Any] = None,
    config: Optional[StrategyConfig] = None,
    decision_date: Optional[datetime] = None,
) -> SignalResult:
    """Compute technical signals from candles + features.

    Uses only rows with trading_date <= decision_date (or the last row if none
    given) so there is no look-ahead. Returns TechnicalSignals with None for
    any unavailable field.
    """
    cfg = config or StrategyConfig()
    missing: List[str] = []

    if not candles:
        # Return empty signals with defaults
        return SignalResult(
            signals=_empty_signals(),
            missing=["all"],
        )

    df = pd.DataFrame(candles)
    required = {"open", "high", "low", "close", "volume"}
    if not required.issubset(set(df.columns)):
        missing_cols = sorted(required - set(df.columns))
        return SignalResult(
            signals=_empty_signals(),
            missing=[f"ohlcv:{c}" for c in missing_cols],
        )

    df = df.sort_values("trading_date").reset_index(drop=True)

    if decision_date is not None:
        dts = pd.to_datetime(df["trading_date"])
        cutoff = pd.to_datetime(decision_date)
        df = df[dts <= cutoff].reset_index(drop=True)
        if df.empty:
            return SignalResult(
                signals=_empty_signals(),
                missing=["all"],
            )

    close = df["close"].astype(float).values
    high = df["high"].astype(float).values
    low = df["low"].astype(float).values
    vol = df["volume"].astype(float).values
    n = len(close)

    # Trading date and close price (required fields)
    trading_date = pd.to_datetime(df["trading_date"].iloc[-1]).date()
    last_close = float(close[-1])

    def series(arr):
        return pd.Series(arr)

    # --- Moving averages ---
    sma_20 = _safe_float(series(close).rolling(window=20, min_periods=1).mean().iloc[-1])
    sma_50 = _safe_float(series(close).rolling(window=50, min_periods=1).mean().iloc[-1])
    ema_12 = _safe_float(series(close).ewm(span=12, adjust=False).mean().iloc[-1])
    ema_26 = _safe_float(series(close).ewm(span=26, adjust=False).mean().iloc[-1])

    # --- RSI (Wilder's) ---
    rsi_14: Optional[float] = None
    if n >= 2:
        delta = series(close).diff()
        gain = delta.clip(lower=0)
        loss = (-delta).clip(lower=0)
        avg_gain = gain.ewm(alpha=1.0 / 14, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1.0 / 14, adjust=False).mean()
        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi = 100.0 - (100.0 / (1.0 + rs))
        rsi_14 = _safe_float(rsi.iloc[-1])
        if rsi_14 is None:
            missing.append("rsi_14")

    # --- MACD ---
    macd = macd_signal = macd_hist = None
    if n >= 26:
        ema_fast = series(close).ewm(span=12, adjust=False).mean()
        ema_slow = series(close).ewm(span=26, adjust=False).mean()
        macd_series = ema_fast - ema_slow
        signal_series = macd_series.ewm(span=9, adjust=False).mean()
        macd = _safe_float(macd_series.iloc[-1])
        macd_signal = _safe_float(signal_series.iloc[-1])
        if macd is not None and macd_signal is not None:
            macd_hist = macd - macd_signal
        else:
            missing.extend([f for f, v in (("macd", macd), ("macd_signal", macd_signal)) if v is None])

    # --- ATR (Wilder's) ---
    atr_14 = None
    if n >= 2:
        prev_close = np.concatenate([[close[0]], close[:-1]])
        tr = np.maximum(
            high - low,
            np.maximum(np.abs(high - prev_close), np.abs(low - prev_close)),
        )
        atr_series = pd.Series(tr).ewm(alpha=1.0 / 14, adjust=False).mean()
        atr_14 = _safe_float(atr_series.iloc[-1])
        if atr_14 is None:
            missing.append("atr_14")

    # --- Bollinger Bands ---
    bb_upper = bb_middle = bb_lower = bb_percent = bb_bandwidth = None
    if n >= 20:
        sma_bb = series(close).rolling(window=20, min_periods=1).mean()
        std_bb = series(close).rolling(window=20, min_periods=1).std()
        bb_middle = _safe_float(sma_bb.iloc[-1])
        bb_std = _safe_float(std_bb.iloc[-1])
        if bb_middle is not None and bb_std is not None:
            bb_upper = bb_middle + 2.0 * bb_std
            bb_lower = bb_middle - 2.0 * bb_std
            bb_bandwidth = (bb_upper - bb_lower) / bb_middle if bb_middle > 0 else None
            width = bb_upper - bb_lower
            if width > 0:
                bb_percent = (last_close - bb_lower) / width
            bb_percent = _safe_float(bb_percent)
            bb_bandwidth = _safe_float(bb_bandwidth)
        else:
            missing.append("bb_percent")

    # --- Volume ---
    volume_ratio = None
    vol_sma_20 = None
    if n >= 21:
        vol_sma = series(vol).rolling(window=20, min_periods=1).mean()
        vol_sma_20 = _safe_float(vol_sma.iloc[-1])
        if vol_sma_20 and vol_sma_20 > 0:
            volume_ratio = float(vol[-1]) / vol_sma_20
        volume_ratio = _safe_float(volume_ratio)
        if volume_ratio is None:
            missing.append("volume_ratio")

    # --- Trend direction ---
    trend_up = trend_down = False
    if sma_20 is not None and sma_50 is not None and ema_12 is not None:
        if last_close > ema_12 and ema_12 > sma_20 and sma_20 > sma_50:
            trend_up = True
        elif last_close < ema_12 and ema_12 < sma_20 and sma_20 < sma_50:
            trend_down = True

    # --- RSI levels ---
    rsi_oversold = rsi_overbought = False
    if rsi_14 is not None:
        rsi_oversold = rsi_14 <= cfg.rsi_oversold
        rsi_overbought = rsi_14 >= cfg.rsi_overbought

    # --- MACD signals ---
    macd_bullish = macd_bearish = False
    if macd is not None and macd_signal is not None:
        macd_bullish = macd > macd_signal
        macd_bearish = macd < macd_signal

    # --- BB squeeze ---
    bb_squeeze = False
    if bb_bandwidth is not None:
        bb_squeeze = bb_bandwidth < 0.05  # tight bands

    # --- Volume confirmation ---
    volume_confirmed = False
    if volume_ratio is not None:
        volume_confirmed = volume_ratio >= cfg.volume_multiplier

    # --- Use FeatureSet for additional signals if provided ---
    if feature_set is not None:
        for fname in ("RSI_14", "MACD", "MACD_SIGNAL", "MACD_HIST", "ATR_14",
                      "BB_PCTB", "Vol_SMA_20", "SMA_20", "SMA_50", "EMA_12", "EMA_26"):
            if feature_set.has_feature(fname):
                val = _safe_float(feature_set.get_feature(fname))
                if fname == "RSI_14" and rsi_14 is None:
                    rsi_14 = val
                elif fname == "ATR_14" and atr_14 is None:
                    atr_14 = val
                elif fname == "BB_PCTB" and bb_percent is None:
                    bb_percent = val

    signals = TechnicalSignals(
        trading_date=trading_date,
        close=last_close,
        sma_short=sma_20,
        sma_long=sma_50,
        ema_short=ema_12,
        ema_long=ema_26,
        rsi=rsi_14,
        macd=macd,
        macd_signal=macd_signal,
        macd_hist=macd_hist,
        adx=None,  # Not computed in Day 2
        bb_upper=bb_upper,
        bb_middle=bb_middle,
        bb_lower=bb_lower,
        bb_percent=bb_percent,
        bb_bandwidth=bb_bandwidth,
        atr=atr_14,
        volume=int(vol[-1]) if vol[-1] > 0 else None,
        volume_sma=vol_sma_20,
        relative_volume=volume_ratio,
        trend_up=trend_up,
        trend_down=trend_down,
        rsi_oversold=rsi_oversold,
        rsi_overbought=rsi_overbought,
        macd_bullish=macd_bullish,
        macd_bearish=macd_bearish,
        bb_squeeze=bb_squeeze,
        volume_confirmed=volume_confirmed,
        has_sufficient_data=n >= 50,
    )
    return SignalResult(signals=signals, missing=missing)


def _empty_signals() -> TechnicalSignals:
    """Return an empty TechnicalSignals with defaults."""
    return TechnicalSignals(
        trading_date=date(1970, 1, 1),
        close=0.0,
        has_sufficient_data=False,
    )