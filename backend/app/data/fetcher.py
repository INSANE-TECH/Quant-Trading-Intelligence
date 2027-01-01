# Quant Trading Intelligence - Data Fetcher

from typing import Dict, List, Optional, Any, Tuple
from datetime import date, datetime

import pandas as pd

from app.data.providers.base import DataProvider
from app.data.validator import DataValidator
from app.database.models import Candle, Instrument, PriceAdjustmentStatus


class DataFetcher:
    """Coordinates historical data fetching, validation, and storage."""

    def __init__(
        self,
        provider: DataProvider,
        storage: 'DataStorage',
        validator: DataValidator,
        retry_count: int = 3,
        timeout: int = 30,
    ):
        """Initialize the data fetcher.

        Args:
            provider: Data provider instance
            storage: Data storage instance
            validator: Data validator instance
            retry_count: Number of retry attempts on failure
            timeout: Request timeout in seconds
        """
        self.provider = provider
        self.storage = storage
        self.validator = validator
        self.retry_count = retry_count
        self.timeout = timeout

    def _get_symbol(self, instrument_id: int) -> Optional[str]:
        """Get the symbol for an instrument ID."""
        instrument = self.storage.get_instrument(instrument_id)
        if instrument:
            return instrument.get('symbol')
        return None

    def fetch_and_store(
        self,
        instrument_id: int,
        start_date: str,
        end_date: str,
    ) -> Dict[str, Any]:
        """Fetch historical data and store it in the database.

        Args:
            instrument_id: Internal instrument ID
            start_date: Start date YYYY-MM-DD
            end_date: End date YYYY-MM-DD

        Returns:
            Dictionary with success/failure status and details
        """
        result: Dict[str, Any] = {
            'success': False,
            'records_downloaded': 0,
            'date_range': 'unknown',
            'provider': self.provider.name,
            'error': None,
            'instrument_id': instrument_id,
        }

        try:
            # Step 1: Fetch data from provider
            raw_data = self._fetch_with_retry(
                instrument_id=instrument_id,
                start_date=start_date,
                end_date=end_date,
            )

            if raw_data is None or raw_data.empty:
                result['error'] = 'No data returned from provider'
                return result

            result['date_range'] = f"{raw_data['date'].min()} to {raw_data['date'].max()}"

            # Step 2: Normalize and validate each record
            stored_count = 0

            for _, row in raw_data.iterrows():
                try:
                    # Normalize the record into our internal candle schema
                    candle = self._normalize_candle(
                        instrument_id=instrument_id,
                        row=row,
                    )

                    # Validate the candle
                    is_valid, validation_errors = self.validator.validate_candle(candle)

                    if is_valid:
                        # Store the candle
                        self.storage.upsert_candle(candle)
                        stored_count += 1
                    else:
                        # Record is invalid - report but don't crash
                        pass  # Could log validation errors if needed

                except Exception as e:
                    # Individual record failure - continue with rest
                    pass  # Could log: f"Record error: {e}"

            result['records_downloaded'] = stored_count
            result['success'] = stored_count > 0

        except Exception as e:
            result['error'] = f'Fetch and store failed: {e}'
            result['records_downloaded'] = 0

        return result

    def _fetch_with_retry(
        self,
        instrument_id: int,
        start_date: str,
        end_date: str,
    ) -> Optional[pd.DataFrame]:
        """Fetch data from provider with retry logic.

        Args:
            instrument_id: Internal instrument ID
            start_date: Start date YYYY-MM-DD
            end_date: End date YYYY-MM-DD

        Returns:
            DataFrame with raw provider data or None
        """
        symbol = self._get_symbol(instrument_id)
        if not symbol:
            return None

        last_error = None

        for attempt in range(self.retry_count):
            try:
                raw_data = self.provider.fetch_historical(
                    symbol=symbol,
                    start_date=start_date,
                    end_date=end_date,
                )

                if raw_data is not None and not raw_data.empty:
                    return raw_data

                last_error = f"Attempt {attempt + 1}: No data returned"

            except Exception as e:
                last_error = f"Attempt {attempt + 1}: {e}"
                continue

        return None

    def _normalize_candle(
        self,
        instrument_id: int,
        row: pd.Series,
    ) -> Candle:
        """Normalize a provider row into our internal Candle schema.

        Args:
            instrument_id: Internal instrument ID
            row: DataFrame row from provider

        Returns:
            Candle instance in internal schema
        """
        # Extract fields from the normalized row
        trading_date = row.get('date', date.today())
        if isinstance(trading_date, str):
            trading_date = datetime.strptime(trading_date, '%Y-%m-%d').date()
        elif hasattr(trading_date, 'date'):
            trading_date = trading_date.date()

        open_price = float(row.get('open', 0) or 0)
        high_price = float(row.get('high', 0) or 0)
        low_price = float(row.get('low', 0) or 0)
        close_price = float(row.get('close', 0) or 0)
        volume = int(row.get('volume', 0) or 0)

        # Determine price adjustment status
        # yfinance with auto_adjust=False gives raw prices;
        # we track whether adjustments (splits/dividends) are needed
        price_adjustment = PriceAdjustmentStatus.UNADJUSTED

        # Check if adjusted close is available
        adjusted_close = None
        if 'adj_close' in row.index or hasattr(row, 'get') and row.get('adj_close') is not None:
            adjusted_close = float(row.get('adj_close', 0) or 0)
            price_adjustment = PriceAdjustmentStatus.ADJUSTED

        return Candle(
            instrument_id=instrument_id,
            trading_date=trading_date,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume,
            adjusted_close=adjusted_close,
            price_adjustment=price_adjustment,
            data_source=self.provider.name,
            retrieval_timestamp=datetime.utcnow(),
        )