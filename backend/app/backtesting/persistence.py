"""Day 6: Persistence for backtesting results.

Stores backtest runs, trades, and equity curve in separate tables.
Does not overwrite Day 1-5 records (instruments/candles/strategy_decisions).
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.backtesting.config import BacktestConfig


@contextmanager
def _connect(db_path: str):
    conn = sqlite3.connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


BACKTESTS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS backtests (
    backtest_id TEXT PRIMARY KEY,
    instrument_id INTEGER,
    symbol TEXT NOT NULL DEFAULT '',
    exchange TEXT NOT NULL DEFAULT '',
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    initial_equity REAL NOT NULL,
    final_equity REAL NOT NULL,
    total_return REAL NOT NULL,
    total_trades INTEGER NOT NULL,
    winning_trades INTEGER NOT NULL,
    losing_trades INTEGER NOT NULL,
    win_rate REAL NOT NULL,
    profit_factor REAL NOT NULL,
    max_drawdown REAL NOT NULL,
    sharpe_ratio REAL,
    sortino_ratio REAL,
    calmar_ratio REAL,
    total_commission REAL NOT NULL DEFAULT 0,
    total_slippage REAL NOT NULL DEFAULT 0,
    benchmark_return REAL,
    benchmark_equity REAL,
    metadata_json TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_backtests_symbol ON backtests(symbol);
CREATE INDEX IF NOT EXISTS idx_backtests_start ON backtests(start_date);
"""

BACKTEST_TRADES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS backtest_trades (
    trade_id TEXT PRIMARY KEY,
    backtest_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL,
    quantity REAL NOT NULL,
    entry_price REAL NOT NULL,
    entry_time TEXT NOT NULL,
    exit_price REAL,
    exit_time TEXT,
    exit_reason TEXT,
    pnl REAL NOT NULL DEFAULT 0,
    commission REAL NOT NULL DEFAULT 0,
    slippage REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'CLOSED',
    FOREIGN KEY (backtest_id) REFERENCES backtests(backtest_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_backtest_trades_backtest ON backtest_trades(backtest_id);
"""

BACKTEST_EQUITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS backtest_equity_curve (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    backtest_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    cash REAL NOT NULL,
    equity REAL NOT NULL,
    positions_value REAL NOT NULL,
    drawdown REAL NOT NULL DEFAULT 0,
    FOREIGN KEY (backtest_id) REFERENCES backtests(backtest_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_backtest_equity_backtest ON backtest_equity_curve(backtest_id);
"""


def init_backtest_tables(db_path: str) -> None:
    with _connect(db_path) as conn:
        conn.executescript(BACKTESTS_TABLE_SQL + BACKTEST_TRADES_TABLE_SQL + BACKTEST_EQUITY_TABLE_SQL)


def save_backtest(result: Any, db_path: Optional[str] = None, config: Optional[BacktestConfig] = None) -> int:
    cfg = config or BacktestConfig(db_path=db_path) if db_path else BacktestConfig()
    path = db_path or cfg.db_path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    init_backtest_tables(path)

    with _connect(path) as conn:
        conn.execute(
            """INSERT OR REPLACE INTO backtests (
                backtest_id, instrument_id, symbol, exchange,
                start_date, end_date, initial_equity, final_equity,
                total_return, total_trades, winning_trades, losing_trades,
                win_rate, profit_factor, max_drawdown, sharpe_ratio, sortino_ratio, calmar_ratio,
                total_commission, total_slippage, benchmark_return, benchmark_equity,
                metadata_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                result.backtest_id,
                getattr(result, "instrument_id", None),
                getattr(result, "symbol", ""),
                getattr(result, "exchange", ""),
                result.start_date.isoformat() if hasattr(result.start_date, "isoformat") else str(result.start_date),
                result.end_date.isoformat() if hasattr(result.end_date, "isoformat") else str(result.end_date),
                result.initial_equity, result.final_equity, result.total_return,
                result.total_trades, result.winning_trades, result.losing_trades,
                result.win_rate, result.profit_factor, result.max_drawdown,
                result.sharpe_ratio, result.sortino_ratio, result.calmar_ratio,
                result.total_commission, result.total_slippage,
                result.benchmark_return, result.benchmark_equity,
                json.dumps(result.metadata) if result.metadata else None,
            ),
        )
        # replace trades/equity
        conn.execute("DELETE FROM backtest_trades WHERE backtest_id=?", (result.backtest_id,))
        conn.execute("DELETE FROM backtest_equity_curve WHERE backtest_id=?", (result.backtest_id,))
        for t in result.trades:
            conn.execute(
                """INSERT INTO backtest_trades (
                    trade_id, backtest_id, symbol, direction, quantity,
                    entry_price, entry_time, exit_price, exit_time, exit_reason,
                    pnl, commission, slippage, status
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    t.trade_id, result.backtest_id, t.symbol, t.direction.value if hasattr(t.direction, "value") else str(t.direction),
                    t.quantity, t.entry_price,
                    t.entry_time.isoformat() if hasattr(t.entry_time, "isoformat") else str(t.entry_time),
                    t.exit_price,
                    t.exit_time.isoformat() if t.exit_time and hasattr(t.exit_time, "isoformat") else (str(t.exit_time) if t.exit_time else None),
                    t.exit_reason, t.pnl, t.commission, t.slippage,
                    t.status.value if hasattr(t.status, "value") else str(t.status),
                ),
            )
        for e in result.equity_curve:
            conn.execute(
                """INSERT INTO backtest_equity_curve (
                    backtest_id, timestamp, cash, equity, positions_value, drawdown
                ) VALUES (?,?,?,?,?,?)""",
                (
                    result.backtest_id,
                    e.timestamp.isoformat() if hasattr(e.timestamp, "isoformat") else str(e.timestamp),
                    e.cash, e.equity, e.positions_value, e.drawdown,
                ),
            )
        conn.commit()
    return 0


def load_backtest(backtest_id: str, db_path: str = "data/database.db") -> Optional[Dict[str, Any]]:
    path = db_path
    init_backtest_tables(path)
    with _connect(path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM backtests WHERE backtest_id=?", (backtest_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        trades = [dict(r) for r in conn.execute("SELECT * FROM backtest_trades WHERE backtest_id=?", (backtest_id,)).fetchall()]
        equity = [dict(r) for r in conn.execute("SELECT * FROM backtest_equity_curve WHERE backtest_id=?", (backtest_id,)).fetchall()]
        result["trades"] = trades
        result["equity_curve"] = equity
        if result.get("metadata_json"):
            try:
                result["metadata"] = json.loads(result["metadata_json"])
            except Exception:
                result["metadata"] = {}
        return result


def list_backtests(db_path: str = "data/database.db", limit: int = 50) -> List[Dict[str, Any]]:
    init_backtest_tables(db_path)
    with _connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM backtests ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
