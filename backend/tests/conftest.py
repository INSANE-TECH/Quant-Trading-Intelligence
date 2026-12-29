"""Conftest for Quant Trading Intelligence tests."""

import pytest
from datetime import date, datetime
from unittest.mock import patch, MagicMock

from app.data.validator import DataValidator
from app.database.models import Candle, Instrument, PriceAdjustmentStatus
from app.data.storage import DataStorage


@pytest.fixture
def validator():
    """Provide a DataValidator instance."""
    return DataValidator()


@pytest.fixture
def sample_candle():
    """Provide a sample Candle instance for testing."""
    return Candle(
        instrument_id=1,
        trading_date=date(2024, 1, 15),
        open=150.0,
        high=155.0,
        low=148.0,
        close=153.0,
        volume=1000000,
    )


@pytest.fixture
def sample_candle_dict():
    """Provide a sample candle as dict for testing."""
    return {
        'instrument_id': 1,
        'trading_date': '2024-01-15',
        'open': 150.0,
        'high': 155.0,
        'low': 148.0,
        'close': 153.0,
        'volume': 1000000,
    }


@pytest.fixture
def sample_instrument():
    """Provide a sample Instrument instance."""
    return Instrument(
        instrument_id=1,
        symbol="AAPL",
        name="Apple Inc.",
        exchange="NASDAQ",
        country="USA",
        currency="USD",
        asset_type="equity",
        provider="yahoo",
        timezone="UTC",
        is_active=True,
    )


@pytest.fixture
def sample_instrument_dict():
    """Provide a sample instrument as dict."""
    return {
        'instrument_id': 1,
        'symbol': 'AAPL',
        'name': 'Apple Inc.',
        'exchange': 'NASDAQ',
        'country': 'USA',
        'currency': 'USD',
        'asset_type': 'equity',
        'provider': 'yahoo',
        'timezone': 'UTC',
        'is_active': True,
    }


@pytest.fixture
def mock_yahoo_data():
    """Provide mock Yahoo Finance historical data."""
    return {
        'date': '2024-01-15',
        'open': 150.0,
        'high': 155.0,
        'low': 148.0,
        'close': 153.0,
        'volume': 1000000,
    }


@pytest.fixture
def db_path(tmp_path):
    """Provide a temporary database path for each test."""
    return str(tmp_path / "test_database.db")


@pytest.fixture
def storage(db_path):
    """Provide a DataStorage instance with temporary database."""
    storage = DataStorage(db_path)
    yield storage
    # Cleanup is handled by tmp_path