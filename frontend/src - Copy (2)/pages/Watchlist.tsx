/** Watchlist Page */

import { useState, useMemo } from 'react';
import { useQueries } from '@tanstack/react-query';
import { useAccounts } from '@api/hooks';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Table } from '@/components/ui/Table';
import { Badge } from '@/components/ui/Badge';
import { formatCurrency, formatNumber, formatPercentage } from '@api/client';
import {
  Search,
  Plus,
  TrendingUp,
  TrendingDown,
  ArrowUpRight,
  Star,
  StarOff,
  ChevronLeft,
  ExternalLink
} from 'lucide-react';
import { cn } from '@utils/cn';
import { queryKeys } from '@api/queryClient';
import { api } from '@api/client';
import type { PriceQuote } from '@/types/api';
import type { AxiosResponse } from 'axios';

// Available symbols for adding to watchlist
const AVAILABLE_SYMBOLS = [
  'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'TSLA', 'NVDA', 'JPM', 'V', 'JNJ',
  'WMT', 'PG', 'MA', 'UNH', 'HD', 'BAC', 'XOM', 'CVX', 'PFE', 'KO',
  'PEP', 'ABT', 'TMO', 'COST', 'AVGO', 'ACN', 'MRK', 'NFLX', 'ADBE', 'CRM',
  'INTC', 'CSCO', 'QCOM', 'TXN', 'AMD', 'HON', 'UPS', 'LOW', 'SBUX', 'MDT',
  'AMGN', 'GILD', 'PYPL', 'NOW', 'INTU', 'ISRG', 'BKNG', 'ADP', 'SYK', 'VRTX',
];

// Default watchlist symbols
const DEFAULT_WATCHLIST = ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA'];

interface WatchlistRow {
  index: number;
  symbol: string;
  last: string;
  change: string;
  changePct: string;
  bid: string;
  ask: string;
  spread: string;
  high: string;
  low: string;
  volume: string;
  hasPosition: boolean;
  positionQty: number;
  positionValue: string;
  unrealizedPnl: string;
  isLoading: boolean;
}

interface SortConfig {
  key: string;
  direction: 'asc' | 'desc';
}

