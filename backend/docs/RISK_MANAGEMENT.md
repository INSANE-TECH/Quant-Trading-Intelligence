# Risk Management Engine

**Day 7 — Quant Trading Intelligence**

---

## 1. Architecture Overview

The Risk Management Engine (`backend/app/risk/`) is the pre-trade validation layer that enforces per-trade and portfolio-level risk limits before approving a trade decision from the Strategy Engine. It implements a deterministic, auditable validation pipeline with circuit breakers for drawdown protection and SQLite-backed audit trail for state recovery.

### Package Structure

```
backend/app/risk/
├── config.py          # RiskConfig — all risk-control parameters
├── models.py          # Data classes: RiskEvent, RiskViolation, PortfolioState, RiskValidationResult
├── validation.py      # validate_trade() — 6-step pre-trade validation pipeline
├── manager.py         # Core risk validation pipeline (validate_trade_risk)
├── exposure.py        # Position/exposure tracking (PortfolioExposure, RiskTrackingState)
├── drawdown.py        # Drawdown circuit breakers (warning/reduce/halt/recovery)
├── persistence.py     # SQLite-backed audit trail and state recovery (RiskDatabase)
└── __init__.py        # Public exports
```

### Validation Pipeline (6 Steps)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. Entry/exit geometry (stop-loss, take-profit, reward-to-risk)            │
├─────────────────────────────────────────────────────────────────────────────┤
│ 2. Position size (risk per trade, max position %, leverage)                 │
├─────────────────────────────────────────────────────────────────────────────┤
│ 3. Concentration (sector/currency exposure limits)                         │
├─────────────────────────────────────────────────────────────────────────────┤
│ 4. Exposure limits (gross/net exposure, concurrent positions)               │
├─────────────────────────────────────────────────────────────────────────────┤
│ 5. Loss limits (daily/weekly/monthly realized P&L)                         │
├─────────────────────────────────────────────────────────────────────────────┤
│ 6. Drawdown circuit breaker (warning/reduce/halt/recovery)                  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Decision Semantics

| Outcome | Meaning | Trigger |
|---------|---------|---------|
| **APPROVED** | Trade passes all risk checks | All 6 steps pass |
| **REJECTED** | Hard violation; trade blocked | Per-trade, concentration, exposure, or loss limit exceeded |
| **HALTED** | Circuit breaker tripped | Drawdown at halt threshold (15% default) |
| **REDUCED** | Position size auto-reduced | Drawdown at reduce threshold (10% default) |

**Critical distinction**: `REJECTED` is a hard block on the trade; `HALTED` suspends all trading until recovery threshold is met (3% default drawdown).

---

## 3. Risk Configuration (`RiskConfig`)

All parameters are **fractions** (e.g., 0.02 = 2%), not percentages to divide by 100.

```python
@dataclass
class RiskConfig:
    # Per-trade limits
    max_risk_per_trade_pct: float = 0.02      # 2% of equity
    max_position_pct_of_equity: float = 0.20  # 20% of equity
    max_leverage: float = 1.0                # No leverage by default
    min_reward_to_risk: float = 1.5          # Minimum R:R ratio
    require_stop_loss: bool = True
    require_take_profit: bool = False
    max_stop_loss_pct: float = 0.05           # 5% max stop distance
    min_stop_loss_pct: float = 0.005          # 0.5% min stop distance

    # Portfolio-level limits
    max_concurrent_positions: int = 10
    max_sector_concentration_pct: float = 0.30  # 30% of equity
    max_currency_exposure_pct: float = 0.50     # 50% of equity
    max_net_exposure_pct: float = 1.0         # 100% of equity
    max_gross_exposure_pct: float = 1.5       # 150% of equity

    # Loss limits (daily/weekly/monthly)
    max_daily_loss_pct: float = 0.03          # 3%
    max_weekly_loss_pct: float = 0.05          # 5%
    max_monthly_loss_pct: float = 0.10         # 10%

    # Drawdown circuit breakers
    drawdown_warning_pct: float = 0.05         # 5%
    drawdown_reduce_pct: float = 0.10          # 10%
    drawdown_halt_pct: float = 0.15            # 15%
    drawdown_recovery_pct: float = 0.03        # 3%

    # Exposure tracking mappings
    sector_mapping: Dict[str, str] = field(default_factory=dict)
    currency_mapping: Dict[str, str] = field(default_factory=dict)

    # Persistence
    db_path: str = "data/database.db"

    # Behavior
    halt_on_violation: bool = True
    auto_reduce_on_drawdown: bool = True
```

