# Strategy Engine & Trade Decision System

**Day 5 — Quant Trading Intelligence**

---

## 1. Architecture Overview

The Strategy Engine (`backend/app/strategy/engine.py`) is the central orchestrator that transforms market data and ML predictions into explainable, risk-controlled trade decisions. It implements a deterministic, auditable pipeline with no autonomous execution, backtesting, or paper-trading logic.

### Package Structure

```
backend/app/strategy/
├── config.py          # StrategyConfig — all tunable thresholds
├── models.py          # Data classes: TradeDecision, MLPrediction, TechnicalSignals, OpportunityScore, TradePlan, PositionSize
├── engine.py          # StrategyEngine — main pipeline
├── signals.py         # compute_signals() — technical indicators from OHLCV
├── scoring.py         # score_opportunity() — 0–100 opportunity score
├── rules.py           # make_decision() — BUY/SELL/HOLD/NO_TRADE logic
├── position_sizing.py # compute_position_size() — risk-based sizing
├── validation.py      # Input validators (fail-closed)
├── explanations.py    # Human-readable audit strings
├── persistence.py     # SQLite upsert for strategy_decisions
└── __init__.py        # Public exports
```

### Decision Pipeline (10 Stages)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. Validate market data (OHLCV integrity, bracketing)                       │
├─────────────────────────────────────────────────────────────────────────────┤
│ 2. Compute technical signals (SMA/EMA/RSI/MACD/BB/ATR/Volume/Trend)         │
├─────────────────────────────────────────────────────────────────────────────┤
│ 3. Validate technical signals (finite, no NaN, boolean consistency)         │
├─────────────────────────────────────────────────────────────────────────────┤
│ 4. Validate ML prediction (probs sum≈1, confidence, top-2 gap, staleness)  │
├─────────────────────────────────────────────────────────────────────────────┤
│ 5. Score opportunity (weighted 0–100, not a probability of profit)          │
├─────────────────────────────────────────────────────────────────────────────┤
│ 6. Build trade plan (entry/stop/target from ATR multipliers)               │
├─────────────────────────────────────────────────────────────────────────────┤
│ 7. Validate entry/stop/target geometry & reward/risk                        │
├─────────────────────────────────────────────────────────────────────────────┤
│ 8. Compute position size (risk-based, stepped, capped)                      │
├─────────────────────────────────────────────────────────────────────────────┤
│ 9. Final decision via rules (direction agreement → reward/risk → score)    │
├─────────────────────────────────────────────────────────────────────────────┤
│ 10. Explain + persist (SQLite upsert)                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Decision Semantics

| Decision  | Meaning                                                                 | Typical Reason                    |
|-----------|-------------------------------------------------------------------------|-----------------------------------|
| **BUY**   | Open new long position                                                  | `OK`                              |
| **SELL**  | Open new short position                                                 | `OK`                              |
| **HOLD**  | Maintain existing position (no new signal, but position held)           | `HOLD_POSITION`                   |
| **NO_TRADE** | Do nothing — no position to manage or conditions unsuitable           | `INSUFFICIENT_DATA`, `REWARD_RISK_TOO_LOW`, `ML_CONFIDENCE_LOW`, etc. |

**Critical distinction**: `HOLD` ≠ `NO_TRADE`. `HOLD` is only returned when `has_existing_position=True` and the pipeline would otherwise return `NO_TRADE`. This prevents accidental closure of valid positions while still blocking new entries when conditions are poor.

---

## 3. ML Prediction Validation

Performed by `validate_ml_prediction()` in `validation.py`:

- **Probabilities**: Must be length-3 array `[P(UP), P(DOWN), P(NEUTRAL)]`, all finite, in `[0,1]`, sum ≈ 1.0 (tolerance `1e-4`).
- **Predicted class**: Must be `0` (UP), `1` (DOWN), or `2` (NEUTRAL).
- **Confidence**: Must be ≥ `config.min_prediction_confidence` (default `0.45`).
- **Top-two gap**: `max(prob) - second_max(prob)` ≥ `config.min_top_two_gap` (default `0.05`). Prevents acting on ambiguous predictions.
- **Staleness**: Checked by caller against `config.max_prediction_age_minutes` (default 1440 min = 24h).

