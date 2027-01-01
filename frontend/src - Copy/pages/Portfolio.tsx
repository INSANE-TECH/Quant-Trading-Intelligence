/** Portfolio Page */

import { useState, useMemo, useEffect } from 'react';
import { useAccounts, usePortfolioData, usePositions } from '@api/hooks';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@components/ui/Card';
import { Button } from '@components/ui/Button';
import { Select } from '@components/ui/Select';
import { Table } from '@components/ui/Table';
import { Badge } from '@components/ui/Badge';
import { Input } from '@components/ui/Input';
import { formatCurrency, formatPercentage, formatNumber } from '@api/client';
import {
  PieChart,
  TrendingUp,
  DollarSign,
  Wallet,
  RefreshCw,
  Download,
  BarChart2,
  Activity,
  Shield,
  CheckCircle,
  XCircle,
  Info,
  Send
} from 'lucide-react';
import { cn } from '@utils/cn';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  AreaChart, Area, PieChart as RechartsPieChart, Pie, Cell
} from 'recharts';

// Helper to parse decimal strings from API
const parseDecimal = (value: string): number => parseFloat(value) || 0;

// Sector colors for visualization (since API doesn't provide sectors)
const SECTOR_COLORS: Record<string, string> = {
  'Technology': '#3b82f6',
  'Healthcare': '#10b981',
  'Financial Services': '#f59e0b',
  'Consumer Cyclical': '#8b5cf6',
  'Industrial': '#ec4899',
  'Energy': '#ef4444',
  'Real Estate': '#06b6d4',
  'Other': '#888888',
};

// Mock sector mapping for symbols (in real app, this would come from a reference data API)
const SYMBOL_SECTORS: Record<string, string> = {
  'AAPL': 'Technology', 'MSFT': 'Technology', 'GOOGL': 'Technology', 'AMZN': 'Consumer Cyclical',
  'NVDA': 'Technology', 'META': 'Technology', 'TSLA': 'Consumer Cyclical', 'JPM': 'Financial Services',
  'JNJ': 'Healthcare', 'V': 'Financial Services', 'PG': 'Consumer Cyclical', 'UNH': 'Healthcare',
  'HD': 'Consumer Cyclical', 'MA': 'Financial Services', 'BAC': 'Financial Services',
  'XOM': 'Energy', 'CVX': 'Energy', 'COP': 'Energy',
  'WMT': 'Consumer Cyclical', 'KO': 'Consumer Cyclical', 'PEP': 'Consumer Cyclical',
  'PFE': 'Healthcare', 'MRK': 'Healthcare', 'ABBV': 'Healthcare',
  'CAT': 'Industrial', 'BA': 'Industrial', 'HON': 'Industrial',
  'SPY': 'Other', 'QQQ': 'Technology', 'IWM': 'Other',
};

const getSector = (symbol: string): string => SYMBOL_SECTORS[symbol] || 'Other';

const generatePerformanceData = () => {
  const data = [];
  let value = 95000;
  let date = new Date('2024-01-01');

  for (let i = 0; i < 365; i++) {
    const dailyReturn = (Math.random() - 0.48) * 0.02;
    value *= (1 + dailyReturn);
    if (i % 7 === 0) {
      data.push({ date: date.toISOString().split('T')[0], value: Math.round(value) });
    }
    date = new Date(date.getTime() + 24 * 60 * 60 * 1000);
  }

  return data;
};

const performanceData = generatePerformanceData();

const generateBenchmarkData = () => {
  const data = [];
  let value = 100000;
  let date = new Date('2024-01-01');

  for (let i = 0; i < 365; i++) {
    const dailyReturn = (Math.random() - 0.5) * 0.015;
    value *= (1 + dailyReturn);
    if (i % 7 === 0) {
      data.push({ date: date.toISOString().split('T')[0], value: Math.round(value) });
    }
    date = new Date(date.getTime() + 24 * 60 * 60 * 1000);
  }

  return data;
};

const benchmarkData = generateBenchmarkData();

