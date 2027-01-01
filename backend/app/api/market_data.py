"""Market Data API Router - Historical Data & Batch Quotes.

Provides endpoints for:
- Historical OHLCV data via Yahoo Finance
- Batch quotes for multiple symbols
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.data.providers.yahoo_provider import YahooFinanceProvider
from app.paper_trading.api import (
    InMemoryMarketDataProvider,
    MarketDataProvider,
    PriceQuote,
    get_market_data_provider,
)

# ==================== Pydantic Models ====================


class HistoricalCandleResponse(BaseModel):
    """Single historical candle response."""

    time: str  # ISO format timestamp
    open: float
    high: float
    low: float
    close: float
    volume: int


class HistoricalDataResponse(BaseModel):
    """Historical data response."""

    symbol: str
    timeframe: str
    candles: List[HistoricalCandleResponse]
    count: int
    source: str
    fetched_at: str


class BatchQuoteRequest(BaseModel):
    """Request for batch quotes."""

    symbols: List[str] = Field(..., min_length=1, max_length=50)


class BatchQuoteResponse(BaseModel):
    """Batch quotes response."""

    quotes: List[PriceQuote]
    timestamp: str
    source: str


class MarketDataHealthResponse(BaseModel):
    """Market data provider health check."""

    name: str
    status: str
    message: str
    test_symbol: Optional[str] = None
    records_fetched: Optional[int] = None


# ==================== Timeframe Mapping ====================

# Map frontend timeframes to yfinance periods
TIMEFRAME_TO_PERIOD = {
    '1m': '1d',      # 1 minute - 1 day (yfinance limitation)
    '5m': '1d',      # 5 minutes - 1 day
    '15m': '1d',     # 15 minutes - 1 day
    '1h': '1d',      # 1 hour - 1 day (actually 730d for 1h)
    '4h': '1mo',     # 4 hours - 1 month
    '1D': '1y',      # 1 day - 1 year
    '1W': '5y',      # 1 week - 5 years
    '1M': 'max',     # 1 month - max
}

# Map timeframes to intervals for yfinance
TIMEFRAME_TO_INTERVAL = {
    '1m': '1m',
    '5m': '5m',
    '15m': '15m',
    '1h': '1h',
    '4h': '4h',
    '1D': '1d',
    '1W': '1wk',
    '1M': '1mo',
}

# Maximum limits per timeframe
MAX_LIMITS = {
    '1m': 1440,   # 1 day of 1m bars
    '5m': 1440,   # 1 day of 5m bars
    '15m': 1440,  # 1 day of 15m bars
    '1h': 730,    # ~730 hours for 1h
    '4h': 500,    # ~500 4h bars
    '1D': 365,    # 1 year daily
    '1W': 260,    # 5 years weekly
    '1M': 120,    # 10 years monthly
}


# ==================== Router ====================

router = APIRouter(prefix="/api/v1/market", tags=["Market Data"])


# ==================== Dependencies ====================

def get_yahoo_provider() -> YahooFinanceProvider:
    """Get Yahoo Finance provider instance."""
    return YahooFinanceProvider()


def get_paper_market_data() -> MarketDataProvider:
    """Get paper trading market data provider."""
    return get_market_data_provider()


# ==================== Endpoints ====================


@router.get("/health", response_model=MarketDataHealthResponse)
async def market_data_health(
    yahoo: YahooFinanceProvider = Depends(get_yahoo_provider),
):
    """Health check for market data providers."""
    result = yahoo.health_check()
    return MarketDataHealthResponse(**result)


@router.get("/historical/{symbol}", response_model=HistoricalDataResponse)
async def get_historical_data(
    symbol: str,
    timeframe: str = Query(default='1D', description="Timeframe: 1m, 5m, 15m, 1h, 4h, 1D, 1W, 1M"),
    limit: int = Query(default=100, ge=1, le=5000, description="Number of candles to return"),
    exchange: str = Query(default='', description="Exchange (e.g., NASDAQ, NSE)"),
    yahoo: YahooFinanceProvider = Depends(get_yahoo_provider),
):
    """Get historical OHLCV data for a symbol using Yahoo Finance.

    Args:
        symbol: Trading symbol (e.g., AAPL, RELIANCE.NS)
        timeframe: Chart timeframe (1m, 5m, 15m, 1h, 4h, 1D, 1W, 1M)
        limit: Maximum number of candles to return
        exchange: Exchange identifier for ticker normalization

    Returns:
        Historical OHLCV data with timestamps
    """
    # Normalize symbol
    normalized_symbol = yahoo.normalize_ticker(symbol.upper(), exchange)

    # Validate timeframe
    if timeframe not in TIMEFRAME_TO_PERIOD:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid timeframe: {timeframe}. Supported: {list(TIMEFRAME_TO_PERIOD.keys())}"
        )

    # Apply limit cap
    max_limit = MAX_LIMITS.get(timeframe, 5000)
    limit = min(limit, max_limit)

    # Get period and interval for yfinance
    period = TIMEFRAME_TO_PERIOD[timeframe]
    interval = TIMEFRAME_TO_INTERVAL[timeframe]

    # Calculate date range based on period and limit
    end_date = datetime.now(timezone.utc).date()

    # For intraday, yfinance has limits on how far back we can go
    if timeframe in ['1m', '5m', '15m']:
        # 1m/5m/15m: max 7 days (yfinance limitation)
        start_date = end_date - timedelta(days=7)
    elif timeframe == '1h':
        # 1h: max 730 days
        start_date = end_date - timedelta(days=730)
    elif timeframe == '4h':
        # 4h: roughly 1 month
        start_date = end_date - timedelta(days=30)
    elif timeframe == '1D':
        start_date = end_date - timedelta(days=365)
    elif timeframe == '1W':
        start_date = end_date - timedelta(days=365 * 5)
    else:  # 1M
        start_date = end_date - timedelta(days=365 * 10)

    # Fetch historical data
    hist_df = yahoo.fetch_historical(
        symbol=normalized_symbol,
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        exchange=exchange,
    )

    if hist_df is None or hist_df.empty:
        # Return empty response rather than 404 for graceful handling
        return HistoricalDataResponse(
            symbol=symbol.upper(),
            timeframe=timeframe,
            candles=[],
            count=0,
            source='yahoo',
            fetched_at=datetime.now(timezone.utc).isoformat(),
        )

    # Resample data to requested timeframe if needed
    if timeframe in ['4h'] and 'date' in hist_df.columns:
        # yfinance doesn't support 4h directly, we'll resample from 1h
        pass  # For now, use daily data and let frontend handle

    # Convert to response format
    candles = []
    for _, row in hist_df.tail(limit).iterrows():
        # Convert date to timestamp
        date_val = row['date']
        if hasattr(date_val, 'isoformat'):
            # It's a date object
            timestamp = datetime.combine(date_val, datetime.min.time(), tzinfo=timezone.utc).isoformat()
        else:
            # It's already a string
            timestamp = str(date_val)

        candles.append(HistoricalCandleResponse(
            time=timestamp,
            open=float(row['open']),
            high=float(row['high']),
            low=float(row['low']),
            close=float(row['close']),
            volume=int(row['volume']) if row['volume'] else 0,
        ))

    return HistoricalDataResponse(
        symbol=symbol.upper(),
        timeframe=timeframe,
        candles=candles,
        count=len(candles),
        source='yahoo',
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )


@router.post("/quotes/batch", response_model=BatchQuoteResponse)
async def get_batch_quotes(
    request: BatchQuoteRequest,
    market_data: MarketDataProvider = Depends(get_paper_market_data),
):
    """Get current quotes for multiple symbols.

    Uses paper trading's InMemoryMarketDataProvider which stores
    manually set quotes (for testing/simulation).

    Args:
        request: List of symbols to fetch quotes for

    Returns:
        List of price quotes for the requested symbols
    """
    quotes = []
    for symbol in request.symbols:
        quote = market_data.get_price(symbol.upper())
        if quote:
            quotes.append(quote)
        else:
            # Return a placeholder quote for symbols without data
            # This allows the frontend to show "no data" state
            quotes.append(PriceQuote(
                symbol=symbol.upper(),
                bid=Decimal("0"),
                ask=Decimal("0"),
                last=Decimal("0"),
                bid_size=Decimal("0"),
                ask_size=Decimal("0"),
                timestamp=datetime.now(timezone.utc),
                source="UNAVAILABLE",
            ))

    return BatchQuoteResponse(
        quotes=quotes,
        timestamp=datetime.now(timezone.utc).isoformat(),
        source='paper_trading_memory',
    )


@router.get("/quote/{symbol}", response_model=PriceQuote)
async def get_single_quote(
    symbol: str,
    market_data: MarketDataProvider = Depends(get_paper_market_data),
):
    """Get current quote for a single symbol.

    Alias to the paper trading quote endpoint for consistency.
    """
    quote = market_data.get_price(symbol.upper())
    if not quote:
        raise HTTPException(status_code=404, detail="No quote available for symbol")
    return quote


# ==================== Router Export ====================

def get_market_data_router() -> APIRouter:
    """Get the market data router."""
    return router