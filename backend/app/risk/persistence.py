"""Day 7: Risk Management Engine - persistence layer.

Handles saving and loading of risk events, violations, and portfolio state
to/from SQLite database for audit trail and state recovery.
"""

from __future__ import annotations

import sqlite3
import json
import os
from datetime import datetime, date, timezone
from typing import Dict, List, Optional, Any

from app.risk.models import (
    RiskEvent,
    RiskViolation,
    PortfolioState,
    RiskValidationResult,
    DecisionOutcome,
    ViolationType,
    ViolationSeverity,
)


class RiskDatabase:
    """SQLite-backed persistence for risk events and violations.

    Stores:
    - Risk events (generated signals, violations, rulings)
    - Risk violations (per-trade, concentration, exposure, loss, drawdown)
    - Portfolio state snapshots (for recovery and audit)
    - Validation result history
    """

    def __init__(self, db_path: str = "risk_events.db") -> None:
        self.db_path = db_path
        self._ensure_dir()
        self._init_db()

    def _ensure_dir(self) -> None:
        """Ensure the database directory exists."""
        db_dir = os.path.dirname(self.db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)

    def _init_db(self) -> None:
        """Initialize the database schema."""
        conn = self._get_conn()
        try:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS risk_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    symbol TEXT,
                    details TEXT,
                    severity TEXT,
                    violation_type TEXT,
                    approved INTEGER NOT NULL DEFAULT 1,
                    trade_decision_id TEXT,
                    portfolio_state_snapshot TEXT
                );

                CREATE TABLE IF NOT EXISTS risk_violations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id INTEGER NOT NULL,
                    violation_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    message TEXT NOT NULL,
                    breach_pct REAL,
                    timestamp TEXT NOT NULL,
                    FOREIGN KEY (event_id) REFERENCES risk_events (id)
                );

                CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    equity REAL NOT NULL,
                    peak_equity REAL NOT NULL,
                    daily_realized_pnl REAL NOT NULL DEFAULT 0.0,
                    weekly_realized_pnl REAL NOT NULL DEFAULT 0.0,
                    monthly_realized_pnl REAL NOT NULL DEFAULT 0.0,
                    gross_long_exposure REAL NOT NULL DEFAULT 0.0,
                    gross_short_exposure REAL NOT NULL DEFAULT 0.0,
                    net_exposure REAL NOT NULL DEFAULT 0.0,
                    sector_exposure TEXT NOT NULL DEFAULT '{}',
                    currency_exposure TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL DEFAULT 'active',
                    -- Period-based drawdown tracking fields
                    period_peak_equity REAL NOT NULL DEFAULT 0.0,
                    period_identifier TEXT NOT NULL DEFAULT '',
                    period_reset_period TEXT NOT NULL DEFAULT 'daily',
                    -- Halt recovery acknowledgement fields
                    lifetime_halt_acknowledged INTEGER NOT NULL DEFAULT 0,
                    period_halt_acknowledged INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS validation_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id INTEGER NOT NULL,
                    approved INTEGER NOT NULL DEFAULT 1,
                    decision_outcome TEXT NOT NULL DEFAULT 'APPROVED',
                    severity TEXT NOT NULL DEFAULT 'WARNING',
                    violation_type TEXT,
                    message TEXT NOT NULL,
                    breach_pct REAL,
                    timestamp TEXT NOT NULL,
                    FOREIGN KEY (event_id) REFERENCES risk_events (id)
                );

                CREATE INDEX IF NOT EXISTS idx_risk_events_timestamp ON risk_events(timestamp DESC);
                CREATE INDEX IF NOT EXISTS idx_risk_events_type ON risk_events(event_type);
                CREATE INDEX IF NOT EXISTS idx_violations_event ON risk_violations(event_id);
                CREATE INDEX IF NOT EXISTS idx_snapshots_timestamp ON portfolio_snapshots(timestamp DESC);
                CREATE INDEX IF NOT EXISTS idx_results_event ON validation_results(event_id);
            """)
        finally:
            conn.close()

    def _get_conn(self) -> sqlite3.Connection:
        """Get a database connection with row factory."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def log_event(
        self,
        event_type: str,
        symbol: Optional[str],
        details: Optional[str] = None,
        severity: str = "INFO",
        violation_type: Optional[str] = None,
        approved: bool = True,
        trade_decision_id: Optional[str] = None,
        portfolio_state_snapshot: Optional[Dict] = None,
    ) -> int:
        """Log a risk event to the database.

        Returns the auto-generated event ID.
        """
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                """INSERT INTO risk_events
                   (timestamp, event_type, symbol, details, severity,
                    violation_type, approved, trade_decision_id,
                    portfolio_state_snapshot)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    datetime.now(timezone.utc).isoformat(),
                    event_type,
                    symbol,
                    details,
                    severity,
                    violation_type,
                    1 if approved else 0,
                    trade_decision_id,
                    json.dumps(portfolio_state_snapshot) if portfolio_state_snapshot else None,
                ),
            )
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def log_violation(
        self,
        event_id: int,
        violation_type: str,
        severity: str,
        message: str,
        breach_pct: Optional[float] = None,
    ) -> int:
        """Log a risk violation associated with an event.

        Returns the auto-generated violation ID.
        """
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                """INSERT INTO risk_violations
                   (event_id, violation_type, severity, message, breach_pct, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    event_id,
                    violation_type,
                    severity,
                    message,
                    breach_pct,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def save_portfolio_snapshot(
        self,
        equity: float,
        peak_equity: float,
        daily_realized_pnl: float = 0.0,
        weekly_realized_pnl: float = 0.0,
        monthly_realized_pnl: float = 0.0,
        gross_long_exposure: float = 0.0,
        gross_short_exposure: float = 0.0,
        net_exposure: float = 0.0,
        sector_exposure: Optional[Dict[str, float]] = None,
        currency_exposure: Optional[Dict[str, float]] = None,
        status: str = "active",
        # Period-based drawdown tracking fields
        period_peak_equity: float = 0.0,
        period_identifier: str = "",
        period_reset_period: str = "daily",
        # Halt recovery acknowledgement fields
        lifetime_halt_acknowledged: bool = False,
        period_halt_acknowledged: bool = False,
    ) -> int:
        """Save a portfolio state snapshot.

        Returns the auto-generated snapshot ID.
        """
        conn = self._get_conn()
        try:
            sector_json = json.dumps(sector_exposure) if sector_exposure else json.dumps({})
            currency_json = json.dumps(currency_exposure) if currency_exposure else json.dumps({})

            cursor = conn.execute(
                """INSERT INTO portfolio_snapshots
                   (timestamp, equity, peak_equity, daily_realized_pnl,
                    weekly_realized_pnl, monthly_realized_pnl,
                    gross_long_exposure, gross_short_exposure, net_exposure,
                    sector_exposure, currency_exposure, status,
                    period_peak_equity, period_identifier, period_reset_period,
                    lifetime_halt_acknowledged, period_halt_acknowledged)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    datetime.now(timezone.utc).isoformat(),
                    equity,
                    peak_equity,
                    daily_realized_pnl,
                    weekly_realized_pnl,
                    monthly_realized_pnl,
                    gross_long_exposure,
                    gross_short_exposure,
                    net_exposure,
                    sector_json,
                    currency_json,
                    status,
                    period_peak_equity,
                    period_identifier,
                    period_reset_period,
                    1 if lifetime_halt_acknowledged else 0,
                    1 if period_halt_acknowledged else 0,
                ),
            )
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def save_validation_result(
        self,
        event_id: int,
        approved: bool,
        decision_outcome: str,
        severity: str,
        violation_type: Optional[str] = None,
        message: str = "",
        breach_pct: Optional[float] = None,
    ) -> int:
        """Save a validation result associated with an event.

        Returns the auto-generated result ID.
        """
        conn = self._get_conn()
        try:
            cursor = conn.execute(
                """INSERT INTO validation_results
                   (event_id, approved, decision_outcome, severity,
                    violation_type, message, breach_pct, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    event_id,
                    1 if approved else 0,
                    decision_outcome,
                    severity,
                    violation_type,
                    message,
                    breach_pct,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def get_recent_events(
        self,
        limit: int = 50,
        event_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve recent risk events.

        Returns list of dicts with event data.
        """
        conn = self._get_conn()
        try:
            if event_type:
                rows = conn.execute(
                    """SELECT * FROM risk_events
                       WHERE event_type = ?
                       ORDER BY timestamp DESC
                       LIMIT ?""",
                    (event_type, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT * FROM risk_events
                       ORDER BY timestamp DESC
                       LIMIT ?""",
                    (limit,),
                ).fetchall()

            events = []
            for row in rows:
                events.append({
                    "id": row["id"],
                    "timestamp": row["timestamp"],
                    "event_type": row["event_type"],
                    "symbol": row["symbol"],
                    "details": row["details"],
                    "severity": row["severity"],
                    "violation_type": row["violation_type"],
                    "approved": bool(row["approved"]),
                    "trade_decision_id": row["trade_decision_id"],
                    "portfolio_state_snapshot": json.loads(row["portfolio_state_snapshot"])
                    if row["portfolio_state_snapshot"]
                    else None,
                })
            return events
        finally:
            conn.close()

    def get_violations_by_event(
        self, event_id: int,
    ) -> List[Dict[str, Any]]:
        """Get all violations associated with a specific event."""
        conn = self._get_conn()
        try:
            rows = conn.execute(
                """SELECT * FROM risk_violations
                   WHERE event_id = ?
                   ORDER BY timestamp ASC""",
                (event_id,),
            ).fetchall()

            violations = []
            for row in rows:
                violations.append({
                    "id": row["id"],
                    "event_id": row["event_id"],
                    "violation_type": row["violation_type"],
                    "severity": row["severity"],
                    "message": row["message"],
                    "breach_pct": row["breach_pct"],
                    "timestamp": row["timestamp"],
                })
            return violations
        finally:
            conn.close()

    def get_recent_validations(
        self,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Get recent validation results."""
        conn = self._get_conn()
        try:
            rows = conn.execute(
                """SELECT * FROM validation_results
                   ORDER BY timestamp DESC
                   LIMIT ?""",
                (limit,),
            ).fetchall()

            results = []
            for row in rows:
                results.append({
                    "id": row["id"],
                    "event_id": row["event_id"],
                    "approved": bool(row["approved"]),
                    "decision_outcome": row["decision_outcome"],
                    "severity": row["severity"],
                    "violation_type": row["violation_type"],
                    "message": row["message"],
                    "breach_pct": row["breach_pct"],
                    "timestamp": row["timestamp"],
                })
            return results
        finally:
            conn.close()

    def close(self) -> None:
        """Close the database connection (not persistent, just close current)."""
        pass  # Each call opens and closes its own connection

    def load_latest_portfolio_snapshot(self) -> Optional[Dict[str, Any]]:
        """Load the most recent portfolio snapshot from the database.

        Returns a dict with all snapshot fields, or None if no snapshot exists.
        This can be used to restore RiskTrackingState after restart.
        """
        conn = self._get_conn()
        try:
            row = conn.execute(
                """SELECT * FROM portfolio_snapshots
                   ORDER BY timestamp DESC
                   LIMIT 1"""
            ).fetchone()

            if row is None:
                return None

            return {
                "id": row["id"],
                "timestamp": row["timestamp"],
                "equity": row["equity"],
                "peak_equity": row["peak_equity"],
                "daily_realized_pnl": row["daily_realized_pnl"],
                "weekly_realized_pnl": row["weekly_realized_pnl"],
                "monthly_realized_pnl": row["monthly_realized_pnl"],
                "gross_long_exposure": row["gross_long_exposure"],
                "gross_short_exposure": row["gross_short_exposure"],
                "net_exposure": row["net_exposure"],
                "sector_exposure": json.loads(row["sector_exposure"]) if row["sector_exposure"] else {},
                "currency_exposure": json.loads(row["currency_exposure"]) if row["currency_exposure"] else {},
                "status": row["status"],
                # Period-based drawdown tracking fields
                "period_peak_equity": row["period_peak_equity"],
                "period_identifier": row["period_identifier"],
                "period_reset_period": row["period_reset_period"],
                # Halt recovery acknowledgement fields
                "lifetime_halt_acknowledged": bool(row["lifetime_halt_acknowledged"]),
                "period_halt_acknowledged": bool(row["period_halt_acknowledged"]),
            }
        finally:
            conn.close()

    def restore_risk_tracking_state(self) -> Optional["RiskTrackingState"]:
        """Restore RiskTrackingState from the latest portfolio snapshot.

        Returns a RiskTrackingState instance populated from the database,
        or None if no snapshot exists.
        """
        from app.risk.exposure import RiskTrackingState, PortfolioExposure, PositionExposure

        snapshot = self.load_latest_portfolio_snapshot()
        if snapshot is None:
            return None

        # Create PortfolioExposure from snapshot
        exposure = PortfolioExposure()
        exposure.gross_long_exposure = snapshot["gross_long_exposure"]
        exposure.gross_short_exposure = snapshot["gross_short_exposure"]
        exposure.net_exposure = snapshot["net_exposure"]
        # Note: sector/currency exposure and individual positions would need
        # additional tables to fully restore; using aggregates from snapshot

        state = RiskTrackingState(
            equity=snapshot["equity"],
            peak_equity=snapshot["peak_equity"],
            daily_realized_pnl=snapshot["daily_realized_pnl"],
            weekly_realized_pnl=snapshot["weekly_realized_pnl"],
            monthly_realized_pnl=snapshot["monthly_realized_pnl"],
            exposure=exposure,
            # Period-based drawdown tracking
            period_peak_equity=snapshot["period_peak_equity"],
            period_identifier=snapshot["period_identifier"],
            period_reset_period=snapshot["period_reset_period"],
            # Halt recovery acknowledgement
            lifetime_halt_acknowledged=snapshot["lifetime_halt_acknowledged"],
            period_halt_acknowledged=snapshot["period_halt_acknowledged"],
            timestamp=datetime.fromisoformat(snapshot["timestamp"].replace("Z", "+00:00"))
            if snapshot["timestamp"]
            else datetime.now(timezone.utc),
        )

        return state


# Global instance for the risk module
_default_db_path = os.path.join("backend", "App", "risk", "risk_events.db")
_risk_db: Optional[RiskDatabase] = None


def get_risk_db() -> RiskDatabase:
    """Get the global risk database instance."""
    global _risk_db
    if _risk_db is None:
        _risk_db = RiskDatabase(_default_db_path)
    return _risk_db


def init_risk_db(db_path: str = None) -> RiskDatabase:
    """Initialize or reset the risk database.

    Useful for test setup or fresh start.
    """
    global _risk_db
    if db_path:
        _risk_db = RiskDatabase(db_path)
    elif _risk_db is None:
        _risk_db = RiskDatabase(_default_db_path)
    return _risk_db