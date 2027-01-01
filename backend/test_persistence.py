"""Demonstrate feature persistence workflow"""
import sys, os
sys.path.insert(0, '.')
from datetime import date, timedelta
from app.features.calculator import FeatureCalculator
from app.database.connection import DatabaseConnection
from app.instruments.registry import InstrumentRegistry
from app.features.storage import FeatureStorage

def main():
    # Set up database - clean start
    db_path = "test_feature_persistence.db"
    if os.path.exists(db_path):
        os.remove(db_path)

    dc = DatabaseConnection(db_path)
    conn = dc.connect()

    # Create tables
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
            FOREIGN KEY (instrument_id) REFERENCES instruments(instrument_id) ON DELETE CASCADE
        )
    """)

    conn.commit()

    # Create instrument
    reg = InstrumentRegistry(dc)
    instrument_id = reg.get_or_create(
        symbol='AAPL',
        exchange='NASDAQ',
        provider='yahoo',
        defaults={'country': 'US', 'currency': 'USD', 'asset_type': 'equity', 'timezone': 'UTC'}
    )
    print(f"Created instrument ID: {instrument_id}")

    # Insert 60 candles
    prices = [150.0 + i * 0.1 for i in range(60)]
    for i in range(60):
        conn.execute(
            "INSERT INTO candles (instrument_id, trading_date, open, high, low, close, volume, adjusted_close, price_adjustment, data_source, retrieval_timestamp) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (instrument_id, date(2023, 1, 1) + timedelta(i),
             prices[i] * 0.995, prices[i] * 1.005, prices[i] * 0.990, prices[i],
             1000000 + i * 1000, prices[i], 'unadjusted', 'unknown', None)
        )
    conn.commit()

    # Verify candles inserted
    candle_count = conn.execute(
        "SELECT COUNT(*) FROM candles WHERE instrument_id = ?", (instrument_id,)
    ).fetchone()[0]
    print(f"Candles inserted: {candle_count}")

    # Calculate features
    calc = FeatureCalculator()
    ohlcv_data = []
    for i in range(60):
        ohlcv_data.append({
            'trading_date': date(2023, 1, 1) + timedelta(i),
            'open': prices[i] * 0.995,
            'high': prices[i] * 1.005,
            'low': prices[i] * 0.990,
            'close': prices[i],
            'volume': 1000000 + i * 1000
        })

    result = calc.calculate_features_for_instrument(
        instrument_id=instrument_id,
        symbol='AAPL',
        exchange='NASDAQ',
        candles=ohlcv_data
    )

    print(f"\nFeatureSet result:")
    print(f"  Instrument ID: {result.instrument_id}")
    print(f"  Symbol: {result.symbol}")
    print(f"  Trading Date: {result.trading_date}")
    print(f"  Number of features: {len(result.features)}")

    # Save features to database
    storage = FeatureStorage(db_path)
    storage.save_features(result)
    print(f"\nFeatures saved to database")

    # Retrieve features
    retrieved = storage.get_features(instrument_id)
    print(f"\nRetrieved features:")
    print(f"  Instrument ID: {retrieved.instrument_id}")
    print(f"  Symbol: {retrieved.symbol}")
    print(f"  Number of features: {len(retrieved.features)}")

    # Compare values
    original_keys = list(result.features.keys())
    retrieved_keys = list(retrieved.features.keys())
    print(f"\nOriginal keys match: {original_keys == retrieved_keys}")

    match_count = 0
    for key in original_keys[:5]:
        orig_val = result.features[key]
        retr_val = retrieved.features[key]
        if isinstance(orig_val, (int, float)) and isinstance(retr_val, (int, float)):
            match = abs(orig_val - retr_val) < 0.001
        else:
            match = str(orig_val) == str(retr_val)
        if match:
            match_count += 1
        print(f"  {key}: original={orig_val:.4f}, retrieved={retr_val:.4f}, match={match}")

    print(f"\nFirst 5 features matched: {match_count}/5")

    # Test idempotent save (second save should not create duplicates)
    storage.save_features(result)
    candle_count_after = conn.execute(
        "SELECT COUNT(*) FROM candles WHERE instrument_id = ?", (instrument_id,)
    ).fetchone()[0]
    print(f"\nCandle count after second save (should be unchanged): {candle_count_after}")

    # Verify another instrument is unaffected
    reg2 = InstrumentRegistry(dc)
    instrument_id2 = reg2.get_or_create(
        symbol='GOOGL',
        exchange='NASDAQ',
        provider='yahoo',
        defaults={'country': 'US', 'currency': 'USD', 'asset_type': 'equity', 'timezone': 'UTC'}
    )

    # Insert candles for second instrument
    prices2 = [2800.0 + i * 0.5 for i in range(60)]
    for i in range(60):
        conn.execute(
            "INSERT INTO candles (instrument_id, trading_date, open, high, low, close, volume, adjusted_close, price_adjustment, data_source, retrieval_timestamp) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (instrument_id2, date(2023, 1, 1) + timedelta(i),
             prices2[i] * 0.998, prices2[i] * 1.002, prices2[i] * 0.995, prices2[i],
             2000000 + i * 500, prices2[i], 'unadjusted', 'unknown', None)
        )
    conn.commit()

    candle_count2 = conn.execute(
        "SELECT COUNT(*) FROM candles WHERE instrument_id = ?", (instrument_id2,)
    ).fetchone()[0]
    print(f"\nSecond instrument candles: {candle_count2}")

    ohlcv_data2 = []
    for i in range(60):
        ohlcv_data2.append({
            'trading_date': date(2023, 1, 1) + timedelta(i),
            'open': prices2[i] * 0.998,
            'high': prices2[i] * 1.002,
            'low': prices2[i] * 0.995,
            'close': prices2[i],
            'volume': 2000000 + i * 500
        })

    result2 = calc.calculate_features_for_instrument(
        instrument_id=instrument_id2,
        symbol='GOOGL',
        exchange='NASDAQ',
        candles=ohlcv_data2
    )

    storage2 = FeatureStorage(db_path)
    storage2.save_features(result2)

    # Verify instrument2 features are separate
    retrieved2 = storage2.get_features(instrument_id2)
    print(f"\nSecond instrument features: {len(retrieved2.features)} features")

    # Check no cross-contamination
    original_instrument_keys = set(result.features.keys())
    retrieved_instrument_keys = set(retrieved.features.keys())
    retrieved2_keys = set(retrieved2.features.keys())
    print(f"\nInstrument 1 keys overlap with Instrument 2: {bool(original_instrument_keys & retrieved2_keys)}")
    print(f"Instrument 2 keys overlap with Instrument 1: {bool(retrieved2_keys & original_instrument_keys)}")

    # Cleanup
    conn.close()
    storage.close()
    storage2.close()
    # Close all connections before removing file
    import time
    time.sleep(0.5)
    if os.path.exists(db_path):
        os.remove(db_path)
    print("\nFeature persistence workflow complete!")

if __name__ == "__main__":
    main()