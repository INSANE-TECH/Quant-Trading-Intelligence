# Quant Trading Intelligence - Database Models

from enum import Enum
from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any
import sqlite3
from datetime import date


class AssetType(Enum):
    """Asset types supported by the system."""
    EQUITY = "equity"
    ETF = "etf"
    INDEX = "index"
    CURRENCY = "currency"
    CRYPTO = "crypto"
    FUTURES = "futures"
    OPTIONS = "options"


class PriceAdjustmentStatus(Enum):
    """Price adjustment status for stored candles."""
    UNADJUSTED = "unadjusted"
    ADJUSTED = "adjusted"
    RAW = "raw"


@dataclass
class Instrument:
    """Instrument model representing a tradable asset."""
    instrument_id: int = 0
    symbol: str = ""
    name: str = ""
    exchange: str = ""
    country: str = ""
    currency: str = ""
    asset_type: AssetType = AssetType.EQUITY
    provider: str = "unknown"
    timezone: str = "UTC"
    is_active: bool = True
    metadata: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        """Convert string asset_type to AssetType enum if needed."""
        if isinstance(self.asset_type, str):
            self.asset_type = AssetType(self.asset_type)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        d = asdict(self)
        d['asset_type'] = self.asset_type.value
        d['is_active'] = self.is_active
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Instrument':
        """Create from dictionary."""
        asset_type = AssetType(data.get('asset_type', 'equity'))
        return cls(
            instrument_id=data.get('instrument_id', 0),
            symbol=data.get('symbol', ''),
            name=data.get('name', ''),
            exchange=data.get('exchange', ''),
            country=data.get('country', ''),
            currency=data.get('currency', ''),
            asset_type=asset_type,
            provider=data.get('provider', ''),
            timezone=data.get('timezone', 'UTC'),
            is_active=data.get('is_active', True),
            metadata=data.get('metadata')
        )


@dataclass
class Candle:
    """Historical candle/OHLCV record."""
    instrument_id: int
    trading_date: date
    open: float
    high: float
    low: float
    close: float
    volume: int
    adjusted_close: Optional[float] = None
    price_adjustment: PriceAdjustmentStatus = PriceAdjustmentStatus.UNADJUSTED
    data_source: str = "unknown"
    retrieval_timestamp: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        d = {
            'instrument_id': self.instrument_id,
            'trading_date': self.trading_date.isoformat(),
            'open': self.open,
            'high': self.high,
            'low': self.low,
            'close': self.close,
            'volume': self.volume,
            'price_adjustment': self.price_adjustment.value,
            'data_source': self.data_source,
        }
        if self.adjusted_close is not None:
            d['adjusted_close'] = self.adjusted_close
        if self.retrieval_timestamp:
            d['retrieval_timestamp'] = self.retrieval_timestamp.isoformat()
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Candle':
        """Create from dictionary."""
        from datetime import datetime
        trading_date = date.fromisoformat(data.get('trading_date', str(date.today())))
        retrieval_ts = None
        if 'retrieval_timestamp' in data and data['retrieval_timestamp']:
            retrieval_ts = datetime.fromisoformat(data['retrieval_timestamp'])
        return cls(
            instrument_id=data.get('instrument_id', 0),
            trading_date=trading_date,
            open=float(data.get('open', 0)),
            high=float(data.get('high', 0)),
            low=float(data.get('low', 0)),
            close=float(data.get('close', 0)),
            volume=int(data.get('volume', 0)),
            adjusted_close=data.get('adjusted_close'),
            price_adjustment=PriceAdjustmentStatus(data.get('price_adjustment', 'unadjusted')),
            data_source=data.get('data_source', 'unknown'),
            retrieval_timestamp=retrieval_ts
        )