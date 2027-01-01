"""Day 8: Paper Trading Engine - SQLite Persistence Layer.

Transactional updates for accounts, orders, fills, positions, daily snapshots, risk events.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, date, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Iterator, Tuple
from uuid import uuid4

from .config import (
    PaperTradingConfig,
    OrderType,
    TimeInForce,
    OrderSide,
    OrderStatus,
)
from .models import (
    Account,
    Order,
    Fill,
    Position,
    PortfolioSnapshot,
    PriceQuote,
    RiskEvent,
    SectorCurrencyExposure,
)


@dataclass
class DatabaseConfig:
    """SQLite database configuration."""
    path: str = "paper_trading.db"
    timeout: float = 30.0
    check_same_thread: bool = False


class PaperTradingDatabase:
    """SQLite database for paper trading with transactional operations."""

    _instance: Optional[PaperTradingDatabase] = None
    _lock = threading.Lock()
    _instance_config: Optional[DatabaseConfig] = None

    def __init__(self, config: DatabaseConfig):
        self.config = config
        self._conn: Optional[sqlite3.Connection] = None
        self._local = threading.local()
        self._init_db()

    @classmethod
    def get_instance(cls, config: Optional[DatabaseConfig] = None) -> PaperTradingDatabase:
        """Get singleton instance.

        If config is provided and differs from the existing instance's config,
        a new instance will be created. Use reset_instance() to force recreation.
        """
        with cls._lock:
            if cls._instance is None:
                if config is None:
                    config = DatabaseConfig()
                cls._instance = cls(config)
                cls._instance_config = config
            elif config is not None and config.path != cls._instance_config.path:
                # Config differs - create new instance for isolation
                cls._instance = cls(config)
                cls._instance_config = config
            return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton instance for test isolation.

        Call this in test setup/teardown to ensure tests don't share
        database state with each other or with runtime.
        """
        with cls._lock:
            if cls._instance is not None:
                cls._instance.close()
                cls._instance = None
                cls._instance_config = None

    def _get_connection(self) -> sqlite3.Connection:
        """Get thread-local database connection."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(
                self.config.path,
                timeout=self.config.timeout,
                check_same_thread=self.config.check_same_thread,
            )
            self._local.conn.row_factory = sqlite3.Row
            # Enable foreign keys
            self._local.conn.execute("PRAGMA foreign_keys = ON")
            # WAL mode for better concurrency
            self._local.conn.execute("PRAGMA journal_mode = WAL")
            # Initialize schema for this connection (needed for :memory: databases)
            self._init_db_for_connection(self._local.conn)
        return self._local.conn

    def close(self) -> None:
        """Close thread-local database connection."""
        if hasattr(self._local, 'conn') and self._local.conn is not None:
            self._local.conn.close()
            self._local.conn = None

    def _init_db_for_connection(self, conn: sqlite3.Connection) -> None:
        """Initialize database schema for a specific connection."""
        # Accounts table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                initial_equity REAL NOT NULL,
                cash_balance REAL NOT NULL,
                buying_power REAL NOT NULL,
                margin_used REAL NOT NULL DEFAULT 0,
                maintenance_margin REAL NOT NULL DEFAULT 0,
                currency TEXT NOT NULL DEFAULT 'USD',
                leverage REAL NOT NULL DEFAULT 1.0,
                created_at TIMESTAMP NOT NULL,
                updated_at TIMESTAMP NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                config_json TEXT
            )
        """)

        # Orders table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                client_order_id TEXT,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                order_type TEXT NOT NULL,
                time_in_force TEXT NOT NULL DEFAULT 'DAY',
                quantity REAL NOT NULL,
                filled_quantity REAL NOT NULL DEFAULT 0,
                remaining_quantity REAL NOT NULL,
                limit_price REAL,
                stop_price REAL,
                avg_fill_price REAL,
                commission REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'PENDING',
                submitted_at TIMESTAMP,
                updated_at TIMESTAMP NOT NULL,
                filled_at TIMESTAMP,
                cancelled_at TIMESTAMP,
                rejected_at TIMESTAMP,
                rejection_reason TEXT,
                parent_order_id TEXT,
                tags_json TEXT,
                metadata_json TEXT,
                FOREIGN KEY (account_id) REFERENCES accounts(id),
                FOREIGN KEY (parent_order_id) REFERENCES orders(id)
            )
        """)

        # Fills table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS fills (
                id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                account_id TEXT NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                quantity REAL NOT NULL,
                price REAL NOT NULL,
                commission REAL NOT NULL DEFAULT 0,
                slippage REAL NOT NULL DEFAULT 0,
                trade_id TEXT,
                executed_at TIMESTAMP NOT NULL,
                liquidity TEXT,
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (account_id) REFERENCES accounts(id)
            )
        """)
        # Drop legacy composite unique index if it exists (migration from old schema)
        # Idempotency now uses fill.id (UUID primary key) only.
        conn.execute("DROP INDEX IF EXISTS idx_fills_idempotency")

        # Positions table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS positions (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                symbol TEXT NOT NULL,
                quantity REAL NOT NULL DEFAULT 0,
                avg_entry_price REAL NOT NULL DEFAULT 0,
                current_price REAL NOT NULL DEFAULT 0,
                market_value REAL NOT NULL DEFAULT 0,
                unrealized_pnl REAL NOT NULL DEFAULT 0,
                realized_pnl REAL NOT NULL DEFAULT 0,
                total_cost_basis REAL NOT NULL DEFAULT 0,
                opened_at TIMESTAMP,
                updated_at TIMESTAMP NOT NULL,
                closed_at TIMESTAMP,
                is_open INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (account_id) REFERENCES accounts(id),
                UNIQUE(account_id, symbol)
            )
        """)

        # Portfolio snapshots table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                timestamp TIMESTAMP NOT NULL,
                total_equity REAL NOT NULL,
                cash_balance REAL NOT NULL,
                buying_power REAL NOT NULL,
                margin_used REAL NOT NULL DEFAULT 0,
                total_unrealized_pnl REAL NOT NULL DEFAULT 0,
                total_realized_pnl REAL NOT NULL DEFAULT 0,
                gross_exposure REAL NOT NULL DEFAULT 0,
                net_exposure REAL NOT NULL DEFAULT 0,
                long_exposure REAL NOT NULL DEFAULT 0,
                short_exposure REAL NOT NULL DEFAULT 0,
                num_positions INTEGER NOT NULL DEFAULT 0,
                sector_exposure_json TEXT,
                currency_exposure_json TEXT,
                drawdown_pct REAL NOT NULL DEFAULT 0,
                peak_equity REAL NOT NULL,
                FOREIGN KEY (account_id) REFERENCES accounts(id)
            )
        """)

        # Risk events table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS risk_events (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                details_json TEXT,
                created_at TIMESTAMP NOT NULL,
                acknowledged INTEGER NOT NULL DEFAULT 0,
                acknowledged_at TIMESTAMP,
                FOREIGN KEY (account_id) REFERENCES accounts(id)
            )
        """)

        # Price quotes table (for historical market data)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS price_quotes (
                id TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                bid REAL NOT NULL,
                ask REAL NOT NULL,
                last REAL NOT NULL,
                bid_size REAL NOT NULL DEFAULT 0,
                ask_size REAL NOT NULL DEFAULT 0,
                timestamp TIMESTAMP NOT NULL,
                source TEXT
            )
        """)

        # Strategy decisions table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS strategy_decisions (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                symbol TEXT NOT NULL,
                action TEXT NOT NULL,
                quantity REAL NOT NULL,
                price REAL,
                stop_loss REAL,
                take_profit REAL,
                confidence REAL NOT NULL DEFAULT 1.0,
                strategy_name TEXT,
                metadata_json TEXT,
                created_at TIMESTAMP NOT NULL,
                executed INTEGER NOT NULL DEFAULT 0,
                order_id TEXT,
                FOREIGN KEY (account_id) REFERENCES accounts(id),
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        """)

        # Create indexes
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_account ON orders(account_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_symbol ON orders(symbol)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_submitted ON orders(submitted_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_fills_order ON fills(order_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_fills_account ON fills(account_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_fills_executed ON fills(executed_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_positions_account ON positions(account_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_account ON portfolio_snapshots(account_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_time ON portfolio_snapshots(timestamp)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_risk_events_account ON risk_events(account_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_risk_events_time ON risk_events(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_price_quotes_symbol ON price_quotes(symbol)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_price_quotes_time ON price_quotes(timestamp)")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Context manager for database transactions."""
        conn = self._get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def _init_db(self) -> None:
        """Initialize database schema for the main connection."""
        conn = self._get_connection()
        self._init_db_for_connection(conn)

    # ==================== Account Operations ====================

    def create_account(self, account: Account) -> str:
        """Create a new account."""
        with self.transaction() as conn:
            conn.execute("""
                INSERT INTO accounts (
                    id, name, initial_equity, cash_balance, buying_power,
                    margin_used, maintenance_margin, currency, leverage,
                    created_at, updated_at, is_active, config_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                account.id,
                account.name,
                float(account.initial_equity),
                float(account.cash_balance),
                float(account.buying_power),
                float(account.margin_used),
                float(account.maintenance_margin),
                account.currency,
                float(account.leverage),
                account.created_at.isoformat() if isinstance(account.created_at, datetime) else account.created_at,
                account.updated_at.isoformat() if isinstance(account.updated_at, datetime) else account.updated_at,
                1 if account.is_active else 0,
                account.config.to_json() if account.config else None,
            ))
        return account.id

    def get_account(self, account_id: str) -> Optional[Account]:
        """Get account by ID."""
        conn = self._get_connection()
        row = conn.execute(
            "SELECT * FROM accounts WHERE id = ?", (account_id,)
        ).fetchone()
        if row:
            return self._row_to_account(row)
        return None

    def update_account(self, account: Account) -> bool:
        """Update account."""
        with self.transaction() as conn:
            cursor = conn.execute("""
                UPDATE accounts SET
                    name = ?, cash_balance = ?, buying_power = ?,
                    margin_used = ?, maintenance_margin = ?, leverage = ?,
                    updated_at = ?, is_active = ?, config_json = ?
                WHERE id = ?
            """, (
                account.name,
                float(account.cash_balance),
                float(account.buying_power),
                float(account.margin_used),
                float(account.maintenance_margin),
                float(account.leverage),
                account.updated_at.isoformat() if isinstance(account.updated_at, datetime) else account.updated_at,
                1 if account.is_active else 0,
                account.config.to_json() if account.config else None,
                account.id,
            ))
            return cursor.rowcount > 0

    def list_accounts(self, active_only: bool = True) -> List[Account]:
        """List all accounts."""
        conn = self._get_connection()
        query = "SELECT * FROM accounts"
        if active_only:
            query += " WHERE is_active = 1"
        query += " ORDER BY created_at DESC"
        rows = conn.execute(query).fetchall()
        return [self._row_to_account(row) for row in rows]

    def _row_to_account(self, row: sqlite3.Row) -> Account:
        """Convert row to Account."""
        from app.paper_trading.config import PaperTradingConfig
        config = None
        if row['config_json']:
            config = PaperTradingConfig.from_json(row['config_json'])

        return Account(
            id=row['id'],
            name=row['name'],
            initial_equity=Decimal(str(row['initial_equity'])),
            cash_balance=Decimal(str(row['cash_balance'])),
            buying_power=Decimal(str(row['buying_power'])),
            margin_used=Decimal(str(row['margin_used'])),
            maintenance_margin=Decimal(str(row['maintenance_margin'])),
            currency=row['currency'],
            leverage=Decimal(str(row['leverage'])),
            created_at=datetime.fromisoformat(row['created_at']) if isinstance(row['created_at'], str) else row['created_at'],
            updated_at=datetime.fromisoformat(row['updated_at']) if isinstance(row['updated_at'], str) else row['updated_at'],
            is_active=bool(row['is_active']),
            config=config,
        )

    # ==================== Order Operations ====================

    def create_order(self, order: Order) -> str:
        """Create a new order."""
        with self.transaction() as conn:
            conn.execute("""
                INSERT INTO orders (
                    id, account_id, client_order_id, symbol, side, order_type,
                    time_in_force, quantity, filled_quantity, remaining_quantity,
                    limit_price, stop_price, avg_fill_price, status,
                    submitted_at, updated_at, filled_at, cancelled_at,
                    rejected_at, rejection_reason, parent_order_id,
                    tags_json, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                order.id,
                order.account_id,
                order.client_order_id,
                order.symbol,
                order.side.value,
                order.order_type.value,
                order.time_in_force.value,
                float(order.quantity),
                float(order.filled_quantity),
                float(order.remaining_quantity),
                float(order.limit_price) if order.limit_price else None,
                float(order.stop_price) if order.stop_price else None,
                float(order.avg_fill_price) if order.avg_fill_price else None,
                order.status.value,
                order.submitted_at.isoformat() if isinstance(order.submitted_at, datetime) else order.submitted_at,
                order.updated_at.isoformat() if isinstance(order.updated_at, datetime) else order.updated_at,
                order.filled_at.isoformat() if order.filled_at and isinstance(order.filled_at, datetime) else order.filled_at,
                order.cancelled_at.isoformat() if order.cancelled_at and isinstance(order.cancelled_at, datetime) else order.cancelled_at,
                order.rejected_at.isoformat() if order.rejected_at and isinstance(order.rejected_at, datetime) else order.rejected_at,
                order.rejected_reason,
                order.parent_order_id,
                order.tags_json,
                order.metadata_json,
            ))
        return order.id

    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order by ID."""
        conn = self._get_connection()
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if row:
            return self._row_to_order(row)
        return None

    def update_order(self, order: Order) -> bool:
        """Update order."""
        with self.transaction() as conn:
            cursor = conn.execute("""
                UPDATE orders SET
                    filled_quantity = ?, remaining_quantity = ?,
                    avg_fill_price = ?, status = ?,
                    updated_at = ?, filled_at = ?,
                    cancelled_at = ?, rejected_at = ?,
                    rejection_reason = ?, metadata_json = ?
                WHERE id = ?
            """, (
                float(order.filled_quantity),
                float(order.remaining_quantity),
                float(order.avg_fill_price) if order.avg_fill_price else None,
                order.status.value,
                order.updated_at.isoformat() if isinstance(order.updated_at, datetime) else order.updated_at,
                order.filled_at.isoformat() if order.filled_at and isinstance(order.filled_at, datetime) else order.filled_at,
                order.cancelled_at.isoformat() if order.cancelled_at and isinstance(order.cancelled_at, datetime) else order.cancelled_at,
                order.rejected_at.isoformat() if order.rejected_at and isinstance(order.rejected_at, datetime) else order.rejected_at,
                order.rejected_reason,
                order.metadata_json,
                order.id,
            ))
            return cursor.rowcount > 0

    def list_orders(
        self,
        account_id: str,
        status: Optional[OrderStatus] = None,
        symbol: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Order]:
        """List orders for an account."""
        conn = self._get_connection()
        query = "SELECT * FROM orders WHERE account_id = ?"
        params: List[Any] = [account_id]

        if status:
            query += " AND status = ?"
            params.append(status.value)
        if symbol:
            query += " AND symbol = ?"
            params.append(symbol)

        query += " ORDER BY submitted_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = conn.execute(query, params).fetchall()
        return [self._row_to_order(row) for row in rows]

    def get_open_orders(self, account_id: str) -> List[Order]:
        """Get all open (non-terminal) orders for an account."""
        conn = self._get_connection()
        rows = conn.execute("""
            SELECT * FROM orders
            WHERE account_id = ? AND status IN ('PENDING', 'PARTIAL', 'SUBMITTED')
            ORDER BY submitted_at
        """, (account_id,)).fetchall()
        return [self._row_to_order(row) for row in rows]

    # ==================== Restart Recovery Operations ====================

    def restore_account_state(self, account_id: str) -> Optional[Dict[str, Any]]:
        """Restore complete account state for restart recovery.

        Returns dict with: account, open_orders, positions, latest_snapshot, risk_events
        """
        account = self.get_account(account_id)
        if not account:
            return None

        open_orders = self.get_open_orders(account_id)
        positions = self.get_all_positions(account_id, open_only=True)
        latest_snapshot = self.get_latest_snapshot(account_id)
        risk_events = self.get_risk_events(account_id, limit=50)

        # Also get fills for open orders to rebuild order state
        fills_by_order: Dict[str, List[Fill]] = {}
        for order in open_orders:
            fills = self.get_fills_for_order(order.id)
            if fills:
                fills_by_order[order.id] = fills

        return {
            "account": account,
            "open_orders": open_orders,
            "positions": positions,
            "latest_snapshot": latest_snapshot,
            "risk_events": risk_events,
            "fills_by_order": fills_by_order,
        }

    def restore_all_active_accounts(self) -> List[Dict[str, Any]]:
        """Restore state for all active accounts."""
        accounts = self.list_accounts(active_only=True)
        restored = []
        for account in accounts:
            state = self.restore_account_state(account.id)
            if state:
                restored.append(state)
        return restored

    def get_recent_fills(self, account_id: str, since: datetime, limit: int = 1000) -> List[Fill]:
        """Get fills since a given timestamp for reconciliation."""
        conn = self._get_connection()
        rows = conn.execute("""
            SELECT * FROM fills
            WHERE account_id = ? AND executed_at >= ?
            ORDER BY executed_at DESC LIMIT ?
        """, (account_id, since.isoformat(), limit)).fetchall()
        return [self._row_to_fill(row) for row in rows]

    def _normalize_fill_base_key(self, order_id: str, symbol: str, side: str, executed_at: datetime) -> tuple:
        """Normalize base fill key for matching (order_id, symbol, side, executed_at)."""
        ts = executed_at.isoformat() if isinstance(executed_at, datetime) else executed_at
        return (order_id, symbol, side, ts)

    def reconcile_fills_with_external(self, account_id: str, external_fills: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Reconcile internal fills with external source (e.g., broker).

        Returns dict with: matched, missing_internal, missing_external, discrepancies
        """
        conn = self._get_connection()
        internal_fills = conn.execute("""
            SELECT * FROM fills WHERE account_id = ?
        """, (account_id,)).fetchall()

        # Index by base key (order_id, symbol, side, executed_at)
        internal_by_base_key = {}
        for row in internal_fills:
            fill = self._row_to_fill(row)
            base_key = self._normalize_fill_base_key(
                fill.order_id, fill.symbol, fill.side.value, fill.executed_at
            )
            internal_by_base_key[base_key] = fill

        matched = []
        missing_internal = []
        discrepancies = []

        for ext in external_fills:
            ext_qty = Decimal(str(ext.get('quantity', 0)))
            ext_price = Decimal(str(ext.get('price', 0)))
            ext_commission = Decimal(str(ext.get('commission', 0)))
            ext_time = ext.get('executed_at')

            base_key = self._normalize_fill_base_key(
                ext.get('order_id'), ext.get('symbol'), ext.get('side'), ext_time
            )
            if base_key in internal_by_base_key:
                internal_fill = internal_by_base_key[base_key]
                # Compare values for discrepancies
                if (abs(float(internal_fill.quantity) - float(ext_qty)) > 1e-8 or
                    abs(float(internal_fill.price) - float(ext_price)) > 1e-8 or
                    abs(float(internal_fill.commission) - float(ext_commission)) > 1e-8):
                    discrepancies.append({
                        "internal": internal_fill,
                        "external": ext,
                        "type": "value_mismatch"
                    })
                matched.append(internal_fill)
            else:
                missing_internal.append(ext)

        # Find missing external
        external_base_keys = set()
        for ext in external_fills:
            base_key = self._normalize_fill_base_key(
                ext.get('order_id'), ext.get('symbol'), ext.get('side'), ext.get('executed_at')
            )
            external_base_keys.add(base_key)

        missing_external = []
        for base_key, fill in internal_by_base_key.items():
            if base_key not in external_base_keys:
                missing_external.append(fill)

        return {
            "matched": matched,
            "missing_internal": missing_internal,
            "missing_external": missing_external,
            "discrepancies": discrepancies,
        }

    def begin_recovery_transaction(self) -> sqlite3.Connection:
        """Begin a transaction for recovery operations."""
        conn = self._get_connection()
        conn.execute("BEGIN IMMEDIATE")
        return conn

    def commit_recovery_transaction(self, conn: sqlite3.Connection) -> None:
        """Commit recovery transaction."""
        conn.commit()

    def rollback_recovery_transaction(self, conn: sqlite3.Connection) -> None:
        """Rollback recovery transaction."""
        conn.rollback()

    def _row_to_order(self, row: sqlite3.Row) -> Order:
        """Convert row to Order."""
        return Order(
            id=row['id'],
            account_id=row['account_id'],
            client_order_id=row['client_order_id'],
            symbol=row['symbol'],
            side=OrderSide(row['side']),
            order_type=OrderType(row['order_type']),
            time_in_force=TimeInForce(row['time_in_force']),
            quantity=Decimal(str(row['quantity'])),
            filled_quantity=Decimal(str(row['filled_quantity'])),
            remaining_quantity=Decimal(str(row['remaining_quantity'])),
            limit_price=Decimal(str(row['limit_price'])) if row['limit_price'] is not None else None,
            stop_price=Decimal(str(row['stop_price'])) if row['stop_price'] is not None else None,
            avg_fill_price=Decimal(str(row['avg_fill_price'])) if row['avg_fill_price'] is not None else None,
            commission=Decimal(str(row['commission'])) if row['commission'] is not None else Decimal("0"),
            status=OrderStatus(row['status']),
            submitted_at=datetime.fromisoformat(row['submitted_at']) if isinstance(row['submitted_at'], str) else row['submitted_at'],
            updated_at=datetime.fromisoformat(row['updated_at']) if isinstance(row['updated_at'], str) else row['updated_at'],
            filled_at=datetime.fromisoformat(row['filled_at']) if row['filled_at'] and isinstance(row['filled_at'], str) else row['filled_at'],
            cancelled_at=datetime.fromisoformat(row['cancelled_at']) if row['cancelled_at'] and isinstance(row['cancelled_at'], str) else row['cancelled_at'],
            rejected_at=datetime.fromisoformat(row['rejected_at']) if row['rejected_at'] and isinstance(row['rejected_at'], str) else row['rejected_at'],
            rejected_reason=row['rejection_reason'],
            parent_order_id=row['parent_order_id'],
            tags={},  # Will be populated from tags_json if needed
            metadata={},  # Will be populated from metadata_json if needed
        )

    # ==================== Fill Operations ====================

    def create_fill(self, fill: Fill) -> str:
        """Create a new fill with idempotency check using fill.id (UUID).

        Idempotency is now based solely on fill.id - two legitimate fills with
        identical order_id, symbol, side, quantity, price, executed_at but different
        fill_ids are both accepted. Only exact duplicate fill_id is rejected.
        """
        with self.transaction() as conn:
            # Check for duplicate fill using fill.id (UUID) as stable identity key
            existing = conn.execute("""
                SELECT id FROM fills WHERE id = ?
            """, (fill.id,)).fetchone()

            if existing:
                # Duplicate fill_id detected - return existing ID for idempotency
                return existing['id']

            conn.execute("""
                INSERT INTO fills (
                    id, order_id, account_id, symbol, side, quantity,
                    price, commission, slippage, trade_id, executed_at, liquidity
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                fill.id,
                fill.order_id,
                fill.account_id,
                fill.symbol,
                fill.side.value,
                float(fill.quantity),
                float(fill.price),
                float(fill.commission),
                float(fill.slippage),
                fill.trade_id,
                fill.executed_at.isoformat() if isinstance(fill.executed_at, datetime) else fill.executed_at,
                fill.liquidity_flag,
            ))
        return fill.id

    def create_fill_atomic(self, fill: Fill, order: Order, position: Optional[Position] = None) -> Tuple[str, bool]:
        """Atomically create fill, update order, and update position in single transaction.

        Returns (fill_id, is_new_fill) where is_new_fill=False means duplicate was detected.

        Idempotency is based solely on fill.id (UUID) as stable identity key.
        """
        with self.transaction() as conn:
            # Check for duplicate fill using fill.id (UUID) as stable identity key
            existing = conn.execute("""
                SELECT id FROM fills WHERE id = ?
            """, (fill.id,)).fetchone()

            if existing:
                # Duplicate fill_id detected - return existing ID
                return existing['id'], False

            # Insert fill
            conn.execute("""
                INSERT INTO fills (
                    id, order_id, account_id, symbol, side, quantity,
                    price, commission, slippage, trade_id, executed_at, liquidity
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                fill.id,
                fill.order_id,
                fill.account_id,
                fill.symbol,
                fill.side.value,
                float(fill.quantity),
                float(fill.price),
                float(fill.commission),
                float(fill.slippage),
                fill.trade_id,
                fill.executed_at.isoformat() if isinstance(fill.executed_at, datetime) else fill.executed_at,
                fill.liquidity_flag,
            ))

            # Update order
            conn.execute("""
                UPDATE orders SET
                    filled_quantity = ?, remaining_quantity = ?,
                    avg_fill_price = ?, status = ?,
                    updated_at = ?, filled_at = ?,
                    cancelled_at = ?, rejected_at = ?,
                    rejection_reason = ?, metadata_json = ?,
                    commission = ?
                WHERE id = ?
            """, (
                float(order.filled_quantity),
                float(order.remaining_quantity),
                float(order.avg_fill_price) if order.avg_fill_price else None,
                order.status.value,
                order.updated_at.isoformat() if isinstance(order.updated_at, datetime) else order.updated_at,
                order.filled_at.isoformat() if order.filled_at and isinstance(order.filled_at, datetime) else order.filled_at,
                order.cancelled_at.isoformat() if order.cancelled_at and isinstance(order.cancelled_at, datetime) else order.cancelled_at,
                order.rejected_at.isoformat() if order.rejected_at and isinstance(order.rejected_at, datetime) else order.rejected_at,
                order.rejected_reason,
                order.metadata_json,
                float(order.commission) if order.commission else 0,
                order.id,
            ))

            # Update position if provided
            if position:
                conn.execute("""
                    INSERT INTO positions (
                        id, account_id, symbol, quantity, avg_entry_price,
                        current_price, market_value, unrealized_pnl, realized_pnl,
                        total_cost_basis, opened_at, updated_at, closed_at, is_open
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(account_id, symbol) DO UPDATE SET
                        quantity = excluded.quantity,
                        avg_entry_price = excluded.avg_entry_price,
                        current_price = excluded.current_price,
                        market_value = excluded.market_value,
                        unrealized_pnl = excluded.unrealized_pnl,
                        realized_pnl = excluded.realized_pnl,
                        total_cost_basis = excluded.total_cost_basis,
                        updated_at = excluded.updated_at,
                        closed_at = excluded.closed_at,
                        is_open = excluded.is_open
                """, (
                    position.id,
                    position.account_id,
                    position.symbol,
                    float(position.quantity),
                    float(position.avg_entry_price),
                    float(position.current_price),
                    float(position.market_value),
                    float(position.unrealized_pnl),
                    float(position.realized_pnl),
                    float(position.total_cost_basis),
                    position.opened_at.isoformat() if position.opened_at and isinstance(position.opened_at, datetime) else position.opened_at,
                    position.updated_at.isoformat() if isinstance(position.updated_at, datetime) else position.updated_at,
                    position.closed_at.isoformat() if position.closed_at and isinstance(position.closed_at, datetime) else position.closed_at,
                    1 if position.is_open else 0,
                ))

        return fill.id, True

    def get_fill_by_idempotency_key(self, order_id: str, symbol: str, side: str,
                                     quantity: Decimal, price: Decimal, executed_at: datetime) -> Optional[Fill]:
        """Get fill by idempotency key for duplicate detection."""
        conn = self._get_connection()
        executed_at_str = executed_at.isoformat() if isinstance(executed_at, datetime) else executed_at
        row = conn.execute("""
            SELECT * FROM fills
            WHERE order_id = ? AND symbol = ? AND side = ?
            AND quantity = ? AND price = ? AND executed_at = ?
        """, (
            order_id,
            symbol,
            side,
            float(quantity),
            float(price),
            executed_at_str,
        )).fetchone()
        if row:
            return self._row_to_fill(row)
        return None

    def get_fills_for_order(self, order_id: str) -> List[Fill]:
        """Get all fills for an order."""
        conn = self._get_connection()
        rows = conn.execute(
            "SELECT * FROM fills WHERE order_id = ? ORDER BY executed_at",
            (order_id,)
        ).fetchall()
        return [self._row_to_fill(row) for row in rows]

    def get_fills_for_account(
        self,
        account_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 1000,
    ) -> List[Fill]:
        """Get fills for an account within date range."""
        conn = self._get_connection()
        query = "SELECT * FROM fills WHERE account_id = ?"
        params: List[Any] = [account_id]

        if start_date:
            query += " AND executed_at >= ?"
            params.append(start_date.isoformat())
        if end_date:
            query += " AND executed_at <= ?"
            params.append(end_date.isoformat())

        query += " ORDER BY executed_at DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()
        return [self._row_to_fill(row) for row in rows]

    def _row_to_fill(self, row: sqlite3.Row) -> Fill:
        """Convert row to Fill."""
        return Fill(
            id=row['id'],
            order_id=row['order_id'],
            account_id=row['account_id'],
            symbol=row['symbol'],
            side=OrderSide(row['side']),
            quantity=Decimal(str(row['quantity'])),
            price=Decimal(str(row['price'])),
            commission=Decimal(str(row['commission'])),
            slippage=Decimal(str(row['slippage'])),
            trade_id=row['trade_id'],
            executed_at=datetime.fromisoformat(row['executed_at']) if isinstance(row['executed_at'], str) else row['executed_at'],
            liquidity_flag=row['liquidity'],
        )

    # ==================== Position Operations ====================

    def upsert_position(self, position: Position) -> str:
        """Insert or update position."""
        with self.transaction() as conn:
            conn.execute("""
                INSERT INTO positions (
                    id, account_id, symbol, quantity, avg_entry_price,
                    current_price, market_value, unrealized_pnl, realized_pnl,
                    total_cost_basis, opened_at, updated_at, closed_at, is_open
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id, symbol) DO UPDATE SET
                    quantity = excluded.quantity,
                    avg_entry_price = excluded.avg_entry_price,
                    current_price = excluded.current_price,
                    market_value = excluded.market_value,
                    unrealized_pnl = excluded.unrealized_pnl,
                    realized_pnl = excluded.realized_pnl,
                    total_cost_basis = excluded.total_cost_basis,
                    updated_at = excluded.updated_at,
                    closed_at = excluded.closed_at,
                    is_open = excluded.is_open
            """, (
                position.id,
                position.account_id,
                position.symbol,
                float(position.quantity),
                float(position.avg_entry_price),
                float(position.current_price),
                float(position.market_value),
                float(position.unrealized_pnl),
                float(position.realized_pnl),
                float(position.total_cost_basis),
                position.opened_at.isoformat() if position.opened_at and isinstance(position.opened_at, datetime) else position.opened_at,
                position.updated_at.isoformat() if isinstance(position.updated_at, datetime) else position.updated_at,
                position.closed_at.isoformat() if position.closed_at and isinstance(position.closed_at, datetime) else position.closed_at,
                1 if position.is_open else 0,
            ))
        return position.id

    def get_position(self, account_id: str, symbol: str) -> Optional[Position]:
        """Get position for account and symbol."""
        conn = self._get_connection()
        row = conn.execute(
            "SELECT * FROM positions WHERE account_id = ? AND symbol = ?",
            (account_id, symbol)
        ).fetchone()
        if row:
            return self._row_to_position(row)
        return None

    def get_all_positions(self, account_id: str, open_only: bool = True) -> List[Position]:
        """Get all positions for an account."""
        conn = self._get_connection()
        query = "SELECT * FROM positions WHERE account_id = ?"
        params: List[Any] = [account_id]
        if open_only:
            query += " AND is_open = 1"
        query += " ORDER BY symbol"
        rows = conn.execute(query, params).fetchall()
        return [self._row_to_position(row) for row in rows]

    def close_position(self, account_id: str, symbol: str) -> bool:
        """Mark position as closed."""
        with self.transaction() as conn:
            cursor = conn.execute("""
                UPDATE positions SET
                    is_open = 0, closed_at = ?, updated_at = ?
                WHERE account_id = ? AND symbol = ?
            """, (
                datetime.now(timezone.utc).isoformat(),
                datetime.now(timezone.utc).isoformat(),
                account_id,
                symbol,
            ))
            return cursor.rowcount > 0

    def _row_to_position(self, row: sqlite3.Row) -> Position:
        """Convert row to Position."""
        return Position(
            id=row['id'],
            account_id=row['account_id'],
            symbol=row['symbol'],
            quantity=Decimal(str(row['quantity'])),
            avg_entry_price=Decimal(str(row['avg_entry_price'])),
            current_price=Decimal(str(row['current_price'])),
            market_value=Decimal(str(row['market_value'])),
            unrealized_pnl=Decimal(str(row['unrealized_pnl'])),
            realized_pnl=Decimal(str(row['realized_pnl'])),
            total_cost_basis=Decimal(str(row['total_cost_basis'])),
            opened_at=datetime.fromisoformat(row['opened_at']) if row['opened_at'] and isinstance(row['opened_at'], str) else row['opened_at'],
            updated_at=datetime.fromisoformat(row['updated_at']) if isinstance(row['updated_at'], str) else row['updated_at'],
            closed_at=datetime.fromisoformat(row['closed_at']) if row['closed_at'] and isinstance(row['closed_at'], str) else row['closed_at'],
            is_open=bool(row['is_open']),
        )

    # ==================== Portfolio Snapshot Operations ====================

    def create_snapshot(self, snapshot: PortfolioSnapshot) -> str:
        """Create a portfolio snapshot."""
        with self.transaction() as conn:
            conn.execute("""
                INSERT INTO portfolio_snapshots (
                    id, account_id, timestamp, total_equity, cash_balance,
                    buying_power, margin_used, total_unrealized_pnl,
                    total_realized_pnl, gross_exposure, net_exposure,
                    long_exposure, short_exposure, num_positions,
                    sector_exposure_json, currency_exposure_json,
                    drawdown_pct, peak_equity
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                snapshot.id,
                snapshot.account_id,
                snapshot.timestamp.isoformat() if isinstance(snapshot.timestamp, datetime) else snapshot.timestamp,
                float(snapshot.total_equity),
                float(snapshot.cash_balance),
                float(snapshot.buying_power),
                float(snapshot.margin_used),
                float(snapshot.total_unrealized_pnl),
                float(snapshot.total_realized_pnl),
                float(snapshot.gross_exposure),
                float(snapshot.net_exposure),
                float(snapshot.long_exposure),
                float(snapshot.short_exposure),
                snapshot.num_positions,
                str(snapshot.sector_exposure) if snapshot.sector_exposure else "{}",
                str(snapshot.currency_exposure) if snapshot.currency_exposure else "{}",
                float(snapshot.drawdown_pct),
                float(snapshot.peak_equity),
            ))
        return snapshot.id

    def get_latest_snapshot(self, account_id: str) -> Optional[PortfolioSnapshot]:
        """Get latest portfolio snapshot for account."""
        conn = self._get_connection()
        row = conn.execute("""
            SELECT * FROM portfolio_snapshots
            WHERE account_id = ?
            ORDER BY timestamp DESC LIMIT 1
        """, (account_id,)).fetchone()
        if row:
            return self._row_to_snapshot(row)
        return None

    def get_snapshots(
        self,
        account_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 1000,
    ) -> List[PortfolioSnapshot]:
        """Get portfolio snapshots for account within date range."""
        conn = self._get_connection()
        query = "SELECT * FROM portfolio_snapshots WHERE account_id = ?"
        params: List[Any] = [account_id]

        if start_date:
            query += " AND timestamp >= ?"
            params.append(start_date.isoformat())
        if end_date:
            query += " AND timestamp <= ?"
            params.append(end_date.isoformat())

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()
        return [self._row_to_snapshot(row) for row in rows]

    def _row_to_snapshot(self, row: sqlite3.Row) -> PortfolioSnapshot:
        """Convert row to PortfolioSnapshot."""
        import ast
        sector_exposure_str = row['sector_exposure_json'] if row['sector_exposure_json'] else '{}'
        currency_exposure_str = row['currency_exposure_json'] if row['currency_exposure_json'] else '{}'

        # Parse dict from string
        try:
            sector_exposure = ast.literal_eval(sector_exposure_str) if sector_exposure_str else {}
        except (ValueError, SyntaxError):
            sector_exposure = {}
        try:
            currency_exposure = ast.literal_eval(currency_exposure_str) if currency_exposure_str else {}
        except (ValueError, SyntaxError):
            currency_exposure = {}

        return PortfolioSnapshot(
            id=row['id'],
            account_id=row['account_id'],
            timestamp=datetime.fromisoformat(row['timestamp']) if isinstance(row['timestamp'], str) else row['timestamp'],
            total_equity=Decimal(str(row['total_equity'])),
            cash_balance=Decimal(str(row['cash_balance'])),
            buying_power=Decimal(str(row['buying_power'])),
            margin_used=Decimal(str(row['margin_used'])),
            total_unrealized_pnl=Decimal(str(row['total_unrealized_pnl'])),
            total_realized_pnl=Decimal(str(row['total_realized_pnl'])),
            gross_exposure=Decimal(str(row['gross_exposure'])),
            net_exposure=Decimal(str(row['net_exposure'])),
            long_exposure=Decimal(str(row['long_exposure'])),
            short_exposure=Decimal(str(row['short_exposure'])),
            num_positions=row['num_positions'],
            sector_exposure=sector_exposure,
            currency_exposure=currency_exposure,
            drawdown_pct=Decimal(str(row['drawdown_pct'])),
            peak_equity=Decimal(str(row['peak_equity'])),
        )

    def get_risk_state(self, account_id: str) -> Optional["RiskTrackingState"]:
        """Get risk tracking state from latest portfolio snapshot for account.

        Returns a RiskTrackingState instance populated from the database,
        or None if no snapshot exists.
        """
        from app.risk.exposure import RiskTrackingState, PortfolioExposure

        snapshot = self.get_latest_snapshot(account_id=account_id)
        if snapshot is None:
            return None

        # Build RiskTrackingState from snapshot
        exposure = PortfolioExposure()
        state = RiskTrackingState(
            equity=float(snapshot.total_equity),
            peak_equity=float(snapshot.peak_equity),
            daily_realized_pnl=float(snapshot.total_realized_pnl),
            weekly_realized_pnl=0.0,
            monthly_realized_pnl=0.0,
            exposure=exposure,
            timestamp=snapshot.timestamp,
            unrealized_pnl=float(snapshot.total_unrealized_pnl),
            period_peak_equity=snapshot.peak_equity,
            period_identifier="",
            period_reset_period="daily",
            lifetime_halt_acknowledged=False,
            period_halt_acknowledged=False,
        )
        return state

    def get_drawdown_tracker_state(self, account_id: str) -> Optional[Dict[str, Any]]:
        """Get drawdown tracker state from latest portfolio snapshot for account."""
        snapshot = self.get_latest_snapshot(account_id=account_id)
        if snapshot is None:
            return None

        # Get risk events to check for halt acknowledgements
        risk_events = self.get_risk_events(account_id=account_id, limit=100)
        lifetime_halt_ack = False
        period_halt_ack = False
        for event in risk_events:
            if event.event_type == "halt_acknowledged":
                details = event.details_json or "{}"
                if "lifetime" in details.lower():
                    lifetime_halt_ack = True
                if "period" in details.lower():
                    period_halt_ack = True

        return {
            'peak_equity': float(snapshot.peak_equity),
            'period_peak_equity': float(snapshot.peak_equity),
            'period_identifier': "",
            'period_reset_period': "daily",
            'lifetime_halt_acknowledged': lifetime_halt_ack,
            'period_halt_acknowledged': period_halt_ack,
            'lifetime_status': "normal",
            'period_status': "normal",
        }

    # ==================== Risk Event Operations ====================

    def create_risk_event(self, event: RiskEvent) -> str:
        """Create a risk event."""
        with self.transaction() as conn:
            conn.execute("""
                INSERT INTO risk_events (
                    id, account_id, event_type, severity, message,
                    details_json, created_at, acknowledged, acknowledged_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                event.id,
                event.account_id,
                event.event_type,
                event.severity,
                event.message,
                event.details_json,
                event.created_at.isoformat() if isinstance(event.created_at, datetime) else event.created_at,
                1 if event.acknowledged else 0,
                event.acknowledged_at.isoformat() if event.acknowledged_at and isinstance(event.acknowledged_at, datetime) else event.acknowledged_at,
            ))
        return event.id

    def get_risk_events(
        self,
        account_id: str,
        severity: Optional[str] = None,
        event_type: Optional[str] = None,
        limit: int = 100,
    ) -> List[RiskEvent]:
        """Get risk events for account."""
        conn = self._get_connection()
        query = "SELECT * FROM risk_events WHERE account_id = ?"
        params: List[Any] = [account_id]

        if severity:
            query += " AND severity = ?"
            params.append(severity)
        if event_type:
            query += " AND event_type = ?"
            params.append(event_type)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()
        return [self._row_to_risk_event(row) for row in rows]

    def _row_to_risk_event(self, row: sqlite3.Row) -> RiskEvent:
        """Convert row to RiskEvent."""
        return RiskEvent(
            id=row['id'],
            account_id=row['account_id'],
            event_type=row['event_type'],
            severity=row['severity'],
            message=row['message'],
            details_json=row['details_json'],
            created_at=datetime.fromisoformat(row['created_at']) if isinstance(row['created_at'], str) else row['created_at'],
            acknowledged=bool(row['acknowledged']),
            acknowledged_at=datetime.fromisoformat(row['acknowledged_at']) if row['acknowledged_at'] and isinstance(row['acknowledged_at'], str) else row['acknowledged_at'],
        )

    # ==================== Price Quote Operations ====================

    def create_price_quote(self, quote: PriceQuote) -> str:
        """Create a price quote record."""
        with self.transaction() as conn:
            quote_id = str(uuid4())
            conn.execute("""
                INSERT INTO price_quotes (
                    id, symbol, bid, ask, last, bid_size, ask_size, timestamp, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                quote_id,
                quote.symbol,
                float(quote.bid),
                float(quote.ask),
                float(quote.last),
                float(quote.bid_size),
                float(quote.ask_size),
                quote.timestamp.isoformat() if isinstance(quote.timestamp, datetime) else quote.timestamp,
                quote.source,
            ))
        return quote_id

    def get_latest_price(self, symbol: str) -> Optional[PriceQuote]:
        """Get latest price quote for symbol."""
        conn = self._get_connection()
        row = conn.execute("""
            SELECT * FROM price_quotes
            WHERE symbol = ?
            ORDER BY timestamp DESC LIMIT 1
        """, (symbol,)).fetchone()
        if row:
            return PriceQuote(
                symbol=row['symbol'],
                bid=Decimal(str(row['bid'])),
                ask=Decimal(str(row['ask'])),
                last=Decimal(str(row['last'])),
                bid_size=Decimal(str(row['bid_size'])),
                ask_size=Decimal(str(row['ask_size'])),
                timestamp=datetime.fromisoformat(row['timestamp']) if isinstance(row['timestamp'], str) else row['timestamp'],
                source=row['source'],
            )
        return None

    # ==================== Strategy Decision Operations ====================

    def create_strategy_decision(
        self,
        account_id: str,
        symbol: str,
        action: str,
        quantity: Decimal,
        price: Optional[Decimal] = None,
        stop_loss: Optional[Decimal] = None,
        take_profit: Optional[Decimal] = None,
        confidence: Decimal = Decimal("1.0"),
        strategy_name: Optional[str] = None,
        metadata_json: Optional[str] = None,
    ) -> str:
        """Record a strategy decision."""
        decision_id = str(uuid4())
        with self.transaction() as conn:
            conn.execute("""
                INSERT INTO strategy_decisions (
                    id, account_id, symbol, action, quantity, price,
                    stop_loss, take_profit, confidence, strategy_name,
                    metadata_json, created_at, executed, order_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                decision_id,
                account_id,
                symbol,
                action,
                float(quantity),
                float(price) if price else None,
                float(stop_loss) if stop_loss else None,
                float(take_profit) if take_profit else None,
                float(confidence),
                strategy_name,
                metadata_json,
                datetime.now(timezone.utc).isoformat(),
                0,
                None,
            ))
        return decision_id

    def link_decision_to_order(self, decision_id: str, order_id: str) -> bool:
        """Link a strategy decision to an executed order."""
        with self.transaction() as conn:
            cursor = conn.execute("""
                UPDATE strategy_decisions SET executed = 1, order_id = ?
                WHERE id = ?
            """, (order_id, decision_id))
            return cursor.rowcount > 0

    def get_pending_decisions(self, account_id: str) -> List[Dict[str, Any]]:
        """Get unexecuted strategy decisions."""
        conn = self._get_connection()
        rows = conn.execute("""
            SELECT * FROM strategy_decisions
            WHERE account_id = ? AND executed = 0
            ORDER BY created_at
        """, (account_id,)).fetchall()
        return [dict(row) for row in rows]


# Global override for testing - allows tests to inject their own database instance
_db_override: Optional[PaperTradingDatabase] = None


def get_db(config: Optional[DatabaseConfig] = None) -> PaperTradingDatabase:
    """Get database instance.

    If _db_override is set (for testing), returns that instance.
    Otherwise returns the singleton instance.
    """
    global _db_override
    if _db_override is not None:
        return _db_override
    return PaperTradingDatabase.get_instance(config)


def set_db_override(db: Optional[PaperTradingDatabase]) -> None:
    """Set database override for testing.

    Args:
        db: Database instance to use, or None to clear override and use singleton.
    """
    global _db_override
    _db_override = db


def clear_db_override() -> None:
    """Clear database override and reset singleton for test isolation."""
    global _db_override
    _db_override = None
    PaperTradingDatabase.reset_instance()