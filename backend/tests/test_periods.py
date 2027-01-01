"""Tests for period rollover tracking (daily/weekly/monthly).

Tests timezone-aware trading dates, period boundaries, leap year handling,
and period rollover behavior.
"""
from datetime import datetime, date, timezone, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.risk.periods import (
    PeriodTracker,
    PeriodBucket,
    is_leap_year,
    month_end_date,
    week_boundary,
    sync_state_to_tracker,
)
from app.risk.exposure import RiskTrackingState


class TestIsLeapYear:
    """Tests for leap year detection."""

    def test_regular_year_not_leap(self):
        assert not is_leap_year(2023)
        assert not is_leap_year(2022)

    def test_divisible_by_4_is_leap(self):
        assert is_leap_year(2024)
        assert is_leap_year(2020)

    def test_divisible_by_100_not_leap(self):
        assert not is_leap_year(1900)
        assert not is_leap_year(2100)

    def test_divisible_by_400_is_leap(self):
        assert is_leap_year(2000)
        assert is_leap_year(2400)


class TestMonthEndDate:
    """Tests for month end date calculation including leap years."""

    def test_january_end(self):
        assert month_end_date(2024, 1) == date(2024, 1, 31)

    def test_february_non_leap(self):
        assert month_end_date(2023, 2) == date(2023, 2, 28)

    def test_february_leap(self):
        assert month_end_date(2024, 2) == date(2024, 2, 29)

    def test_april_end(self):
        assert month_end_date(2024, 4) == date(2024, 4, 30)

    def test_december_ends_at_december_31(self):
        assert month_end_date(2024, 12) == date(2024, 12, 31)

    def test_november_end(self):
        assert month_end_date(2024, 11) == date(2024, 11, 30)


class TestWeekBoundary:
    """Tests for ISO week boundary detection."""

    def test_same_week(self):
        # Jan 15, 2024 is Monday of week 3
        prev = date(2024, 1, 15)  # Monday
        curr = date(2024, 1, 16)  # Tuesday
        assert not week_boundary(prev, curr)

    def test_across_week_boundary(self):
        # Jan 15, 2024 is Monday of ISO week 3
        # Jan 22, 2024 is Monday of ISO week 4
        prev = date(2024, 1, 15)  # Monday W3
        curr = date(2024, 1, 22)  # Monday W4
        assert week_boundary(prev, curr)

    def test_across_year_week_boundary(self):
        # Dec 30, 2024 is Monday, Jan 6, 2025 is Monday next year
        prev = date(2024, 12, 30)  # Monday
        curr = date(2025, 1, 6)  # Monday
        assert week_boundary(prev, curr)


class TestPeriodTrackerTradingDate:
    """Tests for timezone-aware trading date calculation."""

    def test_utc_trading_date(self):
        tracker = PeriodTracker(tz_name="UTC")
        dt = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        assert tracker.trading_date(dt) == date(2024, 6, 15)

    def test_new_york_timezone(self):
        tracker = PeriodTracker(tz_name="America/New_York")
        # June 15, 2024 is during EDT (UTC-4)
        # 03:00 UTC on June 15 is 23:00 EDT June 14 (11PM previous day)
        dt = datetime(2024, 6, 15, 3, 0, 0, tzinfo=timezone.utc)
        assert tracker.trading_date(dt) == date(2024, 6, 14)

    def test_tokyo_timezone(self):
        tracker = PeriodTracker(tz_name="Asia/Tokyo")
        # 10:00 UTC on June 15 is 19:00 JST June 15
        dt = datetime(2024, 6, 15, 10, 0, 0, tzinfo=timezone.utc)
        assert tracker.trading_date(dt) == date(2024, 6, 15)

    def test_timezone_crossing_morning(self):
        tracker = PeriodTracker(tz_name="America/New_York")
        # 02:00 UTC on June 15 is 22:00 EDT June 14
        dt = datetime(2024, 6, 15, 2, 0, 0, tzinfo=timezone.utc)
        assert tracker.trading_date(dt) == date(2024, 6, 14)


