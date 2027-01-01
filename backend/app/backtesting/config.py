"""Day 6: Backtesting Engine - Configuration."""

from dataclasses import dataclass, field
from typing import List


@dataclass
class BacktestConfig:
    """Configuration for the backtesting engine.

    All thresholds are configurable. None encode profitability assumptions.
    """

    initial_equity: float = 100000.0
    commission_rate: float = 0.001  # 0.1% per trade
    slippage_pct: float = 0.0005  # 0.05% slippage per fill
    min_order_qty: float = 0.001
    max_order_qty: float = 1e9
    allow_short: bool = True
    allow_fractional: bool = True
    qty_step: float = 0.001
    risk_free_rate: float = 0.0
    stop_loss_atr_multiplier: float = 2.0
    take_profit_atr_multiplier: float = 3.0
    max_stop_loss_pct: float = 0.05
    min_stop_loss_pct: float = 0.005
    min_reward_to_risk: float = 1.5
    db_path: str = "data/database.db"
    backtests_table: str = "backtests"
    backtest_trades_table: str = "backtest_trades"
    backtest_equity_table: str = "backtest_equity_curve"

    def __post_init__(self) -> None:
        if self.initial_equity <= 0:
            raise ValueError("initial_equity must be positive")
        if self.commission_rate < 0:
            raise ValueError("commission_rate must be >= 0")
        if self.slippage_pct < 0:
            raise ValueError("slippage_pct must be >= 0")


DEFAULT_BACKTEST_CONFIG = BacktestConfig()
