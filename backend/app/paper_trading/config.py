"""Day 8: Paper Trading Engine - Configuration.

Configuration classes for paper trading accounts, execution, and risk integration.
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, Any
from enum import Enum


class OrderType(str, Enum):
    """Order types supported by the paper trading engine."""
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            try:
                return cls[value.upper()]
            except KeyError:
                pass
        return None  # Let enum raise ValueError


class TimeInForce(str, Enum):
    """Time-in-force options for orders."""
    DAY = "DAY"
    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            try:
                return cls[value.upper()]
            except KeyError:
                pass
        return None


class OrderSide(str, Enum):
    """Order side (buy or sell)."""
    BUY = "BUY"
    SELL = "SELL"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            try:
                return cls[value.upper()]
            except KeyError:
                pass
        return None


class OrderStatus(str, Enum):
    """Order lifecycle status."""
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            try:
                return cls[value.upper()]
            except KeyError:
                pass
        return None


@dataclass
class SlippageConfig:
    """Configuration for slippage modeling."""
    # Base slippage in basis points (1 bp = 0.01%)
    base_slippage_bps: float = 1.0
    # Enable volatility scaling
    volatility_scaling: bool = True
    # Enable volume impact
    volume_impact: bool = False
    # Volume impact in basis points per 1% of ADV
    volume_impact_bps: float = 10.0
    # Maximum slippage cap in basis points
    max_slippage_bps: float = 50.0
    # Random seed for reproducible simulation (None = random)
    seed: Optional[int] = None


@dataclass
class CommissionConfig:
    """Configuration for commission modeling."""
    # Per-share commission (USD)
    per_share: float = 0.005
    # Per-trade commission (USD)
    per_trade: float = 1.0
    # Percentage commission
    percentage: float = 0.0
    # Minimum commission per order (USD)
    minimum: float = 1.0


@dataclass
class MarginConfig:
    """Configuration for margin and buying power."""
    # Initial margin requirement (e.g., 0.5 = 50%)
    initial_margin_pct: float = 0.50
    # Maintenance margin requirement (e.g., 0.25 = 25%)
    maintenance_margin_pct: float = 0.25
    # Maximum leverage (e.g., 2.0 = 2x)
    leverage: float = 1.0
    # Enable margin trading
    enabled: bool = True


@dataclass
class PaperTradingConfig:
    """Main configuration for paper trading engine."""
    # Account settings
    initial_equity: float = 100000.0
    base_currency: str = "USD"

    # Execution settings
    slippage: SlippageConfig = field(default_factory=SlippageConfig)
    commission: CommissionConfig = field(default_factory=CommissionConfig)
    margin: MarginConfig = field(default_factory=MarginConfig)

    # Risk integration
    enable_risk_validation: bool = True
    risk_config_path: Optional[str] = None

    # Persistence
    db_path: str = "paper_trading.db"

    # Market data
    price_staleness_threshold_seconds: float = 60.0

    # Engine behavior
    auto_step_on_order: bool = False
    allow_short: bool = True
    allow_margin: bool = True

    # Risk limits (matching Day 7 risk engine)
    max_position_pct_of_equity: float = 0.20
    max_risk_per_trade_pct: float = 0.02
    max_stop_loss_pct: float = 0.05
    max_gross_exposure_pct: float = 1.50
    max_net_exposure_pct: float = 1.00
    max_sector_exposure_pct: float = 0.30
    max_single_position_pct: float = 0.10
    max_concurrent_positions: int = 20
    daily_loss_limit_pct: float = 0.03
    weekly_loss_limit_pct: float = 0.05
    monthly_loss_limit_pct: float = 0.10
    max_drawdown_pct: float = 0.15
    max_leverage: float = 2.0
    loss_limit_period: str = "daily"
    auto_reduce_on_drawdown: bool = True

    # Advanced
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize to JSON string."""
        import json
        from dataclasses import asdict
        from decimal import Decimal

        class DecimalEncoder(json.JSONEncoder):
            def default(self, obj):
                if isinstance(obj, Decimal):
                    return str(obj)
                return super().default(obj)

        return json.dumps(asdict(self), cls=DecimalEncoder)

    @classmethod
    def from_json(cls, json_str: str) -> "PaperTradingConfig":
        """Deserialize from JSON string."""
        import json
        data = json.loads(json_str)
        # Handle nested configs
        if "slippage" in data and isinstance(data["slippage"], dict):
            data["slippage"] = SlippageConfig(**data["slippage"])
        if "commission" in data and isinstance(data["commission"], dict):
            data["commission"] = CommissionConfig(**data["commission"])
        if "margin" in data and isinstance(data["margin"], dict):
            data["margin"] = MarginConfig(**data["margin"])
        return cls(**data)


def get_default_config() -> PaperTradingConfig:
    """Get default paper trading configuration."""
    return PaperTradingConfig()


def load_config_from_dict(config_dict: Dict[str, Any]) -> PaperTradingConfig:
    """Load configuration from dictionary."""
    # This is a simplified loader - in production you'd want full validation
    slippage = SlippageConfig(**config_dict.get("slippage", {}))
    commission = CommissionConfig(**config_dict.get("commission", {}))
    margin = MarginConfig(**config_dict.get("margin", {}))

    return PaperTradingConfig(
        initial_equity=config_dict.get("initial_equity", 100000.0),
        base_currency=config_dict.get("base_currency", "USD"),
        slippage=slippage,
        commission=commission,
        margin=margin,
        enable_risk_validation=config_dict.get("enable_risk_validation", True),
        risk_config_path=config_dict.get("risk_config_path"),
        db_path=config_dict.get("db_path", "paper_trading.db"),
        price_staleness_threshold_seconds=config_dict.get("price_staleness_threshold_seconds", 60.0),
        auto_step_on_order=config_dict.get("auto_step_on_order", False),
        allow_short=config_dict.get("allow_short", True),
        allow_margin=config_dict.get("allow_margin", True),
    )