A `NEUTRAL` (class 2) prediction is treated as non-actionable → `ML_DIRECTION_DISAGREEMENT` → `NO_TRADE`.

---

## 4. Technical Signal Integration

`compute_signals()` in `signals.py` computes interpretable indicators **without look-ahead**:

| Indicator | Window/Params | Output Field |
|-----------|---------------|--------------|
| SMA short/long | 10 / 30 | `sma_short`, `sma_long` |
| EMA short/long | 12 / 26 | `ema_short`, `ema_long` |
| RSI (Wilder) | 14 | `rsi` |
| MACD | 12/26/9 | `macd`, `macd_signal`, `macd_hist` |
| ATR (Wilder) | 14 | `atr` |
| Bollinger Bands | 20, 2σ | `bb_upper`, `bb_middle`, `bb_lower`, `bb_percent`, `bb_bandwidth` |
| Volume ratio | 20 | `relative_volume` (vs 20-bar SMA) |

**Derived booleans** (no hidden state):
- `trend_up`: `close > ema_12 > sma_20 > sma_50`
- `trend_down`: `close < ema_12 < sma_20 < sma_50`
- `rsi_oversold` / `rsi_overbought`: vs configurable thresholds
- `macd_bullish` / `macd_bearish`: `macd > signal`
- `bb_squeeze`: `bb_bandwidth < 0.05`
- `volume_confirmed`: `relative_volume ≥ volume_multiplier`

Missing data is `None`, never silently bullish/bearish. `has_sufficient_data = n ≥ 50`.

Optional `FeatureSet` from Day 2 can supplement/override computed values for parity with training features.

---

## 5. Opportunity Scoring

`score_opportunity()` in `scoring.py` produces a **0–100 score** (not a probability of profit).

### Components & Weights (configurable, must sum to 1.0)

| Component | Weight (default) | Raw Range | Interpretation |
|-----------|------------------|-----------|----------------|
| ML confidence | 0.30 | 0–15 | Scaled from prediction confidence |
| Trend alignment | 0.20 | ±25 | +25 uptrend, -25 downtrend, 0 sideways |
| Momentum (RSI) | 0.15 | 0–15 | Peak 15 at RSI 45–65; tapers at extremes |
| MACD | 0.15* | ±15 | +15 bullish, -15 bearish |
| Volatility (ATR%) | 0.15 | 2–10 | Penalizes very low (<0.5%) or high (>5%) |
| Volume | 0.10 | 0–10 | +10 if ratio≥1.2, +5 if ≥1.0 |
| ADX | 0.10 | 0 | Not scored in Day 5 (placeholder) |

*MACD uses `score_momentum_weight`; separate ADX weight reserved for future.

**Calculation**: Each component normalized to `[0,1]` (or `[-1,1]` for directional), multiplied by weight, summed, then scaled to 0–100 and clamped.

**Limitations**:
- Not a probability of profit — purely a heuristic filter.
- Weights are risk-control parameters, not optimized against test data.
- Correlated indicators (e.g., trend + MACD) may double-count; weights intentionally conservative.

---

## 6. Entry, Stop-Loss, Take-Profit

Built by `_build_trade_plan()` in `engine.py` using ATR-based multipliers:

```
Long:
  entry  = latest_close
  stop   = entry - stop_loss_atr_multiplier * ATR
  target = entry + take_profit_atr_multiplier * ATR

Short:
  entry  = latest_close
  stop   = entry + stop_loss_atr_multiplier * ATR
  target = entry - take_profit_atr_multiplier * ATR
```

Defaults: `stop_loss_atr_multiplier=2.0`, `take_profit_atr_multiplier=3.0` → reward:risk = 1.5.

**Validated** by `validate_entry_stop_target()`:
- Geometry: `stop < entry < target` (long) or `target < entry < stop` (short).
- Stop distance %: `min_stop_loss_pct ≤ |entry-stop|/entry ≤ max_stop_loss_pct` (default 0.5%–5%).
- Reward/risk: `reward/risk ≥ min_reward_to_risk` (default 1.5).

Stored in `TradePlan` with `risk_per_share`, `reward_per_share`, `reward_to_risk`, `stop_loss_pct`, `take_profit_pct`.

