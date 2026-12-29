"""Tests for DataValidator - OHLCV validation."""

import pytest
from datetime import date
from app.data.validator import DataValidator


class TestDataValidator:
    """Test cases for DataValidator."""

    def setup_method(self):
        self.validator = DataValidator()

    def test_valid_ohlcv_record(self):
        """Test that a valid OHLCV record passes validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 1, 15),
            open=150.0,
            high=155.0,
            low=148.0,
            close=153.0,
            volume=1000000,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is True
        assert len(errors) == 0

    def test_positive_prices(self):
        """Test that positive prices pass validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 1, 15),
            open=10.5,
            high=11.0,
            low=9.8,
            close=10.8,
            volume=500000,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is True

    def test_negative_open_fails(self):
        """Test that negative open price fails validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 1, 15),
            open=-5.0,
            high=10.0,
            low=5.0,
            close=8.0,
            volume=100000,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is False
        assert any("positive" in e.lower() for e in errors)

    def test_negative_volume_fails(self):
        """Test that negative volume fails validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 1, 15),
            open=10.0,
            high=15.0,
            low=5.0,
            close=12.0,
            volume=-100,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is False
        assert any("non-negative" in e.lower() or "negative" in e.lower() for e in errors)

    def test_high_less_than_low_fails(self):
        """Test that high < low fails validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 1, 15),
            open=10.0,
            high=5.0,  # High less than low
            low=8.0,
            close=12.0,
            volume=100000,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is False
        assert any("High must be >= Low" in e for e in errors)

    def test_open_outside_range_fails(self):
        """Test that open outside high-low range fails validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 1, 15),
            open=20.0,  # Above high
            high=15.0,
            low=5.0,
            close=12.0,
            volume=100000,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is False
        assert any("Open must be within" in e for e in errors)

    def test_close_outside_range_fails(self):
        """Test that close outside high-low range fails validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 1, 15),
            open=10.0,
            high=15.0,
            low=5.0,
            close=20.0,  # Above high
            volume=100000,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is False
        assert any("Close must be within" in e for e in errors)

    def test_zero_volume_passes(self):
        """Test that zero volume passes validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 1, 15),
            open=10.0,
            high=15.0,
            low=5.0,
            close=12.0,
            volume=0,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is True

    def test_missing_date_fails(self):
        """Test that missing date fails validation."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=None,  # type: ignore
            open=10.0,
            high=15.0,
            low=5.0,
            close=12.0,
            volume=100000,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is False
        assert any("date" in e.lower() for e in errors)

    def test_all_fields_valid(self):
        """Test complete valid record with all checks passing."""
        from app.database.models import Candle
        candle = Candle(
            instrument_id=1,
            trading_date=date(2024, 6, 15),
            open=150.25,
            high=155.50,
            low=149.00,
            close=153.75,
            volume=2500000,
        )
        is_valid, errors = self.validator.validate_candle(candle)
        assert is_valid is True
        assert len(errors) == 0