"""Day 7: Risk Management Engine - drawdown circuit breakers.

Implements warning/reduce/halt/recovery thresholds that pause or modify
trading when drawdown limits are breached.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Literal, Tuple
from datetime import datetime, date, timezone
from decimal import Decimal
import re


# Circuit breaker states
CircuitBreakerState = Literal["normal", "warning", "reduce", "halt", "recovery"]


# Timezone-aware datetime validation (Issue 7)
def validate_timezone_aware(dt: Optional[datetime]) -> datetime:
    """Ensure datetime is timezone-aware, defaulting to UTC.

    Raises ValueError if dt is naive (no timezone info).
    """
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        raise ValueError(f"Naive datetime not allowed: {dt}. All timestamps must be timezone-aware.")
    return dt


# Reset time format validation (Issue 7)
_RESET_TIME_PATTERN = re.compile(r'^([01]\d|2[0-3]):([0-5]\d)$')

def validate_reset_time(reset_time: str) -> str:
    """Validate reset_time is in HH:MM format (24-hour).

    Returns the validated reset_time string.
    Raises ValueError if format is invalid.
    """
    if not isinstance(reset_time, str):
        raise ValueError(f"reset_time must be a string, got {type(reset_time).__name__}")
    if not _RESET_TIME_PATTERN.match(reset_time):
        raise ValueError(f"Invalid reset_time format: '{reset_time}'. Expected HH:MM (24-hour), e.g., '00:00', '16:30'")
    hour, minute = map(int, reset_time.split(':'))
    if hour > 23 or minute > 59:
        raise ValueError(f"Invalid reset_time: '{reset_time}'. Hour must be 0-23, minute 0-59.")
    return reset_time


def validate_reset_period(reset_period: str) -> str:
    """Validate reset_period is one of the allowed values.

    Returns the validated reset_period string.
    Raises ValueError if invalid.
    """
    allowed = ("daily", "weekly", "monthly")
    if reset_period not in allowed:
        raise ValueError(f"Invalid drawdown_reset_period: '{reset_period}'. Must be one of {allowed}")
    return reset_period


@dataclass
class DrawdownLimits:
    """Circuit breaker thresholds as fractions of peak equity.

    Time-based reset attributes (drawdown_reset_period, drawdown_reset_time) control
    when the peak equity reference is reset for drawdown calculations:

    - drawdown_reset_period: "daily", "weekly", or "monthly" - the period boundary
      after which peak equity is reset to current equity
    - drawdown_reset_time: Time of day (HH:MM) when reset is evaluated

    These enable period-based drawdown resets instead of the default calendar-peak
    tracking. For example, with weekly reset, a new peak equity is set at the
    start of each week, allowing recovery from losses within the period.
    """

    drawdown_warning_pct: float = 0.05    # 5% - alert but continue
    drawdown_reduce_pct: float = 0.10    # 10% - reduce position size
    drawdown_halt_pct: float = 0.15      # 15% - halt trading
    drawdown_recovery_pct: float = 0.03  # 3% - resume trading

    drawdown_reset_period: Literal["daily", "weekly", "monthly"] = "daily"
    drawdown_reset_time: str = "00:00"   # midnight reset

    def __post_init__(self):
        """Validate configuration on initialization."""
        validate_reset_period(self.drawdown_reset_period)
        validate_reset_time(self.drawdown_reset_time)
        # Validate threshold ordering
        if not (0 <= self.drawdown_warning_pct < self.drawdown_reduce_pct < self.drawdown_halt_pct <= 1.0):
            raise ValueError("Thresholds must satisfy: 0 <= warning < reduce < halt <= 1.0")
        if not (0 < self.drawdown_recovery_pct <= self.drawdown_halt_pct):
            raise ValueError("Recovery pct must be > 0 and <= halt pct")


@dataclass
class DailyDrawdownReset:
    """Helper to manage drawdown resets based on a specified period.

    This class supports drawdown_reset_period values of "daily", "weekly", or "monthly".
    Uses explicit period identifiers for unambiguous period-boundary detection.

    Integration with DrawdownTracker:
    - When should_reset() returns True, peak_since_reset is reset to the current equity
    - The period_identifier is compared against the current period identifier to detect boundaries
    """

    reset_date: date = field(default_factory=date.today)
    peak_since_reset: float = 100_000.0
    reset_period: Literal["daily", "weekly", "monthly"] = "daily"
    period_identifier: str = ""  # Explicit period identifier: "YYYY-MM-DD", "YYYY-WWW", or "YYYY-MM"

    def __post_init__(self):
        """Initialize reset_period from class default if not set."""
        if self.reset_period is None:
            self.reset_period = "daily"

    def _get_period_identifier(self, check_dt: datetime) -> str:
        """Get the period identifier string for the given datetime.

        Returns a string that uniquely identifies the period (day, week, or month).
        """
        if self.reset_period == "daily":
            return check_dt.strftime("%Y-%m-%d")
        elif self.reset_period == "weekly":
            # ISO week: YYYY-WWW (e.g., 2024-W03)
            iso_cal = check_dt.isocalendar()
            return f"{iso_cal.year}-W{iso_cal.week:02d}"
        elif self.reset_period == "monthly":
            return check_dt.strftime("%Y-%m")
        else:
            return check_dt.strftime("%Y-%m-%d")

    def should_reset(self, check_dt: datetime, reset_time: str = "00:00") -> bool:
        """Whether a reset should occur based on the configured period.

        Uses explicit period identifiers for comparison instead of inferring from dates.
        Also checks if the reset_time has passed for the current period.

        Parameters
        ----------
        check_dt : datetime
            The datetime to check for period boundary. Must be timezone-aware.
        reset_time : str
            Time of day (HH:MM) when reset should be evaluated. Default "00:00".

        Returns
        -------
        bool
            True if the period has changed AND reset_time has passed, and a reset should occur.
        """
        # Validate timezone-aware datetime (Issue 7)
        check_dt = validate_timezone_aware(check_dt)

        # Validate reset_time format (Issue 7)
        reset_time = validate_reset_time(reset_time)

        if isinstance(check_dt, date) and not isinstance(check_dt, datetime):
            # Convert date to datetime for consistent handling
            check_dt = datetime.combine(check_dt, datetime.min.time(), tzinfo=timezone.utc)

        current_period_id = self._get_period_identifier(check_dt)

        # Parse reset_time (HH:MM) - already validated
        reset_hour, reset_minute = map(int, reset_time.split(':'))

        # Check if reset_time has passed for the current period
        check_time = check_dt.time()
        reset_time_obj = datetime.min.replace(hour=reset_hour, minute=reset_minute, tzinfo=timezone.utc).time()
        time_passed = check_time >= reset_time_obj

        # If no stored period identifier (legacy), use conservative policy:
        # Assume period boundary was crossed if equity < peak (drawdown present)
        if not self.period_identifier:
            # This will be handled by the caller based on equity/peak relationship
            # For safety, we don't auto-reset without explicit period info
            self.period_identifier = current_period_id
            return False

        if current_period_id != self.period_identifier:
            # Period boundary crossed - check if reset_time has passed
            if time_passed:
                self.period_identifier = current_period_id
                self.reset_date = check_dt.date() if isinstance(check_dt, datetime) else check_dt
                return True
            else:
                # Period changed but reset_time not yet reached
                return False
        return False

    def update_peak(self, equity: float) -> None:
        """Update peak equity since last reset."""
        if equity > self.peak_since_reset:
            self.peak_since_reset = equity


@dataclass
class CircuitBreakerStatus:
    """Current status of a single circuit breaker (lifetime or period).

    Each instance tracks its own state independently. Use two instances:
    one for lifetime drawdown and one for period drawdown.
    """

    state: CircuitBreakerState = "normal"
    triggered_at: Optional[datetime] = None
    trigger_pct: float = 0.0
    time_in_state: int = 0  # bars/steps in current state
    auto_reduce_enabled: bool = True
    limits: DrawdownLimits = field(default_factory=DrawdownLimits)
    # Halt recovery acknowledgements (Issue 3)
    lifetime_halt_acknowledged: bool = False
    period_halt_acknowledged: bool = False

    def check_and_update(self, current_dd_pct: float) -> Tuple[CircuitBreakerState, bool]:
        """Check drawdown and return (new_state, should_halt).

        Returns the new circuit breaker state and whether trading should be halted.
        """
        self.time_in_state += 1

        # Recovery: if drawdown is below recovery threshold and we were halted,
        # resume normal operation (only if halt was acknowledged)
        if self.state != "normal" and current_dd_pct < self.limits.drawdown_recovery_pct:
            # Only recover if halt was acknowledged, or if we're in reduce/warning
            if self.state == "halt":
                if self.lifetime_halt_acknowledged or self.period_halt_acknowledged:
                    self.state = "normal"
                    self.time_in_state = 0
                    return "normal", False
            else:
                self.state = "normal"
                self.time_in_state = 0
                return "normal", False

        # If already in normal state, check thresholds upward
        if self.state == "normal":
            if current_dd_pct >= self.limits.drawdown_halt_pct:
                self.state = "halt"
                self.triggered_at = datetime.now()
                self.time_in_state = 0
                return "halt", True
            elif current_dd_pct >= self.limits.drawdown_reduce_pct:
                self.state = "reduce"
                self.triggered_at = datetime.now()
                self.time_in_state = 0
                return "reduce", False
            elif current_dd_pct >= self.limits.drawdown_warning_pct:
                self.state = "warning"
                self.triggered_at = datetime.now()
                self.time_in_state = 0
                return "warning", False

        # If in reduce state, check if we can go to recovery or back to normal
        if self.state == "reduce":
            if current_dd_pct < self.limits.drawdown_recovery_pct:
                self.state = "normal"
                self.time_in_state = 0
                return "normal", False
            elif current_dd_pct >= self.limits.drawdown_halt_pct:
                self.state = "halt"
                self.triggered_at = datetime.now()
                self.time_in_state = 0
                return "halt", True

        # If in warning state, check progression
        if self.state == "warning":
            if current_dd_pct >= self.limits.drawdown_reduce_pct:
                self.state = "reduce"
                self.triggered_at = datetime.now()
                self.time_in_state = 0
                return "reduce", False
            elif current_dd_pct < self.limits.drawdown_warning_pct:
                self.state = "normal"
                self.time_in_state = 0
                return "normal", False

        # If in halt state, only recover below the recovery threshold AND after acknowledgement.
        # Otherwise the halt stands (do not silently downgrade to reduce).
        if self.state == "halt":
            if current_dd_pct < self.limits.drawdown_recovery_pct:
                if self.lifetime_halt_acknowledged or self.period_halt_acknowledged:
                    self.state = "normal"
                    self.time_in_state = 0
                    return "normal", False

        return self.state, False

    def should_reduce_position(self) -> bool:
        """Whether current state warrants position size reduction."""
        return self.state in ("reduce", "halt")

    def should_halt_trading(self) -> bool:
        """Whether current state warrants complete trading halt."""
        return self.state == "halt"

    def acknowledge_halt(self, is_lifetime: bool = True) -> None:
        """Acknowledge a halt state to allow recovery.

        Args:
            is_lifetime: True for lifetime drawdown halt, False for period drawdown halt
        """
        if is_lifetime:
            self.lifetime_halt_acknowledged = True
        else:
            self.period_halt_acknowledged = True

    def reset_acknowledgements(self) -> None:
        """Reset halt acknowledgements (e.g., after recovery)."""
        self.lifetime_halt_acknowledged = False
        self.period_halt_acknowledged = False


@dataclass
class DrawdownTracker:
    """Tracks peak equity and current drawdown for circuit breaker evaluation.

    Integrates drawdown_reset_period from DrawdownLimits to reset the period peak equity
    reference at the configured period boundary (daily/weekly/monthly). This allows
    period drawdown protection to reset at the start of each period rather than from
    absolute all-time high.

    Key invariant: lifetime_peak_equity (peak_equity field) is NEVER reset during period rollover.
    Only period_peak_equity (tracked in _reset_helper.peak_since_reset) is reset.

    Circuit Breakers: Now maintains TWO independent CircuitBreakerStatus instances:
    - lifetime_status: evaluates against lifetime peak (never resets)
    - period_status: evaluates against period peak (resets at period boundary)

    Both must allow trading for trade to proceed. Either can halt/reduce.
    """

    peak_equity: float = 100_000.0  # Lifetime peak equity (never reset by period)
    current_equity: float = 100_000.0
    limits: DrawdownLimits = field(default_factory=DrawdownLimits)
    # Independent circuit breakers for lifetime and period drawdown (Issue 1)
    lifetime_status: CircuitBreakerStatus = field(default_factory=CircuitBreakerStatus)
    period_status: CircuitBreakerStatus = field(default_factory=CircuitBreakerStatus)
    # Internal helper for period-based reset (used by reset_if_period_elapsed)
    # Tracks period_peak_equity and period_identifier for explicit period-boundary detection
    _reset_helper: DailyDrawdownReset = field(default_factory=DailyDrawdownReset)

    def __post_init__(self):
        """Initialize reset helper with configured period if not already set.

        Only creates a default DailyDrawdownReset if one wasn't provided in the constructor.
        This allows validation.py to pass a pre-configured _reset_helper with period metadata
        from state for correct period-boundary detection.
        """
        if self._reset_helper.reset_period is None:
            self._reset_helper.reset_period = "daily"
        # Don't overwrite _reset_helper if it was already provided with proper period metadata

        # Pass configured limits to both circuit breakers (Issue 2)
        self.lifetime_status.limits = self.limits
        self.period_status.limits = self.limits
        self.period_status.auto_reduce_enabled = True

    @property
    def last_reset(self) -> date:
        """Get the last reset date from the helper."""
        return self._reset_helper.reset_date

    @last_reset.setter
    def last_reset(self, value: date) -> None:
        """Set the last reset date on the helper."""
        self._reset_helper.reset_date = value

    def reset_if_period_elapsed(self, check_dt: Optional[datetime] = None) -> bool:
        """Reset period peak equity if the configured period has elapsed.

        This implements the drawdown_reset_period behavior:
        - "daily": Reset when calendar date changes
        - "weekly": Reset on ISO week boundary
        - "monthly": Reset on month boundary

        IMPORTANT: This ONLY resets the period-specific peak (peak_since_reset).
        The lifetime peak_equity is NEVER reset during period rollover.

        Also resets period_status circuit breaker state (but NOT lifetime_status).

        Parameters
        ----------
        check_dt : datetime, optional
            The datetime to check. Defaults to now (UTC). Must be timezone-aware.

        Returns
        -------
        bool
            True if a period reset was performed, False otherwise.
        """
        if check_dt is None:
            check_dt = datetime.now(timezone.utc)
        else:
            check_dt = validate_timezone_aware(check_dt)

        reset_time = self.limits.drawdown_reset_time

        if self._reset_helper.should_reset(check_dt, reset_time):
            # Only reset period peak equity, NOT lifetime peak_equity
            self._reset_helper.peak_since_reset = self.current_equity
            # Reset period circuit breaker (not lifetime!)
            self.period_status = CircuitBreakerStatus(
                state="normal",
                auto_reduce_enabled=True,
                limits=self.limits
            )
            return True
        return False

    def update_equity(self, new_equity: float, check_dt: Optional[datetime] = None) -> None:
        """Update current equity, peak equity, and check for period reset.

        Parameters
        ----------
        new_equity : float
            The new equity value.
        check_dt : datetime, optional
            Time to check for period boundary. Defaults to now. Must be timezone-aware.
        """
        self.current_equity = new_equity

        # Update peak equity
        if new_equity > self.peak_equity:
            self.peak_equity = new_equity
            self._reset_helper.peak_since_reset = new_equity

        # Check for period-based reset
        self.reset_if_period_elapsed(check_dt)

    def compute_lifetime_drawdown_pct(self) -> float:
        """Compute current lifetime drawdown as percentage from lifetime peak."""
        if self.peak_equity <= 0:
            return 0.0
        return float((Decimal(str(self.peak_equity)) - Decimal(str(self.current_equity))) / Decimal(str(self.peak_equity)))

    def compute_period_drawdown_pct(self) -> float:
        """Compute current period drawdown as percentage from period peak."""
        period_peak = self._reset_helper.peak_since_reset
        if period_peak <= 0:
            return 0.0
        return float((Decimal(str(period_peak)) - Decimal(str(self.current_equity))) / Decimal(str(period_peak)))

    def check_circuit_breakers(self, check_dt: Optional[datetime] = None) -> Tuple[CircuitBreakerState, bool]:
        """Full circuit breaker check for BOTH lifetime and period drawdown.

        Returns (combined_state, should_halt) where:
        - combined_state: worst state across both breakers (halt > reduce > warning > normal)
        - should_halt: True if either breaker is in halt state

        Parameters
        ----------
        check_dt : datetime, optional
            Time to check for period boundary reset. Defaults to now. Must be timezone-aware.
        """
        # Check for period-based reset before computing drawdown
        if check_dt is None:
            check_dt = datetime.now(timezone.utc)
        else:
            check_dt = validate_timezone_aware(check_dt)
        self.reset_if_period_elapsed(check_dt)

        lifetime_dd = self.compute_lifetime_drawdown_pct()
        period_dd = self.compute_period_drawdown_pct()

        # Evaluate both independently
        lifetime_state, lifetime_halt = self.lifetime_status.check_and_update(lifetime_dd)
        period_state, period_halt = self.period_status.check_and_update(period_dd)

        # Combined state: worst of both
        state_order = {"normal": 0, "warning": 1, "reduce": 2, "halt": 3, "recovery": 4}
        combined_state = max([lifetime_state, period_state], key=lambda s: state_order.get(s, 0))
        should_halt = lifetime_halt or period_halt

        return combined_state, should_halt

    def can_trade(self) -> bool:
        """Whether trading is currently allowed based on drawdown state.

        Trading is halted if EITHER lifetime or period circuit breaker is in halt state.
        """
        return not (self.lifetime_status.should_halt_trading() or self.period_status.should_halt_trading())

    def should_reduce_position(self) -> bool:
        """Whether position size should be reduced based on either circuit breaker."""
        return self.lifetime_status.should_reduce_position() or self.period_status.should_reduce_position()

    def acknowledge_lifetime_halt(self) -> None:
        """Acknowledge lifetime drawdown halt to allow recovery."""
        self.lifetime_status.acknowledge_halt(is_lifetime=True)

    def acknowledge_period_halt(self) -> None:
        """Acknowledge period drawdown halt to allow recovery."""
        self.period_status.acknowledge_halt(is_lifetime=False)

    def reset_halt_acknowledgements(self) -> None:
        """Reset all halt acknowledgements."""
        self.lifetime_status.reset_acknowledgements()
        self.period_status.reset_acknowledgements()