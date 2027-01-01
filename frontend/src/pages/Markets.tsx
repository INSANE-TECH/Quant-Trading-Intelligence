/** Markets Page */

import { useState, useMemo, useEffect, useRef } from 'react';
import { useMarketQuote, useMarketHistory, useMarketQuotes, useAccounts, useCreateOrder } from '@api/hooks';
import { CandlestickChart } from '@components/charts/CandlestickChart';
import { ErrorBoundary } from '@components/ErrorBoundary';
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from '@components/ui/Card';
import { Button } from '@components/ui/Button';
import { Input } from '@components/ui/Input';
import { Select } from '@components/ui/Select';
import { Table } from '@components/ui/Table';
import {
  Search,
  TrendingUp,
  TrendingDown,
  RefreshCw,
  Maximize2,
  Minimize2,
  BarChart2,
  Database,
  Zap,
  AlertCircle,
  Info,
  Loader2,
  Clock,
  WifiOff,
} from 'lucide-react';
import { cn } from '@utils/cn';
import { formatCurrency, formatPercentage, formatNumber } from '@api/client';
import { useQueryClient } from '@tanstack/react-query';
import type { BatchQuoteResponse, PriceQuote } from '../types/api';
import { OrderSide, OrderType, TimeInForce } from '../types/api';

// ============================================
// Timeframe Configuration
// ============================================

interface TimeframeConfig {
  value: string;
  label: string;
  period: string;  // yfinance period
  interval: string; // yfinance interval
}

const TIMEFRAME_CONFIGS: TimeframeConfig[] = [
  { value: '1m', label: '1m', period: '1d', interval: '1m' },
  { value: '5m', label: '5m', period: '1d', interval: '5m' },
  { value: '15m', label: '15m', period: '1d', interval: '15m' },
  { value: '1h', label: '1h', period: '1d', interval: '1h' },
  { value: '4h', label: '4h', period: '1mo', interval: '4h' },
  { value: '1D', label: '1D', period: '1y', interval: '1d' },
  { value: '1W', label: '1W', period: '5y', interval: '1wk' },
  { value: '1M', label: '1M', period: 'max', interval: '1mo' },
];

// ============================================
// Data Source Classification
// ============================================

type DataSourceClass = 'A' | 'B' | 'C' | 'D';

interface DataSourceInfo {
  class: DataSourceClass;
  label: string;
  description: string;
  color: string;
  icon: React.ReactNode;
}

const DATA_SOURCE_CLASSES: Record<DataSourceClass, DataSourceInfo> = {
  A: {
    class: 'A',
    label: 'Live Market',
    description: 'Real-time exchange data (live)',
    color: 'text-accent-green',
    icon: <Zap className="w-4 h-4" />,
  },
  B: {
    class: 'B',
    label: 'Delayed Market',
    description: 'Exchange data with 15-min delay',
    color: 'text-accent-blue',
    icon: <Database className="w-4 h-4" />,
  },
  C: {
    class: 'C',
    label: 'Paper Trading',
    description: 'Simulated quotes from paper trading engine',
    color: 'text-accent-yellow',
    icon: <AlertCircle className="w-4 h-4" />,
  },
  D: {
    class: 'D',
    label: 'Demo / Mock',
    description: 'Static or randomly generated demo data',
    color: 'text-text-muted',
    icon: <Info className="w-4 h-4" />,
  },
};

function DataSourceBadge({ sourceClass, compact = false }: { sourceClass: DataSourceClass; compact?: boolean }) {
  const info = DATA_SOURCE_CLASSES[sourceClass];
  if (compact) {
    return (
      <span
        className={cn(
          'inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium',
          `${info.color} bg-current/10 border border-current/20`
        )}
        title={info.description}
      >
        {info.icon}
        <span>Class {info.class}</span>
      </span>
    );
  }
  return (
    <div
      className={cn(
        'inline-flex items-center gap-2 px-3 py-1.5 rounded-lg',
        `${info.color} bg-current/10 border border-current/20`
      )}
      title={info.description}
    >
      {info.icon}
      <div>
        <span className="font-medium">{info.label}</span>
        <span className="text-xs opacity-75">({info.class})</span>
      </div>
    </div>
  );
}

// ============================================
// Helper: Convert backend candles to chart format
// ============================================

// Lightweight Charts accepts Time as:
// - UTCTimestamp (Unix timestamp in SECONDS)
// - BusinessDay { year, month, day }
// - string in 'YYYY-MM-DD' format ONLY (not full ISO datetime)
// Backend returns ISO format like '2026-03-17T00:00:00+00:00'
// We convert to 'YYYY-MM-DD' for compatibility

function convertToChartTime(isoTime: string): string {
  // Extract just the date portion 'YYYY-MM-DD' from ISO datetime
  // Handles both 'YYYY-MM-DD' and 'YYYY-MM-DDTHH:mm:ss.sssZ' formats
  return isoTime.split('T')[0];
}

