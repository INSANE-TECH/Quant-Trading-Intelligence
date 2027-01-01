/** Overview Page - Dashboard */

import { useSelectedAccountId } from '@store/appStore';
import { usePortfolioData } from '@api/hooks';
import {
  TrendingUp,
  TrendingDown,
  Wallet,
  DollarSign,
  PieChart,
  Activity,
  Target
} from 'lucide-react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@components/ui/Card';
import { MetricCard, EquityCurveChart, DrawdownChart, PositionAllocationChart, MonthlyReturnsChart } from '@components/charts/AnalyticsCharts';
import { formatCurrency, formatPercentage, formatNumber } from '@api/client';
import { Badge } from '@components/ui/Badge';
import { Button } from '@components/ui/Button';
import { Table } from '@components/ui/Table';
import { useNavigate } from 'react-router-dom';

export function Overview() {
  const navigate = useNavigate();
  const accountId = useSelectedAccountId();
  const { account, positions, pnl, orders, isLoading, isError, error, refetch } = usePortfolioData(accountId || '', !!accountId);

  // Calculate key metrics
  const totalEquity = account?.effective_equity || account?.initial_equity || '0';
  const totalPnL = pnl?.total_pnl || '0';
  const unrealizedPnL = pnl?.total_unrealized_pnl || '0';
  const realizedPnL = pnl?.total_realized_pnl || '0';
  const dayPnL = '0'; // Not available in current API
  const totalReturn = pnl?.drawdown_pct || '0'; // Using drawdown as proxy
  const dayReturn = '0'; // Not available in current API
  const maxDrawdown = pnl?.drawdown_pct || '0';
  const sharpeRatio = '0'; // Not available in current API
  const winRate = '0'; // Not available in current API

  const openPositions = positions?.filter((p: any) => p.is_open) || [];
  const openOrders = orders?.filter((o: any) => o.status === 'PENDING' || o.status === 'SUBMITTED' || o.status === 'PARTIAL') || [];

  // Mock equity curve data for demonstration (in real app, this would come from API)
  const equityCurveData = Array.from({ length: 30 }, (_, i) => {
    const base = parseFloat(totalEquity) - (parseFloat(totalPnL) || 0);
    const variation = (Math.random() - 0.5) * base * 0.1;
    return {
      timestamp: Date.now() - (29 - i) * 24 * 60 * 60 * 1000,
      equity: base + variation + (parseFloat(totalPnL) * (i / 29)),
      benchmark: base * (1 + (i / 29) * 0.05),
    };
  });

  const drawdownData = equityCurveData.map((d, i) => {
    const peak = Math.max(...equityCurveData.slice(0, i + 1).map((e) => e.equity));
    return {
      timestamp: d.timestamp,
      drawdown: (d.equity - peak) / peak,
    };
  });

  const positionAllocationData = openPositions.map((p) => ({
    symbol: p.symbol,
    value: parseFloat(p.market_value),
    percentage: (parseFloat(p.market_value) / parseFloat(totalEquity)) * 100,
    color: parseFloat(p.quantity) >= 0 ? '#10b981' : '#ef4444',
    side: parseFloat(p.quantity) >= 0 ? 'long' : 'short' as 'long' | 'short',
  }));

  const monthlyReturnsData = Array.from({ length: 12 }, (_, i) => ({
    month: new Date(Date.now() - (11 - i) * 30 * 24 * 60 * 60 * 1000).toISOString(),
    return: (Math.random() - 0.4) * 0.1,
  }));

  if (!accountId) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Overview</h1>
            <p className="text-text-muted mt-1">Select an account to view portfolio overview</p>
          </div>
        </div>

        <Card variant="glass" className="text-center py-12">
          <div className="w-16 h-16 rounded-2xl bg-accent-blue/20 flex items-center justify-center mx-auto mb-4">
            <Wallet className="w-8 h-8 text-accent-blue" aria-hidden="true" />
          </div>
          <h3 className="text-lg font-semibold text-text-primary mb-2">No Account Selected</h3>
          <p className="text-text-muted mb-6">Select an account from the top navigation to view your portfolio overview, positions, and performance metrics.</p>
          <Button variant="primary" onClick={() => navigate('/settings')}>
            Go to Settings
          </Button>
        </Card>
      </div>
    );
  }

  if (isLoading && !account) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Overview</h1>
            <p className="text-text-muted mt-1">Loading portfolio data...</p>
          </div>
          <Button variant="outline" size="sm" onClick={refetch}>
            Refresh
          </Button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <Card key={i} variant="default" className="animate-pulse">
              <CardContent className="h-20 bg-bg-tertiary/50 rounded-lg" />
            </Card>
          ))}
        </div>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Overview</h1>
          </div>
        </div>
        <Card variant="glass" className="text-center py-12">
          <div className="w-16 h-16 rounded-2xl bg-accent-red/20 flex items-center justify-center mx-auto mb-4">
            <Activity className="w-8 h-8 text-accent-red" aria-hidden="true" />
          </div>
          <h3 className="text-lg font-semibold text-text-primary mb-2">Failed to Load Data</h3>
          <p className="text-text-muted mb-6">{error?.message || 'An error occurred while fetching portfolio data'}</p>
          <Button variant="primary" onClick={refetch}>
            Try Again
          </Button>
        </Card>
      </div>
    );
  }

  const isPositiveDay = parseFloat(dayPnL) >= 0;
  const isPositiveReturn = parseFloat(totalReturn) >= 0;
  const isPositiveDayReturn = parseFloat(dayReturn) >= 0;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Overview</h1>
          <p className="text-text-muted mt-1">
            {account?.name} • {formatCurrency(totalEquity)} Equity
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={refetch}>
            Refresh
          </Button>
          <Button variant="primary" size="sm" onClick={() => navigate('/paper-trading')}>
            Trade
          </Button>
        </div>
      </div>

      {/* Key Metrics Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Equity"
          value={formatCurrency(totalEquity)}
          change={totalReturn}
          changePositive={isPositiveReturn}
          icon={<Wallet className="w-6 h-6" aria-hidden="true" />}
        />
        <MetricCard
          title="Total P&L"
          value={formatCurrency(totalPnL)}
          change={dayPnL}
          changePositive={isPositiveDay}
          icon={<DollarSign className="w-6 h-6" aria-hidden="true" />}
        />
        <MetricCard
          title="Day P&L"
          value={formatCurrency(dayPnL)}
          change={dayReturn}
          changePositive={isPositiveDayReturn}
          icon={<TrendingUp className="w-6 h-6" aria-hidden="true" />}
        />
        <MetricCard
          title="Max Drawdown"
          value={formatPercentage(maxDrawdown, 2)}
          icon={<TrendingDown className="w-6 h-6" aria-hidden="true" />}
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Equity Curve - Full Width on Mobile, 2/3 on Desktop */}
        <div className="lg:col-span-2 space-y-6">
          <Card variant="default">
            <CardHeader>
              <CardTitle>Equity Curve</CardTitle>
              <CardDescription>Portfolio equity vs benchmark over time</CardDescription>
            </CardHeader>
            <CardContent>
              <EquityCurveChart
                data={equityCurveData}
                height={300}
                showBenchmark
                showDrawdown={false}
              />
            </CardContent>
          </Card>

          <Card variant="default">
            <CardHeader>
              <CardTitle>Drawdown</CardTitle>
              <CardDescription>Peak-to-trough decline from equity highs</CardDescription>
            </CardHeader>
            <CardContent>
              <DrawdownChart data={drawdownData} height={180} />
            </CardContent>
          </Card>
        </div>

        {/* Side Panel */}
        <div className="space-y-6">
          {/* Performance Metrics */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Performance Metrics</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <p className="text-xs text-text-muted">Sharpe Ratio</p>
                  <p className="text-xl font-bold font-mono text-text-primary">{parseFloat(sharpeRatio).toFixed(2)}</p>
                </div>
                <div>
                  <p className="text-xs text-text-muted">Win Rate</p>
                  <p className="text-xl font-bold font-mono text-text-primary">{formatPercentage(winRate, 1)}</p>
                </div>
                <div>
                  <p className="text-xs text-text-muted">Realized P&L</p>
                  <p className={`text-xl font-bold font-mono ${parseFloat(realizedPnL) >= 0 ? 'text-accent-green' : 'text-accent-red'}`}>
                    {formatCurrency(realizedPnL)}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-text-muted">Unrealized P&L</p>
                  <p className={`text-xl font-bold font-mono ${parseFloat(unrealizedPnL) >= 0 ? 'text-accent-green' : 'text-accent-red'}`}>
                    {formatCurrency(unrealizedPnL)}
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Position Allocation */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Position Allocation</CardTitle>
            </CardHeader>
            <CardContent>
              {positionAllocationData.length > 0 ? (
                <PositionAllocationChart data={positionAllocationData} height={280} />
              ) : (
                <div className="text-center py-8 text-text-muted">
                  <PieChart className="w-12 h-12 mx-auto mb-3 opacity-50" aria-hidden="true" />
                  <p>No open positions</p>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Monthly Returns */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Monthly Returns</CardTitle>
            </CardHeader>
            <CardContent>
              <MonthlyReturnsChart data={monthlyReturnsData} height={250} />
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Bottom Row: Open Positions & Recent Orders */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Open Positions */}
        <Card variant="default">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Open Positions</CardTitle>
              <CardDescription>{openPositions.length} position{openPositions.length !== 1 ? 's' : ''}</CardDescription>
            </div>
            <Button variant="ghost" size="sm" onClick={() => navigate('/portfolio')}>
              View All
            </Button>
          </CardHeader>
          <CardContent>
            {openPositions.length > 0 ? (
              <Table
                columns={[
                  { key: 'symbol', header: 'Symbol', accessor: (r) => r.symbol, width: '80px' },
                  { key: 'side', header: 'Side', accessor: (r) => <Badge variant={parseFloat(r.quantity) >= 0 ? 'success' : 'danger'} size="sm">{parseFloat(r.quantity) >= 0 ? 'Long' : 'Short'}</Badge>, width: '80px', align: 'center' },
                  { key: 'quantity', header: 'Qty', accessor: (r) => formatNumber(r.quantity), align: 'right', width: '80px' },
                  { key: 'avg_entry_price', header: 'Avg Price', accessor: (r) => formatCurrency(r.avg_entry_price), align: 'right', width: '100px' },
                  { key: 'current_price', header: 'Mark', accessor: (r) => formatCurrency(r.current_price || '0'), align: 'right', width: '100px' },
                  { key: 'unrealized_pnl', header: 'Unrealized P&L', accessor: (r) => formatCurrency(r.unrealized_pnl || '0'), align: 'right', width: '140px' },
                  { key: 'unrealized_pnl_pct', header: 'P&L %', accessor: (r) => {
                      const pnl = parseFloat(r.unrealized_pnl || '0');
                      const cost = parseFloat(r.total_cost_basis || '0');
                      return cost > 0 ? formatPercentage((pnl / cost).toString(), 2) : '0.00%';
                    }, align: 'right', width: '90px' },
                ]}
                data={openPositions}
                keyExtractor={(r) => r.symbol}
                striped
                hoverable
                compact
              />
            ) : (
              <div className="text-center py-8 text-text-muted">
                <Target className="w-12 h-12 mx-auto mb-3 opacity-50" aria-hidden="true" />
                <p>No open positions</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Recent Orders */}
        <Card variant="default">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Orders</CardTitle>
              <CardDescription>{openOrders.length} open order{openOrders.length !== 1 ? 's' : ''}</CardDescription>
            </div>
            <Button variant="ghost" size="sm" onClick={() => navigate('/paper-trading')}>
              View All
            </Button>
          </CardHeader>
          <CardContent>
            {openOrders.length > 0 ? (
              <Table
                columns={[
                  { key: 'symbol', header: 'Symbol', accessor: (r) => r.symbol, width: '80px' },
                  { key: 'side', header: 'Side', accessor: (r) => <Badge variant={r.side === 'BUY' ? 'success' : 'danger'} size="sm">{r.side}</Badge>, width: '70px', align: 'center' },
                  { key: 'order_type', header: 'Type', accessor: (r) => r.order_type, width: '80px', align: 'center' },
                  { key: 'status', header: 'Status', accessor: (r) => {
                    const statusColors: Record<string, 'success' | 'warning' | 'danger' | 'default' | 'neutral'> = {
                      'FILLED': 'success',
                      'PARTIAL': 'warning',
                      'PENDING': 'default',
                      'SUBMITTED': 'default',
                      'CANCELLED': 'danger',
                      'REJECTED': 'danger',
                      'EXPIRED': 'neutral',
                    };
                    const variant = statusColors[r.status] || 'default';
                    return <Badge variant={variant} size="sm">{r.status}</Badge>;
                  }, width: '90px', align: 'center' },
                  { key: 'quantity', header: 'Qty', accessor: (r) => formatNumber(r.quantity), align: 'right', width: '70px' },
                  { key: 'limit_price', header: 'Limit', accessor: (r) => r.limit_price ? formatCurrency(r.limit_price) : '—', align: 'right', width: '90px' },
                  { key: 'filled_quantity', header: 'Filled', accessor: (r) => formatNumber(r.filled_quantity || '0'), align: 'right', width: '70px' },
                ]}
                data={openOrders.slice(0, 10)}
                keyExtractor={(r) => r.id}
                striped
                hoverable
                compact
              />
            ) : (
              <div className="text-center py-8 text-text-muted">
                <Activity className="w-12 h-12 mx-auto mb-3 opacity-50" aria-hidden="true" />
                <p>No open orders</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}