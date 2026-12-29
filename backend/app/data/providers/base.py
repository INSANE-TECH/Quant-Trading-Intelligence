# Quant Trading Intelligence - Data Provider Base

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
from datetime import date, datetime
import pandas as pd


class DataProvider(ABC):
    """Abstract base class for market data providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the provider name."""
        pass

    @abstractmethod
    def fetch_historical(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        exchange: str = "",
    ) -> Optional[pd.DataFrame]:
        """Fetch historical OHLCV data for a symbol.

        Args:
            symbol: Trading symbol
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            exchange: Exchange identifier

        Returns:
            DataFrame with columns: date, open, high, low, close, volume
            or None if data cannot be fetched
        """
        pass

    @abstractmethod
    def get_supported_exchanges(self) -> List[str]:
        """Return list of exchanges supported by this provider."""
        pass

    @abstractmethod
    def normalize_ticker(self, symbol: str, exchange: str) -> str:
        """Normalize a ticker symbol for the provider.

        Args:
            symbol: Raw ticker symbol
            exchange: Exchange identifier

        Returns:
            Provider-normalized ticker symbol
        """
        pass

    def health_check(self) -> Dict[str, Any]:
        """Perform a health check on the provider.

        Returns:
            Dictionary with health status information
        """
        return {
            'name': self.name,
            'status': 'unknown',
            'message': 'Health check not implemented'
        }