interface ChartCandle {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
}

interface ChartVolume {
  time: string;
  value: number;
  color: string;
}

function convertToChartCandles(candles: Array<{ time: string; open: number; high: number; low: number; close: number; volume: number }>): ChartCandle[] {
  return candles.map(c => ({
    time: convertToChartTime(c.time),
    open: c.open,
    high: c.high,
    low: c.low,
    close: c.close,
  }));
}

function convertToChartVolume(candles: Array<{ time: string; open: number; close: number; volume: number }>): ChartVolume[] {
  return candles.map(c => ({
    time: convertToChartTime(c.time),
    value: c.volume,
    color: c.close >= c.open ? '#10b981' : '#ef4444',
  }));
}

// ============================================
// Markets Page Component
// ============================================

const MOCK_SYMBOLS = [
  'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'TSLA', 'NVDA', 'JPM', 'V', 'JNJ',
  'WMT', 'PG', 'MA', 'UNH', 'HD', 'BAC', 'XOM', 'CVX', 'PFE', 'KO'
];

export function Markets() {
  const queryClient = useQueryClient();
  const [selectedSymbol, setSelectedSymbol] = useState<string>('AAPL');
  const [searchQuery, setSearchQuery] = useState('');
  const [timeframe, setTimeframe] = useState<string>('1D');
  const [expandedChart, setExpandedChart] = useState(false);
  const [watchlist, setWatchlist] = useState<string[]>(['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA']);

  // Loading state tracking for LOADING BEHAVIOUR
  const [hasInitialQuoteData, setHasInitialQuoteData] = useState(false);
  const [hasInitialBatchData, setHasInitialBatchData] = useState(false);
  const [hasInitialHistoryData, setHasInitialHistoryData] = useState(false);
  const [lastQuoteUpdate, setLastQuoteUpdate] = useState<Date | null>(null);
  const [lastBatchUpdate, setLastBatchUpdate] = useState<Date | null>(null);

  // Track when queries first start loading (for stale detection even when requests fail)
  const quoteLoadStartTime = useRef<number | null>(null);
  const batchLoadStartTime = useRef<number | null>(null);

  // Track if this is the very first page load (for showing loading on fresh page load)
  // Use sessionStorage to persist across component remounts (navigation away/back)
  const initialHasLoaded = () => {
    if (typeof window !== 'undefined') {
      const seen = sessionStorage.getItem('markets-has-loaded');
      return !seen;
    }
    return true;
  };

  const [isFirstPageLoad, setIsFirstPageLoad] = useState(initialHasLoaded);
  const [hasShownInitialLoading, setHasShownInitialLoading] = useState(false);
  const mountTime = useRef<number>(Date.now());
  const [showInitialLoading, setShowInitialLoading] = useState(initialHasLoaded);
  const [forceInitialLoading, setForceInitialLoading] = useState(initialHasLoaded);

  // Force periodic re-render to update stale indicators (every 5 seconds)
  const [, setStaleCheckTrigger] = useState(0);
  useEffect(() => {
    const interval = setInterval(() => setStaleCheckTrigger(n => n + 1), 5000);
    return () => clearInterval(interval);
  }, []);

  // Order form state for Quick Trade
  const [orderForm, setOrderForm] = useState<{
    accountId: string;
    symbol: string;
    side: OrderSide;
    order_type: OrderType;
    quantity: string;
    limit_price: string;
    stop_price: string;
    time_in_force: TimeInForce;
  }>({
    accountId: '',
    symbol: 'AAPL',
    side: OrderSide.BUY,
    order_type: OrderType.MARKET,
    quantity: '100',
    limit_price: '',
    stop_price: '',
    time_in_force: TimeInForce.DAY,
  });
  const [orderSubmitting, setOrderSubmitting] = useState(false);

  // Single symbol quote (real-time, paper trading source = Class C)
  const { data: quote, isLoading: quoteLoading, isFetching: quoteFetching, dataUpdatedAt: quoteDataUpdatedAt } = useMarketQuote(selectedSymbol, true);

  // Historical data for candlestick chart (Yahoo Finance = Class B - delayed)
  const { data: historyData, isLoading: historyLoading, isFetching: historyFetching, error: historyError } = useMarketHistory(
    selectedSymbol,
    timeframe,
    200,
    true
  );

  // Batch quotes for market overview table and watchlist (paper trading = Class C)
  const { data: batchQuotes, isLoading: batchLoading, dataUpdatedAt: batchDataUpdatedAt } = useMarketQuotes(MOCK_SYMBOLS, true) as { data: BatchQuoteResponse | undefined; isLoading: boolean; dataUpdatedAt: number };

  const { data: accounts = [] } = useAccounts(true);

  // Synchronous check: if we're within the first 3 seconds of mount, force loading to show
  // This ensures loading shows on the VERY first render, before any effects run
  const timeSinceMount = Date.now() - mountTime.current;
  const shouldShowInitialLoadingSync = isFirstPageLoad || (hasShownInitialLoading && timeSinceMount < 3000);

  // Show initial loading on mount until we have BOTH quote and history data
  // This handles fast query resolution (e.g., page reload with networkidle wait)
  // Keep loading for minimum 3 seconds even if data arrives faster
  // BUT: if React Query already has cached data (from previous navigation), don't show loading
  useEffect(() => {
    if (isFirstPageLoad && !hasShownInitialLoading) {
      setIsFirstPageLoad(false);
      setHasShownInitialLoading(true);
      sessionStorage.setItem('markets-has-loaded', 'true');

      // Check if we already have cached data from React Query
      // The queries return data immediately if cached (via placeholderData)
      const hasCachedQuote = !!quote;
      const hasCachedHistory = !!historyData;
      const hasCachedBatch = !!batchQuotes?.quotes?.length;

      // If we have cached data, don't show initial loading at all
      if (hasCachedQuote && hasCachedHistory && hasCachedBatch) {
        setShowInitialLoading(false);
        setForceInitialLoading(false);
        setHasInitialQuoteData(true);
        setHasInitialHistoryData(true);
        setHasInitialBatchData(true);
      } else {
        // No cached data - show loading for minimum 3 seconds
        setShowInitialLoading(true);
        setForceInitialLoading(true);

        // Minimum display time for loading (3 seconds)
        const minTimeout = setTimeout(() => {
          setForceInitialLoading(false);
        }, 3000);

        // Backup timeout to prevent stuck loading
        const backupTimeout = setTimeout(() => {
          setShowInitialLoading(false);
          setForceInitialLoading(false);
        }, 15000);

        return () => {
          clearTimeout(minTimeout);
          clearTimeout(backupTimeout);
        };
      }
    } else if (hasShownInitialLoading) {
      // On subsequent navigations within same session, don't show initial loading
      setShowInitialLoading(false);
      setForceInitialLoading(false);
    }
  }, [quote, historyData, batchQuotes, isFirstPageLoad, hasShownInitialLoading]);

  // Update orderForm accountId when accounts load
  useEffect(() => {
    if (accounts.length > 0 && !orderForm.accountId) {
      setOrderForm(prev => ({ ...prev, accountId: accounts[0].id }));
    }
  }, [accounts]);

  // Order creation mutation for Buy/Sell buttons - use accountId from orderForm
  const createOrderMutation = useCreateOrder(orderForm.accountId);

  // Track initial data load and update timestamps using dataUpdatedAt from React Query
  // dataUpdatedAt is a timestamp (ms) that updates on every successful fetch
  const prevQuoteDataUpdatedAt = useRef<number>(0);
  const prevBatchDataUpdatedAt = useRef<number>(0);

  useEffect(() => {
    if (quote && !hasInitialQuoteData) {
      setHasInitialQuoteData(true);
    }
    // Update timestamp on every successful fetch using dataUpdatedAt
    if (quote && quoteDataUpdatedAt > prevQuoteDataUpdatedAt.current) {
      setLastQuoteUpdate(new Date(quoteDataUpdatedAt));
      prevQuoteDataUpdatedAt.current = quoteDataUpdatedAt;
      // Reset load start time on successful fetch
      quoteLoadStartTime.current = null;
    }
    // Track when loading starts (for stale detection even when requests fail)
    if (quoteLoading && !quoteLoadStartTime.current) {
      quoteLoadStartTime.current = Date.now();
    }
  }, [quote, quoteDataUpdatedAt, hasInitialQuoteData, quoteLoading]);

  useEffect(() => {
    if (batchQuotes?.quotes && batchQuotes.quotes.length > 0 && !hasInitialBatchData) {
      setHasInitialBatchData(true);
    }
    // Update timestamp on every successful fetch using dataUpdatedAt
    if (batchQuotes?.quotes && batchQuotes.quotes.length > 0 && batchDataUpdatedAt > prevBatchDataUpdatedAt.current) {
      setLastBatchUpdate(new Date(batchDataUpdatedAt));
      prevBatchDataUpdatedAt.current = batchDataUpdatedAt;
      // Reset load start time on successful fetch
      batchLoadStartTime.current = null;
    }
    // Track when loading starts (for stale detection even when requests fail)
    if (batchLoading && !batchLoadStartTime.current) {
      batchLoadStartTime.current = Date.now();
    }
  }, [batchQuotes, batchDataUpdatedAt, hasInitialBatchData, batchLoading]);

  useEffect(() => {
    if (historyData?.candles && historyData.candles.length > 0 && !hasInitialHistoryData) {
      setHasInitialHistoryData(true);
    }
  }, [historyData, hasInitialHistoryData]);

  // Stale data indicator - show if:
  // 1. Data was successfully fetched before but is now older than 2x refetch interval (30s for quotes, 60s for batch)
  // 2. OR loading started but hasn't completed for more than the stale threshold (handles initial load failures)
  const isQuoteStale = (lastQuoteUpdate && (Date.now() - lastQuoteUpdate.getTime()) > 30000) ||
    (quoteLoadStartTime.current && (Date.now() - quoteLoadStartTime.current) > 30000);
  const isBatchStale = (lastBatchUpdate && (Date.now() - lastBatchUpdate.getTime()) > 60000) ||
    (batchLoadStartTime.current && (Date.now() - batchLoadStartTime.current) > 60000);

  // Convert historical data to chart format
  const candleData = useMemo(() => {
    if (!historyData?.candles || historyData.candles.length === 0) {
      return [] as ChartCandle[];
    }
    return convertToChartCandles(historyData.candles);
  }, [historyData]);

  const volumeData = useMemo(() => {
    if (!historyData?.candles || historyData.candles.length === 0) {
      return [] as ChartVolume[];
    }
    return convertToChartVolume(historyData.candles);
  }, [historyData]);

  // Build market table data from batch quotes (real data)
  const marketTableData = useMemo(() => {
    if (!batchQuotes?.quotes) {
      // Fallback to empty array - component will show loading
      return MOCK_SYMBOLS.map(symbol => ({
        symbol,
        name: symbol,
        last: '0.00',
        change: '0.00',
        changePct: '0.00',
        bid: '0.00',
        ask: '0.00',
        spread: '0.00',
        volume: 0,
        inWatchlist: watchlist.includes(symbol),
        sourceClass: 'C' as DataSourceClass,
      }));
    }

    // Create a map for quick lookup
    const quotes = batchQuotes?.quotes ?? [];
    const quoteMap = new Map<string, PriceQuote>(quotes.map((q: PriceQuote) => [q.symbol, q]));

    return MOCK_SYMBOLS.map(symbol => {
      const q = quoteMap.get(symbol);
      if (!q || parseFloat(q.last) === 0) {
        // No quote available for this symbol
        return {
          symbol,
          name: symbol,
          last: '0.00',
          change: '0.00',
          changePct: '0.00',
          bid: '0.00',
          ask: '0.00',
          spread: '0.00',
          volume: 0,
          inWatchlist: watchlist.includes(symbol),
          sourceClass: 'C' as DataSourceClass,
        };
      }

      const qTyped = q as PriceQuote;
      const last = parseFloat(qTyped.last);
      const bid = parseFloat(qTyped.bid);
      const ask = parseFloat(qTyped.ask);
      const change = last - bid; // Approximate change from bid
      const changePct = bid > 0 ? (change / bid) * 100 : 0;

      return {
        symbol,
        name: symbol,
        last: last.toFixed(2),
        change: change.toFixed(2),
        changePct: changePct.toFixed(2),
        bid: bid.toFixed(2),
        ask: ask.toFixed(2),
        spread: (ask - bid).toFixed(2),
        volume: qTyped.volume ?? 0,
        inWatchlist: watchlist.includes(symbol),
        sourceClass: 'C' as DataSourceClass,
      };
    });
  }, [batchQuotes, watchlist]);

  const handleSymbolClick = (symbol: string) => {
    setSelectedSymbol(symbol);
  };

  const toggleWatchlist = (symbol: string) => {
    setWatchlist(prev => prev.includes(symbol)
      ? prev.filter(s => s !== symbol)
      : [...prev, symbol]
    );
  };

  const isInWatchlist = (symbol: string) => watchlist.includes(symbol);

  // Data source classifications for display
  const quoteSourceClass: DataSourceClass = 'C'; // Paper trading = Class C
  const historySourceClass: DataSourceClass = historyData?.source === 'yahoo' ? 'B' : 'D';

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Markets</h1>
          <p className="text-text-muted mt-1">Real-time quotes, charts, and market data</p>
        </div>
        <div className="flex items-center gap-2">
          <DataSourceBadge sourceClass={quoteSourceClass} compact />
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              // Targeted React Query invalidation instead of full page reload
              // Query key format: ['market', 'quote', symbol, 'history', timeframe, limit]
              queryClient.invalidateQueries({ queryKey: ['market', 'quote', selectedSymbol, 'history'] });
              queryClient.invalidateQueries({ queryKey: ['market', 'quote', selectedSymbol] });
              queryClient.invalidateQueries({ queryKey: ['market', 'quotes', MOCK_SYMBOLS.sort().join(',')] });
            }}
          >
            <RefreshCw className="w-4 h-4 mr-1" aria-hidden="true" />
            Refresh
          </Button>
        </div>
      </div>

      {/* Main Layout: Chart + Watchlist/Market Table */}
      <div className={cn('grid gap-6', expandedChart ? 'grid-cols-1' : 'lg:grid-cols-3')}>
        {/* Chart Panel - 2/3 width or full width when expanded */}
        <div className={cn('lg:col-span-2 transition-all duration-300', expandedChart && 'lg:col-span-3')}>
          <Card variant="default" className={cn('h-full', expandedChart && 'lg:h-[calc(100vh-200px)]')}>
            <CardHeader className="flex flex-row items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <span className="text-lg font-bold text-text-primary" data-testid="selected-symbol">{selectedSymbol}</span>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => toggleWatchlist(selectedSymbol)}
                    aria-label={isInWatchlist(selectedSymbol) ? 'Remove from watchlist' : 'Add to watchlist'}
                    className={isInWatchlist(selectedSymbol) ? 'text-accent-yellow' : 'text-text-muted'}
                  >
                    <svg className={cn('w-5 h-5', isInWatchlist(selectedSymbol) && 'fill-current')} fill={isInWatchlist(selectedSymbol) ? 'currentColor' : 'none'} stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z" />
                    </svg>
                  </Button>
                </div>
                {quote && (
                  <div className="flex items-center gap-4 text-sm">
                    <span className="text-text-secondary">Last:</span>
                    <span className="font-mono font-medium text-text-primary">{parseFloat(quote.last).toFixed(2)}</span>
                    <span className={cn('font-mono font-medium', parseFloat(quote.last) >= parseFloat(quote.bid) ? 'text-accent-green' : 'text-accent-red')}>
                      {(() => {
                        const change = parseFloat(quote.last) - parseFloat(quote.bid);
                        const changePct = (parseFloat(quote.last) / parseFloat(quote.bid) - 1) * 100;
                        return `${change >= 0 ? '+' : ''}${change.toFixed(2)} (${changePct >= 0 ? '+' : ''}${changePct.toFixed(2)}%)`;
                      })()}
                    </span>
                    {/* Stale data indicator for quote */}
                    {isQuoteStale && (
                      <span className="flex items-center gap-1 text-xs text-accent-yellow/80" title="Quote data may be stale" data-testid="quote-stale-indicator" style={{ display: 'flex', visibility: 'visible' }}>
                        <WifiOff className="w-3 h-3" />
                        <span>Stale</span>
                      </span>
                    )}
                  </div>
                )}
              </div>
              <div className="flex items-center gap-2">
                <Select
                  options={TIMEFRAME_CONFIGS.map(tf => ({ value: tf.value, label: tf.label }))}
                  value={timeframe}
                  onChange={(value: string) => setTimeframe(value)}
                  className="w-24"
                  aria-label="Chart timeframe"
                />
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => setExpandedChart(!expandedChart)}
                  aria-label={expandedChart ? 'Minimize chart' : 'Expand chart'}
                >
                  {expandedChart ? <Minimize2 className="w-5 h-5" /> : <Maximize2 className="w-5 h-5" />}
                </Button>
              </div>
            </CardHeader>
            <CardContent className="p-0 h-full">
              {/* Loading state - show full loading on initial mount OR when no data exists */}
              {(showInitialLoading || forceInitialLoading || shouldShowInitialLoadingSync) || ((!hasInitialHistoryData && !hasInitialQuoteData) && (quoteLoading || historyLoading || quoteFetching || historyFetching)) ? (
                <div className="h-full flex items-center justify-center" data-testid="chart-full-loading">
                  <div className="flex flex-col items-center gap-3">
                    <svg className="animate-spin h-8 w-8 text-accent-blue" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                    </svg>
                    <span className="text-text-muted text-sm">Loading chart data...</span>
                  </div>
                </div>
              ) : (
                <ErrorBoundary
                  fallback={
                    <div className="h-full flex items-center justify-center">
                      <div className="text-center p-6">
                        <svg className="w-12 h-12 mx-auto mb-4 text-accent-red/50" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                        </svg>
                        <p className="text-text-muted">Failed to load chart</p>
                      </div>
                    </div>
                  }
                >
                  <CandlestickChart
                    data={candleData}
                    volumeData={volumeData}
                    // currentQuote removed - historical candlesticks show pure Yahoo Finance OHLC only
                    // Paper trading quotes displayed separately in UI
                    symbol={selectedSymbol}
                    height={expandedChart ? 600 : 450}
                    timeframe={timeframe}
                    onTimeframeChange={setTimeframe}
                    loading={historyFetching} // Only show loading overlay during background fetch for historical data
                    error={historyError ? historyError.message : null}
                  />
                </ErrorBoundary>
              )}
            </CardContent>
          </Card>

          {/* Data Source Attribution for Chart */}
          <div className="mt-3 flex items-center justify-between text-xs text-text-muted">
            <div className="flex items-center gap-3">
              <DataSourceBadge sourceClass={historySourceClass} compact />
              <span>Chart data: {historyData?.source === 'yahoo' ? 'Yahoo Finance (15-min delay)' : 'Demo data'}</span>
              {historyData && (
                <span className="flex items-center gap-1">
                  <span>•</span>
                  <span>{historyData.count} candles</span>
                  <span>•</span>
                  <span>Fetched: {new Date(historyData.fetched_at).toLocaleTimeString()}</span>
                </span>
              )}
            </div>
            <div className="flex items-center gap-3">
              <DataSourceBadge sourceClass={quoteSourceClass} compact />
              <span>Live quote: Paper Trading Engine (simulated)</span>
              {quote && (
                <span className="flex items-center gap-1">
                  <span>•</span>
                  <span>Updated: {new Date(quote.timestamp).toLocaleTimeString()}</span>
                </span>
              )}
              {/* Last successful update timestamp for quote */}
              {lastQuoteUpdate && (
                <span className="flex items-center gap-1 ml-2" data-testid="quote-last-update">
                  <Clock className="w-3 h-3" />
                  <span className="text-text-muted">Last refresh: {lastQuoteUpdate.toLocaleTimeString()}</span>
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Side Panel: Search + Watchlist + Market Table */}
        {!expandedChart && (
          <div className="space-y-6 lg:col-span-1">
            {/* Search & Symbol Selector */}
            <Card variant="default">
              <CardHeader>
                <CardTitle>Symbol Search</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <Input
                  type="search"
                  placeholder="Search symbols..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  leftIcon={<Search className="w-4 h-4" aria-hidden="true" />}
                />

                <div className="max-h-60 overflow-y-auto space-y-1">
                  {MOCK_SYMBOLS
                    .filter(s => s.toLowerCase().includes(searchQuery.toLowerCase()))
                    .slice(0, 20)
                    .map(symbol => (
                    <button
                      key={symbol}
                      onClick={() => handleSymbolClick(symbol)}
                      className={cn(
                        'w-full px-3 py-2 rounded-lg text-left transition-colors flex items-center justify-between',
                        selectedSymbol === symbol
                          ? 'bg-accent-blue/10 text-accent-blue border border-accent-blue/20'
                          : 'text-text-secondary hover:text-text-primary hover:bg-bg-tertiary'
                      )}
                    >
                      <span className="font-medium">{symbol}</span>
                      {isInWatchlist(symbol) && (
                        <svg className="w-4 h-4 text-accent-yellow fill-current" viewBox="0 0 24 24" aria-hidden="true">
                          <path d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z" />
                        </svg>
                      )}
                    </button>
                  ))}
                </div>
              </CardContent>
            </Card>

            {/* Watchlist - now uses real batch quotes */}
            <Card variant="default">
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>Watchlist</CardTitle>
                <span className="text-sm text-text-muted">{watchlist.length} symbols</span>
              </CardHeader>
              <CardContent>
                {watchlist.length > 0 ? (
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {watchlist.map(symbol => {
                      const data = marketTableData.find(d => d.symbol === symbol);
                      if (!data) return null;

                      return (
                        <button
                          key={symbol}
                          onClick={() => handleSymbolClick(symbol)}
                          className={cn(
                            'w-full px-3 py-2 rounded-lg transition-colors flex items-center justify-between',
                            selectedSymbol === symbol
                              ? 'bg-accent-blue/10 text-accent-blue'
                              : 'hover:bg-bg-tertiary'
                          )}
                        >
                          <div className="flex items-center gap-2">
                            <span className="font-medium">{symbol}</span>
                            <DataSourceBadge sourceClass={data.sourceClass} compact />
                            {data && (
                              <span className={cn(
                                'text-xs font-mono font-medium px-2 py-0.5 rounded',
                                parseFloat(data.changePct) >= 0 ? 'bg-accent-green/20 text-accent-green' : 'bg-accent-red/20 text-accent-red'
                              )}>
                                {parseFloat(data.changePct) >= 0 ? '+' : ''}{parseFloat(data.changePct).toFixed(2)}%
                              </span>
                            )}
                          </div>
                          {data && (
                            <span className="font-mono text-text-primary">{parseFloat(data.last).toFixed(2)}</span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <div className="text-center py-8 text-text-muted">
                    <BarChart2 className="w-10 h-10 mx-auto mb-2 opacity-50" aria-hidden="true" />
                    <p className="text-sm">No symbols in watchlist</p>
                    <p className="text-xs mt-1">Click the star icon on any symbol to add</p>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Quick Account Actions */}
            {accounts.length > 0 && (
              <Card variant="default">
                <CardHeader>
                  <CardTitle>Quick Trade</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Select
                    label="Account"
                    options={accounts.map(a => ({ value: a.id, label: `${a.name} (${a.id.slice(0,8)}...)` }))}
                    placeholder="Select account"
                    value={orderForm.accountId || accounts[0]?.id || ''}
                    onChange={(value: string) => setOrderForm(prev => ({ ...prev, accountId: value }))}
                    data-testid="account-select"
                  />
                  <div className="flex items-center gap-2 text-xs text-accent-yellow/80">
                    <AlertCircle className="w-3 h-3" />
                    <span>Order book prices are SIMULATED (Paper Trading Engine)</span>
                  </div>
                  <Select
                    label="Order Type"
                    value={orderForm.order_type}
                    options={[
                      { value: OrderType.MARKET, label: 'Market' },
                      { value: OrderType.LIMIT, label: 'Limit' },
                      { value: OrderType.STOP, label: 'Stop' },
                      { value: OrderType.STOP_LIMIT, label: 'Stop Limit' },
                    ]}
                    onChange={(value: string) => setOrderForm(prev => ({ ...prev, order_type: value as OrderType }))}
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      label="Quantity"
                      type="number"
                      placeholder="100"
                      value={orderForm.quantity}
                      onChange={(e) => setOrderForm(prev => ({ ...prev, quantity: e.target.value }))}
                    />
                    <Input
                      label="Limit Price"
                      type="number"
                      placeholder="0.00"
                      value={orderForm.limit_price}
                      onChange={(e) => setOrderForm(prev => ({ ...prev, limit_price: e.target.value }))}
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <Button
                      variant="success"
                      className="w-full"
                      data-testid="buy-button"
                      onClick={async (e) => {
                        e.preventDefault();
                        if (!orderForm.accountId || !selectedSymbol || !orderForm.quantity) return;
                        console.log('Buy order - Account ID:', orderForm.accountId, 'Symbol:', selectedSymbol, 'Quantity:', orderForm.quantity);
                        setOrderSubmitting(true);
                        try {
                          await createOrderMutation.mutateAsync({
                            symbol: selectedSymbol,
                            side: OrderSide.BUY,
                            order_type: orderForm.order_type,
                            quantity: orderForm.quantity,
                            limit_price: orderForm.limit_price || undefined,
                            stop_price: orderForm.stop_price || undefined,
                            time_in_force: orderForm.time_in_force,
                          }, {
                            onError: (error) => {
                              console.error('Buy order failed:', error);
                              alert(`Buy order failed: ${error.message}`);
                            }
                          });
                        } finally {
                          setOrderSubmitting(false);
                        }
                      }}
                      disabled={orderSubmitting || !orderForm.accountId || !selectedSymbol || !orderForm.quantity}
                    >
                      {orderSubmitting ? (
                        <>
                          <Loader2 className="w-4 h-4 mr-1 animate-spin" aria-hidden="true" />
                          Submitting...
                        </>
                      ) : (
                        <>
                          <TrendingUp className="w-4 h-4 mr-1" aria-hidden="true" />
                          Buy
                        </>
                      )}
                    </Button>
                    <Button
                      variant="danger"
                      className="w-full"
                      data-testid="sell-button"
                      onClick={async (e) => {
                        e.preventDefault();
                        if (!orderForm.accountId || !selectedSymbol || !orderForm.quantity) return;
                        console.log('Sell order - Account ID:', orderForm.accountId, 'Symbol:', selectedSymbol, 'Quantity:', orderForm.quantity);
                        setOrderSubmitting(true);
                        try {
                          await createOrderMutation.mutateAsync({
                            symbol: selectedSymbol,
                            side: OrderSide.SELL,
                            order_type: orderForm.order_type,
                            quantity: orderForm.quantity,
                            limit_price: orderForm.limit_price || undefined,
                            stop_price: orderForm.stop_price || undefined,
                            time_in_force: orderForm.time_in_force,
                          }, {
                            onError: (error) => {
                              console.error('Sell order failed:', error);
                              alert(`Sell order failed: ${error.message}`);
                            }
                          });
                        } finally {
                          setOrderSubmitting(false);
                        }
                      }}
                      disabled={orderSubmitting || !orderForm.accountId || !selectedSymbol || !orderForm.quantity}
                    >
                      {orderSubmitting ? (
                        <>
                          <Loader2 className="w-4 h-4 mr-1 animate-spin" aria-hidden="true" />
                          Submitting...
                        </>
                      ) : (
                        <>
                          <TrendingDown className="w-4 h-4 mr-1" aria-hidden="true" />
                          Sell
                        </>
                      )}
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        )}
      </div>

      {/* Market Data Table - Full Width Below - Now uses REAL batch quotes */}
      <Card variant="default">
        <CardHeader>
          <div className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Market Overview</CardTitle>
              <CardDescription>Real-time quotes for major symbols (Paper Trading Engine - Simulated)</CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <DataSourceBadge sourceClass="C" compact />
              {/* Last successful update timestamp for batch quotes */}
              {lastBatchUpdate && (
                <span className="flex items-center gap-1 text-xs text-text-muted" data-testid="batch-last-update">
                  <Clock className="w-3 h-3" />
                  <span>Last refresh: {lastBatchUpdate.toLocaleTimeString()}</span>
                </span>
              )}
              {/* Stale data indicator for batch */}
              {isBatchStale && (
                <span className="flex items-center gap-1 text-xs text-accent-yellow/80" title="Market data may be stale" data-testid="batch-stale-indicator" style={{ display: 'flex', visibility: 'visible' }}>
                  <WifiOff className="w-3 h-3" />
                  <span>Stale</span>
                </span>
              )}
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {/* Loading state - show full loading on initial mount OR when no data exists */}
          {(showInitialLoading || forceInitialLoading || shouldShowInitialLoadingSync || !hasInitialBatchData) ? (
            <div className="flex items-center justify-center py-12" data-testid="table-full-loading">
              <div className="flex flex-col items-center gap-3">
                <svg className="animate-spin h-8 w-8 text-accent-blue" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                </svg>
                <span className="text-text-muted text-sm">Loading market data...</span>
              </div>
            </div>
          ) : (
            <Table
              columns={[
                { key: 'symbol', header: 'Symbol', accessor: (r) => (
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{r.symbol}</span>
                    <DataSourceBadge sourceClass={r.sourceClass} compact />
                  </div>
                ), width: '100px' },
                { key: 'last', header: 'Last', accessor: (r) => formatCurrency(r.last), align: 'right', width: '100px' },
                { key: 'change', header: 'Change', accessor: (r) => (
                  <span className={cn('font-mono', parseFloat(r.change) >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                    {parseFloat(r.change) >= 0 ? '+' : ''}{parseFloat(r.change).toFixed(2)}
                  </span>
                ), align: 'right', width: '100px' },
                { key: 'changePct', header: 'Change %', accessor: (r) => (
                  <span className={cn('font-mono', parseFloat(r.changePct) >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                    {parseFloat(r.changePct) >= 0 ? '+' : ''}{formatPercentage(r.changePct, 2)}
                  </span>
                ), align: 'right', width: '110px' },
                { key: 'bid', header: 'Bid', accessor: (r) => (
                  <div className="flex items-center justify-end gap-1">
                    <span className="font-mono text-accent-green">{formatCurrency(r.bid)}</span>
                    <span className="text-[10px] text-accent-yellow/70">SIM</span>
                  </div>
                ), align: 'right', width: '100px' },
                { key: 'ask', header: 'Ask', accessor: (r) => (
                  <div className="flex items-center justify-end gap-1">
                    <span className="font-mono text-accent-red">{formatCurrency(r.ask)}</span>
                    <span className="text-[10px] text-accent-yellow/70">SIM</span>
                  </div>
                ), align: 'right', width: '100px' },
                { key: 'spread', header: 'Spread', accessor: (r) => formatCurrency(r.spread), align: 'right', width: '90px' },
                { key: 'volume', header: 'Volume', accessor: (r) => formatNumber(r.volume), align: 'right', width: '120px' },
                { key: 'inWatchlist', header: '', accessor: (r) => r.inWatchlist ? (
                  <svg className="w-4 h-4 text-accent-yellow fill-current mx-auto" viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z" />
                  </svg>
                ) : (
                  <button
                    onClick={(e) => { e.stopPropagation(); toggleWatchlist(r.symbol); }}
                    className="p-1 text-text-muted hover:text-accent-yellow transition-colors"
                    aria-label="Add to watchlist"
                  >
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976-2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z" />
                    </svg>
                  </button>
                ), align: 'center', width: '40px' },
              ]}
              data={marketTableData}
              keyExtractor={(r) => r.symbol}
              striped
              hoverable
              compact
              onRowClick={(row) => handleSymbolClick(row.symbol)}
            />
          )}
        </CardContent>
      </Card>

      {/* Data Source Legend */}
      <Card variant="outlined" className="border-border-primary/50">
        <CardContent className="pt-4">
          <h4 className="text-sm font-medium text-text-secondary mb-3">Data Source Classification</h4>
          <div className="flex flex-wrap gap-3">
            <DataSourceBadge sourceClass="A" />
            <DataSourceBadge sourceClass="B" />
            <DataSourceBadge sourceClass="C" />
            <DataSourceBadge sourceClass="D" />
          </div>
          <p className="text-xs text-text-muted mt-2">
            This page displays: Chart data = <strong className="text-text-primary">Class B (Yahoo Finance, delayed)</strong> |
            Live quotes & tables = <strong className="text-text-primary">Class C (Paper Trading Engine, simulated)</strong>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}