---

## 7. Reward/Risk Validation

`check_reward_risk()` in `rules.py` enforces `plan.reward_per_share / plan.risk_per_share ≥ config.min_reward_to_risk`.

This is the **primary gate** after directional agreement — a trade plan with poor reward/risk is rejected before opportunity score is even checked.

---

## 8. Position Sizing

`compute_position_size()` in `position_sizing.py` — risk-based, deterministic:

```
risk_amount = equity * risk_per_trade_pct        (default 1% of equity)
raw_qty     = risk_amount / |entry - stop|
stepped_qty = floor(raw_qty / qty_step) * qty_step
capped_qty  = min(stepped_qty, max_position_pct_of_equity * equity / entry)
```

Constraints applied in order:
1. **Step rounding** down to `qty_step` (default 0.001).
2. **Minimum qty** `min_position_qty` (default 0.001) → zero if below.
3. **Fractional toggle** `allow_fractional_qty` (default True).
4. **Max position** `max_position_pct_of_equity` (default 20%).

Returns `PositionSize` with `quantity`, `risk_amount`, `equity_used`, `position_value`, `qty_before_constraints`, `constraints_applied`, `valid`, `invalid_reason`.

---

## 9. Explanation Generation

`build_full_explanation()` in `explanations.py` produces a structured audit string:

```
Decision: BUY — All checks passed
| ML: class=UP (0), probs=[0.600, 0.300, 0.100], top2_gap=0.300, confidence=0.750
| Tech: trend=up, RSI=55.2, MACD=0.1234 signal=0.0987 hist=0.0247, SMA_short=150.25 SMA_long=148.10, EMA_short=149.80, ATR=2.1000, BB%=0.520, vol_ratio=1.15
| Score: 62.3/100 [ml=11.25 trend=25.00 momentum=15.00 macd=15.00 volatility=10.00 volume=5.00 adx=0.00]
| Plan: side=long entry=152.50 stop=148.30 target=158.80 risk/share=4.20 reward/share=6.30 R:R=1.50
| Size: qty=23.810 notional=3631.50 risk_amount=1000.00 equity_used=100000.00
```

`build_audit_line()` provides a compact single-line version for logs.

---

## 10. SQLite Persistence

`persistence.py` — table `strategy_decisions`:

```sql
CREATE TABLE strategy_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    instrument_id INTEGER NOT NULL,
    timestamp TEXT NOT NULL,              -- ISO8601 UTC
    trading_date TEXT NOT NULL,           -- YYYY-MM-DD
    decision TEXT NOT NULL,               -- BUY/SELL/HOLD/NO_TRADE
    symbol TEXT, exchange TEXT,
    ml_prediction TEXT,                   -- JSON
    technical_signals TEXT,               -- JSON
    opportunity_score TEXT,               -- JSON
    trade_plan TEXT,                      -- JSON
    position_size TEXT,                   -- JSON
    reasons TEXT,                         -- JSON array
    explanations TEXT,                    -- JSON array
    config_version TEXT,
    UNIQUE(instrument_id, timestamp, decision)
);
```

`save_decision()` performs **idempotent upsert** (same instrument+timestamp+decision = update). Persistence failures are caught and do not block decision return.

---

## 11. Configuration Reference (`StrategyConfig`)

```python
@dataclass
class StrategyConfig:
    # ML
    min_prediction_confidence: float = 0.45
    min_top_two_gap: float = 0.05
    max_prediction_age_minutes: int = 1440

    # Technical
    sma_short_window: int = 10
    sma_long_window: int = 30
    ema_short_window: int = 12
    ema_long_window: int = 26
    rsi_window: int = 14
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    adx_window: int = 14
    adx_min_strength: float = 20.0
    bb_window: int = 20
    bb_num_std: float = 2.0
    atr_window: int = 14
    volume_sma_window: int = 20
    volume_confirmation_required: bool = True
    volume_multiplier: float = 1.0

    # Scoring (sum = 1.0 validated in __post_init__)
    score_ml_weight: float = 0.30
    score_trend_weight: float = 0.20
    score_momentum_weight: float = 0.15
    score_volatility_weight: float = 0.15
    score_volume_weight: float = 0.10
    score_adx_weight: float = 0.10

    # Entry/Stop/Target
    entry_method: str = "market_close"
    stop_loss_atr_multiplier: float = 2.0
    take_profit_atr_multiplier: float = 3.0
    min_reward_to_risk: float = 1.5
    max_stop_loss_pct: float = 0.05
    min_stop_loss_pct: float = 0.005

    # Position sizing
    default_equity: float = 100_000.0
    risk_per_trade_pct: float = 0.01
    min_position_qty: float = 0.001
    qty_step: float = 0.001
    max_position_pct_of_equity: float = 0.20
    allow_fractional_qty: bool = True

    # Persistence
    db_path: str = "data/database.db"
    decisions_table: str = "strategy_decisions"
    config_version: str = "1.0.0"
```

