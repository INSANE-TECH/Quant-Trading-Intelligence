"""Day 7: Period rollover tracking for risk loss limits.

Independent daily/weekly/monthly P&L buckets with explicit timezone and
trading-date semantics. Preserves historical tracking: each period's P&L
is never counted in another period.

Week boundaries use ISO week (Monday-Sunday). Month/year/leap-year
boundaries are handled via calendar arithmetic. Timezone is configurable
(default UTC) so callers can align to exchange trading days.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, date, timezone, timedelta, tzinfo
from typing import Optional, Any
from zoneinfo import ZoneInfo


PERIODS = ("daily", "weekly", "monthly")


@dataclass
class PeriodBucket:
    """P&L accumulated for a single period."""
    period_type: str
    period_key: str  # e.g. "2026-01-15", "2026-W03", "2026-01"
    realized_pnl: float = 0.0
    start_date: Optional[date] = None
    end_date: Optional[date] = None


@dataclass
class PeriodTracker:
    """Tracks daily/weekly/monthly realized P&L with timezone-aware rollover.

    Each bucket is keyed by its calendar period. When the trading date
    crosses a boundary, a new bucket is created and the old one is
    retained (never merged).
    """
    tz_name: str = "UTC"
    buckets: dict = field(default_factory=dict)  # (period_type, period_key) -> PeriodBucket

    def _tz(self) -> tzinfo:
        try:
            return ZoneInfo(self.tz_name)
        except Exception:
            return timezone.utc

    def trading_date(self, dt: Optional[datetime] = None) -> date:
        """Return the trading date in the configured timezone."""
        if dt is None:
            dt = datetime.now(self._tz())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(self._tz()).date()

    def period_key(self, period_type: str, d: date) -> str:
        if period_type == "daily":
            return d.isoformat()
        if period_type == "weekly":
            iso = d.isocalendar()
            return f"{iso[0]}-W{iso[1]:02d}"
        if period_type == "monthly":
            return f"{d.year:04d}-{d.month:02d}"
        raise ValueError(f"unknown period_type {period_type}")

    def get_bucket(self, period_type: str, d: Optional[date] = None) -> PeriodBucket:
        if d is None:
            d = self.trading_date()
        key = self.period_key(period_type, d)
        bucket_key = (period_type, key)
        if bucket_key not in self.buckets:
            self.buckets[bucket_key] = PeriodBucket(
                period_type=period_type, period_key=key, start_date=d,
            )
        return self.buckets[bucket_key]

    def add_pnl(self, period_type: str, pnl: float, dt: Optional[datetime] = None) -> None:
        d = self.trading_date(dt) if dt is not None else self.trading_date()
        bucket = self.get_bucket(period_type, d)
        bucket.realized_pnl += pnl

    def pnl_for(self, period_type: str, dt: Optional[Any] = None) -> float:
        """Get P&L for the given date/datetime, or current date if None.

        Accepts Optional[datetime], Optional[date], or None.
        """
        if dt is None:
            d = self.trading_date()
        elif isinstance(dt, date) and not isinstance(dt, datetime):
            d = dt  # Already a date, use directly
        else:
            d = self.trading_date(dt)  # Convert datetime to date
        bucket = self.get_bucket(period_type, d)
        return bucket.realized_pnl

    def rollover_occurred(self, period_type: str, prev: date, curr: date) -> bool:
        """Whether prev and curr fall in different periods (rollover)."""
        return self.period_key(period_type, prev) != self.period_key(period_type, curr)

    def reset_period(self, period_type: str, new_date: date) -> bool:
        """Return True if a new bucket must be created (rollover)."""
        # Always creates lazily; this just signals.
        return True


def is_leap_year(year: int) -> bool:
    return (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)


def month_end_date(year: int, month: int) -> date:
    """Last day of the given month (handles leap years)."""
    if month == 12:
        return date(year, 12, 31)
    # first day of next month minus one day
    if month == 1:
        nm, ny = 2, year
    elif month == 2:
        nm, ny = 3, year
    else:
        nm, ny = month + 1, year
    return date(ny, nm, 1) - timedelta(days=1)


def week_boundary(prev: date, curr: date) -> bool:
    """True if prev and curr are in different ISO weeks."""
    return prev.isocalendar()[:2] != curr.isocalendar()[:2]


def sync_state_to_tracker(state, tracker: PeriodTracker, dt: Optional[datetime] = None) -> None:
    """Populate RiskTrackingState pnl fields from PeriodTracker for the given datetime.

    If dt is None, uses state.timestamp if available, otherwise current time.
    """
    if dt is None and hasattr(state, "timestamp") and state.timestamp is not None:
        dt = state.timestamp
    state.daily_realized_pnl = tracker.pnl_for("daily", dt)
    state.weekly_realized_pnl = tracker.pnl_for("weekly", dt)
    state.monthly_realized_pnl = tracker.pnl_for("monthly", dt)