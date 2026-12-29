# Quant Trading Intelligence - Main Entry Point

import sys
import argparse
from datetime import datetime, date

from app.config import DATABASE_PATH, LOG_DIR, DEFAULT_PROVIDER, REQUEST_TIMEOUT, RETRY_COUNT
from app.database.connection import DatabaseConnection
from app.data.providers.base import DataProvider
from app.data.providers.yahoo_provider import YahooFinanceProvider
from app.data.fetcher import DataFetcher
from app.data.validator import DataValidator
from app.data.storage import DataStorage
from app.instruments.registry import InstrumentRegistry


def cmd_download(args):
    """Download historical data for specified instruments."""
    provider_name = getattr(args, 'provider', DEFAULT_PROVIDER)

    # Parse symbols
    symbols = args.symbol
    if isinstance(symbols, str):
        symbols = [s.strip() for s in symbols.split(',') if s.strip()]

    # Parse date range
    start_date = args.start if args.start else DEFAULT_START_DATE
    end_date = args.end if args.end else DEFAULT_END_DATE

    # Initialize components
    provider = YahooFinanceProvider()
    db = DatabaseConnection(str(DATABASE_PATH))
    registry = InstrumentRegistry(db)
    storage = DataStorage(db)
    validator = DataValidator()
    fetcher = DataFetcher(provider, storage, validator)

    print(f"Downloading historical data from {provider_name}")
    print(f"Symbols: {symbols}")
    print(f"Date range: {start_date} to {end_date}")
    print()

    try:
        if args.single:
            # Download single symbol
            symbol = symbols[0] if symbols else args.symbol
            exchange = args.exchange

            # Get or create instrument
            instrument_id = registry.get_or_create(
                symbol=symbol,
                exchange=exchange,
                provider=provider_name,
                defaults={
                    'country': 'unknown',
                    'currency': 'unknown',
                    'asset_type': 'equity',
                    'timezone': 'unknown'
                }
            )

            # Fetch and store data
            result = fetcher.fetch_and_store(
                instrument_id=instrument_id,
                start_date=start_date,
                end_date=end_date
            )

            print_result(result, f"Single symbol: {symbol}")

        else:
            # Download multiple symbols
            for symbol in symbols:
                exchange = getattr(args, 'exchange', None)
                if exchange and isinstance(exchange, list):
                    exchange = exchange[symbols.index(symbol)] if symbol in exchange else None

                instrument_id = registry.get_or_create(
                    symbol=symbol,
                    exchange=exchange or 'unknown',
                    provider=provider_name,
                    defaults={
                        'country': 'unknown',
                        'currency': 'unknown',
                        'asset_type': 'equity',
                        'timezone': 'unknown'
                    }
                )

                result = fetcher.fetch_and_store(
                    instrument_id=instrument_id,
                    start_date=start_date,
                    end_date=end_date
                )

                print_result(result, f"Symbol: {symbol}")

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    finally:
        db.close()


