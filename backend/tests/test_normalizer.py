"""Tests for data normalization - provider schema to internal schema."""

import pytest
from unittest.mock import patch
import pandas as pd
from datetime import date

from app.data.providers.yahoo_provider import YahooFinanceProvider
from app.data.fetcher import DataFetcher
from app.data.validator import DataValidator
from app.database.models import Candle, PriceAdjustmentStatus


class TestNormalization:
    """Test cases for data normalization."""

    @patch('app.data.providers.yahoo_provider.yf.Ticker')
    def test_provider_to_internal_schema(self, mock_ticker):
        """Test that yfinance schema is normalized to internal schema."""
        provider = YahooFinanceProvider()

        # Create mock DataFrame in yfinance format (uppercase column names)
        # yfinance returns: Date, Open, High, Low, Close, Volume, Dividends, Stock Splits
        mock_df = pd.DataFrame({
            'Date': pd.date_range('2024-01-15', periods=3, freq='D'),
            'Open': [100.0, 101.0, 102.0],
            'High': [105.0, 106.0, 107.0],
            'Low': [95.0, 96.0, 97.0],
            'Close': [103.0, 104.0, 105.0],
            'Volume': [1000000, 1100000, 1200000],
            'Dividends': [0.0, 0.0, 0.0],
            'Stock Splits': [0.0, 0.0, 0.0],
        })
        mock_ticker.return_value.history.return_value = mock_df

        # Test provider fetch method returns data in yfinance format
        result = provider.fetch_historical(
            symbol="AAPL",
            start_date="2024-01-15",
            end_date="2024-01-17",
            exchange="NASDAQ",
        )

        # Should return DataFrame (not None)
        assert result is not None
        assert not result.empty

        # Check columns exist (after provider normalization to lowercase)
        assert 'open' in result.columns
        assert 'high' in result.columns
        assert 'low' in result.columns
        assert 'close' in result.columns
        assert 'volume' in result.columns

        # Test normalization through fetcher - only check first row
        from app.database.connection import DatabaseConnection
        import tempfile, os

        db_fd, db_path = tempfile.mkstemp(suffix='.db')
        os.close(db_fd)

        try:
            storage = __import__('app.data.storage', fromlist=['DataStorage']).DataStorage(db_path)
            validator = DataValidator()
            fetcher = DataFetcher(provider, storage, validator)

            # Only check the first row (index 0)
            row = result.iloc[0]
            candle = fetcher._normalize_candle(instrument_id=1, row=row)

            # Verify internal schema
            assert candle.instrument_id == 1
            assert candle.open == 100.0  # First row
            assert candle.high == 105.0
            assert candle.low == 95.0
            assert candle.close == 103.0
            assert candle.volume == 1000000
            assert candle.price_adjustment == PriceAdjustmentStatus.UNADJUSTED
            assert candle.data_source == "yahoo"
            assert candle.trading_date == date(2024, 1, 15)  # First row date

        finally:
            storage.close()
            os.unlink(db_path)