export function Watchlist() {
  const [watchlist, setWatchlist] = useState<string[]>(() => {
    const saved = localStorage.getItem('watchlist');
    return saved ? JSON.parse(saved) : DEFAULT_WATCHLIST;
  });
  const [searchQuery, setSearchQuery] = useState('');
  const [showAddModal, setShowAddModal] = useState(false);
  const [sortConfig] = useState<SortConfig>({
    key: 'symbol',
    direction: 'asc'
  });

  const { data: accounts = [] } = useAccounts(true);

  // Save watchlist to localStorage
  const saveWatchlist = (list: string[]) => {
    setWatchlist(list);
    localStorage.setItem('watchlist', JSON.stringify(list));
  };

  // Add symbol to watchlist
  const addToWatchlist = (symbol: string) => {
    const upperSymbol = symbol.toUpperCase();
    if (!watchlist.includes(upperSymbol) && AVAILABLE_SYMBOLS.includes(upperSymbol)) {
      saveWatchlist([...watchlist, upperSymbol]);
    }
    setShowAddModal(false);
    setSearchQuery('');
  };

  // Remove symbol from watchlist
  const removeFromWatchlist = (symbol: string) => {
    saveWatchlist(watchlist.filter(s => s !== symbol));
  };

  // Reorder watchlist
  const moveSymbol = (symbol: string, direction: 'up' | 'down') => {
    const index = watchlist.indexOf(symbol);
    if (direction === 'up' && index > 0) {
      const newList = [...watchlist];
      [newList[index], newList[index - 1]] = [newList[index - 1], newList[index]];
      saveWatchlist(newList);
    } else if (direction === 'down' && index < watchlist.length - 1) {
      const newList = [...watchlist];
      [newList[index], newList[index + 1]] = [newList[index + 1], newList[index]];
      saveWatchlist(newList);
    }
  };

  // Fetch quotes for all watchlist symbols using useQueries (parallel queries)
  // This respects React Hooks rules by calling hooks at the top level
  const quoteQueries = useQueries({
    queries: watchlist.map(symbol => ({
      queryKey: queryKeys.market.quote(symbol),
      queryFn: () => api.market.getQuote(symbol),
      enabled: !!symbol,
      refetchInterval: 2000,
      select: (response: AxiosResponse<PriceQuote>) => response.data,
    })),
  });

  // Extract quote data and loading states
  const quotes = useMemo(() => watchlist.map((symbol, index) => ({
    symbol,
    quote: quoteQueries[index]?.data,
    isLoading: quoteQueries[index]?.isLoading ?? false,
    isError: quoteQueries[index]?.isError ?? false,
    error: quoteQueries[index]?.error,
  })), [watchlist, quoteQueries]);

  // Combine quote data with watchlist
  const watchlistData = useMemo(() => watchlist.map((symbol, index) => {
    const quoteData = quotes.find(q => q.symbol === symbol);
    const quote = quoteData?.quote;
    const isLoading = quoteData?.isLoading;

    const last = quote?.last ? parseFloat(quote.last) : 0;
    const bid = quote?.bid ? parseFloat(quote.bid) : 0;
    const ask = quote?.ask ? parseFloat(quote.ask) : 0;
    const high = last; // Not available from API, use last as fallback
    const low = last; // Not available from API, use last as fallback
    const volume = 0; // Not available from API

    // Mock change values since API doesn't provide them
    const change = 0;
    const changePct = 0;

    // Mock position data - in real app, would come from positions API
    const hasPosition = Math.random() > 0.7;
    const positionQty = hasPosition ? Math.floor(Math.random() * 500) + 10 : 0;
    const positionValue = hasPosition ? positionQty * last : 0;
    const unrealizedPnl = hasPosition ? (Math.random() - 0.3) * positionValue * 0.1 : 0;

    return {
      index: index + 1,
      symbol,
      last: last.toFixed(2),
      change: change.toFixed(2),
      changePct: changePct.toFixed(2),
      bid: bid.toFixed(2),
      ask: ask.toFixed(2),
      spread: (ask - bid).toFixed(2),
      high: high.toFixed(2),
      low: low.toFixed(2),
      volume: formatNumber(volume),
      hasPosition,
      positionQty,
      positionValue: positionValue.toFixed(2),
      unrealizedPnl: unrealizedPnl.toFixed(2),
      isLoading,
    } as WatchlistRow;
  }), [watchlist, quotes]);

  // Sort data
  const sortedData = useMemo(() => [...watchlistData].sort((a: WatchlistRow, b: WatchlistRow) => {
    const aVal = a[sortConfig.key as keyof WatchlistRow];
    const bVal = b[sortConfig.key as keyof WatchlistRow];
    if (aVal === bVal) return 0;
    const direction = sortConfig.direction === 'asc' ? 1 : -1;
    if (typeof aVal === 'string' && typeof bVal === 'string') {
      return aVal > bVal ? direction : -direction;
    }
    if (typeof aVal === 'number' && typeof bVal === 'number') {
      return aVal > bVal ? direction : -direction;
    }
    return 0;
  }), [watchlistData, sortConfig]);

  // Filter available symbols for add modal
  const filteredAvailableSymbols = AVAILABLE_SYMBOLS
    .filter(s => !watchlist.includes(s))
    .filter(s => s.toLowerCase().includes(searchQuery.toLowerCase()));

  // Summary stats
  const totalValue = watchlistData.reduce((sum, item) => sum + parseFloat(item.last), 0);
  const totalChange = watchlistData.reduce((sum, item) => sum + parseFloat(item.change), 0);
  const totalPnl = watchlistData.reduce((sum, item) => sum + parseFloat(item.unrealizedPnl), 0);
  const gainers = watchlistData.filter(item => parseFloat(item.changePct) > 0).length;
  const losers = watchlistData.filter(item => parseFloat(item.changePct) < 0).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Watchlist</h1>
          <p className="text-text-muted mt-1">Track your favorite symbols and monitor positions</p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={() => window.location.reload()}>
            <ExternalLink className="w-4 h-4 mr-1" aria-hidden="true" />
            Refresh
          </Button>
          <Button onClick={() => setShowAddModal(true)}>
            <Plus className="w-4 h-4 mr-1" aria-hidden="true" />
            Add Symbol
          </Button>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Symbols</p>
                <p className="text-2xl font-bold text-text-primary">{watchlist.length}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-blue/10 flex items-center justify-center">
                <Star className="w-5 h-5 text-accent-blue" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Total Value</p>
                <p className="text-2xl font-bold text-text-primary">{formatCurrency(totalValue.toFixed(2))}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-green/10 flex items-center justify-center">
                <TrendingUp className="w-5 h-5 text-accent-green" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Day Change</p>
                <p className={cn('text-2xl font-bold', totalChange >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                  {totalChange >= 0 ? '+' : ''}{formatCurrency(totalChange.toFixed(2))}
                </p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-yellow/10 flex items-center justify-center">
                <ArrowUpRight className="w-5 h-5 text-accent-yellow" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Unrealized P&L</p>
                <p className={cn('text-2xl font-bold', totalPnl >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                  {totalPnl >= 0 ? '+' : ''}{formatCurrency(totalPnl.toFixed(2))}
                </p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-purple/10 flex items-center justify-center">
                <ArrowUpRight className="w-5 h-5 text-accent-purple" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Gainers / Losers</p>
                <p className="text-2xl font-bold text-text-primary">
                  <span className="text-accent-green">{gainers}</span> / <span className="text-accent-red">{losers}</span>
                </p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-orange/10 flex items-center justify-center">
                <TrendingUp className="w-5 h-5 text-accent-orange" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Main Watchlist Table */}
      <Card variant="default">
        <CardHeader>
          <CardTitle>Watchlist Symbols</CardTitle>
          <CardDescription>Drag to reorder • Click row for details • Star to remove</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {sortedData.length > 0 ? (
            <Table
              columns={[
                {
                  key: 'index',
                  header: '#',
                  accessor: (r) => (
                    <div className="flex items-center gap-2">
                      <span className="text-text-muted font-mono">{r.index}</span>
                      <div className="flex flex-col" onClick={(e) => e.stopPropagation()}>
                        <button
                          onClick={(e) => { e.stopPropagation(); moveSymbol(r.symbol, 'up'); }}
                          className="p-0.5 text-text-muted hover:text-text-primary"
                          aria-label="Move up"
                          disabled={r.index === 1}
                        >
                          <ChevronLeft className="w-3 h-3 rotate-90" aria-hidden="true" />
                        </button>
                        <button
                          onClick={(e) => { e.stopPropagation(); moveSymbol(r.symbol, 'down'); }}
                          className="p-0.5 text-text-muted hover:text-text-primary"
                          aria-label="Move down"
                          disabled={r.index === watchlist.length}
                        >
                          <ChevronLeft className="w-3 h-3 -rotate-90" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  ),
                  width: '60px',
                  align: 'center'
                },
                {
                  key: 'symbol',
                  header: 'Symbol',
                  accessor: (r) => (
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-text-primary">{r.symbol}</span>
                      {r.hasPosition && (
                        <Badge variant="success" size="sm">Position</Badge>
                      )}
                      <button
                        onClick={(e) => { e.stopPropagation(); removeFromWatchlist(r.symbol); }}
                        className="p-1 text-text-muted hover:text-accent-red transition-colors"
                        aria-label="Remove from watchlist"
                      >
                        <Star className="w-4 h-4 fill-current text-accent-yellow" aria-hidden="true" />
                      </button>
                    </div>
                  ),
                  width: '120px'
                },
                {
                  key: 'last',
                  header: 'Last',
                  accessor: (r) => <span className="font-mono font-medium text-text-primary">{formatCurrency(r.last)}</span>,
                  align: 'right',
                  width: '100px',
                  sortable: true,
                },
                {
                  key: 'change',
                  header: 'Change',
                  accessor: (r) => (
                    <span className={cn('font-mono', parseFloat(r.change) >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {parseFloat(r.change) >= 0 ? '+' : ''}{formatCurrency(r.change)}
                    </span>
                  ),
                  align: 'right',
                  width: '100px',
                  sortable: true,
                },
                {
                  key: 'changePct',
                  header: 'Change %',
                  accessor: (r) => (
                    <span className={cn('font-mono font-medium', parseFloat(r.changePct) >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {parseFloat(r.changePct) >= 0 ? '+' : ''}{formatPercentage(r.changePct, 2)}
                    </span>
                  ),
                  align: 'right',
                  width: '110px',
                  sortable: true,
                },
                {
                  key: 'bid',
                  header: 'Bid',
                  accessor: (r) => <span className="font-mono text-text-secondary">{formatCurrency(r.bid)}</span>,
                  align: 'right',
                  width: '100px'
                },
                {
                  key: 'ask',
                  header: 'Ask',
                  accessor: (r) => <span className="font-mono text-text-secondary">{formatCurrency(r.ask)}</span>,
                  align: 'right',
                  width: '100px'
                },
                {
                  key: 'spread',
                  header: 'Spread',
                  accessor: (r) => <span className="font-mono text-text-muted">{formatCurrency(r.spread)}</span>,
                  align: 'right',
                  width: '90px'
                },
                {
                  key: 'high',
                  header: 'High',
                  accessor: (r) => <span className="font-mono text-text-secondary">{formatCurrency(r.high)}</span>,
                  align: 'right',
                  width: '100px'
                },
                {
                  key: 'low',
                  header: 'Low',
                  accessor: (r) => <span className="font-mono text-text-secondary">{formatCurrency(r.low)}</span>,
                  align: 'right',
                  width: '100px'
                },
                {
                  key: 'volume',
                  header: 'Volume',
                  accessor: (r) => <span className="font-mono text-text-secondary">{r.volume}</span>,
                  align: 'right',
                  width: '120px',
                  sortable: true,
                },
                {
                  key: 'positionValue',
                  header: 'Position Value',
                  accessor: (r) => r.hasPosition ? (
                    <span className="font-mono font-medium text-text-primary">{formatCurrency(r.positionValue)}</span>
                  ) : (
                    <span className="text-text-muted">—</span>
                  ),
                  align: 'right',
                  width: '130px'
                },
                {
                  key: 'unrealizedPnl',
                  header: 'Unrealized P&L',
                  accessor: (r) => r.hasPosition ? (
                    <span className={cn('font-mono font-medium', parseFloat(r.unrealizedPnl) >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {parseFloat(r.unrealizedPnl) >= 0 ? '+' : ''}{formatCurrency(r.unrealizedPnl)}
                    </span>
                  ) : (
                    <span className="text-text-muted">—</span>
                  ),
                  align: 'right',
                  width: '140px',
                  sortable: true,
                },
              ]}
              data={sortedData}
              keyExtractor={(r: WatchlistRow) => r.symbol}
              striped
              hoverable
              compact
              loading={sortedData.some(d => d.isLoading)}
            />
          ) : (
            <div className="flex flex-col items-center justify-center py-16 text-center">
              <StarOff className="w-16 h-16 text-text-muted mb-4" aria-hidden="true" />
              <h3 className="text-lg font-medium text-text-primary mb-1">Watchlist is empty</h3>
              <p className="text-text-muted mb-4">Add symbols to start tracking them</p>
              <Button onClick={() => setShowAddModal(true)}>
                <Plus className="w-4 h-4 mr-1" aria-hidden="true" />
                Add Symbol
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Quick Actions */}
      <Card variant="default">
        <CardHeader>
          <CardTitle>Quick Actions</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-3">
            {accounts.length > 0 && (
              <>
                <Select
                  label="Account"
                  options={accounts.map(a => ({ value: a.id, label: `${a.name} (${a.id.slice(0,8)}...)` }))}
                  placeholder="Select account"
                  className="w-64"
                />
                <Button variant="ghost" size="sm">
                  <TrendingUp className="w-4 h-4 mr-1" aria-hidden="true" />
                  Buy Selected
                </Button>
                <Button variant="ghost" size="sm">
                  <TrendingDown className="w-4 h-4 mr-1" aria-hidden="true" />
                  Sell Selected
                </Button>
              </>
            )}
            <Button variant="ghost" size="sm" onClick={() => setShowAddModal(true)}>
              <Plus className="w-4 h-4 mr-1" aria-hidden="true" />
              Add Symbol
            </Button>
            <Button variant="ghost" size="sm">
              <ExternalLink className="w-4 h-4 mr-1" aria-hidden="true" />
              Export Watchlist
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Add Symbol Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={() => setShowAddModal(false)}>
          <Card variant="elevated" className="w-full max-w-md mx-4" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <CardTitle>Add Symbol to Watchlist</CardTitle>
              <CardDescription>Search and select symbols to add</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <Input
                type="search"
                placeholder="Search symbols (e.g., AAPL)..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                leftIcon={<Search className="w-4 h-4" aria-hidden="true" />}
                autoFocus
              />

              <div className="max-h-60 overflow-y-auto space-y-1">
                {filteredAvailableSymbols.length > 0 ? (
                  filteredAvailableSymbols.slice(0, 50).map(symbol => (
                    <button
                      key={symbol}
                      onClick={() => addToWatchlist(symbol)}
                      className="w-full px-3 py-2 rounded-lg text-left hover:bg-bg-tertiary transition-colors flex items-center justify-between"
                    >
                      <span className="font-medium">{symbol}</span>
                      <Plus className="w-4 h-4 text-text-muted" aria-hidden="true" />
                    </button>
                  ))
                ) : (
                  <div className="text-center py-8 text-text-muted">
                    <p className="text-sm">No matching symbols found</p>
                  </div>
                )}
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Button variant="ghost" onClick={() => setShowAddModal(false)}>Cancel</Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}