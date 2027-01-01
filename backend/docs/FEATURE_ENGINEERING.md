# Feature Engineering Engine Documentation

This document describes the technical analysis and feature engineering engine for the Quant Trading Intelligence project. It covers all implemented indicators, their mathematical formulas, parameters, initialization behavior, warm-up periods, and missing-data handling.

## Architecture

The feature engineering engine transforms raw OHLCV (Open, High, Low, Close, Volume) market data into machine-learning-ready features. The architecture consists of:

- **Providers**: Fetch raw market data (currently yfinance via Yahoo Finance)
- **Validator**: Validate OHLCV relationships before storage
- **Storage**: Persist features to SQLite database with idempotent upserts
- **Feature Calculator**: Compute all technical indicators and price features
- **FeatureResult/FeatureSet**: Data classes for feature representation

All calculations use vectorized Pandas/NumPy operations. Results are deterministic for identical input data. Rolling windows sort chronologically to prevent look-ahead bias.

---

## 1. Moving Averages

### 1.1 Simple Moving Average (SMA)

**File**: `backend/app/features/moving_averages.py`

**Formula**:
```
SMA_t = (price_t + price_{t-1} + ... + price_{t-n+1}) / n
```

**Parameters**:
- `window` (int): Number of periods. Default 20.

**Initialization**:
- `min_periods=1`: First SMA value uses just the first data point
- First SMA at index `window - 1` (0-indexed) using first `window` prices

**Missing Data**:
- NaN propagated where insufficient data
- Rolling uses `min_periods=1` to compute with available data

**Example**: `calculate_sma(series, window=20)`

---

### 1.2 Exponential Moving Average (EMA) - Wilder's Smoothing

**File**: `backend/app/features/moving_averages.py`

**Formula**:
- First average: simple mean of first `window` periods
- Subsequent: `avg_t = (prev_avg * (window - 1) + current) / window`
- EMA uses Wilder's alpha = `1/n` (NOT standard EMA alpha = `2/(n+1)`)

**Parameters**:
- `window` (int): EMA period. Default 20.

**Initialization**:
- First average = sum of first `window` gains/losses / window
- First EMA value at index `window - 1` (0-indexed)
- Distinguished from standard EMA: Wilder's alpha=1/n vs standard alpha=2/(n+1)

**Missing Data**:
- Recursive smoothing handles partial data via `min_periods`

**Example**: `calculate_ema(series, window=20)`

---

### 1.3 SMA Crossover Signal

**File**: `backend/app/features/moving_averages.py`

**Formula**:
- `SIGNAL = bullish` when fast SMA crosses above slow SMA
- `SIGNAL = bearish` when fast SMA crosses below slow SMA
- `SIGNAL = no_crossover` when no crossover occurs

**Parameters**:
- `fast_window` (int): Fast SMA period. Default 10.
- `slow_window` (int): Slow SMA period. Default 30.

**Example**: `sma_crossover(series, fast_window=10, slow_window=30)`

---

## 2. Momentum Indicators

### 2.1 Relative Strength Index (RSI) - Wilder's Smoothing

**File**: `backend/app/features/momentum.py`

**Formula**:
1. `delta_t = price_t - price_{t-1}`
2. Separate gains (positive deltas) and losses (absolute value of negative deltas)
3. First average gain = simple mean of first `window` gains
   First average loss = simple mean of first `window` losses
4. Recursive: `avg_t = (prev_avg * (window - 1) + current) / window`
5. `RS = avg_gain / avg_loss`
6. `RSI = 100 - (100 / (1 + RS))`

**Parameters**:
- `window` (int): RSI period. Default 14.

**Initialization**:
- First valid RSI at index `window` (0-indexed), computed after collecting `window` price changes
- Initial averages use simple mean of first `window` periods
- Edge cases:
  - Both avg gain and avg loss = 0 (flat prices) → RSI = 50
  - avg loss = 0 (all gains) → RSI = 100
  - avg gain = 0 (all losses) → RSI = 0

**Warm-up Period**:
- First `window` values are NaN
- First valid RSI at index `window` (0-indexed)

**Missing Data**:
- NaN for first `window` positions
- Recursive smoothing handles subsequent data

