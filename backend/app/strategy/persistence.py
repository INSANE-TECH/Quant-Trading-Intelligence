"""Day 5: Persistence for strategy decisions.

Stores decisions in the existing SQLite database using a new table.
Idempotent upsert, reproducible, records full snapshot for audit.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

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


# --- Table schema ---
DECISIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS strategy_decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    instrument_id INTEGER NOT NULL,
    symbol TEXT NOT NULL DEFAULT '',
    exchange TEXT NOT NULL DEFAULT '',
    trading_date TEXT NOT NULL DEFAULT '',
    decision_type TEXT NOT NULL,
    reason TEXT NOT NULL,
    ml_prediction_json TEXT,
    technical_signals_json TEXT,
    opportunity_score_json TEXT,
    trade_plan_json TEXT,
    position_size_json TEXT,
    explanation TEXT,
    config_version TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(instrument_id, timestamp, decision_type)
);
CREATE INDEX IF NOT EXISTS idx_strat_decisions_inst_time
    ON strategy_decisions(instrument_id, timestamp);
"""


def init_decisions_table(db_path: str) -> None:
    """Create the strategy_decisions table if it doesn't exist."""
    with sqlite3.connect(db_path) as conn:
        conn.executescript(DECISIONS_TABLE_SQL)
        # Backfill columns for tables created before symbol/exchange/trading_date existed
        existing = {row[1] for row in conn.execute("PRAGMA table_info(strategy_decisions)").fetchall()}
        for col, decl in (
            ("symbol", "TEXT NOT NULL DEFAULT ''"),
            ("exchange", "TEXT NOT NULL DEFAULT ''"),
            ("trading_date", "TEXT NOT NULL DEFAULT ''"),
        ):
            if col not in existing:
                try:
                    conn.execute(f"ALTER TABLE strategy_decisions ADD COLUMN {col} {decl}")
                except sqlite3.OperationalError:
                    pass
        conn.commit()


def _to_json(obj: Any) -> Optional[str]:
    if obj is None:
        return None
    if hasattr(obj, "to_dict"):
        return json.dumps(obj.to_dict())
    if hasattr(obj, "__dict__"):
        return json.dumps(obj.__dict__)
    return json.dumps(obj)


def _from_json(cls, data: Optional[str]):
    if data is None:
        return None
    try:
        d = json.loads(data)
        if hasattr(cls, "from_dict"):
            return cls.from_dict(d)
        return d
    except Exception:
        return None


def save_decision(
    decision: TradeDecision,
    db_path: Optional[str] = None,
) -> int:
    """Persist a TradeDecision. Returns the decision_id (or -1 on failure).

    Idempotent: upsert on (instrument_id, timestamp, decision_type).
    """
    path = db_path or StrategyConfig().db_path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    init_decisions_table(path)

    ml_json = _to_json(decision.ml_prediction)
    tech_json = _to_json(decision.technical_signals)
    score_json = _to_json(decision.opportunity_score)
    plan_json = _to_json(decision.trade_plan)
    size_json = _to_json(decision.position_size)

    with sqlite3.connect(path) as conn:
        cur = conn.execute(
            """
            INSERT INTO strategy_decisions (
                instrument_id, symbol, exchange, trading_date,
                decision_type, reason,
                ml_prediction_json, technical_signals_json,
                opportunity_score_json, trade_plan_json,
                position_size_json, explanation, config_version, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(instrument_id, timestamp, decision_type) DO UPDATE SET
                symbol=excluded.symbol,
                exchange=excluded.exchange,
                trading_date=excluded.trading_date,
                reason=excluded.reason,
                ml_prediction_json=excluded.ml_prediction_json,
                technical_signals_json=excluded.technical_signals_json,
                opportunity_score_json=excluded.opportunity_score_json,
                trade_plan_json=excluded.trade_plan_json,
                position_size_json=excluded.position_size_json,
                explanation=excluded.explanation,
                config_version=excluded.config_version,
                created_at=datetime('now')
            """,
            (
                decision.instrument_id,
                decision.symbol,
                decision.exchange,
                decision.trading_date.isoformat() if hasattr(decision.trading_date, "isoformat") else str(decision.trading_date),
                decision.decision.value,
                decision.reasons[0].value if decision.reasons else DecisionReason.OK.value,
                ml_json,
                tech_json,
                score_json,
                plan_json,
                size_json,
                decision.explanations[0] if decision.explanations else "",
                decision.config_version,
                decision.timestamp.isoformat(),
            ),
        )
        conn.commit()
        # Return the rowid of inserted/updated row
        return cur.lastrowid or -1


def get_decisions_for_instrument(
    instrument_id: int,
    db_path: Optional[str] = None,
    limit: int = 100,
    since: Optional[datetime] = None,
) -> List[TradeDecision]:
    """Retrieve decisions for an instrument, newest first."""
    path = db_path or StrategyConfig().db_path
    init_decisions_table(path)

    query = """
        SELECT instrument_id, symbol, exchange, trading_date,
               decision_type, reason,
               ml_prediction_json, technical_signals_json,
               opportunity_score_json, trade_plan_json,
               position_size_json, explanation, config_version,
               timestamp
        FROM strategy_decisions
        WHERE instrument_id = ?
    """
    params: List[Any] = [instrument_id]
    if since:
        query += " AND timestamp >= ?"
        params.append(since.isoformat())
    query += " ORDER BY timestamp DESC LIMIT ?"
    params.append(limit)

    results = []
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        for row in conn.execute(query, params):
            results.append(_row_to_decision(row))
    return results


def get_latest_decision(
    instrument_id: int,
    db_path: Optional[str] = None,
) -> Optional[TradeDecision]:
    """Get the most recent decision for an instrument."""
    decisions = get_decisions_for_instrument(instrument_id, db_path, limit=1)
    return decisions[0] if decisions else None


def _row_to_decision(row: sqlite3.Row) -> TradeDecision:
    ml = _from_json(MLPrediction, row["ml_prediction_json"])
    tech = _from_json(TechnicalSignals, row["technical_signals_json"])
    score = _from_json(OpportunityScore, row["opportunity_score_json"])
    plan = _from_json(TradePlan, row["trade_plan_json"])
    size = _from_json(PositionSize, row["position_size_json"])
    return TradeDecision(
        instrument_id=row["instrument_id"],
        symbol=row["symbol"] or "",
        exchange=row["exchange"] or "",
        trading_date=date.fromisoformat(row["trading_date"]) if row["trading_date"] else date(1970, 1, 1),
        decision=DecisionType(row["decision_type"]),
        reasons=[DecisionReason(row["reason"])] if row["reason"] else [],
        ml_prediction=ml,
        technical_signals=tech,
        opportunity_score=score,
        trade_plan=plan,
        position_size=size,
        explanations=[row["explanation"]] if row["explanation"] else [],
        config_version=row["config_version"],
        timestamp=datetime.fromisoformat(row["timestamp"]),
    )