def cmd_update(args):
    """Update existing historical data."""
    symbols = args.symbol if isinstance(args.symbol, list) else [args.symbol] if args.symbol else []
    provider_name = getattr(args, 'provider', DEFAULT_PROVIDER)

    db = DatabaseConnection(str(DATABASE_PATH))
    registry = InstrumentRegistry(db)
    storage = DataStorage(db)
    provider = YahooFinanceProvider()
    validator = DataValidator()
    fetcher = DataFetcher(provider, storage, validator)

    print(f"Updating existing data from {provider_name}")
    print()

    try:
        for symbol in symbols:
            # Find instrument
            instrument = registry.find_by_symbol(symbol=symbol)
            if not instrument:
                print(f"Instrument not found: {symbol}")
                continue

            instrument_id = instrument['instrument_id']

            # Check latest stored date
            latest_date = storage.get_latest_date(instrument_id)
            print(f"  {symbol}: Latest stored date = {latest_date}")

            if latest_date:
                # Incremental update from tomorrow
                from datetime import timedelta
                next_date = (datetime.strptime(latest_date, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d')
            else:
                # Full re-download
                next_date = "2000-01-01"

            end_date = args.end if args.end else DEFAULT_END_DATE

            result = fetcher.fetch_and_store(
                instrument_id=instrument_id,
                start_date=next_date,
                end_date=end_date
            )

            print_result(result, f"Update: {symbol}")

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    finally:
        db.close()


def cmd_list_instruments(args):
    """List all instruments in the database."""
    db = DatabaseConnection(str(DATABASE_PATH))
    registry = InstrumentRegistry(db)

    print("Instruments in database:")
    print("=" * 80)

    instruments = registry.list_all()
    if not instruments:
        print("  (none)")
    else:
        for inst in instruments:
            parts = [
                f"ID: {inst['instrument_id']:>3}",
                f"Symbol: {inst['symbol']:<15}",
                f"Exchange: {inst['exchange']:<12}",
                f"Country: {inst.get('country', ''):<8}",
                f"Currency: {inst.get('currency', ''):<6}",
                f"Type: {inst.get('asset_type', ''):<8}",
                f"Provider: {inst.get('provider', ''):<10}",
            ]
            print(" | ".join(parts))

    db.close()


def cmd_latest(args):
    """Display latest stored candles."""
    symbol = args.symbol
    exchange = args.exchange
    limit = args.limit if args.limit else 10

    db = DatabaseConnection(str(DATABASE_PATH))
    storage = DataStorage(db)

    # Find instrument
    from app.instruments.registry import InstrumentRegistry
    registry = InstrumentRegistry(db)
    instrument = registry.find_by_symbol(symbol=symbol, exchange=exchange)

    if not instrument:
        print(f"Instrument not found: {symbol} on {exchange}")
        db.close()
        return

    instrument_id = instrument['instrument_id']
    candles = storage.get_latest(instrument_id, limit=limit)

    print(f"Latest {limit} candles for {symbol} ({exchange}):")
    print("=" * 80)

    if not candles:
        print("  No data found.")
    else:
        for i, candle in enumerate(candles, 1):
            print(f"  {i}. Date: {candle['trading_date']} | "
                  f"Open: {candle['open']:.2f} | High: {candle['high']:.2f} | "
                  f"Low: {candle['low']:.2f} | Close: {candle['close']:.2f} | "
                  f"Volume: {candle['volume']:,}")

    db.close()


def cmd_stats(args):
    """Display record counts and statistics."""
    db = DatabaseConnection(str(DATABASE_PATH))

    from app.data.storage import DataStorage
    from app.instruments.registry import InstrumentRegistry

    storage = DataStorage(db)
    registry = InstrumentRegistry(db)

    # Instrument counts
    instruments = registry.list_all()
    print(f"Total instruments: {len(instruments)}")
    print()

    # Candle counts per instrument
    for inst in instruments[:10]:  # Show first 10
        instrument_id = inst['instrument_id']
        count = storage.get_count(instrument_id)
        latest = storage.get_latest_date(instrument_id)
        print(f"  {inst['symbol']:>10} ({inst['exchange']}): {count} records, latest: {latest}")

    if len(instruments) > 10:
        print(f"  ... and {len(instruments) - 10} more instruments")

    # Total count
    total = storage.total_count()
    print(f"\nTotal candle records: {total}")

    db.close()


def cmd_validate(args):
    """Validate stored data for a symbol."""
    symbol = args.symbol
    exchange = args.exchange

    db = DatabaseConnection(str(DATABASE_PATH))
    from app.instruments.registry import InstrumentRegistry
    from app.data.validator import DataValidator
    from app.data.storage import DataStorage

    registry = InstrumentRegistry(db)
    instrument = registry.find_by_symbol(symbol=symbol, exchange=exchange)

    if not instrument:
        print(f"Instrument not found: {symbol} on {exchange}")
        db.close()
        return

    instrument_id = instrument['instrument_id']
    storage = DataStorage(db)
    validator = DataValidator()

    # Get all candles for instrument
    candles = storage.get_all(instrument_id)

    if not candles:
        print(f"No data found for {symbol} ({exchange})")
        db.close()
        return

    # Validate each candle
    valid_count = 0
    invalid_count = 0
    issues = []

    for i, candle in enumerate(candles, 1):
        result = validator.validate_candle(candle)
        if result['valid']:
            valid_count += 1
        else:
            invalid_count += 1
            issues.append(f"  Record {i} ({candle['trading_date']}): {result['errors']}")

    print(f"Validation results for {symbol} ({exchange}):")
    print("=" * 80)
    print(f"  Total records: {len(candles)}")
    print(f"  Valid: {valid_count}")
    print(f"  Invalid: {invalid_count}")
    print()

    if issues:
        print("Issues found:")
        for issue in issues[:20]:
            print(issue)
        if len(issues) > 20:
            print(f"  ... and {len(issues) - 20} more issues")
    else:
        print("  No issues found - all records valid!")

    db.close()


def cmd_sources(args):
    """Display provider information."""
    print("Data Provider Information:")
    print("=" * 80)
    print(f"  Default provider: {DEFAULT_PROVIDER}")
    print(f"  Request timeout: {REQUEST_TIMEOUT}s")
    print(f"  Retry count: {RETRY_COUNT}")
    print(f"  Provider: yahoo (Yahoo Finance via yfinance)")
    print()
    print("  Provider status: Integrated and verified")
    print("  Global coverage: Via yfinance supported exchanges")
    print("  Known limitations: Subject to yfinance access characteristics")
    print()
    db = DatabaseConnection(str(DATABASE_PATH))
    from app.instruments.registry import InstrumentRegistry
    registry = InstrumentRegistry(db)
    print("  Instruments in database:")
    for inst in registry.list_all()[:5]:
        print(f"    - {inst['symbol']} on {inst['exchange']}")
    db.close()


def print_result(result, label):
    """Print download result."""
    print(f"  {label}:")
    if result.get('success'):
        print(f"    Success: {result.get('records_downloaded', 0)} records downloaded")
        print(f"    Date range: {result.get('date_range', 'N/A')}")
        print(f"    Provider: {result.get('provider', 'N/A')}")
    else:
        print(f"    Failed: {result.get('error', 'Unknown error')}")
    print()


def cmd_help(_):
    """Display help."""
    print(__doc__)


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog='quant-trading-intelligence',
        description='Quantitative Trading Intelligence - Global Historical Market Data Foundation'
    )

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # --- download command ---
    download_parser = subparsers.add_parser('download', help='Download historical data')
    download_parser.add_argument('--symbol', '-s', type=str, default=None,
                                  help='Single symbol to download (e.g., AAPL)')
    download_parser.add_argument('--symbols', type=str, default=None,
                                  help='Comma-separated symbols (e.g., AAPL,MSFT,RELIANCE.NS)')
    download_parser.add_argument('--exchange', type=str, default=None,
                                  help='Exchange (e.g., NASDAQ, NSE)')
    download_parser.add_argument('--start', type=str, default=None,
                                  help='Start date YYYY-MM-DD')
    download_parser.add_argument('--end', type=str, default=None,
                                  help='End date YYYY-MM-DD')
    download_parser.add_argument('--provider', type=str, default=None,
                                  help='Data provider')
    download_parser.add_argument('--single', action='store_true', default=False,
                                  help='Download single symbol mode')
    download_parser.set_defaults(func=cmd_download)

    # --- update command ---
    update_parser = subparsers.add_parser('update', help='Update existing data')
    update_parser.add_argument('--symbol', '-s', type=str, nargs='+', required=False,
                                  help='Symbol(s) to update')
    update_parser.add_argument('--end', type=str, default=None,
                                  help='End date YYYY-MM-DD')
    update_parser.add_argument('--provider', type=str, default=None,
                                  help='Data provider')
    update_parser.set_defaults(func=cmd_update)

    # --- list-instruments command ---
    list_parser = subparsers.add_parser('instruments', help='List instruments in database')
    list_parser.set_defaults(func=cmd_list_instruments)

    # --- latest command ---
    latest_parser = subparsers.add_parser('latest', help='Display latest stored candles')
    latest_parser.add_argument('--symbol', '-s', type=str, required=True,
                                  help='Symbol to display')
    latest_parser.add_argument('--exchange', type=str, default=None,
                                  help='Exchange')
    latest_parser.add_argument('--limit', '-l', type=int, default=10,
                                  help='Number of latest records to show')
    latest_parser.set_defaults(func=cmd_latest)

    # --- stats command ---
    stats_parser = subparsers.add_parser('stats', help='Display record counts and statistics')
    stats_parser.set_defaults(func=cmd_stats)

    # --- validate command ---
    validate_parser = subparsers.add_parser('validate', help='Validate stored data')
    validate_parser.add_argument('--symbol', '-s', type=str, required=True,
                                  help='Symbol to validate')
    validate_parser.add_argument('--exchange', type=str, default=None,
                                  help='Exchange')
    validate_parser.set_defaults(func=cmd_validate)

    # --- sources command ---
    sources_parser = subparsers.add_parser('sources', help='Display provider information')
    sources_parser.set_defaults(func=cmd_sources)

    # --- help ---
    parser.set_defaults(func=cmd_help)

    # Parse args and execute
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()