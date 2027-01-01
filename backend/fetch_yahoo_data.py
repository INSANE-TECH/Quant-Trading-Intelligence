#!/usr/bin/env python3
"""Fetch genuine Yahoo Finance data for AAPL, MSFT, GOOGL and store through the pipeline."""

import sqlite3
import importlib.util
import pandas as pd
from datetime import datetime, date

# Load config via importlib (avoids package import issues)
spec = importlib.util.spec_from_file_location('config', r'C:\Projects\Quant-Trading-Intelligence\backend\app\config.py')
config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config)

DATABASE_PATH = config.DATABASE_PATH

# Import yfinance
import yfinance as yf

def create_tables_if_needed():
    """Create database tables if they don't exist."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS instruments (
            instrument_id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            name TEXT,
            exchange TEXT NOT NULL,
            country TEXT NOT NULL,
            currency TEXT NOT NULL,
            asset_type TEXT NOT NULL DEFAULT 'equity',
            provider TEXT NOT NULL DEFAULT 'unknown',
            timezone TEXT NOT NULL DEFAULT 'UTC',
            is_active INTEGER NOT NULL DEFAULT 1,
            metadata TEXT,
            UNIQUE(symbol, exchange, provider)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS candles (
            candle_id INTEGER PRIMARY KEY AUTOINCREMENT,
            instrument_id INTEGER NOT NULL,
            trading_date DATE NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            volume INTEGER NOT NULL,
            adjusted_close REAL,
            price_adjustment TEXT NOT NULL DEFAULT 'unadjusted',
            data_source TEXT NOT NULL DEFAULT 'unknown',
            retrieval_timestamp DATETIME,
            UNIQUE(instrument_id, trading_date),
            FOREIGN KEY (instrument_id) REFERENCES instruments(instrument_id)
                ON DELETE CASCADE
        )
    """)
    conn.commit()
    conn.close()

