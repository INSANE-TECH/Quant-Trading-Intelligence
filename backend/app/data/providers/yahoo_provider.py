# Quant Trading Intelligence - Yahoo Finance Provider

import yfinance as yf
import pandas as pd
from typing import Dict, List, Optional, Any
from datetime import date, datetime

from app.data.providers.base import DataProvider


class YahooFinanceProvider(DataProvider):
    """Yahoo Finance data provider via yfinance.

    Note: Yahoo Finance access is unofficial and subject to yfinance's
    access characteristics, rate limits, and terms of use.

    This provider is isolated behind the DataProvider interface so
    alternative providers can be substituted in the future.
    """

    @property
    def name(self) -> str:
        return "yahoo"

    def fetch_historical(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        exchange: str = "",
    ) -> Optional[pd.DataFrame]:
        """Fetch historical OHLCV data for a symbol using yfinance.

        Args:
            symbol: Trading symbol (may include exchange suffix like .NS, .L, etc.)
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            exchange: Exchange identifier (informational, not used for yfinance lookup)

        Returns:
            DataFrame with columns: Open, High, Low, Close, Volume,
            and optionally Dividends, Stock Splits
            or None if data cannot be fetched
        """
        try:
            # Handle empty/invalid symbol
            if not symbol or not symbol.strip():
                return None

            # Create Ticker object
            ticker = yf.Ticker(symbol.strip())

            # Fetch historical data
            hist = ticker.history(
                start=start_date,
                end=end_date,
                auto_adjust=False,  # We handle adjustment ourselves
                timeout=REQUEST_TIMEOUT if 'REQUEST_TIMEOUT' in dir() else 30,
            )

            # Check if we got data
            if hist is None or hist.empty:
                return None

            # yfinance returns data with DatetimeIndex
            # Reset index to get date as a column
            hist = hist.reset_index()

            # Rename columns to match our internal schema
            # yfinance uses: Date, Open, High, Low, Close, Volume, Dividends, Stock Splits
            column_mapping = {
                'Date': 'date',
                'Open': 'open',
                'High': 'high',
                'Low': 'low',
                'Close': 'close',
                'Volume': 'volume',
            }

            # Rename only columns that exist
            rename_dict = {}
            for old_col, new_col in column_mapping.items():
                if old_col in hist.columns:
                    rename_dict[old_col] = new_col
            hist = hist.rename(columns=rename_dict)

            # Ensure date column is properly formatted
            if 'date' in hist.columns:
                hist['date'] = pd.to_datetime(hist['date']).dt.date

            # Select only the columns we need, preserving any extras
            needed_cols = ['date', 'open', 'high', 'low', 'close', 'volume']
            available_cols = [c for c in needed_cols if c in hist.columns]
            hist = hist[available_cols]

            # Convert types
            hist['open'] = pd.to_numeric(hist['open'], errors='coerce')
            hist['high'] = pd.to_numeric(hist['high'], errors='coerce')
            hist['low'] = pd.to_numeric(hist['low'], errors='coerce')
            hist['close'] = pd.to_numeric(hist['close'], errors='coerce')
            hist['volume'] = pd.to_numeric(hist['volume'], errors='coerce').astype('Int64')

            # Sort by date ascending
            if 'date' in hist.columns:
                hist = hist.sort_values('date').reset_index(drop=True)

            # Replace None/NaN with proper handling
            hist = hist.fillna({
                'open': 0, 'high': 0, 'low': 0, 'close': 0, 'volume': 0
            })

            return hist if not hist.empty else None

        except Exception as e:
            # Log the error but don't crash
            print(f"  Yahoo Finance fetch error for {symbol}: {e}")
            return None

    def get_supported_exchanges(self) -> List[str]:
        """Yahoo Finance supports many exchanges globally."""
        return [
            "NYSE", "NASDAQ", "NSE", "BSE",  # US + India
            "LSE", "XETRA", "Euronext", "SIX",  # Europe
            "TSE", "HKEX", "SSE", "SZSE",  # Asia
            "ASX", "SGX", "KRX",  # Other Asia
            "TSX",  # Canada
            "JSE",  # South Africa
            "SAUDI",  # Saudi Arabia
        ]

    def normalize_ticker(self, symbol: str, exchange: str) -> str:
        """Normalize a ticker symbol for Yahoo Finance.

        Yahoo Finance uses specific suffixes for different exchanges:
        - .NS for National Stock Exchange India
        - .BO for Bombay Stock Exchange India
        - .L for London Stock Exchange
        - .PA for Paris (Euronext)
        - .DE for Germany (XETRA)
        - .Z for SIX Swiss Exchange
        - .T for Tokyo Stock Exchange
        - .K for KRX
        - .S for SSE
        - .Z for Shenzhen
        - .AX for ASX
        - .SI for SGX

        For US exchanges, the symbol is typically used as-is.
        """
        symbol = symbol.strip()
        exchange = exchange.strip().upper() if exchange else ""

        # If already has a suffix, return as-is
        suffixes = ['.NS', '.BO', '.L', '.PA', '.DE', '.Z', '.T', '.K', '.S', '.AX', '.SI']
        for suffix in suffixes:
            if symbol.endswith(suffix):
                return symbol

        # Add exchange-appropriate suffix
        if exchange.upper() in ['NSE', 'N']:
            # Check if it looks like an Indian stock already
            if not any(symbol.endswith(s) for s in suffixes):
                symbol = symbol + '.NS'
        elif exchange.upper() in ['BSE', 'B']:
            if not any(symbol.endswith(s) for s in suffixes):
                symbol = symbol + '.BO'
        elif exchange.upper() in ['LSE',]:
            if not any(symbol.endswith(s) for s in suffixes):
                # London typically uses the symbol as-is or with .L
                if not symbol.endswith('.L'):
                    symbol = symbol + '.L'
        elif exchange.upper() in ['XETRA', 'GER', 'DE']:
            if not any(symbol.endswith(s) for s in suffixes):
                if not symbol.endswith('.DE'):
                    symbol = symbol + '.DE'
        elif exchange.upper() in ['TSX', 'TSX']:
            if not any(symbol.endswith(s) for s in suffixes):
                if not symbol.endswith('.TO'):
                    symbol = symbol + '.TO'
        elif exchange.upper() in ['ASX', 'AU']:
            if not any(symbol.endswith(s) for s in suffixes):
                if not symbol.endswith('.AX'):
                    symbol = symbol + '.AX'
        elif exchange.upper() in ['SGX', 'SG']:
            if not any(symbol.endswith(s) for s in suffixes):
                if not symbol.endswith('.SI'):
                    symbol = symbol + '.SI'
        elif exchange.upper() in ['JSE',]:
            if not any(symbol.endswith(s) for s in suffixes):
                if not symbol.endswith('.J'):
                    symbol = symbol + '.J'
        # For US exchanges (NASDAQ, NYSE), use symbol as-is
        # For other exchanges, return as-is and let yfinance handle it

        return symbol

    def health_check(self) -> Dict[str, Any]:
        """Perform a health check on Yahoo Finance provider."""
        try:
            # Quick test - try to fetch a small data point
            ticker = yf.Ticker("AAPL")
            hist = ticker.history(period="1d", start="2020-01-01", end="2020-01-02")

            if hist is not None and not hist.empty:
                return {
                    'name': self.name,
                    'status': 'healthy',
                    'message': 'Yahoo Finance accessible',
                    'test_symbol': 'AAPL',
                    'records_fetched': len(hist)
                }
            else:
                return {
                    'name': self.name,
                    'status': 'degraded',
                    'message': 'Yahoo Finance returned no data for test'
                }
        except Exception as e:
            return {
                'name': self.name,
                'status': 'unhealthy',
                'message': f'Yahoo Finance error: {e}'
            }