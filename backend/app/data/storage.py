# Quant Trading Intelligence - Data Storage

import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import date, datetime

from app.config import DATABASE_PATH
from app.database.connection import DatabaseConnection
from app.database.models import Candle, Instrument, PriceAdjustmentStatus


class DataStorage:
    """Manages SQLite persistent storage for instruments and candles."""

    def __init__(self, db_path: str = str(DATABASE_PATH)):
        self.db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _init_db(self) -> None:
        """Initialize the database schema."""
        self._conn = sqlite3.connect(self.db_path)
        try:
            # Create instruments table
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS instruments (
                    instrument_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    name TEXT,
                    exchange TEXT NOT NULL,
                    country TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    asset_type TEXT NOT NULL DEFAULT 'equity',
                    provider TEXT NOT NULL DEFAULT 'unknown',
                    timezone TEXT NOT NULL DEFAULT 'UTC',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    metadata TEXT,
                    UNIQUE(symbol, exchange, provider)
                )
            """)

            # Create candles table with unique constraint on instrument_id + trading_date
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS candles (
                    candle_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    instrument_id INTEGER NOT NULL,
                    trading_date DATE NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume INTEGER NOT NULL,
                    adjusted_close REAL,
                    price_adjustment TEXT NOT NULL DEFAULT 'unadjusted',
                    data_source TEXT NOT NULL DEFAULT 'unknown',
                    retrieval_timestamp DATETIME,
                    UNIQUE(instrument_id, trading_date),
                    FOREIGN KEY (instrument_id) REFERENCES instruments(instrument_id)
                        ON DELETE CASCADE
                )
            """)

            # Create provider_info table
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS provider_info (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider_name TEXT NOT NULL DEFAULT 'unknown',
                    last_successful_download DATETIME,
                    last_attempted_download DATETIME,
                    download_status TEXT NOT NULL DEFAULT 'unknown',
                    error_info TEXT,
                    UNIQUE(provider_name)
                )
            """)

            self._conn.commit()
        except sqlite3.Error as e:
            self._conn.rollback()
            raise sqlite3.Error(f"Database initialization failed: {e}")

    def _get_connection(self) -> sqlite3.Connection:
        """Get the database connection, initializing if needed."""
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.execute("PRAGMA busy_timeout=30000")
        return self._conn

    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

    # Instrument methods

    def upsert_instrument(self, instrument: Instrument) -> int:
        """Insert or update an instrument.

        Returns the instrument_id.
        """
        conn = self._get_connection()
        try:
            # Check if instrument already exists
            existing = conn.execute(
                "SELECT instrument_id FROM instruments WHERE symbol = ? AND exchange = ? AND provider = ?",
                (instrument.symbol, instrument.exchange, instrument.provider)
            ).fetchone()

            if existing:
                instrument_id = existing[0]
                # Update existing
                conn.execute("""
                    UPDATE instruments SET
                        name = ?, country = ?, currency = ?, asset_type = ?,
                        provider = ?, timezone = ?, is_active = ?, metadata = ?
                    WHERE instrument_id = ?
                """, (
                    instrument.name, instrument.country, instrument.currency,
                    instrument.asset_type.value, instrument.provider, instrument.timezone,
                    instrument.is_active, instrument.metadata, instrument_id
                ))
            else:
                # Insert new
                cursor = conn.execute("""
                    INSERT INTO instruments (symbol, name, exchange, country, currency,
                                            asset_type, provider, timezone, is_active, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    instrument.symbol, instrument.name, instrument.exchange,
                    instrument.country, instrument.currency,
                    instrument.asset_type.value, instrument.provider, instrument.timezone,
                    instrument.is_active, instrument.metadata
                ))
                instrument_id = cursor.lastrowid

            return instrument_id
        except sqlite3.Error as e:
            conn.rollback()
            raise

    def get_instrument_by_symbol(self, symbol: str, exchange: str = "", provider: str = "") -> Optional[Dict]:
        """Find instrument by symbol and exchange."""
        conn = self._get_connection()
        query = "SELECT instrument_id, symbol, name, exchange, country, currency, asset_type, provider, timezone, is_active, metadata FROM instruments WHERE symbol = ?"
        params = [symbol]

        if exchange:
            query += " AND exchange = ?"
            params.append(exchange)

        if provider:
            query += " AND provider = ?"
            params.append(provider)

        row = conn.execute(query, params).fetchone()

        if row:
            columns = [desc[0] for desc in conn.execute("SELECT * FROM instruments LIMIT 1").description]
            return dict(zip(columns, row))
        return None

    def get_all_instruments(self) -> List[Dict]:
        """Get all instruments."""
        conn = self._get_connection()
        rows = conn.execute(
            "SELECT instrument_id, symbol, name, exchange, country, currency, asset_type, provider, timezone, is_active, metadata FROM instruments"
        ).fetchall()

        columns = [desc[0] for desc in conn.execute("SELECT * FROM instruments LIMIT 1").description]
        return [dict(zip(columns, row)) for row in rows]

    def get_instrument(self, instrument_id: int) -> Optional[Dict]:
        """Get instrument by ID."""
        conn = self._get_connection()
        row = conn.execute(
            "SELECT instrument_id, symbol, name, exchange, country, currency, asset_type, provider, timezone, is_active, metadata FROM instruments WHERE instrument_id = ?",
            (instrument_id,)
        ).fetchone()

        if row:
            columns = [desc[0] for desc in conn.execute("SELECT * FROM instruments LIMIT 1").description]
            return dict(zip(columns, row))
        return None

    # Candle methods

    def upsert_candle(self, candle: Candle) -> bool:
        """Upsert a candle (insert or update if exists).

        Uses INSERT ... ON CONFLICT DO UPDATE for idempotent updates.
        Does NOT delete and re-insert the row, preserving any side-effects
        and avoiding issues with foreign key constraints.

        Returns True if successful.
        """
        conn = self._get_connection()
        try:
            conn.execute("""
                INSERT INTO candles (instrument_id, trading_date, open, high, low, close, volume,
                                   adjusted_close, price_adjustment, data_source, retrieval_timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(instrument_id, trading_date) DO UPDATE SET
                    open=excluded.open,
                    high=excluded.high,
                    low=excluded.low,
                    close=excluded.close,
                    volume=excluded.volume,
                    adjusted_close=excluded.adjusted_close,
                    price_adjustment=excluded.price_adjustment,
                    data_source=excluded.data_source,
                    retrieval_timestamp=excluded.retrieval_timestamp
            """, (
                candle.instrument_id,
                candle.trading_date.isoformat() if isinstance(candle.trading_date, date) else candle.trading_date,
                candle.open,
                candle.high,
                candle.low,
                candle.close,
                candle.volume,
                candle.adjusted_close,
                candle.price_adjustment.value if candle.price_adjustment else 'unadjusted',
                candle.data_source,
                candle.retrieval_timestamp.isoformat() if candle.retrieval_timestamp else None,
            ))
            conn.commit()
            return True
        except sqlite3.Error as e:
            conn.rollback()
            raise

    def get_candle(self, instrument_id: int, trading_date: date) -> Optional[Dict]:
        """Get a specific candle by instrument_id and date."""
        conn = self._get_connection()
        row = conn.execute(
            "SELECT candle_id, instrument_id, trading_date, open, high, low, close, volume, "
            "adjusted_close, price_adjustment, data_source, retrieval_timestamp "
            "FROM candles WHERE instrument_id = ? AND trading_date = ?",
            (instrument_id, trading_date.isoformat())
        ).fetchone()

        if row:
            columns = [desc[0] for desc in conn.execute("SELECT * FROM candles LIMIT 1").description]
            return dict(zip(columns, row))
        return None

    def get_all(self, instrument_id: int) -> List[Dict]:
        """Get all candles for an instrument."""
        conn = self._get_connection()
        rows = conn.execute(
            "SELECT candle_id, instrument_id, trading_date, open, high, low, close, volume, "
            "adjusted_close, price_adjustment, data_source, retrieval_timestamp "
            "FROM candles WHERE instrument_id = ? ORDER BY trading_date ASC",
            (instrument_id,)
        ).fetchall()

        columns = [desc[0] for desc in conn.execute("SELECT * FROM candles LIMIT 1").description]
        return [dict(zip(columns, row)) for row in rows]

    def get_latest_date(self, instrument_id: int) -> Optional[str]:
        """Get the latest stored trading date for an instrument."""
        conn = self._get_connection()
        row = conn.execute(
            "SELECT MAX(trading_date) FROM candles WHERE instrument_id = ?",
            (instrument_id,)
        ).fetchone()

        if row and row[0]:
            return row[0]
        return None

    def get_latest(self, instrument_id: int, limit: int = 10) -> List[Dict]:
        """Get the latest N candles for an instrument."""
        conn = self._get_connection()
        rows = conn.execute(
            "SELECT candle_id, instrument_id, trading_date, open, high, low, close, volume, "
            "adjusted_close, price_adjustment, data_source, retrieval_timestamp "
            "FROM candles WHERE instrument_id = ? ORDER BY trading_date DESC LIMIT ?",
            (instrument_id, limit)
        ).fetchall()

        columns = [desc[0] for desc in conn.execute("SELECT * FROM candles LIMIT 1").description]
        return [dict(zip(columns, row)) for row in rows]

    def get_count(self, instrument_id: int) -> int:
        """Get the number of candles for an instrument."""
        conn = self._get_connection()
        row = conn.execute(
            "SELECT COUNT(*) FROM candles WHERE instrument_id = ?",
            (instrument_id,)
        ).fetchone()
        return row[0] if row else 0

    def total_count(self) -> int:
        """Get total number of candle records."""
        conn = self._get_connection()
        row = conn.execute("SELECT COUNT(*) FROM candles").fetchone()
        return row[0] if row else 0

    def get_instrument_candles_with_stats(self, instrument_id: int) -> Dict:
        """Get candles with statistics for an instrument."""
        conn = self._get_connection()
        rows = conn.execute("""
            SELECT c.*, i.symbol, i.exchange, i.currency
            FROM candles c
            JOIN instruments i ON c.instrument_id = i.instrument_id
            WHERE c.instrument_id = ?
            ORDER BY c.trading_date ASC
        """, (instrument_id,)).fetchall()

        columns = [desc[0] for desc in conn.execute("SELECT * FROM candles LIMIT 1").description]
        candles = [dict(zip(columns, row)) for row in rows]

        # Count by price_adjustment
        adjustment_counts = {}
        for c in candles:
            key = c.get('price_adjustment', 'unknown')
            adjustment_counts[key] = adjustment_counts.get(key, 0) + 1

        return {
            'instrument_id': instrument_id,
            'symbol': candles[0].get('symbol', '') if candles else '',
            'exchange': candles[0].get('exchange', '') if candles else '',
            'currency': candles[0].get('currency', '') if candles else '',
            'total_records': len(candles),
            'date_range': f"{candles[0]['trading_date']} to {candles[-1]['trading_date']}" if candles else 'unknown',
            'adjustment_distribution': adjustment_counts,
        }

    # Provider info methods

    def upsert_provider_info(self, provider_name: str, status: str = 'unknown', error_info: str = None) -> None:
        """Update provider information."""
        conn = self._get_connection()
        try:
            now = datetime.utcnow().isoformat()

            # Check if provider exists
            existing = conn.execute(
                "SELECT id FROM provider_info WHERE provider_name = ?",
                (provider_name,)
            ).fetchone()

            if existing:
                conn.execute("""
                    UPDATE provider_info SET
                        last_successful_download = CASE WHEN ? = 'success' THEN ? ELSE last_successful_download END,
                        last_attempted_download = ?,
                        download_status = ?,
                        error_info = ?
                    WHERE provider_name = ?
                """, (status, now, now, status, error_info, provider_name))
            else:
                conn.execute("""
                    INSERT INTO provider_info (provider_name, last_successful_download, last_attempted_download, download_status, error_info)
                    VALUES (?, ?, ?, ?, ?)
                """, (provider_name, now if status == 'success' else None, now, status, error_info, provider_name))

            conn.commit()
        except sqlite3.Error as e:
            conn.rollback()
            raise