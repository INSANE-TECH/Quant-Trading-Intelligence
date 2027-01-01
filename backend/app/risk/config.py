"""Day 7: Risk Management Configuration.

All risk-control parameters for per-trade and portfolio-level limits.
None encode profitability assumptions — they are risk-control parameters
for a deterministic validation pipeline.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class RiskConfig:
    """Configuration for the risk management engine.

    Parameters govern per-trade limits, portfolio limits, exposure tracking,
    drawdown controls, and persistence.
    """

    # ------------------------------------------------------------------
    # Per-trade risk limits
    # ------------------------------------------------------------------
    max_risk_per_trade_pct: float = 0.02
    """Maximum risk per trade as fraction of equity (default 2%)."""

    max_position_pct_of_equity: float = 0.20
    """Maximum single position notional as fraction of equity (default 20%)."""

    max_leverage: float = 1.0
    """Maximum portfolio leverage (gross exposure / equity). 1.0 = no leverage."""

    min_reward_to_risk: float = 1.5
    """Minimum reward-to-risk ratio for trade approval."""

    require_stop_loss: bool = True
    """Reject trades without a defined stop-loss."""

    require_take_profit: bool = False
    """Reject trades without a defined take-profit (optional)."""

    max_stop_loss_pct: float = 0.05
    """Maximum stop-loss distance as fraction of entry price (default 5%)."""

    min_stop_loss_pct: float = 0.005
    """Minimum stop-loss distance as fraction of entry price (default 0.5%)."""

    # ------------------------------------------------------------------
    # Portfolio-level risk limits
    # ------------------------------------------------------------------
    max_concurrent_positions: int = 10
    """Maximum number of concurrent open positions."""

    max_sector_concentration_pct: float = 0.30
    """Maximum sector exposure as fraction of equity (default 30%)."""

    max_currency_exposure_pct: float = 0.50
    """Maximum single currency net exposure as fraction of equity (default 50%)."""

    max_net_exposure_pct: float = 1.0
    """Maximum net exposure (long - short) as fraction of equity (default 100%)."""

    max_gross_exposure_pct: float = 1.5
    """Maximum gross exposure (long + short) as fraction of equity (default 150%)."""

    # ------------------------------------------------------------------
    # Loss limits (daily/weekly)
    # ------------------------------------------------------------------
    max_daily_loss_pct: float = 0.03
    """Maximum daily realized loss as fraction of equity (default 3%)."""

    max_weekly_loss_pct: float = 0.05
    """Maximum weekly realized loss as fraction of equity (default 5%)."""

    max_monthly_loss_pct: float = 0.10
    """Maximum monthly realized loss as fraction of equity (default 10%)."""

    # ------------------------------------------------------------------
    # Drawdown circuit breakers
    # ------------------------------------------------------------------
    drawdown_warning_pct: float = 0.05
    """Drawdown threshold for warning (default 5%)."""

    drawdown_reduce_pct: float = 0.10
    """Drawdown threshold for position reduction (default 10%)."""

    drawdown_halt_pct: float = 0.15
    """Drawdown threshold for trading halt (default 15%)."""

    drawdown_recovery_pct: float = 0.03
    """Drawdown recovery threshold to resume normal trading (default 3%)."""

    drawdown_reset_period: str = "daily"
    """Period for drawdown resets: 'daily', 'weekly', or 'monthly'."""

    drawdown_reset_time: str = "00:00"
    """Reset time in HH:MM format (UTC). When the clock crosses this time,
    the peak equity resets to current equity for fresh drawdown calculation."""

    # ------------------------------------------------------------------
    # Exposure tracking
    # ------------------------------------------------------------------
    sector_mapping: Dict[str, str] = field(default_factory=dict)
    """Optional mapping: symbol -> sector. Used for concentration limits."""

    currency_mapping: Dict[str, str] = field(default_factory=dict)
    """Optional mapping: symbol -> currency. Used for currency exposure limits."""

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    db_path: str = "data/database.db"
    risk_events_table: str = "risk_events"
    risk_violations_table: str = "risk_violations"
    portfolio_state_table: str = "risk_portfolio_state"
    config_version: str = "1.0.0"

    # ------------------------------------------------------------------
    # Behavior
    # ------------------------------------------------------------------
    halt_on_violation: bool = True
    """If True, halt new trades on limit breach (circuit breaker)."""

    auto_reduce_on_drawdown: bool = True
    """If True, automatically reduce positions when drawdown_reduce_pct hit."""

    def __post_init__(self) -> None:
        if not 0 < self.max_risk_per_trade_pct <= 0.10:
            raise ValueError("max_risk_per_trade_pct must be in (0, 0.10]")
        if not 0 < self.max_position_pct_of_equity <= 1.0:
            raise ValueError("max_position_pct_of_equity must be in (0, 1.0]")
        if self.max_leverage < 1.0:
            raise ValueError("max_leverage must be >= 1.0")
        if self.min_reward_to_risk <= 0:
            raise ValueError("min_reward_to_risk must be positive")
        if not 0 < self.max_stop_loss_pct <= 0.20:
            raise ValueError("max_stop_loss_pct must be in (0, 0.20]")
        if not 0 < self.min_stop_loss_pct <= self.max_stop_loss_pct:
            raise ValueError("min_stop_loss_pct must be <= max_stop_loss_pct")
        if self.max_concurrent_positions < 1:
            raise ValueError("max_concurrent_positions must be >= 1")
        if not 0 < self.max_sector_concentration_pct <= 1.0:
            raise ValueError("max_sector_concentration_pct must be in (0, 1.0]")
        if not 0 < self.max_currency_exposure_pct <= 1.0:
            raise ValueError("max_currency_exposure_pct must be in (0, 1.0]")
        if not 0 < self.max_net_exposure_pct <= 5.0:
            raise ValueError("max_net_exposure_pct must be in (0, 5.0]")
        if not 0 < self.max_gross_exposure_pct <= 5.0:
            raise ValueError("max_gross_exposure_pct must be in (0, 5.0]")
        if not 0 < self.max_daily_loss_pct <= 0.20:
            raise ValueError("max_daily_loss_pct must be in (0, 0.20]")
        if not 0 < self.max_weekly_loss_pct <= 0.30:
            raise ValueError("max_weekly_loss_pct must be in (0, 0.30]")
        if not 0 < self.max_monthly_loss_pct <= 0.50:
            raise ValueError("max_monthly_loss_pct must be in (0, 0.50]")
        if not 0 < self.drawdown_warning_pct < self.drawdown_reduce_pct < self.drawdown_halt_pct < 1.0:
            raise ValueError("drawdown thresholds must be ordered: warning < reduce < halt < 1.0")


DEFAULT_RISK_CONFIG = RiskConfig()