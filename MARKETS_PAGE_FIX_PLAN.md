# Markets Page - Data Integrity & Loading Bug Fix Plan

## Current State Analysis

### DATA INTEGRITY ISSUES (CRITICAL)

| Component | Current Data Source | Classification | Issue |
|-----------|-------------------|----------------|-------|
| **Candlestick Chart** | `generateMockCandleData()` - random Math.random() | **D - Static/Demo/Mock** | 100% fabricated data, no real API |
| **Market Overview Table** | `marketTableData` - random Math.random() | **D - Static/Demo/Mock** | 100% fabricated data |
| **Watchlist** | Uses `marketTableData` (mock) | **D - Static/Demo/Mock** | Same mock data as table |
| **Order Book** | NOT IMPLEMENTED | **E - Unknown** | Missing entirely |
| **Buy/Sell Panel** | UI only, console.log onChange | **D - Static/Demo/Mock** | No actual order submission |
| **Current Quote** | `/paper/market/quote/{symbol}` | **C - Simulated Paper-Trading** | Real backend but InMemoryMarketDataProvider (set manually) |

### REPEATED LOADING BUG (HIGH)

**Root Cause**: Not a full page reload (Playwright confirms 1 document request only). The "loading" is UI flickering from:

1. **`useMarketQuote`** has `refetchInterval: 2000` but NO individual `staleTime` - uses global 5000ms
2. **React Query v5 behavior**: During refetch, `isLoading` can briefly become true if data goes stale
3. **CandlestickChart useEffect (lines 227-241)**: Triggers on EVERY `currentQuote` change, creates new array, calls `setData` - causes chart re-render
4. **No `placeholderData` or `keepPreviousData`**: UI flashes loading state during refetch

## FIX PLAN

### Phase 1: Fix Repeated Loading Bug (Immediate)
1. **Add `staleTime` to `useMarketQuote`** - Set to 1000ms so data isn't immediately stale
2. **Add `placeholderData` to `useMarketQuote`** - Keep previous data visible during refetch
3. **Fix `CandlestickChart` useEffect** - Don't recreate full data array on every quote, just update last candle in-place
4. **Set `refetchInterval` to 5000ms** - Match staleTime, reduce API calls

### Phase 2: Connect Real Historical Data (Candlestick Chart)
1. **Create backend endpoint** `/api/v1/market/historical/{symbol}` using YahooFinanceProvider
2. **Create frontend hook** `useMarketHistory(symbol, timeframe)` 
3. **Connect CandlestickChart** to use real historical data instead of mock
4. **Add timeframe mapping** (1m, 5m, 15m, 1h, 4h, 1D, 1W, 1M) to Yahoo Finance periods

### Phase 3: Replace Mock Market Data (Market Overview & Watchlist)
1. **Create batch quote endpoint** `/api/v1/market/quotes?symbols=AAPL,MSFT,GOOGL`
2. **Create frontend hook** `useMarketQuotes(symbols[])`
3. **Replace `marketTableData`** with real quote data
4. **Add loading/error states** for table

### Phase 4: Implement Order Book (Future)
- Add order book endpoint using paper trading engine's order book
- Create OrderBook component

### Phase 5: Connect Buy/Sell Panel to Real Orders
- Wire up order submission to `/paper/account/{id}/orders`
- Add account selection, validation, success/error handling

### Phase 6: Add Data Source Labels
- Add badges/labels showing data classification for each component
- A: Genuine Historical, B: Genuine Live, C: Simulated Paper, D: Static/Demo, E: Unknown

## IMPLEMENTATION ORDER

1. **Fix Loading Bug** (Phase 1) - 30 min
2. **Backend Historical Data API** (Phase 2) - 60 min
3. **Frontend Historical Data Hook + Chart Integration** (Phase 2) - 45 min
4. **Batch Quotes API + Frontend Hook** (Phase 3) - 45 min
5. **Replace Market Table + Watchlist** (Phase 3) - 30 min
6. **Data Source Labels** (Phase 6) - 15 min
7. **Verification Tests** - 30 min

Total: ~4 hours

## BACKEND FILES TO MODIFY/CREATE
- `backend/app/main.py` - Add market data router
- `backend/app/api/market_data.py` - New router for historical/batch quotes

## FRONTEND FILES TO MODIFY
- `frontend/src/api/hooks.ts` - Add `useMarketHistory`, `useMarketQuotes`, fix `useMarketQuote`
- `frontend/src/pages/Markets.tsx` - Replace mock data, add labels
- `frontend/src/components/charts/CandlestickChart.tsx` - Fix useEffect, use real data