**Validation**: `__post_init__` enforces ordering constraints (e.g., `drawdown_warning_pct < drawdown_reduce_pct < drawdown_halt_pct < 1.0`) and range bounds.

---

## 4. Drawdown Circuit Breakers

Four thresholds govern trading behavior as drawdown increases:

| Threshold | Default | Action |
|-----------|---------|--------|
| **Warning** | 5% | Alert; trading continues (auto-reduce if enabled) |
| **Reduce** | 10% | Reduce position sizes; trading continues |
| **Halt** | 15% | Halt all new trades until recovery |
| **Recovery** | 3% | Resume normal trading (drawdown below threshold) |

State machine: `normal → warning → reduce → halt → recovery → normal`

`DrawdownTracker` tracks peak equity and current equity, computing drawdown as `(peak - current) / peak`. `CircuitBreakerStatus.check_and_update()` transitions between states.

---

## 5. Exposure Tracking

### Data Structures

- **`PositionExposure`**: Per-symbol tracking (quantity, entry_price, market_value, unrealized/realized P&L).
- **`SectorCurrencyExposure`**: Aggregates exposure by sector and currency.
- **`PortfolioExposure`**: Aggregate gross long/short, net exposure, sector/currency breakdowns, per-symbol positions.
- **`RiskTrackingState`**: Current risk state — equity, peak equity, daily/weekly/monthly realized P&L, exposure, drawdown_pct, days since last win/loss.

### Exposure Updates

`PortfolioExposure.update_position()` adds/updates a position and recalculates all aggregates. `clear_position()` removes a position entirely. Sector/currency tallies are updated via `add_position()`/`remove_position()`.

---

## 6. Models & Data Structures

### `RiskValidationResult`

```python
@dataclass
class RiskValidationResult:
    approved: bool
    decision_outcome: DecisionOutcome  # APPROVED / REJECTED / HALTED / REDUCED
    severity: ViolationSeverity        # WARNING / DANGER / CRITICAL
    violation_type: Optional[ViolationType]
    message: str
    breach_pct: float                 # Fraction by which limit was breached
    position_size_check: bool
    concentration_check: bool
    exposure_check: bool
    loss_limit_check: bool
    drawdown_check: bool
    metadata: Dict[str, Any]
```

### `PortfolioState`

Full portfolio snapshot: equity, positions, gross/short/net exposure, sector/currency exposure, daily/weekly/monthly realized P&L, peak equity, max drawdown %.

### `RiskEvent` / `RiskViolation`

Audit records for risk events and individual violations, with `to_dict()`/`from_dict()` serialization.

---

## 7. Persistence (`RiskDatabase`)

SQLite-backed audit trail with 4 tables:

| Table | Purpose |
|-------|---------|
| `risk_events` | All risk-checking events (signals, violations, rulings) |
| `risk_violations` | Per-trade, concentration, exposure, loss, drawdown violations |
| `portfolio_snapshots` | Portfolio state snapshots for recovery and audit |
| `validation_results` | Validation result history |

Global singleton: `get_risk_db()` / `init_risk_db(db_path)`.

---

## 8. Integration with Strategy Engine

The Risk Engine validates `TradeDecision` objects produced by the Strategy Engine. The validation pipeline:

1. Extracts `trade_plan` (entry_price, stop_loss, take_profit, quantity) from the decision.
2. Validates entry/exit geometry and reward-to-risk ratio.
3. Checks position size against risk per trade and max position %.
4. Validates sector/currency concentration and gross/net exposure.
5. Checks daily/weekly/monthly loss limits.
6. Evaluates drawdown circuit breakers.

**Entry point**: `validate_trade(trade_decision, config, state)` in `backend/app/risk/validation.py`.

---

## 9. Example Usage

```python
from app.risk.validation import validate_trade
from app.risk.config import RiskConfig, DEFAULT_RISK_CONFIG
from app.risk.exposure import RiskTrackingState

# Create a risk tracking state
state = RiskTrackingState(
    equity=100_000.0,
    peak_equity=100_000.0,
    daily_realized_pnl=0.0,
)

# Validate a trade decision
result = validate_trade(
    trade_decision=decision,  # TradeDecision from StrategyEngine
    config=DEFAULT_RISK_CONFIG,
    state=state,
)

print(result.approved)           # True / False
print(result.decision_outcome)   # DecisionOutcome.APPROVED / REJECTED / HALTED / REDUCED
print(result.message)            # Human-readable explanation
print(result.breach_pct)         # Fraction breached (0 if none)
```

---

## 10. Test Results

**53 Day 7 risk tests** — all passing (20+ test categories):

| Test Class | Tests | Focus |
|------------|-------|-------|
| `TestRiskConfig` | 5 | Config validation and defaults |
| `TestPerTradeLimits` | 7 | Stop-loss, take-profit, reward-to-risk |
| `TestConcentrationLimits` | 6 | Sector/currency exposure |
| `TestExposureLimits` | 6 | Gross/net exposure, leverage |
| `TestLossLimits` | 6 | Daily/weekly/monthly loss |
| `TestDrawdownCircuitBreakers` | 8 | Warning/reduce/halt/recovery |
| `TestRiskValidationResult` | 4 | Result structure and serialization |
| `TestPortfolioState` | 5 | State tracking and updates |
| `TestIntegration` | 6 | End-to-end with Strategy Engine decisions |

**Full backend suite**: 254 tests pass (Day 5 + Day 6 + Day 7 baseline intact).

---

## 11. Known Limitations

| Area | Limitation |
|------|------------|
| **Position sizing** | Uses simplified market value estimate; does not integrate with actual broker position sizes |
| **Concentration tracking** | Requires sector/currency mappings in config; defaults to empty (no concentration checks) |
| **Loss limits** | Uses realized P&L only; does not account for unrealized (open) losses |
| **Drawdown** | Peak equity tracked from state; no automatic daily reset in validation pipeline |
| **Persistence** | Global singleton database; tests may create temporary DB files |
| **No execution** | Risk engine approves/rejects decisions only; no order management or broker integration |
| **Leverage** | `max_leverage` check is informational (warns but does not hard-reject) |

---

## 12. Files Changed in Day 7

| File | Purpose |
|------|---------|
| `backend/app/risk/__init__.py` | Public exports |
| `backend/app/risk/config.py` | RiskConfig dataclass |
| `backend/app/risk/models.py` | RiskEvent, RiskViolation, PortfolioState, RiskValidationResult |
| `backend/app/risk/validation.py` | 6-step validation pipeline (`validate_trade`) |
| `backend/app/risk/manager.py` | Core risk validation (`validate_trade_risk`) |
| `backend/app/risk/exposure.py` | Position/exposure tracking |
| `backend/app/risk/drawdown.py` | Drawdown circuit breakers |
| `backend/app/risk/persistence.py` | SQLite audit trail (`RiskDatabase`) |
| `backend/tests/test_risk.py` | 53 comprehensive test cases |
| `backend/docs/RISK_MANAGEMENT.md` | This document |

---

*Day 7 complete. All 53 risk tests pass; 254 backend tests pass (baseline intact).*