class TestPeriodKeyGeneration:
    """Tests for period key formatting."""

    def test_daily_key_iso_format(self):
        tracker = PeriodTracker()
        d = date(2024, 6, 15)
        assert tracker.period_key("daily", d) == "2024-06-15"

    def test_weekly_key_iso_format(self):
        tracker = PeriodTracker()
        # June 17, 2024 is Monday of ISO week 25
        d = date(2024, 6, 17)
        assert tracker.period_key("weekly", d) == "2024-W25"

    def test_monthly_key_format(self):
        tracker = PeriodTracker()
        d = date(2024, 6, 15)
        assert tracker.period_key("monthly", d) == "2024-06"

    def test_weekly_year_boundary(self):
        tracker = PeriodTracker()
        # Jan 1, 2024 is in ISO week 1 of 2024
        d = date(2024, 1, 1)
        assert tracker.period_key("weekly", d).startswith("2024-W")


class TestPeriodBuckets:
    """Tests for period bucket creation and P&L tracking."""

    def test_get_bucket_creates_new(self):
        tracker = PeriodTracker()
        d = date(2024, 6, 15)

        bucket = tracker.get_bucket("daily", d)
        assert bucket.period_type == "daily"
        assert bucket.period_key == "2024-06-15"
        assert bucket.realized_pnl == 0.0

        # Get same bucket returns same instance
        bucket2 = tracker.get_bucket("daily", d)
        assert bucket2 is bucket

    def test_add_pnl_to_bucket(self):
        tracker = PeriodTracker()
        d = date(2024, 6, 15)

        tracker.add_pnl("daily", -100.0, datetime(2024, 6, 15, tzinfo=timezone.utc))
        assert tracker.pnl_for("daily", d) == -100.0

    def test_pnl_for_different_dates(self):
        tracker = PeriodTracker()

        dt1 = datetime(2024, 6, 15, tzinfo=timezone.utc)
        dt2 = datetime(2024, 6, 16, tzinfo=timezone.utc)

        tracker.add_pnl("daily", 50.0, dt1)
        tracker.add_pnl("daily", -25.0, dt2)

        # PNL for June 15
        assert tracker.pnl_for("daily", date(2024, 6, 15)) == 50.0

        # PNL for June 16
        assert tracker.pnl_for("daily", date(2024, 6, 16)) == -25.0

    def test_weekly_bucket_rollover(self):
        tracker = PeriodTracker()

        # June 17, 2024 is Monday of ISO week 25
        dt_mon = datetime(2024, 6, 17, tzinfo=timezone.utc)
        # Sunday of week 25
        dt_sun = datetime(2024, 6, 23, 23, 59, 59, tzinfo=timezone.utc)
        # Monday of week 26
        dt_next_mon = datetime(2024, 6, 24, tzinfo=timezone.utc)

        # Add P&L to week 25
        tracker.add_pnl("weekly", -500.0, dt_mon)
        assert tracker.pnl_for("weekly", dt_mon) == -500.0
        assert tracker.pnl_for("weekly", dt_sun) == -500.0

        # Rollover creates new bucket for week 26
        tracker.add_pnl("weekly", 100.0, dt_next_mon)
        assert tracker.pnl_for("weekly", dt_next_mon) == 100.0

        # Week 25 should still have -500 (never merged)
        bucket_25 = tracker.get_bucket("weekly", date(2024, 6, 17))
        bucket_26 = tracker.get_bucket("weekly", date(2024, 6, 24))
        assert bucket_25 is not bucket_26


