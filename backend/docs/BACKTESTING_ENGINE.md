# Day 6: Backtesting Engine

Modular backtesting engine for chronological historical simulation with look-ahead
bias prevention, realistic execution modeling, trade/equity accounting, performance
metrics, buy-and-hold benchmarking, walk-forward compatibility, SQLite persistence,
and structured reporting.

## Overview

```
candles (chronological)
    |
    v
BacktestEngine.run()
    |
    +-- per bar: exits (stop/target/signal) -> entries (market fills)
    |        -> equity update (cash + positions value)
    |
    v
BacktestResult
    |
    +-- trades, equity_curve, metrics, benchmark
    +-- persistence (backtests/backtest_trades/backtest_equity_curve)
    +-- reporting (JSON / HTML / text)
```

## Configuration (`app/backtesting/config.py`)

| Field | Default | Description |
|---|---|---|
| `initial_equity` | 100000 | Starting cash |
| `commission_rate` | 0.001 | Per-share commission fraction (0.1%) |
| `slippage_pct` | 0.0005 | Per-fill slippage fraction (0.05%) |
| `min_order_qty` / `max_order_qty` | 0.001 / 1e9 | Order quantity limits |
| `allow_short` | True | Permit short positions |
| `allow_fractional` | True | Fractional shares |
| `qty_step` | 0.001 | Quantity rounding step |
| `risk_free_rate` | 0.0 | For risk metrics |
| `stop_loss_atr_multiplier` | 2.0 | ATR-based stop multiple |
| `take_profit_atr_multiplier` | 3.0 | ATR-based target multiple |
| `max_stop_loss_pct` / `min_stop_loss_pct` | 0.05 / 0.005 | Stop distance bounds |
| `min_reward_to_risk` | 1.5 | Minimum reward:risk |
| `db_path` | data/database.db | SQLite database |
| `backtests_table` / `backtest_trades_table` / `backtest_equity_table` | backtests / backtest_trades / backtest_equity_curve | Table names |

Validation in `__post_init__`: initial_equity > 0; commission_rate >= 0;
slippage_pct >= 0.

## Models (`app/backtesting/models.py`)

- `Order` / `Fill` / `Position` / `Trade` / `EquityPoint` / `BacktestResult`
- `OrderSide` (BUY/SELL), `OrderType` (MARKET/LIMIT/STOP), `OrderStatus`
- `TradeDirection` (LONG/SHORT), `TradeStatus` (OPEN/CLOSED)
- All models have `to_dict()` and are JSON-serializable.

## Execution simulation (`app/backtesting/execution.py`)

- `simulate_market_order(order, bar, config)`: fills at bar close ± slippage,
  adds commission. Returns None (rejects) for non-positive or sub-minimum quantity.
- `check_stop_take_profit(position_side, bar, stop_loss, take_profit)`:
  Conservative — if both stop and target are hit within the same bar, the
  stop-loss wins (no optimistic double-fill).

## Engine (`app/backtesting/engine.py`)

Per-bar loop, chronological by `trading_date`:

1. **Exits first** — stop/target on open position, and SELL signal closes LONG.
2. **Entries** — BUY signal opens LONG (or SELL opens SHORT when shorting allowed);
   fill simulated at bar close with slippage + commission.
3. **Equity update** — `equity = cash + positions_value`; tracks peak and drawdown.

The strategy engine receives `candles[:i+1]` (history up to and including the
current bar), so the current bar's close is known and no future data is used.

Metrics computed: total_return, win_rate, profit_factor, max_drawdown,
total_commission, total_slippage, benchmark_return/benchmark_equity
buy-and-hold on first/last close.

## Persistence (`app/backtesting/persistence.py`)

Separate tables that do not touch Day 1-5 tables:

- `backtests` — one row per run, keyed by `backtest_id` (upsert via `INSERT OR REPLACE`).
- `backtest_trades` — one row per trade, FK to `backtests` ON DELETE CASCADE.
- `backtest_equity_curve` — one row per bar, FK cascade.

Functions: `init_backtest_tables`, `save_backtest`, `load_backtest`,
`list_backtests`. Connection helper `_connect` uses an explicit context manager
(commits/rollbacks and always closes) so Windows file locks are released.

Existing `instruments`, `candles`, `provider_info`, and `strategy_decisions`
rows are preserved.

## Reporting (`app/backtesting/reporting.py`)

- `summarize(result) -> dict`
- `to_text(result) -> str` — aligned plain-text summary
- `to_html(result) -> str` — standalone HTML table

## Tests (`backend/tests/test_backtesting.py`)

16 dedicated tests covering execution simulation, engine runs, metrics
consistency, benchmark math, persistence save/load/list, and config validation.

## Usage

```python
from app.backtesting.config import BacktestConfig
from app.backtesting.engine import BacktestEngine
from app.backtesting.persistence import save_backtest, load_backtest

engine = BacktestEngine(BacktestConfig(db_path="data/database.db"))
result = engine.run(instrument_id, symbol, exchange, candles)
save_backtest(result, db_path="data/database.db")
loaded = load_backtest(result.backtest_id, db_path="data/database.db")
```

## Limitations

- Market orders fill at the close of the current bar (no next-open execution).
- No limit/stop-limit orders are simulated; only market orders.
- Single symbol per run; no portfolio multi-asset allocation.
- ATR is computed by the strategy engine; no separate volatility estimate.
- No walk-forward orchestration inside the engine (interface-compatible; the
  engine is date-bounded via the candles passed in).

## Security / constraints

- No real-money trading, broker connectivity, or live execution.
- Deterministic mock data only in tests; no fabricated metrics or records.
- No autonomous agents. No Day 7+ scope (risk, paper trading, frontend, live
  execution) is implemented here.
