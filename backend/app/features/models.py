# Quant Trading Intelligence - Feature Models

from enum import Enum
from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any, List
from datetime import date, datetime
import numpy as np


class FeatureStatus(Enum):
    """Status of a feature calculation."""
    CALCULATED = "calculated"
    INSUFFICIENT_DATA = "insufficient_data"
    SKIPPED = "skipped"
    INVALID = "invalid"


@dataclass
class FeatureResult:
    """Result of a single feature calculation."""
    instrument_id: int
    symbol: str
    exchange: str
    trading_date: date
    feature_name: str
    feature_value: float
    feature_status: FeatureStatus = FeatureStatus.CALCULATED
    warmup: bool = False  # True if calculation is within warm-up period

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        d = {
            'instrument_id': self.instrument_id,
            'symbol': self.symbol,
            'exchange': self.exchange,
            'trading_date': self.trading_date.isoformat(),
            'feature_name': self.feature_name,
            'feature_value': self.feature_value,
            'feature_status': self.feature_status.value,
            'warmup': self.warmup,
        }
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FeatureResult':
        """Create from dictionary."""
        from datetime import datetime
        trading_date = date.fromisoformat(data.get('trading_date', str(date.today())))
        return cls(
            instrument_id=data.get('instrument_id', 0),
            symbol=data.get('symbol', ''),
            exchange=data.get('exchange', ''),
            trading_date=trading_date,
            feature_name=data.get('feature_name', ''),
            feature_value=float(data.get('feature_value', 0)),
            feature_status=FeatureStatus(data.get('feature_status', 'calculated')),
            warmup=bool(data.get('warmup', False)),
        )


@dataclass
class FeatureSet:
    """A set of features for one instrument on one date."""
    instrument_id: int
    symbol: str
    exchange: str
    trading_date: date
    features: Dict[str, float] = None

    def __post_init__(self):
        if self.features is None:
            self.features = {}

    def add_feature(self, name: str, value: float, status: FeatureStatus = FeatureStatus.CALCULATED, warmup: bool = False):
        """Add a feature to the set."""
        self.features[name] = value

    def get_feature(self, name: str) -> Optional[float]:
        """Get a feature value by name."""
        return self.features.get(name)

    def has_feature(self, name: str) -> bool:
        """Check if a feature exists."""
        return name in self.features

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        d = {
            'instrument_id': self.instrument_id,
            'symbol': self.symbol,
            'exchange': self.exchange,
            'trading_date': self.trading_date.isoformat(),
        }
        d.update(self.features)
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FeatureSet':
        """Create from dictionary."""
        from datetime import datetime
        trading_date = date.fromisoformat(data.get('trading_date', str(date.today())))
        features = {k: v for k, v in data.items()
                    if k not in ('instrument_id', 'symbol', 'exchange', 'trading_date')}
        return cls(
            instrument_id=data.get('instrument_id', 0),
            symbol=data.get('symbol', ''),
            exchange=data.get('exchange', ''),
            trading_date=trading_date,
            features=features,
        )