---

## 12. Known Limitations

| Area | Limitation |
|------|------------|
| **Scoring** | Heuristic 0–100; not calibrated to win-rate or expectancy. Weights are risk controls, not optimized. |
| **ADX** | Weight reserved but not computed (Day 2 feature set lacks ADX). |
| **ML integration** | Requires external `MLPrediction`; no model loading/scheduling in Day 5. |
| **Multi-instrument** | Engine processes one instrument per call; `generate_decisions_for_instruments()` is a convenience loop, not a portfolio optimizer. |
| **No execution** | No broker API, no order management, no paper trading — Day 5 is decision generation only. |
| **Staleness check** | Caller must enforce `max_prediction_age_minutes`; validator only sanity-checks timestamp. |
| **Gaps/holidays** | Calendar logic minimal; `decision_date` filters candles but does not adjust for exchange calendars. |
| **Short selling** | Logic symmetric but assumes shortable instruments; no borrow-cost or locate checks. |

---

## 13. Example Usage

```python
from datetime import datetime
from app.strategy.engine import StrategyEngine
from app.strategy.models import MLPrediction

# 1. Load candles (from Day 1 storage) — list of dicts with trading_date, open, high, low, close, volume
candles = [...]  # sorted ascending, ≥50 bars for has_sufficient_data

# 2. Provide an ML prediction (from Day 4 model)
ml_pred = MLPrediction(
    model_name="XGBoost_v1",
    probabilities=[0.62, 0.28, 0.10],
    predicted_class=0,  # UP
    confidence=0.62,
    top_two_gap=0.34,
    prediction_timestamp=datetime.utcnow(),
)

# 3. Create engine and generate decision
engine = StrategyEngine()
decision = engine.generate_decision(
    instrument_id=3,
    symbol="AAPL",
    exchange="NASDAQ",
    candles=candles,
    ml_prediction=ml_pred,
    has_existing_position=False,
    decision_date=datetime(2024, 1, 15),
)

# 4. Inspect
print(decision.decision)           # DecisionType.BUY / SELL / HOLD / NO_TRADE
print(decision.reasons[0])         # DecisionReason.OK / REWARD_RISK_TOO_LOW / etc.
print(decision.explanations[0])    # Full human-readable audit string
print(decision.trade_plan)         # TradePlan or None
print(decision.position_size)      # PositionSize or None

# 5. Decision is automatically persisted to data/database.db
```

---

## 14. Files Changed in Day 5

| File | Purpose |
|------|---------|
| `backend/app/strategy/__init__.py` | Public exports |
| `backend/app/strategy/config.py` | StrategyConfig |
| `backend/app/strategy/models.py` | All dataclasses |
| `backend/app/strategy/engine.py` | Pipeline orchestrator |
| `backend/app/strategy/signals.py` | Technical indicators |
| `backend/app/strategy/scoring.py` | Opportunity score |
| `backend/app/strategy/rules.py` | Decision logic |
| `backend/app/strategy/position_sizing.py` | Risk-based sizing |
| `backend/app/strategy/validation.py` | Input validators |
| `backend/app/strategy/explanations.py` | Audit strings |
| `backend/app/strategy/persistence.py` | SQLite upsert |
| `backend/docs/STRATEGY_ENGINE.md` | This document |

---

*Day 5 complete. Day 6 (walk-forward backtesting) requires explicit approval.*