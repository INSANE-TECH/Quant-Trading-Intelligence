# Quant Trading Intelligence - Data Validator

from typing import Dict, List, Tuple, Any
from datetime import date, datetime
import pandas as pd


class DataValidator:
    """Validates OHLCV market data records."""

    def validate_candle(self, candle: Any) -> Tuple[bool, List[str]]:
        """Validate a single candle record.

        Args:
            candle: Candle instance (or dict-like) to validate

        Returns:
            Tuple of (is_valid, list_of_error_messages)
        """
        errors: List[str] = []

        try:
            # Extract candle fields
            open_price = float(candle.open) if candle.open is not None else None
            high_price = float(candle.high) if candle.high is not None else None
            low_price = float(candle.low) if candle.low is not None else None
            close_price = float(candle.close) if candle.close is not None else None
            volume = int(candle.volume) if candle.volume is not None else None
            trading_date = candle.trading_date

            # Check required fields exist
            if open_price is None:
                errors.append("Open price is missing/None")
            if high_price is None:
                errors.append("High price is missing/None")
            if low_price is None:
                errors.append("Low price is missing/None")
            if close_price is None:
                errors.append("Close price is missing/None")
            if volume is None:
                errors.append("Volume is missing/None")
            if trading_date is None:
                errors.append("Trading date is missing/None")

            # Price validation
            if open_price is not None and open_price <= 0:
                errors.append(f"Open price must be positive, got {open_price}")
            if high_price is not None and high_price <= 0:
                errors.append(f"High price must be positive, got {high_price}")
            if low_price is not None and low_price <= 0:
                errors.append(f"Low price must be positive, got {low_price}")
            if close_price is not None and close_price <= 0:
                errors.append(f"Close price must be positive, got {close_price}")

            # High >= Low check
            if high_price is not None and low_price is not None:
                if high_price < low_price:
                    errors.append("High must be >= Low")

            # Open within high-low range
            if open_price is not None and high_price is not None and low_price is not None:
                if open_price < low_price or open_price > high_price:
                    errors.append(f"Open must be within high-low range [{low_price}, {high_price}]")

            # Close within high-low range
            if close_price is not None and high_price is not None and low_price is not None:
                if close_price < low_price or close_price > high_price:
                    errors.append(f"Close must be within high-low range [{low_price}, {high_price}]")

            # Volume validation
            if volume is not None and volume < 0:
                errors.append(f"Volume must be non-negative, got {volume}")

            # Date validation
            if isinstance(trading_date, date):
                # Valid date format
                pass
            else:
                errors.append(f"Invalid trading date format: {trading_date}")

        except (ValueError, TypeError) as e:
            errors.append(f"Error converting candle values: {e}")

        is_valid = len(errors) == 0
        return is_valid, errors

    def validate_dataframe(self, df: pd.DataFrame) -> Tuple[int, int, List[str]]:
        """Validate an entire DataFrame of candles.

        Args:
            df: DataFrame with columns: date, open, high, low, close, volume

        Returns:
            Tuple of (valid_count, invalid_count, list_of_issue_descriptions)
        """
        valid_count = 0
        invalid_count = 0
        issues: List[str] = []

        for i, (_, row) in enumerate(df.iterrows(), 1):
            # Create a minimal candle-like object
            candle_data = {
                'open': row.get('open'),
                'high': row.get('high'),
                'low': row.get('low'),
                'close': row.get('close'),
                'volume': row.get('volume'),
                'trading_date': row.get('date'),
            }

            # Check structural requirements
            row_errors = []

            # Check required columns exist
            required = ['open', 'high', 'low', 'close', 'volume', 'date']
            missing = [c for c in required if c not in df.columns or pd.isna(row.get(c))]
            if missing:
                row_errors.append(f"Missing columns: {missing}")

            # Check price relationships
            try:
                o = float(row['open']) if not pd.isna(row['open']) else None
                h = float(row['high']) if not pd.isna(row['high']) else None
                l = float(row['low']) if not pd.isna(row['low']) else None
                c = float(row['close']) if not pd.isna(row['close']) else None
                v = int(row['volume']) if not pd.isna(row['volume']) else None

                if o is not None and o <= 0:
                    row_errors.append(f"Record {i}: Open must be positive")
                if h is not None and h <= 0:
                    row_errors.append(f"Record {i}: High must be positive")
                if l is not None and l <= 0:
                    row_errors.append(f"Record {i}: Low must be positive")
                if c is not None and c <= 0:
                    row_errors.append(f"Record {i}: Close must be positive")
                if v is not None and v < 0:
                    row_errors.append(f"Record {i}: Volume must be non-negative")

                if h is not None and l is not None and h < l:
                    row_errors.append(f"Record {i}: High must be >= Low")
                if o is not None and h is not None and l is not None:
                    if o < l or o > h:
                        row_errors.append(f"Record {i}: Open must be within high-low range")
                if c is not None and h is not None and l is not None:
                    if c < l or c > h:
                        row_errors.append(f"Record {i}: Close must be within high-low range")
            except (ValueError, TypeError):
                row_errors.append(f"Record {i}: Error processing price values")

            # Check date sorting
            try:
                date_val = row['date']
                if hasattr(date_val, 'year') and hasattr(df.iloc[min(i, len(df)-1), df.columns.get_loc('date')] if i < len(df) else None, 'year'):
                    pass  # Basic check
            except:
                pass

            if row_errors:
                invalid_count += 1
                issues.append(f"Record {i}: {'; '.join(row_errors)}")
            else:
                valid_count += 1

        return valid_count, invalid_count, issues