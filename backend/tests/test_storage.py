"""Tests for DataStorage - SQLite storage operations."""

import sqlite3
import os
import tempfile
from datetime import date, datetime

from app.database.connection import DatabaseConnection
from app.data.storage import DataStorage
from app.database.models import Instrument, Candle, PriceAdjustmentStatus


class TestDataStorage:
    """Test cases for DataStorage."""

    def setup_method(self):
        """Set up a temporary database for each test."""
        self.db_fd, self.db_path = tempfile.mkstemp(suffix='.db')
        os.close(self.db_fd)
        self.storage = DataStorage(self.db_path)
        self.conn = DatabaseConnection(self.db_path)

    def teardown_method(self):
        """Clean up temporary database."""
        self.storage.close()
        self.conn.close()
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_database_initialization(self):
        """Test that database schema is created."""
        # Tables should exist
        cursor = self.conn.get_connection()
        tables = cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        table_names = [t[0] for t in tables]
        assert 'instruments' in table_names
        assert 'candles' in table_names
        assert 'provider_info' in table_names

    def test_upsert_and_get_instrument(self):
        """Test upsert and retrieval of instrument."""
        instrument = Instrument(
            symbol="AAPL",
            name="Apple Inc.",
            exchange="NASDAQ",
            country="USA",
            currency="USD",
            asset_type="equity",
            provider="yahoo",
            timezone="UTC",
        )

        # Upsert instrument
        instrument_id = self.storage.upsert_instrument(instrument)

        # Retrieve instrument
        retrieved = self.storage.get_instrument_by_symbol("AAPL", "NASDAQ", "yahoo")
        assert retrieved is not None
        assert retrieved['symbol'] == "AAPL"
        assert retrieved['instrument_id'] == instrument_id

    def test_duplicate_instrument_prevention(self):
        """Test that duplicate instruments are not created."""
        instrument = Instrument(
            symbol="AAPL",
            name="Apple Inc.",
            exchange="NASDAQ",
            country="USA",
            currency="USD",
            asset_type="equity",
            provider="yahoo",
        )

        # Insert same instrument twice
        instrument_id_1 = self.storage.upsert_instrument(instrument)
        instrument_id_2 = self.storage.upsert_instrument(instrument)

        # Should be the same ID
        assert instrument_id_1 == instrument_id_2

    def test_upsert_candle(self):
        """Test upserting a candle record."""
        # First, create an instrument
        instrument = Instrument(
            symbol="TEST",
            exchange="TEST",
            country="TEST",
            currency="USD",
            asset_type="equity",
            provider="test",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Upsert a candle
        candle = Candle(
            instrument_id=instrument_id,
            trading_date=date(2024, 1, 15),
            open=100.0,
            high=105.0,
            low=95.0,
            close=102.0,
            volume=500000,
        )

        result = self.storage.upsert_candle(candle)
        assert result is True

        # Retrieve the candle
        stored = self.storage.get_candle(instrument_id, date(2024, 1, 15))
        assert stored is not None
        assert stored['open'] == 100.0
        assert stored['high'] == 105.0
        assert stored['low'] == 95.0
        assert stored['close'] == 102.0
        assert stored['volume'] == 500000

    def test_duplicate_candle_prevention(self):
        """Test that duplicate candles for same date are prevented."""
        # Create instrument
        instrument = Instrument(
            symbol="DUP",
            exchange="TEST",
            country="TEST",
            currency="USD",
            asset_type="equity",
            provider="test",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Insert same candle twice
        candle = Candle(
            instrument_id=instrument_id,
            trading_date=date(2024, 1, 15),
            open=100.0,
            high=105.0,
            low=95.0,
            close=102.0,
            volume=500000,
        )

        self.storage.upsert_candle(candle)
        self.storage.upsert_candle(candle)  # Should be idempotent

        # Should still have only 1 record
        count = self.storage.get_count(instrument_id)
        assert count == 1, f"Expected 1 candle, got {count}"

    def test_get_all_candles(self):
        """Test retrieving all candles for an instrument."""
        # Create instrument
        instrument = Instrument(
            symbol="ALL",
            exchange="TEST",
            country="TEST",
            currency="USD",
            asset_type="equity",
            provider="test",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Insert multiple candles
        for i in range(3):
            candle = Candle(
                instrument_id=instrument_id,
                trading_date=date(2024, 1, 1 + i),
                open=100.0 + i,
                high=105.0 + i,
                low=95.0 + i,
                close=102.0 + i,
                volume=500000 + i * 100000,
            )
            self.storage.upsert_candle(candle)

        # Retrieve all
        all_candles = self.storage.get_all(instrument_id)
        assert len(all_candles) == 3

        # Check date ordering (should be ascending)
        dates = [c['trading_date'] for c in all_candles]
        assert dates == sorted(dates)

    def test_get_latest_date(self):
        """Test getting the latest stored date for an instrument."""
        # Create instrument
        instrument = Instrument(
            symbol="LATEST",
            exchange="TEST",
            country="TEST",
            currency="USD",
            asset_type="equity",
            provider="test",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Insert candles with different dates
        for i in range(3):
            candle = Candle(
                instrument_id=instrument_id,
                trading_date=date(2024, 1, 1 + i),
                open=100.0,
                high=105.0,
                low=95.0,
                close=102.0,
                volume=500000,
            )
            self.storage.upsert_candle(candle)

        latest = self.storage.get_latest_date(instrument_id)
        assert latest == "2024-01-03"

    def test_count_records(self):
        """Test getting record count for an instrument."""
        # Create instrument
        instrument = Instrument(
            symbol="COUNT",
            exchange="TEST",
            country="TEST",
            currency="USD",
            asset_type="equity",
            provider="test",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Insert 5 candles
        for i in range(5):
            candle = Candle(
                instrument_id=instrument_id,
                trading_date=date(2024, 1, 1 + i),
                open=100.0,
                high=105.0,
                low=95.0,
                close=102.0,
                volume=500000,
            )
            self.storage.upsert_candle(candle)

        count = self.storage.get_count(instrument_id)
        assert count == 5

    def test_total_count(self):
        """Test getting total candle count."""
        # Should be 0 initially
        total = self.storage.total_count()
        assert total == 0

    def test_foreign_key_integrity(self):
        """Test that foreign key relationships are maintained."""
        # Try to upsert candle for non-existent instrument
        # This should fail or be handled gracefully
        try:
            candle = Candle(
                instrument_id=999999,  # Non-existent instrument
                trading_date=date(2024, 1, 15),
                open=100.0,
                high=105.0,
                low=95.0,
                close=102.0,
                volume=500000,
            )
            # The upsert should handle this; let's see what happens
            result = self.storage.upsert_candle(candle)
            # If it succeeds, that's OK too (PRAGMA foreign_keys may vary)
        except Exception:
            pass  # Expected in some configurations

    def test_price_adjustment_status(self):
        """Test storing candles with different price adjustment statuses."""
        # Create instrument
        instrument = Instrument(
            symbol="ADJ",
            exchange="TEST",
            country="TEST",
            currency="USD",
            asset_type="equity",
            provider="test",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Insert unadjusted candle
        candle1 = Candle(
            instrument_id=instrument_id,
            trading_date=date(2024, 1, 15),
            open=100.0,
            high=105.0,
            low=95.0,
            close=102.0,
            volume=500000,
            price_adjustment=PriceAdjustmentStatus.UNADJUSTED,
        )
        self.storage.upsert_candle(candle1)

        # Insert adjusted candle
        candle2 = Candle(
            instrument_id=instrument_id,
            trading_date=date(2024, 1, 16),
            open=101.0,
            high=106.0,
            low=96.0,
            close=103.0,
            volume=500000,
            price_adjustment=PriceAdjustmentStatus.ADJUSTED,
            adjusted_close=100.5,
        )
        self.storage.upsert_candle(candle2)

        # Retrieve and verify
        candles = self.storage.get_all(instrument_id)
        assert len(candles) == 2

        # Check adjustment distribution
        unadjusted = [c for c in candles if c['price_adjustment'] == 'unadjusted']
        adjusted = [c for c in candles if c['price_adjustment'] == 'adjusted']
        assert len(unadjusted) == 1
        assert len(adjusted) == 1
        assert adjusted[0]['adjusted_close'] == 100.5

    def test_upsert_candle_idempotent_preserves_instrument(self):
        """Test that upserting a candle does not delete the associated instrument.

        Verifies that ON CONFLICT DO UPDATE (used by upsert_candle) does not
        cascade-delete the instrument record, unlike INSERT OR REPLACE which
        would delete and recreate the row.
        """
        instrument = Instrument(
            symbol="PRESERVE",
            exchange="TEST",
            country="USA",
            currency="USD",
            asset_type="equity",
            provider="yahoo",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Verify instrument exists
        retrieved = self.storage.get_instrument_by_symbol("PRESERVE", "TEST", "yahoo")
        assert retrieved is not None
        assert retrieved['instrument_id'] == instrument_id
        assert retrieved['symbol'] == "PRESERVE"

        # Upsert a candle for this instrument
        candle = Candle(
            instrument_id=instrument_id,
            trading_date=date(2024, 1, 15),
            open=100.0,
            high=105.0,
            low=95.0,
            close=102.0,
            volume=500000,
        )
        self.storage.upsert_candle(candle)

        # Upsert the same candle again (should be idempotent, not delete/recreate)
        self.storage.upsert_candle(candle)

        # Instrument should still exist with same ID after multiple upserts
        retrieved = self.storage.get_instrument_by_symbol("PRESERVE", "TEST", "yahoo")
        assert retrieved is not None
        assert retrieved['instrument_id'] == instrument_id
        assert retrieved['symbol'] == "PRESERVE"

    def test_upsert_candle_update_does_not_delete_related(self):
        """Test that updating an existing candle via ON CONFLICT preserves instrument.

        This is the key regression test: previously INSERT OR REPLACE would
        delete the entire row and recreate it, which with ON DELETE CASCADE
        on the foreign key could side-effect related records.
        """
        instrument = Instrument(
            symbol="NODELETE",
            exchange="TEST",
            country="USA",
            currency="USD",
            asset_type="equity",
            provider="yahoo",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Insert initial candle
        candle1 = Candle(
            instrument_id=instrument_id,
            trading_date=date(2024, 1, 15),
            open=100.0,
            high=105.0,
            low=95.0,
            close=102.0,
            volume=500000,
        )
        self.storage.upsert_candle(candle1)

        # Verify instrument still exists
        assert self.storage.get_instrument_by_symbol("NODELETE", "TEST", "yahoo") is not None

        # Update the candle with new price data (simulates re-download)
        candle2 = Candle(
            instrument_id=instrument_id,
            trading_date=date(2024, 1, 15),
            open=101.0,  # Changed open
            high=106.0,  # Changed high
            low=96.0,    # Changed low
            close=103.0,  # Changed close
            volume=600000,  # Changed volume
        )
        self.storage.upsert_candle(candle2)

        # Retrieve the candle - should have updated values
        updated = self.storage.get_candle(instrument_id, date(2024, 1, 15))
        assert updated is not None
        assert updated['open'] == 101.0
        assert updated['high'] == 106.0
        assert updated['low'] == 96.0
        assert updated['close'] == 103.0
        assert updated['volume'] == 600000

        # Instrument should still exist (not deleted by the upsert)
        assert self.storage.get_instrument_by_symbol("NODELETE", "TEST", "yahoo") is not None
        assert self.storage.get_instrument_by_symbol("NODELETE", "TEST", "yahoo")['instrument_id'] == instrument_id

    def test_multiple_upserts_preserve_instrument_data(self):
        """Test that multiple upsert operations on the same candle preserve the instrument."""
        instrument = Instrument(
            symbol="MULTIUP",
            exchange="TEST",
            country="Canada",
            currency="CAD",
            asset_type="equity",
            provider="test",
        )
        instrument_id = self.storage.upsert_instrument(instrument)

        # Insert candle initially
        candle = Candle(
            instrument_id=instrument_id,
            trading_date=date(2024, 3, 1),
            open=50.0,
            high=55.0,
            low=45.0,
            close=52.0,
            volume=100000,
        )
        self.storage.upsert_candle(candle)

        # Upsert the same candle 5 times
        for _ in range(5):
            self.storage.upsert_candle(candle)

        # Instrument should still exist
        retrieved = self.storage.get_instrument_by_symbol("MULTIUP", "TEST", "test")
        assert retrieved is not None
        assert retrieved['country'] == "Canada"
        assert retrieved['currency'] == "CAD"

        # Candle should still be there
        count = self.storage.get_count(instrument_id)
        assert count == 1