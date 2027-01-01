# Quant Trading Intelligence - Feature Storage

import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import date, datetime

from app.database.connection import DatabaseConnection
from app.features.models import FeatureResult, FeatureSet


class FeatureStorage:
    """Manages SQLite persistent storage for calculated features."""

    def __init__(self, db_path: str = None):
        self.db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _init_db(self) -> None:
        """Initialize the database schema for features."""
        if self.db_path is None:
            raise ValueError("db_path must be set for FeatureStorage")
        self._conn = sqlite3.connect(self.db_path)
        try:
            # Create features table
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS features (
                    feature_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    instrument_id INTEGER NOT NULL,
                    feature_name TEXT NOT NULL,
                    feature_value REAL NOT NULL,
                    trading_date DATE,
                    calculation_timestamp DATETIME,
                    UNIQUE(instrument_id, feature_name, trading_date),
                    FOREIGN KEY (instrument_id) REFERENCES instruments(instrument_id) ON DELETE CASCADE
                )
            """)

            # Create feature_calculations log table
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS feature_calculations (
                    calc_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    instrument_id INTEGER NOT NULL,
                    calculation_name TEXT NOT NULL,
                    input_candle_count INTEGER,
                    warmup_period INTEGER,
                    timestamp DATETIME,
                    success INTEGER NOT NULL DEFAULT 1
                )
            """)

            self._conn.commit()
        except sqlite3.Error as e:
            self._conn.rollback()
            raise sqlite3.Error(f"Feature storage database initialization failed: {e}")

    def _get_connection(self) -> sqlite3.Connection:
        """Get the database connection."""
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

    def save_features(self, feature_set: FeatureSet) -> bool:
        """Save calculated features to database.

        Uses INSERT ... ON CONFLICT to be idempotent - preserves
        existing records and avoids duplicates.
        """
        conn = self._get_connection()
        try:
            instrument_id = feature_set.instrument_id

            # Save each feature
            for feature_name, feature_value in feature_set.features.items():
                # Determine trading_date from the feature set
                trading_date = feature_set.trading_date

                # Handle None values - store as 0.0 for NOT NULL constraint
                # NaN values are converted to None by the calculator
                if feature_value is None:
                    feature_value = 0.0

                conn.execute("""
                    INSERT INTO features (instrument_id, feature_name, feature_value, trading_date, calculation_timestamp)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(instrument_id, feature_name, trading_date) DO UPDATE SET
                        feature_value=excluded.feature_value,
                        calculation_timestamp=excluded.calculation_timestamp
                """, (
                    instrument_id,
                    feature_name,
                    feature_value,
                    trading_date.isoformat() if isinstance(trading_date, date) else trading_date,
                    datetime.utcnow().isoformat()
                ))

            # Log the calculation (warmup_period defaults to 0 if not available)
            warmup_period = getattr(feature_set, 'warmup_period', 0)
            conn.execute("""
                INSERT INTO feature_calculations (instrument_id, calculation_name, input_candle_count, warmup_period, timestamp, success)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                instrument_id,
                f"FeatureCalc_{len(feature_set.features)}features",
                len(feature_set.features) if feature_set.features else 0,
                warmup_period,
                datetime.utcnow().isoformat(),
                1
            ))

            conn.commit()
            return True
        except sqlite3.Error as e:
            conn.rollback()
            raise

    def get_features(self, instrument_id: int) -> FeatureSet:
        """Retrieve all features for an instrument.

        Returns a FeatureSet with all stored features.
        """
        conn = self._get_connection()
        try:
            rows = conn.execute("""
                SELECT feature_name, feature_value, trading_date
                FROM features WHERE instrument_id = ?
                ORDER BY feature_name, trading_date
            """, (instrument_id,)).fetchall()

            features = {}
            trading_date = None
            for row in rows:
                feature_name = row[0]
                feature_value = row[1]
                trading_date = row[2]
                features[feature_name] = feature_value

            return FeatureSet(
                instrument_id=instrument_id,
                symbol="",
                exchange="",
                trading_date=trading_date,
                features=features,
            )
        except sqlite3.Error as e:
            raise

    def get_all_candles_for_instrument(self, instrument_id: int) -> List[Dict]:
        """Get all candles for an instrument (for feature calculation)."""
        from app.data.storage import DataStorage
        data_storage = DataStorage(self.db_path)
        return data_storage.get_all(instrument_id)