export function Portfolio() {
  const [selectedAccountId, setSelectedAccountId] = useState<string>('');
  const [viewMode, setViewMode] = useState<'overview' | 'positions' | 'performance' | 'allocation'>('overview');
  const [timeRange, setTimeRange] = useState<'1M' | '3M' | '6M' | '1Y' | 'ALL'>('1Y');
  const [showTransferModal, setShowTransferModal] = useState(false);
  const [transferForm, setTransferForm] = useState({
    from_account: '',
    to_account: '',
    amount: 0,
    currency: 'USD',
  });

  const { data: accounts = [] } = useAccounts(true);
  const portfolioData = usePortfolioData(selectedAccountId || '', true);
  const { data: positions = [] } = usePositions(selectedAccountId, true);

  // Initialize selected account
  useEffect(() => {
    if (!selectedAccountId && accounts.length > 0) {
      setSelectedAccountId(accounts[0].id);
    }
  }, [accounts, selectedAccountId]);

  const selectedAccount = accounts.find(a => a.id === selectedAccountId);

  // Transform positions to include computed fields
  const accountPositions = useMemo(() => {
    return positions.map((p: {
      id: string;
      symbol: string;
      quantity: string;
      avg_entry_price: string;
      current_price: string;
      market_value: string;
      total_cost_basis: string;
      unrealized_pnl: string;
      realized_pnl: string;
    }) => {
      const quantity = parseDecimal(p.quantity);
      const avgEntryPrice = parseDecimal(p.avg_entry_price);
      const currentPrice = parseDecimal(p.current_price);
      const marketValue = parseDecimal(p.market_value);
      const totalCostBasis = parseDecimal(p.total_cost_basis);
      const unrealizedPnl = parseDecimal(p.unrealized_pnl);
      const realizedPnl = parseDecimal(p.realized_pnl);
      const unrealizedPnlPct = totalCostBasis > 0 ? (unrealizedPnl / totalCostBasis) * 100 : 0;

      // Generate a mock day change (in real app, this would come from market data)
      const dayChange = (Math.random() - 0.48) * 0.05;
      const dayChangeValue = marketValue * dayChange;
      const weight = marketValue > 0 ? (marketValue / (parseDecimal(selectedAccount?.effective_equity || '100000'))) * 100 : 0;
      const sector = getSector(p.symbol);

      return {
        ...p,
        quantity_num: quantity,
        avg_entry_price_num: avgEntryPrice,
        current_price_num: currentPrice,
        market_value_num: marketValue,
        cost_basis_num: totalCostBasis,
        unrealized_pnl_num: unrealizedPnl,
        unrealized_pnl_pct_num: unrealizedPnlPct,
        realized_pnl_num: realizedPnl,
        day_change_num: dayChange,
        day_change_value_num: dayChangeValue,
        weight_num: weight,
        sector,
      };
    }).sort((a: { market_value_num: number }, b: { market_value_num: number }) => b.market_value_num - a.market_value_num);
  }, [positions, selectedAccount]);

  // Portfolio totals
  const portfolioSummary = portfolioData.pnl;
  const totalValue = parseDecimal(portfolioSummary?.total_equity || selectedAccount?.effective_equity || '0') || accountPositions.reduce((sum: number, p) => sum + p.market_value_num, 0);
  const totalCost = accountPositions.reduce((sum: number, p) => sum + p.cost_basis_num, 0);
  const totalUnrealizedPnl = accountPositions.reduce((sum: number, p) => sum + p.unrealized_pnl_num, 0);
  const totalUnrealizedPnlPct = totalCost > 0 ? (totalUnrealizedPnl / totalCost) * 100 : 0;
  const totalDayChange = accountPositions.reduce((sum: number, p) => sum + p.day_change_value_num, 0);
  const totalDayChangePct = totalValue > 0 ? (totalDayChange / (totalValue - totalDayChange)) * 100 : 0;
  const cashBalance = parseDecimal(selectedAccount?.cash_balance || '0');
  const buyingPower = parseDecimal(selectedAccount?.buying_power || '0');

  // Allocation by sector
  const sectorAllocation = useMemo(() => {
    const sectors: Record<string, { value: number; positions: Array<{ sector: string; market_value_num: number }> }> = {};
    accountPositions.forEach((p) => {
      if (!sectors[p.sector]) {
        sectors[p.sector] = { value: 0, positions: [] };
      }
      sectors[p.sector].value += p.market_value_num;
      sectors[p.sector].positions.push(p);
    });
    return Object.entries(sectors).map(([sector, data]) => ({
      sector,
      value: totalValue > 0 ? (data.value / totalValue) * 100 : 0,
      color: SECTOR_COLORS[sector] || '#888',
      change: (Math.random() - 0.5) * 5, // Mock change vs target
      count: data.positions.length,
    })).sort((a: { value: number }, b: { value: number }) => b.value - a.value);
  }, [accountPositions, totalValue]);

  // Top/Bottom performers
  const topGainers = [...accountPositions].filter(p => p.unrealized_pnl_pct_num > 0).sort((a, b) => b.unrealized_pnl_pct_num - a.unrealized_pnl_pct_num).slice(0, 5);
  const topLosers = [...accountPositions].filter(p => p.unrealized_pnl_pct_num < 0).sort((a, b) => a.unrealized_pnl_pct_num - b.unrealized_pnl_pct_num).slice(0, 5);

  const getStatusBadge = (isActive: boolean) => {
    if (isActive) return <Badge variant="success" size="sm"><CheckCircle className="w-3 h-3 mr-1" /> Active</Badge>;
    return <Badge variant="danger" size="sm"><XCircle className="w-3 h-3 mr-1" /> Inactive</Badge>;
  };

  const handleAccountChange = (accountId: string) => {
    setSelectedAccountId(accountId);
  };

  // Handle transfer form changes
  const handleFromAccountChange = (value: string) => {
    setTransferForm({...transferForm, from_account: value});
  };

  const handleToAccountChange = (value: string) => {
    setTransferForm({...transferForm, to_account: value});
  };

  const handleTransfer = () => {
    setShowTransferModal(true);
  };

  const handleTransferSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    // In real app, call transfer API
    setShowTransferModal(false);
  };

  // Custom tooltip formatter for Recharts
  // Recharts Tooltip formatter signature: (value: ValueType, name: NameType, item: TooltipPayloadEntry, index: number, payload: TooltipPayload) => ReactNode
  // ValueType can be string | number | readonly (string | number)[] | undefined
  const dateFormatter = (value: string | number | undefined) =>
    new Date(String(value ?? '')).toLocaleDateString();

  const labelFormatter = (_label: React.ReactNode, _payload: readonly unknown[]) =>
    dateFormatter('');

  const portfolioTooltipFormatter = (_value: any, _name: any) => [
    'Value',
    '$' + (typeof _value === 'number' ? _value.toLocaleString() : String(_value ?? ''))
  ];

  const percentTooltipFormatter = (_value: any, _name: any) => [
    'Percentage',
    (typeof _value === 'number' ? (_value * 100).toFixed(2) : String(_value ?? '')) + '%'
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-accent-blue/10 flex items-center justify-center">
            <Wallet className="w-5 h-5 text-accent-blue" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Portfolio</h1>
            <p className="text-text-muted mt-1">Account overview, positions, and performance analytics</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Select
            value={selectedAccountId}
            onChange={handleAccountChange}
            options={accounts.map(a => ({ value: a.id, label: `${a.name} (${a.id.slice(0,8)})` }))}
            placeholder="Select account"
            className="w-[200px]"
          />
          <Button variant="outline" size="sm" onClick={handleTransfer}>
            <Send className="w-4 h-4 mr-1" />
            Transfer
          </Button>
          <Button variant="outline" size="sm">
            <RefreshCw className="w-4 h-4 mr-1" />
            Refresh
          </Button>
        </div>
      </div>

      {/* Account Summary Cards */}
      {selectedAccount && (
        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4">
          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Total Value</p>
                  <p className="text-2xl font-bold text-text-primary">{formatCurrency(totalValue.toFixed(2))}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-blue/10 flex items-center justify-center">
                  <DollarSign className="w-5 h-5 text-accent-blue" />
                </div>
              </div>
              <div className="flex items-center gap-1 mt-2">
                <TrendingUp className={cn('w-4 h-4', totalUnrealizedPnl >= 0 ? 'text-accent-green' : 'text-accent-red')} />
                <span className={cn('text-sm font-medium', totalUnrealizedPnl >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                  {totalUnrealizedPnl >= 0 ? '+' : ''}{formatCurrency(totalUnrealizedPnl.toFixed(2))} ({totalUnrealizedPnl >= 0 ? '+' : ''}{totalUnrealizedPnlPct.toFixed(2)}%)
                </span>
              </div>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Day Change</p>
                  <p className="text-2xl font-bold text-text-primary">{formatCurrency(totalDayChange.toFixed(2))}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-yellow/10 flex items-center justify-center">
                  <Activity className="w-5 h-5 text-accent-yellow" />
                </div>
              </div>
              <div className="flex items-center gap-1 mt-2">
                <span className={cn('text-sm font-medium', totalDayChange >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                  {totalDayChange >= 0 ? '+' : ''}{totalDayChangePct.toFixed(2)}%
                </span>
                <span className="text-sm text-text-muted">vs yesterday close</span>
              </div>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Cash Balance</p>
                  <p className="text-2xl font-bold text-text-primary">{formatCurrency(cashBalance.toFixed(2))}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-green/10 flex items-center justify-center">
                  <DollarSign className="w-5 h-5 text-accent-green" />
                </div>
              </div>
              <p className="text-sm text-text-muted mt-2">Available for trading</p>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Buying Power</p>
                  <p className="text-2xl font-bold text-text-primary">{formatCurrency(buyingPower.toFixed(2))}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-purple/10 flex items-center justify-center">
                  <Shield className="w-5 h-5 text-accent-purple" />
                </div>
              </div>
              <p className="text-sm text-text-muted mt-2">Including margin</p>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Positions</p>
                  <p className="text-2xl font-bold text-text-primary">{accountPositions.length}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-orange/10 flex items-center justify-center">
                  <BarChart2 className="w-5 h-5 text-accent-orange" />
                </div>
              </div>
              <p className="text-sm text-text-muted mt-2">Unique holdings</p>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Account Status</p>
                  <p className="text-2xl font-bold text-text-primary">{getStatusBadge(selectedAccount.is_active)}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-bg-tertiary flex items-center justify-center">
                  <Info className="w-5 h-5 text-text-muted" />
                </div>
              </div>
              <p className="text-sm text-text-muted mt-2">{selectedAccount.currency} • Leverage: {selectedAccount.leverage}x</p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* View Tabs */}
      <div className="flex gap-1 bg-bg-tertiary rounded-lg p-1" role="tablist">
        {[
          { key: 'overview', label: 'Overview', icon: Activity },
          { key: 'positions', label: 'Positions', icon: BarChart2 },
          { key: 'performance', label: 'Performance', icon: TrendingUp },
          { key: 'allocation', label: 'Allocation', icon: PieChart },
        ].map(tab => (
          <button
            key={tab.key}
            role="tab"
            aria-selected={viewMode === tab.key}
            onClick={() => setViewMode(tab.key as typeof viewMode)}
            className={cn(
              'flex items-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition-colors',
              viewMode === tab.key
                ? 'bg-bg-primary text-text-primary shadow-sm'
                : 'text-text-muted hover:text-text-primary'
            )}
          >
            <tab.icon className="w-4 h-4" />
            {tab.label}
          </button>
        ))}
      </div>

      {/* Overview Tab */}
      {viewMode === 'overview' && (
        <div className="space-y-6">
          {/* Performance Chart */}
          <Card variant="default">
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Portfolio Performance</CardTitle>
                <CardDescription>Total portfolio value over time vs benchmark</CardDescription>
              </div>
              <div className="flex items-center gap-1">
                {['1M', '3M', '6M', '1Y', 'ALL'].map(range => (
                  <button
                    key={range}
                    onClick={() => setTimeRange(range as typeof timeRange)}
                    className={cn(
                      'px-3 py-1 text-xs rounded-md transition-colors',
                      timeRange === range
                        ? 'bg-accent-blue text-white'
                        : 'text-text-muted hover:text-text-primary'
                    )}
                  >
                    {range}
                  </button>
                ))}
              </div>
            </CardHeader>
            <CardContent>
              <div className="h-[350px]">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={performanceData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <defs>
                      <linearGradient id="portfolioGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3}/>
                        <stop offset="95%" stopColor="#3b82f6" stopOpacity={0}/>
                      </linearGradient>
                      <linearGradient id="benchmarkGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.2}/>
                        <stop offset="95%" stopColor="#f59e0b" stopOpacity={0}/>
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                    <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={dateFormatter} interval="preserveStartEnd" />
                    <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => '$' + (v/1000).toFixed(0) + 'k'} width={50} />
                    <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={labelFormatter} formatter={portfolioTooltipFormatter} />
                    <Area type="monotone" dataKey="value" stroke="#3b82f6" strokeWidth={2} fillOpacity={1} fill="url(#portfolioGradient)" name="Portfolio" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Top Movers & Quick Stats */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <Card variant="default" className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Top Gainers</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-3 max-h-[300px] overflow-y-auto">
                  {topGainers.length > 0 ? topGainers.map((pos, i) => (
                    <div key={pos.id} className="flex items-center justify-between p-3 bg-bg-tertiary/50 rounded-lg hover:bg-bg-tertiary transition-colors">
                      <div className="flex items-center gap-3">
                        <span className="text-sm text-text-muted w-6">{i + 1}</span>
                        <div>
                          <p className="font-medium text-text-primary">{pos.symbol}</p>
                          <p className="text-xs text-text-muted">{pos.sector} • {formatNumber(pos.quantity_num.toString())} shares</p>
                        </div>
                      </div>
                      <div className="text-right">
                        <p className="font-mono font-medium text-accent-green">+{pos.unrealized_pnl_pct_num.toFixed(2)}%</p>
                        <p className="text-sm text-text-muted">{formatCurrency(pos.unrealized_pnl_num.toFixed(2))}</p>
                      </div>
                    </div>
                  )) : (
                    <div className="text-center py-8 text-text-muted">No gaining positions</div>
                  )}
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Top Losers</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-3 max-h-[300px] overflow-y-auto">
                  {topLosers.length > 0 ? topLosers.map((pos, i) => (
                    <div key={pos.id} className="flex items-center justify-between p-3 bg-bg-tertiary/50 rounded-lg hover:bg-bg-tertiary transition-colors">
                      <div className="flex items-center gap-3">
                        <span className="text-sm text-text-muted w-6">{i + 1}</span>
                        <div>
                          <p className="font-medium text-text-primary">{pos.symbol}</p>
                          <p className="text-xs text-text-muted">{pos.sector} • {formatNumber(pos.quantity_num.toString())} shares</p>
                        </div>
                      </div>
                      <div className="text-right">
                        <p className="font-mono font-medium text-accent-red">{pos.unrealized_pnl_pct_num.toFixed(2)}%</p>
                        <p className="text-sm text-text-muted">{formatCurrency(pos.unrealized_pnl_num.toFixed(2))}</p>
                      </div>
                    </div>
                  )) : (
                    <div className="text-center py-8 text-text-muted">No losing positions</div>
                  )}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Key Metrics */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Portfolio Metrics</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-4">
                {[
                  { label: 'Total Return', value: portfolioSummary?.drawdown_pct ? formatPercentage(portfolioSummary.drawdown_pct.toString(), 2) : `${totalUnrealizedPnlPct.toFixed(2)}%`, trend: (totalUnrealizedPnlPct >= 0 ? 'up' : 'down') as 'up' | 'down' },
                  { label: 'Day Return', value: `${totalDayChangePct.toFixed(2)}%`, trend: (totalDayChangePct >= 0 ? 'up' : 'down') as 'up' | 'down' },
                  { label: 'Sharpe Ratio', value: '1.42', trend: 'neutral' as const },
                  { label: 'Max Drawdown', value: portfolioSummary?.drawdown_pct ? formatPercentage(portfolioSummary.drawdown_pct.toString(), 2) : '-8.9%', trend: 'down' as const },
                  { label: 'Volatility (Ann.)', value: '15.3%', trend: 'neutral' as const },
                  { label: 'Beta (SPY)', value: '0.92', trend: 'neutral' as const },
                  { label: 'Win Rate', value: '58.3%', trend: 'up' as const },
                  { label: 'Profit Factor', value: '1.67', trend: 'up' as const },
                ].map((m: { label: string; value: string; trend: 'up' | 'down' | 'neutral' }, i: number) => (
                  <div key={i} className="p-4 bg-bg-tertiary/50 rounded-lg">
                    <p className="text-xs text-text-muted">{m.label}</p>
                    <p className={cn('text-xl font-bold font-mono mt-1', m.trend === 'up' ? 'text-accent-green' : m.trend === 'down' ? 'text-accent-red' : 'text-text-primary')}>{m.value}</p>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Positions Tab */}
      {viewMode === 'positions' && (
        <Card variant="default">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Positions</CardTitle>
              <CardDescription>{accountPositions.length} holdings in {selectedAccount?.name || 'selected account'}</CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm">
                <Download className="w-4 h-4 mr-1" />
                Export CSV
              </Button>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <Table
              columns={[
                {
                  key: 'symbol',
                  header: 'Symbol',
                  accessor: (p) => (
                    <div>
                      <p className="font-medium text-text-primary">{p.symbol}</p>
                      <p className="text-xs text-text-muted">{p.sector}</p>
                    </div>
                  ),
                  width: '140px'
                },
                {
                  key: 'quantity',
                  header: 'Quantity',
                  accessor: (p) => <span className="font-mono text-text-secondary">{formatNumber(p.quantity_num.toString())}</span>,
                  align: 'right',
                  width: '100px'
                },
                {
                  key: 'avg_price',
                  header: 'Avg Price',
                  accessor: (p) => <span className="font-mono text-text-secondary">{formatCurrency(p.avg_entry_price_num.toFixed(2))}</span>,
                  align: 'right',
                  width: '110px'
                },
                {
                  key: 'current_price',
                  header: 'Current',
                  accessor: (p) => (
                    <div className="text-right">
                      <p className="font-mono font-medium text-text-primary">{formatCurrency(p.current_price_num.toFixed(2))}</p>
                      <p className={cn('text-xs font-mono', p.day_change_num >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                        {p.day_change_num >= 0 ? '+' : ''}{(p.day_change_num * 100).toFixed(2)}%
                      </p>
                    </div>
                  ),
                  align: 'right',
                  width: '120px'
                },
                {
                  key: 'market_value',
                  header: 'Market Value',
                  accessor: (p) => <span className="font-mono font-medium text-text-primary">{formatCurrency(p.market_value_num.toFixed(2))}</span>,
                  align: 'right',
                  width: '130px'
                },
                {
                  key: 'weight',
                  header: 'Weight',
                  accessor: (p) => <span className="font-mono text-text-secondary">{p.weight_num.toFixed(1)}%</span>,
                  align: 'right',
                  width: '90px'
                },
                {
                  key: 'unrealized_pnl',
                  header: 'Unrealized P&L',
                  accessor: (p) => (
                    <div className="text-right">
                      <p className={cn('font-mono font-medium', p.unrealized_pnl_num >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                        {p.unrealized_pnl_num >= 0 ? '+' : ''}{formatCurrency(p.unrealized_pnl_num.toFixed(2))}
                      </p>
                      <p className={cn('text-xs font-mono', p.unrealized_pnl_num >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                        {p.unrealized_pnl_pct_num >= 0 ? '+' : ''}{p.unrealized_pnl_pct_num.toFixed(2)}%
                      </p>
                    </div>
                  ),
                  align: 'right',
                  width: '140px'
                },
                {
                  key: 'realized_pnl',
                  header: 'Realized P&L',
                  accessor: (p) => (
                    <span className={cn('font-mono', p.realized_pnl_num >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {p.realized_pnl_num >= 0 ? '+' : ''}{formatCurrency(p.realized_pnl_num.toFixed(2))}
                    </span>
                  ),
                  align: 'right',
                  width: '130px'
                },
              ]}
              data={accountPositions}
              keyExtractor={(p: { id: string }) => p.id}
              striped
              hoverable
              compact
            />
          </CardContent>
        </Card>
      )}

      {/* Performance Tab */}
      {viewMode === 'performance' && (
        <div className="space-y-6">
          {/* Equity Curve with Benchmark */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Equity Curve vs Benchmark</CardTitle>
              <CardDescription>Portfolio performance compared to S&P 500</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[400px]">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={performanceData.map((d, i) => ({ ...d, benchmark: benchmarkData[i]?.value || d.value }))} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                    <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={dateFormatter} interval="preserveStartEnd" />
                    <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => '$' + (v/1000).toFixed(0) + 'k'} width={50} />
                    <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={labelFormatter} formatter={portfolioTooltipFormatter} />
                    <Line type="monotone" dataKey="value" stroke="#3b82f6" strokeWidth={2} dot={false} name="Portfolio" />
                    <Line type="monotone" dataKey="benchmark" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 5" dot={false} name="S&P 500" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Rolling Returns & Drawdown */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card variant="default">
              <CardHeader>
                <CardTitle>Rolling Returns (30-day)</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={generateRollingReturns()} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="rollingGradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#10b981" stopOpacity={0.3}/>
                          <stop offset="95%" stopColor="#10b981" stopOpacity={0}/>
                          <stop offset="50%" stopColor="#ef4444" stopOpacity={0.3}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={dateFormatter} interval="preserveStartEnd" />
                      <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => (v * 100).toFixed(1) + '%'} width={50} />
                      <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={labelFormatter} formatter={percentTooltipFormatter} />
                      <Area type="monotone" dataKey="return" stroke="#10b981" strokeWidth={2} fillOpacity={1} fill="url(#rollingGradient)" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Drawdown Periods</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={generateDrawdownPeriodsData()} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="ddGradient2" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3}/>
                          <stop offset="95%" stopColor="#ef4444" stopOpacity={0}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={dateFormatter} interval="preserveStartEnd" />
                      <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => (v * 100).toFixed(1) + '%'} width={50} />
                      <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={labelFormatter} formatter={percentTooltipFormatter} />
                      <Area type="monotone" dataKey="drawdown" stroke="#ef4444" strokeWidth={2} fillOpacity={1} fill="url(#ddGradient2)" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Monthly Returns Heatmap */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Monthly Returns</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-text-muted">
                      <th className="text-left p-2 font-medium">Year</th>
                      {['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'].map(m => (
                        <th key={m} className="text-center p-2 font-medium">{m}</th>
                      ))}
                      <th className="text-right p-2 font-medium">YTD</th>
                    </tr>
                  </thead>
                  <tbody>
                    {['2023', '2024'].map(year => {
                      const monthly = generateMonthlyReturnsData(year);
                      const ytd = monthly.reduce((sum, m) => sum + m.value, 0);
                      return (
                        <tr key={year}>
                          <td className="p-2 font-medium text-text-primary">{year}</td>
                          {monthly.map(m => (
                            <td key={m.month} className="p-2 text-center">
                              <div className={cn(
                                'w-full h-8 rounded text-xs flex items-center justify-center font-mono',
                                m.value >= 0 ? 'bg-accent-green/20 text-accent-green' : 'bg-accent-red/20 text-accent-red'
                              )}>
                                {m.value >= 0 ? '+' : ''}{m.value.toFixed(2)}%
                              </div>
                            </td>
                          ))}
                          <td className="p-2 text-right font-mono font-medium">{ytd >= 0 ? '+' : ''}{ytd.toFixed(2)}%</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Allocation Tab */}
      {viewMode === 'allocation' && (
        <div className="space-y-6">
          {/* Sector Allocation */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card variant="default">
              <CardHeader>
                <CardTitle>Sector Allocation</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[350px] flex items-center justify-center">
                  <ResponsiveContainer width="100%" height="100%">
                    <RechartsPieChart>
                      <Pie
                        data={sectorAllocation}
                        cx="50%"
                        cy="50%"
                        innerRadius={60}
                        outerRadius={100}
                        fill="#8884d8"
                        paddingAngle={3}
                        dataKey="value"
                        nameKey="sector"
                        label={({ name, value }) => `${name} ${typeof value === 'number' ? value.toFixed(1) : String(value ?? '')}%`}
                        labelLine={false}
                      >
                        {sectorAllocation.map((s) => <Cell key={s.sector} fill={s.color} />)}
                      </Pie>
                      <Tooltip formatter={percentTooltipFormatter} contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} />
                    </RechartsPieChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Allocation Details</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-3 max-h-[350px] overflow-y-auto">
                  {sectorAllocation.map((sector) => (
                    <div key={sector.sector} className="flex items-center gap-4 p-3 bg-bg-tertiary/50 rounded-lg">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: sector.color }} />
                      <div className="flex-1 min-w-0">
                        <p className="font-medium text-text-primary truncate">{sector.sector}</p>
                        <div className="h-2 bg-bg-secondary rounded-full overflow-hidden mt-1">
                          <div
                            className="h-full rounded-full transition-all"
                            style={{ width: `${sector.value}%`, backgroundColor: sector.color }}
                          />
                        </div>
                      </div>
                      <div className="text-right w-32">
                        <p className="font-mono font-medium text-text-primary">{sector.value.toFixed(1)}%</p>
                        <p className={cn('text-xs', sector.change >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                          {sector.change >= 0 ? '+' : ''}{sector.change.toFixed(1)}% vs target
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Top Holdings by Weight */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Top Holdings by Weight</CardTitle>
            </CardHeader>
            <CardContent>
              <Table
                columns={[
                  { key: 'symbol', header: 'Symbol', accessor: (p) => <span className="font-medium text-text-primary">{p.symbol}</span>, width: '100px' },
                  { key: 'sector', header: 'Sector', accessor: (p) => <span className="text-text-secondary">{p.sector}</span>, width: '150px' },
                  { key: 'quantity', header: 'Shares', accessor: (p) => <span className="font-mono text-text-secondary">{formatNumber(p.quantity_num.toString())}</span>, align: 'right', width: '100px' },
                  { key: 'market_value', header: 'Market Value', accessor: (p) => <span className="font-mono font-medium text-text-primary">{formatCurrency(p.market_value_num.toFixed(2))}</span>, align: 'right', width: '140px' },
                  { key: 'weight', header: 'Portfolio %', accessor: (p) => <span className="font-mono font-medium text-text-primary">{p.weight_num.toFixed(2)}%</span>, align: 'right', width: '120px' },
                  { key: 'unrealized_pnl_pct', header: 'Unrealized P&L %', accessor: (p) => <span className={cn('font-mono', p.unrealized_pnl_pct_num >= 0 ? 'text-accent-green' : 'text-accent-red')}>{p.unrealized_pnl_pct_num >= 0 ? '+' : ''}{p.unrealized_pnl_pct_num.toFixed(2)}%</span>, align: 'right', width: '140px' },
                  { key: 'day_change', header: 'Day Change %', accessor: (p) => <span className={cn('font-mono', p.day_change_num >= 0 ? 'text-accent-green' : 'text-accent-red')}>{p.day_change_num >= 0 ? '+' : ''}{(p.day_change_num * 100).toFixed(2)}%</span>, align: 'right', width: '130px' },
                ]}
                data={accountPositions.slice(0, 20)}
                keyExtractor={(p: { id: string }) => p.id}
                striped
                hoverable
                compact
              />
            </CardContent>
          </Card>
        </div>
      )}

      {/* Transfer Modal */}
      {showTransferModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setShowTransferModal(false)}>
          <Card variant="elevated" className="w-full max-w-md" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <CardTitle>Transfer Funds</CardTitle>
            </CardHeader>
            <form onSubmit={handleTransferSubmit}>
              <CardContent className="space-y-4">
                <Select
                  label="From Account"
                  options={accounts.map(a => ({ value: a.id, label: `${a.name} (${formatCurrency(parseDecimal(a.cash_balance).toFixed(2))} available)` }))}
                  value={transferForm.from_account}
                  onChange={handleFromAccountChange}
                  placeholder="Select source account"
                  required
                />

                <Select
                  label="To Account"
                  options={accounts.map(a => ({ value: a.id, label: a.name }))}
                  value={transferForm.to_account}
                  onChange={handleToAccountChange}
                  placeholder="Select destination account"
                  required
                />

                <Input
                  label="Amount (USD)"
                  type="number"
                  step="0.01"
                  min="0.01"
                  value={transferForm.amount}
                  onChange={(e) => setTransferForm({...transferForm, amount: parseFloat(e.target.value)})}
                  required
                />

                <div className="flex justify-end gap-2 pt-4 border-t border-border">
                  <Button type="button" variant="ghost" onClick={() => setShowTransferModal(false)}>Cancel</Button>
                  <Button type="submit">Transfer</Button>
                </div>
              </CardContent>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}

// Helper functions
function generateRollingReturns() {
  const data = [];
  let date = new Date('2024-01-01');
  for (let i = 0; i < 52; i++) {
    const ret = (Math.random() - 0.45) * 0.08;
    data.push({ date: date.toISOString().split('T')[0], return: ret });
    date = new Date(date.getTime() + 7 * 24 * 60 * 60 * 1000);
  }
  return data;
}

function generateDrawdownPeriodsData() {
  const data = [];
  let peak = 100000;
  let current = 100000;
  let date = new Date('2024-01-01');

  for (let i = 0; i < 52; i++) {
    const change = (Math.random() - 0.48) * 0.03;
    current *= (1 + change);
    peak = Math.max(peak, current);
    const dd = (current - peak) / peak;
    data.push({ date: date.toISOString().split('T')[0], drawdown: dd });
    date = new Date(date.getTime() + 7 * 24 * 60 * 60 * 1000);
  }

  return data;
}

function generateMonthlyReturnsData(_year: string) {
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return months.map(month => ({
    month,
    value: parseFloat(((Math.random() - 0.45) * 8).toFixed(2)),
  }));
}