def upsert_instrument(symbol, name, exchange, country):
    """Upsert an instrument and return its ID."""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.execute(
        "SELECT instrument_id FROM instruments WHERE symbol = ? AND exchange = ?",
        (symbol, exchange)
    ).fetchone()

    if cursor:
        instrument_id = cursor[0]
        conn.execute("""
            UPDATE instruments SET name = ?, country = ?, currency = ?, exchange = ?
            WHERE instrument_id = ?
        """, (name, country, 'USD', exchange, instrument_id))
    else:
        cursor = conn.execute("""
            INSERT INTO instruments (symbol, name, exchange, country, currency, asset_type, provider)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (symbol, name, exchange, country, 'USD', 'equity', 'yahoo'))
        instrument_id = cursor.lastrowid

    conn.commit()
    conn.close()
    return instrument_id

def fetch_and_store_yf(symbol, instrument_id, start_date, end_date):
    """Fetch data from Yahoo Finance and store in database."""
    # Fetch from Yahoo Finance
    ticker = yf.Ticker(symbol)
    hist = ticker.history(start=start_date, end=end_date, auto_adjust=False)

    if hist is None or hist.empty:
        print(f"  ERROR: No data returned for {symbol}")
        return None

    # Debug: show structure
    print(f"  DataFrame shape: {hist.shape}")
    print(f"  DataFrame index name: {hist.index.name}")
    print(f"  DataFrame columns: {hist.columns.tolist()}")

    # Reset index to get date as column (Date is the default index name for yfinance)
    hist = hist.reset_index()

    # Handle potential duplicate column names from reset_index
    # yfinance returns 'Date' as index name, reset_index creates 'Date' column
    # We need to drop any duplicate columns
    hist = hist.loc[:, ~hist.columns.duplicated()]

    # Handle different date column names
    date_col = None
    for col_name in ['Date', 'Datetime', 'date', 'date_time']:
        if col_name in hist.columns:
            date_col = col_name
            break

    if date_col is None:
        print(f"  ERROR: No date column found!")
        return None

    # Convert date column
    hist['date'] = pd.to_datetime(hist[date_col]).dt.date

    # Keep only needed columns
    hist = hist[['date', 'Open', 'High', 'Low', 'Close', 'Volume']].copy()

    # Rename columns
    hist.columns = ['date', 'open', 'high', 'low', 'close', 'volume']

    # Fill NaN values
    hist = hist.fillna(0)

    # Sort by date
    hist = hist.sort_values('date').reset_index(drop=True)

    print(f"  Fetched {len(hist)} records from {symbol}")
    print(f"  Date range: {hist['date'].min()} to {hist['date'].max()}")
    print(f"  Missing values: {hist.isnull().sum().sum()}")

    # Store in database
    conn = sqlite3.connect(DATABASE_PATH)
    stored_count = 0
    now = datetime.utcnow()

    for _, row in hist.iterrows():
        try:
            conn.execute("""
                INSERT INTO candles (instrument_id, trading_date, open, high, low, close, volume,
                                   price_adjustment, data_source, retrieval_timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(instrument_id, trading_date) DO UPDATE SET
                    open=excluded.open,
                    high=excluded.high,
                    low=excluded.low,
                    close=excluded.close,
                    volume=excluded.volume,
                    price_adjustment=excluded.price_adjustment,
                    data_source=excluded.data_source,
                    retrieval_timestamp=excluded.retrieval_timestamp
            """, (
                instrument_id,
                row['date'].isoformat() if isinstance(row['date'], date) else row['date'],
                float(row['open']),
                float(row['high']),
                float(row['low']),
                float(row['close']),
                int(row['volume']),
                'unadjusted',
                'yahoo',
                now.isoformat()
            ))
            stored_count += 1
        except Exception as e:
            print(f"  Error storing record: {e}")

    conn.commit()
    conn.close()
    print(f"  Stored {stored_count} candles")

    return hist

def verify_storage():
    """Verify the stored data."""
    conn = sqlite3.connect(DATABASE_PATH)

    # Get all instruments with yahoo provider
    instruments = conn.execute(
        "SELECT instrument_id, symbol FROM instruments WHERE provider = 'yahoo'"
    ).fetchall()

    print("\n" + "="*60)
    print("VERIFICATION")
    print("="*60)

    for inst_id, symbol in instruments:
        count = conn.execute(
            "SELECT COUNT(*) FROM candles WHERE instrument_id = ?",
            (inst_id,)
        ).fetchone()[0]

        latest = conn.execute(
            "SELECT MAX(trading_date) FROM candles WHERE instrument_id = ?",
            (inst_id,)
        ).fetchone()

        earliest = conn.execute(
            "SELECT MIN(trading_date) FROM candles WHERE instrument_id = ?",
            (inst_id,)
        ).fetchone()

        # Check for nulls
        nulls = conn.execute(
            "SELECT SUM(CASE WHEN open IS NULL OR high IS NULL OR low IS NULL OR close IS NULL OR volume IS NULL THEN 1 ELSE 0 END) FROM candles WHERE instrument_id = ?",
            (inst_id,)
        ).fetchone()[0]

        latest_date = latest[0] if latest and latest[0] else 'N/A'
        earliest_date = earliest[0] if earliest and earliest[0] else 'N/A'

        print(f"  {symbol}: {count} candles, range: {earliest_date} to {latest_date}, nulls: {nulls}")

    conn.close()

def main():
    # Create tables if needed
    create_tables_if_needed()

    # Test instruments
    symbols = [
        ('AAPL', 'Apple Inc.', 'NASDAQ', 'US'),
        ('MSFT', 'Microsoft Corporation', 'NASDAQ', 'US'),
        ('GOOGL', 'Alphabet Inc. Class A', 'NASDAQ', 'US'),
    ]

    # Date range: 2024-12-30 to 2026-12-29 (500 trading days)
    start_date = '2024-12-30'
    end_date = '2026-12-29'

    print("="*60)
    print("FETCHING YAHOO FINANCE DATA")
    print("="*60)
    print(f"Date range: {start_date} to {end_date}")

    for symbol, name, exchange, country in symbols:
        print(f"\n{'='*60}")
        print(f"Processing: {symbol} ({name})")
        print(f"{'='*60}")

        instrument_id = upsert_instrument(symbol, name, exchange, country)
        print(f"  Instrument ID: {instrument_id}")

        hist = fetch_and_store_yf(symbol, instrument_id, start_date, end_date)

    verify_storage()
    print("\nDone!")

if __name__ == '__main__':
    main()