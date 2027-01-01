
/** Overview Page - Dashboard */

import { useSelectedAccountId } from '@store/appStore';
import { usePortfolioData } from '@api/hooks';
import {
  Wallet,
  DollarSign,
  PieChart,
  Activity,
  Target
} from 'lucide-react';
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent
} from '@components/ui/Card';
import { cn } from '@utils/cn';
import {
  EquityCurveChart,
  DrawdownChart,
  PositionAllocationChart,
  MonthlyReturnsChart
} from '@components/charts/AnalyticsCharts';
import {
  formatCurrency,
  formatPercentage,
  formatNumber
} from '@api/client';
import { Badge } from '@components/ui/Badge';
import { Button } from '@components/ui/Button';
import { Table } from '@components/ui/Table';
import { useNavigate } from 'react-router-dom';

export function Overview() {
  const navigate = useNavigate();
  const accountId = useSelectedAccountId();

  const {
    account,
    positions,
    pnl,
    orders,
    isLoading,
    isError,
    error,
    refetch
  } = usePortfolioData(accountId || '', !!accountId);

  // ============================================================
  // KEY METRICS
  // ============================================================

  const totalEquity =
    account?.effective_equity ||
    account?.initial_equity ||
    '0';

  const totalPnL = pnl?.total_pnl || '0';
  const unrealizedPnL = pnl?.total_unrealized_pnl || '0';
  const realizedPnL = pnl?.total_realized_pnl || '0';

  // Daily P&L is not currently provided by the API.
  const dayPnL = '0';

  const maxDrawdown = pnl?.drawdown_pct || '0';

  // These metrics are not currently provided by the API.
  const sharpeRatio = '0';
  const winRate = '0';

  const isPositivePnL = parseFloat(totalPnL) >= 0;
  const isPositiveDrawdown = parseFloat(maxDrawdown) <= 0;

  // ============================================================
  // POSITIONS & ORDERS
  // ============================================================

  const openPositions =
    positions?.filter((p: any) => p.is_open) || [];

  const openOrders =
    orders?.filter(
      (o: any) =>
        o.status === 'PENDING' ||
        o.status === 'SUBMITTED' ||
        o.status === 'PARTIAL'
    ) || [];

  // ============================================================
  // CHART DATA
  // ============================================================

  // Mock equity curve data for demonstration.
  // Replace with historical portfolio equity data when available.
  const equityCurveData = Array.from({ length: 30 }, (_, i) => {
    const base =
      parseFloat(totalEquity) -
      (parseFloat(totalPnL) || 0);

    const variation =
      (Math.random() - 0.5) * base * 0.1;

    return {
      timestamp:
        Date.now() -
        (29 - i) * 24 * 60 * 60 * 1000,

      equity:
        base +
        variation +
        (parseFloat(totalPnL) * (i / 29)),

      benchmark:
        base * (1 + (i / 29) * 0.05),
    };
  });

  const drawdownData = equityCurveData.map((d, i) => {
    const peak = Math.max(
      ...equityCurveData
        .slice(0, i + 1)
        .map((e) => e.equity)
    );

    return {
      timestamp: d.timestamp,
      drawdown: peak > 0
        ? (d.equity - peak) / peak
        : 0,
    };
  });

  const positionAllocationData = openPositions.map((p) => {
    const marketValue = parseFloat(p.market_value) || 0;
    const equity = parseFloat(totalEquity) || 0;
    const quantity = parseFloat(p.quantity) || 0;

    return {
      symbol: p.symbol,
      value: marketValue,
      percentage:
        equity !== 0
          ? (marketValue / equity) * 100
          : 0,
      color: quantity >= 0 ? '#10b981' : '#ef4444',
      side: quantity >= 0
        ? 'long'
        : 'short' as 'long' | 'short',
    };
  });

  // Mock monthly returns data for demonstration.
  // Replace with actual historical monthly returns when available.
  const monthlyReturnsData = Array.from({ length: 12 }, (_, i) => ({
    month: new Date(
      Date.now() -
      (11 - i) * 30 * 24 * 60 * 60 * 1000
    ).toISOString(),

    return: (Math.random() - 0.4) * 0.1,
  }));

  // ============================================================
  // NO ACCOUNT SELECTED
  // ============================================================

  if (!accountId) {
    return (
      <div className="space-y-6 min-w-0">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Overview
          </h1>

          <p className="text-text-muted mt-1">
            Select an account to view portfolio overview
          </p>
        </div>

        <Card
          variant="glass"
          className="text-center py-12"
        >
          <div className="w-16 h-16 rounded-2xl bg-accent-blue/20 flex items-center justify-center mx-auto mb-4">
            <Wallet className="w-8 h-8 text-accent-blue" />
          </div>

          <h3 className="text-lg font-semibold text-text-primary mb-2">
            No Account Selected
          </h3>

          <p className="text-text-muted mb-6">
            Select an account from the top navigation to view your portfolio
            overview, positions, and performance metrics.
          </p>

          <Button
            variant="primary"
            onClick={() => navigate('/settings')}
          >
            Go to Settings
          </Button>
        </Card>
      </div>
    );
  }

  // ============================================================
  // LOADING STATE
  // ============================================================

  if (isLoading && !account) {
    return (
      <div className="space-y-6 min-w-0">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-text-primary">
              Overview
            </h1>
            <p className="text-text-muted mt-1">
              Loading portfolio data...
            </p>
          </div>

          <Button variant="outline" size="sm" onClick={refetch}>
            Refresh
          </Button>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
            gap: '16px',
            width: '100%',
          }}
        >
          {[1, 2, 3, 4].map((i) => (
            <Card
              key={i}
              variant={i === 1 ? 'elevated' : 'default'}
              className={`animate-pulse kpi-card ${i === 1 ? 'kpi-card--primary' : 'kpi-card--secondary'}`}
              style={{ minHeight: '168px', padding: 'var(--space-4-5)' }}
            >
              <CardContent className="h-20 bg-bg-tertiary/50 rounded-xl" />
            </Card>
          ))}
        </div>
      </div>
    );
  }

  // ============================================================
  // ERROR STATE
  // ============================================================

  if (isError) {
    return (
      <div className="space-y-6 min-w-0">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Overview
          </h1>
        </div>

        <Card variant="glass" className="text-center py-12">
          <div className="w-16 h-16 rounded-2xl bg-accent-red/20 flex items-center justify-center mx-auto mb-4">
            <Activity className="w-8 h-8 text-accent-red" />
          </div>

          <h3 className="text-lg font-semibold text-text-primary mb-2">
            Failed to Load Data
          </h3>

          <p className="text-text-muted mb-6">
            {error?.message ||
              'An error occurred while fetching portfolio data'}
          </p>

          <Button variant="primary" onClick={refetch}>
            Try Again
          </Button>
        </Card>
      </div>
    );
  }

  // ============================================================
  // MAIN DASHBOARD
  // ============================================================

  return (
    <div className="space-y-6 min-w-0">

      {/* HEADER */}

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold text-text-primary">
            Overview
          </h1>

          <p className="text-text-muted mt-1">
            {account?.name} • {formatCurrency(totalEquity)} Equity
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <Button variant="outline" size="sm" onClick={refetch}>
            Refresh
          </Button>

          <Button
            variant="primary"
            size="sm"
            onClick={() => navigate('/paper-trading')}
          >
            Trade
          </Button>
        </div>
      </div>

      {/* ========================================================
          KEY METRICS
      ======================================================== */}

      <section
        aria-label="Key portfolio metrics"
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
          gap: '16px',
          width: '100%',
          alignItems: 'stretch',
        }}
      >

        {/* TOTAL EQUITY - PRIMARY METRIC */}

        <Card
          variant="elevated"
          padding="none"
          className="min-w-0 kpi-card kpi-card--primary"
        >
          <div className="kpi-card__header">
            <p className="kpi-card__label">Total Equity</p>

            <div className="kpi-card__icon kpi-card__icon--brand">
              <Wallet size={19} strokeWidth={1.8} />
            </div>
          </div>

          <div className="min-w-0">
            <p className="kpi-card__value kpi-card__value--lg">
              {formatCurrency(totalEquity)}
            </p>

            <p className="kpi-card__description">
              Current account value
            </p>
          </div>
        </Card>

        {/* TOTAL P&L - SECONDARY EMPHASIS */}

        <Card
          variant="default"
          padding="none"
          className="min-w-0 kpi-card kpi-card--secondary"
        >
          <div className="kpi-card__header">
            <p className="kpi-card__label">Total P&amp;L</p>

            <div className={cn(
              'kpi-card__icon',
              isPositivePnL ? 'kpi-card__icon--profit' : 'kpi-card__icon--loss'
            )}>
              <DollarSign size={19} strokeWidth={1.8} />
            </div>
          </div>

          <div className="min-w-0">
            <p className={cn(
              'kpi-card__value kpi-card__value--md',
              isPositivePnL ? 'kpi-card__value--profit' : 'kpi-card__value--loss'
            )}>
              {formatCurrency(totalPnL)}
            </p>

            <p className="kpi-card__description">
              Realized + unrealized
            </p>
          </div>
        </Card>

        {/* DAY P&L */}

        <Card
          variant="default"
          padding="none"
          className="min-w-0 kpi-card kpi-card--secondary"
        >
          <div className="kpi-card__header">
            <p className="kpi-card__label">Day P&amp;L</p>

            <div className="kpi-card__icon kpi-card__icon--info">
              <Activity size={19} strokeWidth={1.8} />
            </div>
          </div>

          <div className="min-w-0">
            <p className="kpi-card__value kpi-card__value--md">
              {formatCurrency(dayPnL)}
            </p>

            <p className="kpi-card__description">
              Daily data unavailable
            </p>
          </div>
        </Card>

        {/* MAX DRAWDOWN */}

        <Card
          variant="default"
          padding="none"
          className="min-w-0 kpi-card kpi-card--secondary"
        >
          <div className="kpi-card__header">
            <p className="kpi-card__label">Max Drawdown</p>

            <div className={cn(
              'kpi-card__icon',
              isPositiveDrawdown ? 'kpi-card__icon--warning' : 'kpi-card__icon--loss'
            )}>
              <Target size={19} strokeWidth={1.8} />
            </div>
          </div>

          <div className="min-w-0">
            <p className={cn(
              'kpi-card__value kpi-card__value--md',
              isPositiveDrawdown ? 'kpi-card__value--warning' : 'kpi-card__value--loss'
            )}>
              {formatPercentage(maxDrawdown, 2)}
            </p>

            <p className="kpi-card__description">
              Peak-to-trough decline
            </p>
          </div>
        </Card>

      </section>

      {/* ========================================================
          CHARTS ROW
      ======================================================== */}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 min-w-0">

        <div className="lg:col-span-2 space-y-6 min-w-0">

          <Card variant="default" className="min-w-0">
            <CardHeader>
              <CardTitle>Equity Curve</CardTitle>
              <CardDescription>
                Portfolio equity vs benchmark over time
              </CardDescription>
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

          <Card variant="default" className="min-w-0">
            <CardHeader>
              <CardTitle>Drawdown</CardTitle>
              <CardDescription>
                Peak-to-trough decline from equity highs
              </CardDescription>
            </CardHeader>

            <CardContent>
              <DrawdownChart data={drawdownData} height={180} />
            </CardContent>
          </Card>

        </div>

        {/* SIDE PANEL */}

        <div className="space-y-6 min-w-0">

          <Card variant="default" className="min-w-0">
            <CardHeader>
              <CardTitle>Performance Metrics</CardTitle>
            </CardHeader>

            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-4">

                <div className="min-w-0">
                  <p className="text-xs text-text-muted">Sharpe Ratio</p>
                  <p className="text-xl font-bold font-mono text-text-primary">
                    {parseFloat(sharpeRatio).toFixed(2)}
                  </p>
                </div>

                <div className="min-w-0">
                  <p className="text-xs text-text-muted">Win Rate</p>
                  <p className="text-xl font-bold font-mono text-text-primary">
                    {formatPercentage(winRate, 1)}
                  </p>
                </div>

                <div className="min-w-0">
                  <p className="text-xs text-text-muted">Realized P&amp;L</p>
                  <p className={`text-xl font-bold font-mono truncate ${
                    parseFloat(realizedPnL) >= 0
                      ? 'text-accent-green'
                      : 'text-accent-red'
                  }`}>
                    {formatCurrency(realizedPnL)}
                  </p>
                </div>

                <div className="min-w-0">
                  <p className="text-xs text-text-muted">Unrealized P&amp;L</p>
                  <p className={`text-xl font-bold font-mono truncate ${
                    parseFloat(unrealizedPnL) >= 0
                      ? 'text-accent-green'
                      : 'text-accent-red'
                  }`}>
                    {formatCurrency(unrealizedPnL)}
                  </p>
                </div>

              </div>
            </CardContent>
          </Card>

          <Card variant="default" className="min-w-0">
            <CardHeader>
              <CardTitle>Position Allocation</CardTitle>
            </CardHeader>

            <CardContent>
              {positionAllocationData.length > 0 ? (
                <PositionAllocationChart
                  data={positionAllocationData}
                  height={280}
                />
              ) : (
                <div className="text-center py-8 text-text-muted">
                  <PieChart className="w-12 h-12 mx-auto mb-3 opacity-50" />
                  <p>No open positions</p>
                </div>
              )}
            </CardContent>
          </Card>

          <Card variant="default" className="min-w-0">
            <CardHeader>
              <CardTitle>Monthly Returns</CardTitle>
            </CardHeader>

            <CardContent>
              <MonthlyReturnsChart
                data={monthlyReturnsData}
                height={250}
              />
            </CardContent>
          </Card>

        </div>
      </div>

      {/* ========================================================
          BOTTOM ROW: OPEN POSITIONS & RECENT ORDERS
      ======================================================== */}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 min-w-0">

        {/* OPEN POSITIONS */}

        <Card variant="default" className="min-w-0">
          <CardHeader className="flex flex-row items-center justify-between gap-3">
            <div className="min-w-0">
              <CardTitle>Open Positions</CardTitle>
              <CardDescription>
                {openPositions.length} position{openPositions.length !== 1 ? 's' : ''}
              </CardDescription>
            </div>

            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate('/portfolio')}
            >
              View All
            </Button>
          </CardHeader>

          <CardContent>
            {openPositions.length > 0 ? (
              <Table
                columns={[
                  {
                    key: 'symbol',
                    header: 'Symbol',
                    accessor: (r) => r.symbol,
                    width: '80px'
                  },
                  {
                    key: 'side',
                    header: 'Side',
                    accessor: (r) => (
                      <Badge
                        variant={parseFloat(r.quantity) >= 0 ? 'success' : 'danger'}
                        size="sm"
                      >
                        {parseFloat(r.quantity) >= 0 ? 'Long' : 'Short'}
                      </Badge>
                    ),
                    width: '80px',
                    align: 'center'
                  },
                  {
                    key: 'quantity',
                    header: 'Qty',
                    accessor: (r) => formatNumber(r.quantity),
                    align: 'right',
                    width: '80px'
                  },
                  {
                    key: 'avg_entry_price',
                    header: 'Avg Price',
                    accessor: (r) => formatCurrency(r.avg_entry_price),
                    align: 'right',
                    width: '100px'
                  },
                  {
                    key: 'current_price',
                    header: 'Mark',
                    accessor: (r) => formatCurrency(r.current_price || '0'),
                    align: 'right',
                    width: '100px'
                  },
                  {
                    key: 'unrealized_pnl',
                    header: 'Unrealized P&L',
                    accessor: (r) => formatCurrency(r.unrealized_pnl || '0'),
                    align: 'right',
                    width: '140px'
                  },
                  {
                    key: 'unrealized_pnl_pct',
                    header: 'P&L %',
                    accessor: (r) => {
                      const pnlValue = parseFloat(r.unrealized_pnl || '0');
                      const cost = parseFloat(r.total_cost_basis || '0');

                      return cost > 0
                        ? formatPercentage((pnlValue / cost).toString(), 2)
                        : '0.00%';
                    },
                    align: 'right',
                    width: '90px'
                  },
                ]}
                data={openPositions}
                keyExtractor={(r) => r.symbol}
                striped
                hoverable
                compact
              />
            ) : (
              <div className="text-center py-8 text-text-muted">
                <Target className="w-12 h-12 mx-auto mb-3 opacity-50" />
                <p>No open positions</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* RECENT ORDERS */}

        <Card variant="default" className="min-w-0">
          <CardHeader className="flex flex-row items-center justify-between gap-3">
            <div className="min-w-0">
              <CardTitle>Recent Orders</CardTitle>
              <CardDescription>
                {openOrders.length} open order{openOrders.length !== 1 ? 's' : ''}
              </CardDescription>
            </div>

            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate('/paper-trading')}
            >
              View All
            </Button>
          </CardHeader>

          <CardContent>
            {openOrders.length > 0 ? (
              <Table
                columns={[
                  {
                    key: 'symbol',
                    header: 'Symbol',
                    accessor: (r) => r.symbol,
                    width: '80px'
                  },
                  {
                    key: 'side',
                    header: 'Side',
                    accessor: (r) => (
                      <Badge
                        variant={r.side === 'BUY' ? 'success' : 'danger'}
                        size="sm"
                      >
                        {r.side}
                      </Badge>
                    ),
                    width: '70px',
                    align: 'center'
                  },
                  {
                    key: 'order_type',
                    header: 'Type',
                    accessor: (r) => r.order_type,
                    width: '80px',
                    align: 'center'
                  },
                  {
                    key: 'status',
                    header: 'Status',
                    accessor: (r) => {
                      const statusColors: Record<
                        string,
                        'success' | 'warning' | 'danger' | 'default' | 'neutral'
                      > = {
                        FILLED: 'success',
                        PARTIAL: 'warning',
                        PENDING: 'default',
                        SUBMITTED: 'default',
                        CANCELLED: 'danger',
                        REJECTED: 'danger',
                        EXPIRED: 'neutral',
                      };

                      const variant = statusColors[r.status] || 'default';

                      return (
                        <Badge variant={variant} size="sm">
                          {r.status}
                        </Badge>
                      );
                    },
                    width: '90px',
                    align: 'center'
                  },
                  {
                    key: 'quantity',
                    header: 'Qty',
                    accessor: (r) => formatNumber(r.quantity),
                    align: 'right',
                    width: '70px'
                  },
                  {
                    key: 'limit_price',
                    header: 'Limit',
                    accessor: (r) =>
                      r.limit_price
                        ? formatCurrency(r.limit_price)
                        : '—',
                    align: 'right',
                    width: '90px'
                  },
                  {
                    key: 'filled_quantity',
                    header: 'Filled',
                    accessor: (r) => formatNumber(r.filled_quantity || '0'),
                    align: 'right',
                    width: '70px'
                  },
                ]}
                data={openOrders.slice(0, 10)}
                keyExtractor={(r) => r.id}
                striped
                hoverable
                compact
              />
            ) : (
              <div className="text-center py-8 text-text-muted">
                <Activity className="w-12 h-12 mx-auto mb-3 opacity-50" />
                <p>No open orders</p>
              </div>
            )}
          </CardContent>
        </Card>

      </div>
    </div>
  );
}
