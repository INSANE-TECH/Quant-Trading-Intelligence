"""Tests for DataFetcher - data fetching, validation, and storage."""

import os
import tempfile
import pytest
from unittest.mock import patch, MagicMock
import pandas as pd
from datetime import date, datetime

from app.data.providers.yahoo_provider import YahooFinanceProvider
from app.data.fetcher import DataFetcher
from app.data.validator import DataValidator
from app.data.storage import DataStorage
from app.database.connection import DatabaseConnection
from app.database.models import Candle, Instrument, PriceAdjustmentStatus


class TestDataFetcher:
    """Test cases for DataFetcher."""

    def setup_method(self):
        """Set up test fixtures."""
        self.db_fd, self.db_path = self._create_temp_db()
        self.storage = DataStorage(self.db_path)
        self.conn = DatabaseConnection(self.db_path)
        self.provider = YahooFinanceProvider()
        self.validator = DataValidator()
        self.fetcher = DataFetcher(self.provider, self.storage, self.validator)

    def _create_temp_db(self):
        """Create a temporary database path."""
        import tempfile
        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        return fd, path

    def teardown_method(self):
        """Clean up after each test."""
        self.storage.close()
        self.conn.close()
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_fetcher_initialization(self):
        """Test DataFetcher can be initialized."""
        assert self.fetcher is not None
        assert self.fetcher.provider is self.provider
        assert self.fetcher.validator is self.validator

    @patch('app.data.providers.yahoo_provider.yf')
    def test_fetch_and_store_success(self, mock_yf, tmp_path):
        """Test successful fetch and store cycle."""
        import os

        # Create a minimal DataFrame mock
        mock_df = pd.DataFrame({
            'date': pd.date_range('2024-01-15', periods=3, freq='D'),
            'open': [100.0, 101.0, 102.0],
            'high': [105.0, 106.0, 107.0],
            'low': [95.0, 96.0, 97.0],
            'close': [103.0, 104.0, 105.0],
            'volume': [1000000, 1100000, 1200000],
        })
        mock_df['date'] = mock_df['date'].dt.date

        # Mock the provider fetch
        with patch.object(self.provider, 'fetch_historical', return_value=mock_df):
            # Create instrument first
            from app.instruments.registry import InstrumentRegistry
            registry = InstrumentRegistry(self.conn)
            instrument_id = registry.get_or_create(
                symbol="AAPL", exchange="NASDAQ", provider="yahoo"
            )

            # Fetch and store
            result = self.fetcher.fetch_and_store(
                instrument_id=instrument_id,
                start_date="2024-01-15",
                end_date="2024-01-17",
            )

            # Check results
            assert result['success'] is True
            assert result['records_downloaded'] > 0
            assert result['error'] is None
            assert result['date_range'] is not None

    @patch('app.data.providers.yahoo_provider.yf')
    def test_fetch_and_store_no_data(self, mock_yf, tmp_path):
        """Test when provider returns no data."""
        # Mock provider returning None/empty
        with patch.object(self.provider, 'fetch_historical', return_value=None):
            from app.instruments.registry import InstrumentRegistry
            registry = InstrumentRegistry(self.conn)
            instrument_id = registry.get_or_create(
                symbol="UNKNOWN", exchange="NYSE", provider="yahoo"
            )

            result = self.fetcher.fetch_and_store(
                instrument_id=instrument_id,
                start_date="2024-01-15",
                end_date="2024-01-17",
            )

            assert result['success'] is False
            assert result['records_downloaded'] == 0
            assert 'No data' in (result.get('error') or '')

    @patch('app.data.providers.yahoo_provider.yf')
    def test_fetch_and_store_with_retry(self, mock_yf, tmp_path):
        """Test fetch with retry logic."""
        import os

        # Create mock DataFrame
        mock_df = pd.DataFrame({
            'date': pd.date_range('2024-01-15', periods=2, freq='D'),
            'open': [100.0, 101.0],
            'high': [105.0, 106.0],
            'low': [95.0, 96.0],
            'close': [103.0, 104.0],
            'volume': [1000000, 1100000],
        })
        mock_df['date'] = mock_df['date'].dt.date

        # Mock provider failing first time, succeeding second
        call_count = 0
        def side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                return None  # Fail first time
            return mock_df  # Succeed second time

        with patch.object(self.provider, 'fetch_historical', side_effect=side_effect):
            from app.instruments.registry import InstrumentRegistry
            registry = InstrumentRegistry(self.conn)
            instrument_id = registry.get_or_create(
                symbol="RETRY", exchange="NASDAQ", provider="yahoo"
            )

            result = self.fetcher.fetch_and_store(
                instrument_id=instrument_id,
                start_date="2024-01-15",
                end_date="2024-01-16",
            )

            # Should succeed after retry
            assert result['success'] is True
            assert result['records_downloaded'] > 0

    def test_normalize_candle(self):
        """Test candle normalization from provider row."""
        # Create a row series simulating yfinance output
        row = pd.Series({
            'date': '2024-01-15',
            'open': 150.0,
            'high': 155.0,
            'low': 148.0,
            'close': 153.0,
            'volume': 1000000,
        })

        candle = self.fetcher._normalize_candle(
            instrument_id=1,
            row=row,
        )

        assert candle.instrument_id == 1
        assert candle.trading_date == date(2024, 1, 15)
        assert candle.open == 150.0
        assert candle.high == 155.0
        assert candle.low == 148.0
        assert candle.close == 153.0
        assert candle.volume == 1000000
        assert candle.price_adjustment == PriceAdjustmentStatus.UNADJUSTED
        assert candle.data_source == "yahoo"

    def test_normalize_candle_with_adjusted(self):
        """Test candle normalization with adjusted close."""
        row = pd.Series({
            'date': '2024-01-15',
            'open': 150.0,
            'high': 155.0,
            'low': 148.0,
            'close': 153.0,
            'adj_close': 149.5,
            'volume': 1000000,
        })

        candle = self.fetcher._normalize_candle(
            instrument_id=1,
            row=row,
        )

        assert candle.adjusted_close == 149.5
        assert candle.price_adjustment == PriceAdjustmentStatus.ADJUSTED

    def test_empty_dataframe_handling(self):
        """Test handling of empty DataFrame from provider."""
        empty_df = pd.DataFrame({
            'date': pd.DatetimeIndex([]),
            'open': [],
            'high': [],
            'low': [],
            'close': [],
            'volume': [],
        })

        with patch.object(self.provider, 'fetch_historical', return_value=empty_df):
            from app.instruments.registry import InstrumentRegistry
            registry = InstrumentRegistry(self.conn)
            instrument_id = registry.get_or_create(
                symbol="EMPTY", exchange="NYSE", provider="yahoo"
            )

            result = self.fetcher.fetch_and_store(
                instrument_id=instrument_id,
                start_date="2024-01-15",
                end_date="2024-01-17",
            )

            assert result['success'] is False
            assert result['records_downloaded'] == 0

    def test_multiple_instruments(self):
        """Test fetching data for multiple instruments."""
        mock_df = pd.DataFrame({
            'date': pd.date_range('2024-01-15', periods=2, freq='D'),
            'open': [100.0, 101.0],
            'high': [105.0, 106.0],
            'low': [95.0, 96.0],
            'close': [103.0, 104.0],
            'volume': [1000000, 1100000],
        })
        mock_df['date'] = mock_df['date'].dt.date

        with patch.object(self.provider, 'fetch_historical', return_value=mock_df):
            from app.instruments.registry import InstrumentRegistry
            registry = InstrumentRegistry(self.conn)

            # Create multiple instruments
            ids = []
            for symbol in ["AAPL", "MSFT", "GOOGL"]:
                instrument_id = registry.get_or_create(
                    symbol=symbol, exchange="NASDAQ", provider="yahoo"
                )
                ids.append(instrument_id)

            # Fetch and store for each
            for instrument_id in ids:
                result = self.fetcher.fetch_and_store(
                    instrument_id=instrument_id,
                    start_date="2024-01-15",
                    end_date="2024-01-16",
                )
                assert result['success'] is True