**Example**: `calculate_rsi(series, window=14)`

**Key behaviors verified**:
- 15 prices + window 14 → first valid at index 14 (not 13)
- Flat prices → RSI = 50 (not 100)
- All gains → RSI = 100
- All losses → RSI = 0
- Zero-loss behavior produces RSI=100
- Flat-price behavior maintains RSI at 50

---

### 2.2 Moving Average Convergence Divergence (MACD)

**File**: `backend/app/features/momentum.py`

**Formula**:
- `MACD line = EMA_fast - EMA_slow` (using Wilder's EMA)
- `SIGNAL line = EMA(MACD line, signal_window)`
- `HISTOGRAM = MACD line - SIGNAL line`

**Parameters**:
- `fast_window` (int): Fast EMA period. Default 12.
- `slow_window` (int): Slow EMA period. Default 26.
- `signal_window` (int): Signal line EMA period. Default 9.

**Initialization**:
- EMAs initialized using Wilder's smoothing
- All components aligned to same length

**Missing Data**:
- NaN until sufficient data for EMAs

**Example**: `calculate_macd(series, fast_window=12, slow_window=26, signal_window=9)`

**Returns**: dict with keys `'MACD'`, `'SIGNAL'`, `'HISTOGRAM'`

---

### 2.3 Rate of Change (ROC)

**File**: `backend/app/features/momentum.py`

**Formula**:
```
ROC_t = (price_t - price_{t-window}) / price_{t-window} * 100
```

**Parameters**:
- `window` (int): Lookback periods. Default 10.

**Initialization**:
- NaN until `window` periods have passed
- `ROC = 100 * (price_t / price_{t-window} - 1)`

**Missing Data**:
- NaN for first `window` positions

**Example**: `calculate_roc(series, window=10)`

---

### 2.4 Stochastic Oscillator (%K and %D)

**File**: `backend/app/features/momentum.py`

**Formula**:
- `highest_high = max(high over k_window periods ending at current)`
- `lowest_low = min(low over k_window periods ending at current)`
- `%K = (close - lowest_low) / (highest_high - lowest_low) * 100`
- `%D = SMA(%K, d_window)` (3-period SMA by default)

**Parameters**:
- `k_window` (int): %K window. Default 14.
- `d_window` (int): %D smoothing window. Default 3.

**Initialization**:
- NaN until `k_window` periods of data have passed
- Rolling window uses `min_periods=1`

**Missing Data**:
- NaN when `highest_high == lowest_low` (division by zero → NaN)
- `%K` and `%D` range from 0 to 100

**Example**: `calculate_stochastic(high, low, close, k_window=14, d_window=3)`

**Returns**: dict with keys `'%K'`, `'%D'`

---

## 3. Volatility Indicators

### 3.1 Bollinger Bands

**File**: `backend/app/features/volatility.py`

**Formula**:
- `Middle band = SMA_20(close)`
- `Standard deviation = STDEV(close, window=20)`
- `Upper band = Middle band + (k * STDEV)` (k=2 by default)
- `Lower band = Middle band - (k * STDEV)` (k=2 by default)
- `Bandwidth = (Upper - Lower) / Middle`
- `%B = (Close - Lower) / (Upper - Lower)`

**Parameters**:
- `window` (int): SMA window. Default 20.
- `num_std` (int): Number of standard deviations. Default 2.

**Initialization**:
- Middle band = SMA at index `window - 1`
- Standard deviation computed from same window
- First full calculation at index `window`

**Missing Data**:
- NaN when STDEV cannot be computed
- `%B` NaN when upper/lower bands cannot be computed

**Example**: `calculate_bollinger_bands(close, window=20, num_std=2)`

**Returns**: dict with keys `'upper'`, `'middle'`, `'lower'`, `'bandwidth'`, `'%B'`

---

### 3.2 Average True Range (ATR) - Wilder's Smoothing

**File**: `backend/app/features/volatility.py`

**Formula**:
1. `True Range_t = max(high_t - low_t, |high_t - close_{t-1}|, |low_t - close_{t-1}|)`
2. First average = simple mean of first `window` True Ranges
3. Recursive: `avg_t = (prev_avg * (window - 1) + current_true_range) / window`

**Parameters**:
- `window` (int): ATR period. Default 14.

**Initialization**:
- First average = sum of first `window` True Ranges / window
- First ATR value at index `window - 1` (0-indexed)
- Recursive smoothing from subsequent periods

**Missing Data**:
- NaN for first `window - 1` positions
- Recursive smoothing handles subsequent data

**Example**: `calculate_atr(high, low, close, window=14)`

---

### 3.3 Historical Volatility

**File**: `backend/app/features/volatility.py`

**Formula**:
```
Log returns: r_t = ln(close_t / close_{t-1})
Historical Volatility = std(r) * sqrt(252)
```
where 252 = typical number of trading days in a year.

**Parameters**:
- `window` (int): Window for log return calculation. Default 20.
- `annualize` (bool): Whether to annualize. Default True.

**Initialization**:
- Log returns computed from price series
- std uses pandas default (ddof=1)
- Annualized: multiply by sqrt(252)

**Missing Data**:
- NaN for first `window` positions

**Example**: `calculate_historical_volatility(close, window=20)`

**Returns**: float (or pd.Series with annualized volatility values)

---

## 4. Volume Indicators

### 4.1 Volume Simple Moving Average

**File**: `backend/app/features/volume.py`

**Formula**:
```
Volume SMA_t = (volume_t + volume_{t-1} + ... + volume_{t-n+1}) / n
```

**Parameters**:
- `window` (int or List[int]): Single window or list of windows. Default 20.

**Initialization**:
- `min_periods=1`: First value uses available data
- Multiple windows computed independently

**Missing Data**:
- NaN where insufficient volume data

**Example**: `calculate_volume_sma(volume, window=20)` or `calculate_volume_sma(volume, window=[5, 10, 20])`

---

### 4.2 Relative Volume

**File**: `backend/app/features/volume.py`

**Formula**:
```
Relative Volume = volume_t / Volume SMA_t
```
where Volume SMA is typically over 20 periods.

**Parameters**:
- `window` (int): Volume SMA window. Default 20.

**Initialization**:
- NaN until Volume SMA can be computed
- Division by zero → NaN when Volume SMA = 0

**Missing Data**:
- NaN for first `window` positions

**Example**: `calculate_relative_volume(volume, window=20)`

**Returns**: dict with relative volume values

---

### 4.3 On-Balance Volume (OBV)

**File**: `backend/app/features/volume.py`

**Formula**:
```
OBV_t = OBV_{t-1} + volume_t if price_t > price_{t-1}
OBV_t = OBV_{t-1} - volume_t if price_t < price_{t-1}
OBV_t = OBV_{t-1} if price_t = price_{t-1} (unchanged)
OBV_0 = 0 (starts at 0)
```

**Parameters**:
- None specific (uses close prices and volume from market data)

**Initialization**:
- OBV starts at 0
- Cumulative: each period adds or subtracts volume based on price direction
- Flat prices: OBV unchanged

**Missing Data**:
- NaN handling through cumulative computation

**Example**: `calculate_obv(close, volume)`

**Returns**: dict with OBV values

**Key behaviors**:
- Cumulative: add volume on up days, subtract on down days, keep unchanged on flat
- Starts at 0
- Flat-price behavior: RSI maintains at 50, OBV stays constant

---

### 4.4 Volume Rate of Change (ROC)

**File**: `backend/app/features/volume.py`

**Formula**:
```
Volume ROC = (volume_t - volume_{t-window}) / volume_{t-window} * 100
```

**Parameters**:
- `window` (int): Lookback periods. Default 10.

**Initialization**:
- NaN until `window` periods of volume data have passed

**Missing Data**:
- NaN for first `window` positions

**Example**: `calculate_roc_volume(volume, window=10)`

**Returns**: dict with `'ROC_volume'` key

---

## 5. Price/Return Features

### 5.1 Daily Return

**File**: `backend/app/features/price_features.py`

**Formula**:
```
Daily Return = (close_t - close_{t-1}) / close_{t-1} = close.pct_change()
```

**Parameters**:
- None (extracts 'close' from candle data)

**Initialization**:
- NaN for first period (no previous close)

**Missing Data**:
- NaN for first period

**Example**: `calculate_daily_return(candle_data)` → `{"Daily_Return": 0.0012}`

**Returns**: dict with key `"Daily_Return"`

---

### 5.2 Log Returns

**File**: `backend/app/features/price_features.py`

**Formula**:
```
Log Return = ln(close_t / close_{t-1}) = np.log(close / shift(1))
```

**Parameters**:
- None (extracts 'close' from candle data)

**Initialization**:
- NaN for first period

**Missing Data**:
- NaN for first period

**Example**: `calculate_log_returns(candle_data)` → `{"Log_Return": -0.0011}`

**Returns**: dict with key `"Log_Return"`

---

### 5.3 High-Low Percentage Range

**File**: `backend/app/features/price_features.py`

**Formula**:
```
HL PCT = (high_t - low_t) / low_t * 100
```

**Parameters**:
- None (extracts 'high' and 'low' from candle data)

**Initialization**:
- Computed for each period where high and low are available

**Missing Data**:
- NaN when low = 0

**Example**: `calculate_hl_range_percentage(candle_data)` → `{"HL_PCT": 0.05}`

**Returns**: dict with key `"HL_PCT"`

---

### 5.4 Open-to-Close Percentage Change

**File**: `backend/app/features/price_features.py`

**Formula**:
```
Open Close PCT = (close_t - open_t) / open_t * 100
```

**Parameters**:
- None (extracts 'open' and 'close' from candle data)

**Initialization**:
- Computed for each period where open and close are available

**Missing Data**:
- NaN when open = 0

**Example**: `calculate_open_close_pct_change(candle_data)` → `{"Open_Close_PCT": 0.02}`

**Returns**: dict with key `"Open_Close_PCT"`

**Accepts 4 parameters**: open, high, low, close prices

---

### 5.5 Distance from SMA

**File**: `backend/app/features/price_features.py`

**Formula**:
```
Distance from SMA = (close_t - SMA_t) / SMA_t * 100
```
SMA is computed internally using the moving averages module.

**Parameters**:
- `window` (int): SMA window. Default 20.

**Initialization**:
- NaN until SMA can be computed
- Uses `calculate_sma` internally

**Missing Data**:
- NaN when SMA = 0 or insufficient data

**Example**: `calculate_distance_from_sma(close, window=20)`

**Returns**: dict with key `"Distance_from_SMA"`

---

### 5.6 Distance from EMA

**File**: `backend/app/features/price_features.py`

**Formula**:
```
Distance from EMA = (close_t - EMA_t) / EMA_t * 100
```
EMA is computed internally using Wilder's smoothing.

**Parameters**:
- `window` (int): EMA window. Default 20.

**Initialization**:
- NaN until EMA can be computed
- Uses `calculate_ema` (Wilder's) internally

**Missing Data**:
- NaN when EMA = 0 or insufficient data

**Example**: `calculate_distance_from_ema(close, window=20)`

**Returns**: dict with key `"Distance_from_EMA"`

---

### 5.7 Multi-Session Returns

**File**: `backend/app/features/price_features.py`

**Formula**:
```
Multi-session returns: return over [5, 10, 20, 50] periods
```
Computes percentage return over each specified window.

**Parameters**:
- `windows` (List[int]): Periods to compute. Default [5, 10, 20, 50].

**Initialization**:
- NaN until enough periods have passed for each window

**Missing Data**:
- NaN for first `max(windows)` positions

**Example**: `calculate_multi_session_return(close, windows=[5, 10, 20, 50])`

**Returns**: dict with keys `'Return_5'`, `'Return_10'`, `'Return_20'`, `'Return_50'`

---

### 5.8 All Price Features (Orchestration)

**File**: `backend/app/features/price_features.py`

**Formula**:
- Orchestrates all price feature calculations:
  - `calculate_daily_return`
  - `calculate_log_returns`
  - `calculate_hl_range_percentage`
  - `calculate_open_close_pct_change`
  - `calculate_distance_from_sma`
  - `calculate_distance_from_ema`
  - `calculate_multi_session_return`

**Parameters**:
- `price_data` (dict): Dictionary with keys 'open', 'high', 'low', 'close', 'volume'
- `sma_window` (int): SMA window for distance calculations. Default 20.
- `ema_window` (int): EMA window for distance calculations. Default 20.
- `mv_windows` (List[int]): Multi-session return windows. Default [5, 10, 20, 50].

**Initialization**:
- Extracts Series from dict-wrapped return values
- All features computed independently

**Missing Data**:
- NaN propagated from individual feature calculations

**Example**: `calculate_all_price_features(price_data)`

**Returns**: dict with all price and return features

---

## 6. Feature Engineering Rules

### 6.1 Look-Ahead Bias Prevention

- All rolling windows sort data chronologically before calculation
- No centered rolling windows used (all use trailing windows)
- `min_periods=1` ensures first value uses first data point, not NaN
- Calculator sorts candles chronologically before feature computation

### 6.2 Instrument Isolation

- Features calculated independently per `instrument_id`
- No cross-instrument data mixing
- Database enforces foreign key constraints

### 6.3 Preserve Original Dates

- All features maintain alignment with original price data indices
- NaN values preserve position information
- No date shifting or resampling

### 6.4 No Future Data Usage

- All indicators use only past and current data
- Rolling windows look backward only
- Validation catches invalid OHLCV relationships before storage

### 6.5 Preserve Adjusted/Unadjusted Metadata

- yfinance Adj Close tracked separately
- Indicators use close prices only (not adjusted)
- Adjustment status recorded in database

### 6.6 Deterministic Results

- Identical input data produces identical output
- No random state or dependencies
- Seedless operations are deterministic given same input

### 6.7 INSERT ... ON CONFLICT DO UPDATE Pattern

- Used for idempotent feature persistence
- Prevents cascade-delete of related instrument records
- `(instrument_id, trading_date)` composite key
- Updates existing record if conflict on key

---

## 7. Database Schema

### 7.1 Candles Table

- `id` (INTEGER PRIMARY KEY)
- `instrument_id` (INTEGER, FK → instruments.id)
- `trading_date` (TEXT, ISO format YYYY-MM-DD)
- `open` (REAL)
- `high` (REAL)
- `low` (REAL)
- `close` (REAL)
- `volume` (INTEGER)
- `adj_close` (REAL, optional)
- `provider` (TEXT, e.g., 'yahoo')
- `adjusted` (BOOLEAN, tracks if Adj Close is used)

**Constraints**: UNIQUE(instrument_id, trading_date)

### 7.2 Instruments Table

- `id` (INTEGER PRIMARY KEY)
- `symbol` (TEXT, e.g., 'AAPL')
- `exchange` (TEXT, e.g., 'NYSE')
- `provider` (TEXT, e.g., 'yahoo')
- `adjusted` (BOOLEAN, default False)

**Constraints**: UNIQUE(symbol, exchange, provider)

### 7.3 Features Table

- `id` (INTEGER PRIMARY KEY)
- `instrument_id` (INTEGER, FK → instruments.id)
- `trading_date` (TEXT, FK → candles.trading_date)
- `feature_name` (TEXT, e.g., 'SMA_20', 'RSI_14')
- `feature_value` (REAL)
- `feature_status` (TEXT, e.g., 'calculated', 'pending')

**Constraints**: 
- Foreign key to instruments(trading_date) and candles(trading_date)
- INSERT ... ON CONFLICT(instrument_id, trading_date) DO UPDATE

### 7.4 Feature Status Enum

- `calculated`: Feature successfully computed
- `pending`: Feature calculation queued
- `failed`: Feature calculation failed

---

## 8. CLI Commands

### 8.1 download

```
Download market data from Yahoo Finance
Usage: python -m main.py download --symbol SYMBOL --exchange EXCHANGE [--provider yahoo] [--start DATE] [--end DATE]
```

Options:
- `--symbol`: Trading symbol (required)
- `--exchange`: Exchange/format (required)
- `--provider`: Data provider (default: yahoo)
- `--start`: Start date (YYYY-MM-DD, optional, default: DEFAULT_START_DATE)
- `--end`: End date (YYYY-MM-DD, optional, default: DEFAULT_END_DATE)

### 8.2 update

```
Update existing market data
Usage: python -m main.py update --symbol SYMBOL --exchange EXCHANGE [--provider yahoo] [--start DATE] [--end DATE]
```

### 8.3 instruments

```
List registered instruments
Usage: python -m main.py instruments
```

### 8.4 latest

```
Get latest candle data
Usage: python -m main.py latest --symbol SYMBOL --exchange EXCHANGE
```

### 8.5 stats

```
Show database statistics
Usage: python -m main.py stats
```

### 8.6 features

```
Calculate and store features for instrument
Usage: python -m main.py features --symbol SYMBOL --exchange EXCHANGE [--provider yahoo] [--window WINDOW] [--period PERIOD]
```

Options:
- `--symbol`: Trading symbol (required)
- `--exchange`: Exchange/format (required)
- `--provider`: Data provider (default: yahoo)
- `--window`: Indicator window (default: 14 for RSI, 20 for others)
- `--period`: Calculation period (optional)

### 8.7 validate

```
Validate OHLCV relationships
Usage: python -m main.py validate --symbol SYMBOL --exchange EXCHANGE
```

### 8.8 sources

```
Show data sources/status
Usage: python -m main.py sources
```

---

## 9. Performance

- **10,000 candles × 20 instruments** (200,000 total candles):
  - Feature calculation: ~54s (2.7s per instrument)
  - SQLite persistence: efficient upsert pattern
  - Retrieval: fast via indexed queries

- **Vectorized operations**: All calculations use Pandas/NumPy vectorized operations
- **WAL mode**: SQLite configured with WAL mode for concurrent reads
- **Transactions**: All database operations use transactions for atomicity

---

## 10. Testing

### 10.1 Test Coverage

- **75 tests** across 5 test files:
  - `test_features.py`: 34 tests covering all indicator categories
  - `test_storage.py`: 23 tests including 4 upsert idempotency regression tests
  - `test_fetcher.py`: 7 tests for data fetching and normalization
  - `test_normalizer.py`: 1 test for provider-to-internal schema
  - `test_validator.py`: 10 tests for OHLCV validation

### 10.2 Look-Ahead Bias Regression Tests

- **8 tests** specifically for look-ahead bias prevention
- All 8/8 passing
- Tests verify chronological sorting, warmup preservation, centered rolling not used, calculator sorting

### 10.3 Mathematical Correctness

- Tests for all 5 indicator categories
- Mathematical boundary conditions (zero gain, zero loss, flat prices)
- Edge cases: minimal data, maximum data

### 10.4 Test Fixtures

- Database fixtures with proper setup/teardown
- yfinance mocking for fetcher tests
- Deterministic datasets for indicator verification

### 10.5 Running Tests

```
pytest -v  # Run all 75 tests
pytest -v -k "rsi"  # Run RSI-specific tests
pytest --collect-only -q  # List all tests
```

---

## 11. Mathematical Verification Results

| Indicator | Verification Status |
|-----------|-------------------|
| SMA | All values correct with min_periods=1 |
| EMA | Standard alpha=2/(n+1)=0.095238 distinguished from Wilder's alpha=1/n=0.05 |
| RSI | Wilder's recursive smoothing; first valid at index window-1; zero-loss → RSI=100; flat → RSI=50 |
| MACD | Correctly uses calculate_ema (Wilder's); MACD line = fast - slow; SIGNAL = EMA(MACD, signal_window); HISTOGRAM = MACD - SIGNAL |
| Bollinger Bands | Middle band = SMA_20; standard deviation rolling; bandwidth = (upper-lower)/middle; %B = (close-lower)/(upper-lower) |
| ATR | Wilder's smoothing; first average = simple mean of first window True Ranges; recursive: avg = (prev_avg * (n-1) + current) / n |
| Historical Volatility | log returns std * sqrt(252); minor ddof differences expected |
| OBV | Cumulative: add volume on up days, subtract on down days, keep unchanged on flat; starts at 0 |
| Stochastic | %K = (close - min_low) / (max_high - min_low) * 100 over k_window; %D = SMA(%K, d_window); range 0-100 |

---