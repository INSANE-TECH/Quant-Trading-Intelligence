# Quant Trading Intelligence - Strategy Configuration
#
# Day 5: Strategy Engine & Trade Decision System configuration.
#
# All thresholds are configurable. None of these encode profitability assumptions
# or are optimized against the Day 4 test set. They are risk-control parameters
# for a deterministic decision pipeline.

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class StrategyConfig:
    """Configuration for the trade decision pipeline.

    Parameters govern signal interpretation, scoring, entry/exit levels,
    position sizing, and decision rules. All values are documented below.
    """

    # ------------------------------------------------------------------
    # ML signal interpretation (section 3 of spec)
    # ------------------------------------------------------------------
    min_prediction_confidence: float = 0.45
    """Minimum probability on the predicted class required to act."""
    min_top_two_gap: float = 0.05
    """Minimum gap between highest and second-highest class probability."""
    max_prediction_age_minutes: int = 60 * 24
    """Maximum age of a prediction before it is considered stale (minutes)."""

    # ------------------------------------------------------------------
    # Technical signals (section 4 of spec)
    # ------------------------------------------------------------------
    sma_short_window: int = 10
    sma_long_window: int = 30
    ema_short_window: int = 12
    ema_long_window: int = 26
    rsi_window: int = 14
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    adx_window: int = 14
    adx_min_strength: float = 20.0
    bb_window: int = 20
    bb_num_std: float = 2.0
    atr_window: int = 14
    volume_sma_window: int = 20
    volume_confirmation_required: bool = True
    volume_multiplier: float = 1.0

    # ------------------------------------------------------------------
    # Opportunity scoring (section 5 of spec)
    # ------------------------------------------------------------------
    score_ml_weight: float = 0.30
    score_trend_weight: float = 0.20
    score_momentum_weight: float = 0.15
    score_volatility_weight: float = 0.15
    score_volume_weight: float = 0.10
    score_adx_weight: float = 0.10
    min_opportunity_score: float = 35.0
    """Minimum total opportunity score (0-100) required to enter a trade."""

    @property
    def score_weights_sum(self) -> float:
        return (
            self.score_ml_weight
            + self.score_trend_weight
            + self.score_momentum_weight
            + self.score_volatility_weight
            + self.score_volume_weight
            + self.score_adx_weight
        )

    # ------------------------------------------------------------------
    # Entry / stop-loss / take-profit (section 6 of spec)
    # ------------------------------------------------------------------
    entry_method: str = "market_close"
    """'market_close' uses latest close; 'next_open' would use next bar."""
    stop_loss_atr_multiplier: float = 2.0
    take_profit_atr_multiplier: float = 3.0
    min_reward_to_risk: float = 1.5
    max_stop_loss_pct: float = 0.05
    min_stop_loss_pct: float = 0.005

    # ------------------------------------------------------------------
    # Position sizing (section 8 of spec)
    # ------------------------------------------------------------------
    default_equity: float = 100_000.0
    risk_per_trade_pct: float = 0.01
    min_position_qty: float = 0.001
    qty_step: float = 0.001
    max_position_pct_of_equity: float = 0.20
    allow_fractional_qty: bool = True

    # ------------------------------------------------------------------
    # Persistence (section 11 of spec)
    # ------------------------------------------------------------------
    db_path: str = "data/database.db"
    decisions_table: str = "strategy_decisions"
    config_version: str = "1.0.0"

    # ------------------------------------------------------------------
    # Multi-instrument isolation
    # ------------------------------------------------------------------
    supported_exchanges: List[str] = field(
        default_factory=lambda: ["NASDAQ", "NYSE", "LSE", "TSE"]
    )
    supported_currencies: List[str] = field(
        default_factory=lambda: ["USD", "CAD", "GBP", "EUR", "JPY"]
    )

    def __post_init__(self) -> None:
        total = self.score_weights_sum
        if abs(total - 1.0) > 1e-6:
            raise ValueError(
                f"Opportunity score weights must sum to 1.0, got {total}"
            )
        if not 0 < self.min_prediction_confidence <= 1:
            raise ValueError("min_prediction_confidence must be in (0, 1]")
        if not 0 <= self.min_top_two_gap <= 1:
            raise ValueError("min_top_two_gap must be in [0, 1]")
        if self.risk_per_trade_pct <= 0 or self.risk_per_trade_pct > 0.5:
            raise ValueError("risk_per_trade_pct must be in (0, 0.5]")
        if self.stop_loss_atr_multiplier <= 0:
            raise ValueError("stop_loss_atr_multiplier must be positive")
        if self.take_profit_atr_multiplier <= 0:
            raise ValueError("take_profit_atr_multiplier must be positive")
        if self.min_reward_to_risk <= 0:
            raise ValueError("min_reward_to_risk must be positive")
        if not 0 < self.max_position_pct_of_equity <= 1:
            raise ValueError("max_position_pct_of_equity must be in (0, 1]")


DEFAULT_STRATEGY_CONFIG = StrategyConfig()