class TestPeriodRolloverBehavior:
    """Tests for period rollover edge cases."""

    def test_month_end_rollover(self):
        """Test that month-end creates new monthly bucket."""
        tracker = PeriodTracker()

        dm1 = datetime(2024, 6, 30, 12, 0, 0, tzinfo=timezone.utc)
        dm2 = datetime(2024, 7, 1, 12, 0, 0, tzinfo=timezone.utc)

        tracker.add_pnl("monthly", -1000.0, dm1)
        assert tracker.pnl_for("monthly", dm1) == -1000.0

        tracker.add_pnl("monthly", 500.0, dm2)
        assert tracker.pnl_for("monthly", dm1) == -1000.0  # Unchanged
        assert tracker.pnl_for("monthly", dm2) == 500.0

    def test_leap_year_february_end(self):
        """Test Feb 29 handling in leap year."""
        tracker = PeriodTracker()

        # Feb 29, 2024 (leap year)
        dt = datetime(2024, 2, 29, 12, 0, 0, tzinfo=timezone.utc)
        tracker.add_pnl("monthly", -500.0, dt)
        assert tracker.pnl_for("monthly", dt) == -500.0

        # Mar 1, 2024
        dt2 = datetime(2024, 3, 1, 12, 0, 0, tzinfo=timezone.utc)
        tracker.add_pnl("monthly", 200.0, dt2)
        assert tracker.pnl_for("monthly", dt) == -500.0  # Feb unchanged
        assert tracker.pnl_for("monthly", dt2) == 200.0

    def test_year_end_rollover(self):
        """Test year-end rollover preserves previous year's P&L."""
        tracker = PeriodTracker()

        dm31 = datetime(2024, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        dj1 = datetime(2025, 1, 1, 0, 0, 1, tzinfo=timezone.utc)

        tracker.add_pnl("monthly", -2000.0, dm31)
        assert tracker.pnl_for("monthly", dm31) == -2000.0

        tracker.add_pnl("monthly", 1000.0, dj1)
        assert tracker.pnl_for("monthly", dm31) == -2000.0  # Unchanged


class TestSyncStateToTracker:
    """Tests for syncing RiskTrackingState to PeriodTracker."""

    def test_sync_populates_state_from_tracker(self):
        tracker = PeriodTracker()
        dt = datetime(2024, 6, 15, tzinfo=timezone.utc)

        tracker.add_pnl("daily", -100.0, dt)
        tracker.add_pnl("weekly", -500.0, dt)
        tracker.add_pnl("monthly", -2000.0, dt)

        state = RiskTrackingState(equity=100_000.0)
        state.timestamp = dt  # Set timestamp so sync_state_to_tracker uses correct date
        sync_state_to_tracker(state, tracker)

        assert state.daily_realized_pnl == -100.0
        assert state.weekly_realized_pnl == -500.0
        assert state.monthly_realized_pnl == -2000.0

    def test_sync_with_explicit_datetime(self):
        tracker = PeriodTracker()
        state = RiskTrackingState(equity=100_000.0)

        # Add P&L for specific datetime
        dt = datetime(2024, 6, 15, tzinfo=timezone.utc)
        tracker.add_pnl("daily", -50.0, dt)

        sync_state_to_tracker(state, tracker, dt)
        assert state.daily_realized_pnl == -50.0

    def test_sync_without_pnl(self):
        tracker = PeriodTracker()
        state = RiskTrackingState(equity=100_000.0)

        # No P&L added
        sync_state_to_tracker(state, tracker)

        assert state.daily_realized_pnl == 0.0
        assert state.weekly_realized_pnl == 0.0
        assert state.monthly_realized_pnl == 0.0


class TestPeriodTrackerWithTimezone:
    """Tests for PeriodTracker across timezones."""

    def test_asia_pacific_new_day(self):
        """Test that Asia/Pacific regions can have different trading dates."""
        tracker = PeriodTracker(tz_name="Asia/Tokyo")

        # Midnight UTC is already next day in Tokyo
        dt = datetime(2024, 6, 15, 0, 0, 0, tzinfo=timezone.utc)
        # 09:00 JST June 15
        assert tracker.trading_date(dt) == date(2024, 6, 15)

    def test_european_timezone(self):
        """Test European timezone handling."""
        tracker = PeriodTracker(tz_name="Europe/London")

        # 22:00 UTC June 14 is 23:00 BST June 14
        dt = datetime(2024, 6, 14, 22, 0, 0, tzinfo=timezone.utc)
        assert tracker.trading_date(dt) == date(2024, 6, 14)

        # 00:00 UTC June 15 is 01:00 BST June 15
        dt2 = datetime(2024, 6, 15, 0, 0, 0, tzinfo=timezone.utc)
        assert tracker.trading_date(dt2) == date(2024, 6, 15)