# Quant Trading Intelligence - Instrument Registry

import sqlite3
from typing import Dict, List, Optional, Any
from datetime import date, datetime

from app.database.connection import DatabaseConnection
from app.database.models import Instrument


class InstrumentRegistry:
    """Registry for managing instrument definitions.

    Supports global markets with proper instrument identification.
    Uses internal instrument_id as primary reference, not just ticker symbol.
    Distinguishes same ticker on different exchanges.
    """

    def __init__(self, db_connection: DatabaseConnection):
        """Initialize the instrument registry.

        Args:
            db_connection: Active database connection
        """
        self.db = db_connection

    def find_by_symbol_symbol_and_provider(
        self,
        symbol: str,
        exchange: str = "",
        provider: str = "unknown",
    ) -> Optional[Dict[str, Any]]:
        """Find instrument by symbol, exchange, and provider.

        Uses symbol + exchange + provider as the unique key.
        Returns instrument dict or None if not found.

        This is the core identification mechanism - the same ticker on
        different exchanges will be treated as different instruments.
        """
        conn = self.db.get_connection()
        query = """
            SELECT instrument_id, symbol, name, exchange, country, currency,
                   asset_type, provider, timezone, is_active, metadata
            FROM instruments
            WHERE symbol = ?
        """
        params = [symbol]

        if exchange:
            query += " AND exchange = ?"
            params.append(exchange)

        if provider:
            query += " AND provider = ?"
            params.append(provider)

        row = conn.execute(query, params).fetchone()

        if row:
            columns = [desc[0] for desc in conn.execute(
                "SELECT * FROM instruments LIMIT 1").description]
            return dict(zip(columns, row))
        return None

    def find_by_symbol(self, symbol: str, exchange: str = "") -> Optional[Dict[str, Any]]:
        """Find instrument by symbol and optional exchange.

        Args:
            symbol: Ticker symbol
            exchange: Exchange identifier (optional)

        Returns:
            Instrument dict or None
        """
        return self.find_by_symbol_symbol_and_provider(
            symbol=symbol, exchange=exchange, provider="unknown"
        )

    def get_or_create(
        self,
        symbol: str,
        exchange: str = "",
        provider: str = "unknown",
        defaults: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Get existing instrument or create new one.

        Uses symbol + exchange + provider as the unique key.
        Returns the internal instrument_id.

        Args:
            symbol: Ticker symbol
            exchange: Exchange identifier
            provider: Data provider name
            defaults: Default values for new instruments

        Returns:
            Internal instrument_id
        """
        # Search for existing instrument
        existing = self.find_by_symbol_symbol_and_provider(
            symbol=symbol, exchange=exchange, provider=provider
        )

        if existing:
            return existing['instrument_id']

        # Create new instrument with defaults
        name = defaults.get('name', symbol) if defaults else symbol
        country = defaults.get('country', 'unknown') if defaults else 'unknown'
        currency = defaults.get('currency', 'USD') if defaults else 'USD'
        asset_type = defaults.get('asset_type', 'equity') if defaults else 'equity'
        timezone = defaults.get('timezone', 'UTC') if defaults else 'UTC'

        conn = self.db.get_connection()
        try:
            cursor = conn.execute("""
                INSERT INTO instruments (symbol, name, exchange, country, currency,
                                        asset_type, provider, timezone, is_active, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbol, name, exchange, country, currency,
                asset_type, provider, timezone, True, defaults.get('metadata') if defaults else None
            ))

            instrument_id = cursor.lastrowid
            conn.commit()
            return instrument_id
        except sqlite3.Error as e:
            conn.rollback()
            raise

    def list_all(self) -> List[Dict[str, Any]]:
        """List all instruments in the database."""
        conn = self.db.get_connection()
        rows = conn.execute("""
            SELECT instrument_id, symbol, name, exchange, country, currency,
                   asset_type, provider, timezone, is_active, metadata
            FROM instruments ORDER BY symbol, exchange
        """).fetchall()

        columns = [desc[0] for desc in conn.execute(
            "SELECT * FROM instruments LIMIT 1").description]
        return [dict(zip(columns, row)) for row in rows]

    def list_by_provider(self, provider: str) -> List[Dict[str, Any]]:
        """List instruments by provider."""
        conn = self.db.get_connection()
        rows = conn.execute("""
            SELECT instrument_id, symbol, name, exchange, country, currency,
                   asset_type, provider, timezone, is_active, metadata
            FROM instruments
            WHERE provider = ?
            ORDER BY symbol, exchange
        """, (provider,)).fetchall()

        columns = [desc[0] for desc in conn.execute(
            "SELECT * FROM instruments LIMIT 1").description]
        return [dict(zip(columns, row)) for row in rows]

    def update(
        self,
        instrument_id: int,
        **kwargs: Any,
    ) -> bool:
        """Update an existing instrument.

        Args:
            instrument_id: Internal instrument ID
            **kwargs: Fields to update (symbol, name, exchange, country, currency,
                     asset_type, provider, timezone, is_active, metadata)

        Returns:
            True if update was successful
        """
        conn = self.db.get_connection()

        # Build dynamic update query
        set_clauses = []
        params = []

        for key, value in kwargs.items():
            if hasattr(Instrument, key) or key in ['symbol', 'name', 'exchange',
                                                     'country', 'currency', 'asset_type',
                                                     'provider', 'timezone', 'is_active',
                                                     'metadata']:
                set_clauses.append(f"{key} = ?")
                params.append(value)

        if not set_clauses:
            return False

        params.append(instrument_id)

        try:
            query = f"""
                UPDATE instruments
                SET {', '.join(set_clauses)}
                WHERE instrument_id = ?
            """
            conn.execute(query, params)
            conn.commit()
            return True
        except sqlite3.Error as e:
            conn.rollback()
            raise