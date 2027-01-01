/** Backtesting Page */

import { useState } from 'react';
import { useStrategies, useCreateBacktest } from '@api/hooks';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@components/ui/Card';
import { Button } from '@components/ui/Button';
import { Input } from '@components/ui/Input';
import { Select } from '@components/ui/Select';
import { Table } from '@components/ui/Table';
import { Badge } from '@components/ui/Badge';
import { formatCurrency, formatPercentage } from '@api/client';
import {
  Play,
  BarChart2,
  TrendingUp,
  TrendingDown,
  Download,
  Clock,
  Loader2,
  CheckCircle,
  XCircle,
  FileText,
  Trash2
} from 'lucide-react';
import { cn } from '@utils/cn';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  AreaChart, Area, PieChart, Pie, Cell,
  Legend
} from 'recharts';

// Mock backtest runs
const generateMockBacktests = () => [
  {
    id: 'bt_001',
    strategy_id: 'strat_001',
    strategy_name: 'RSI Mean Reversion',
    status: 'completed',
    start_date: '2023-01-01',
    end_date: '2024-12-31',
    initial_capital: 100000,
    final_capital: 123400,
    total_return: 0.234,
    annual_return: 0.187,
    sharpe: 1.45,
    sortino: 1.89,
    max_drawdown: -0.089,
    calmar: 2.10,
    win_rate: 0.58,
    profit_factor: 1.67,
    total_trades: 156,
    avg_trade: 150.64,
    best_trade: 2340.50,
    worst_trade: -1200.75,
    avg_holding_days: 4.2,
    var_95: -0.023,
    cvar_95: -0.031,
    beta: 0.72,
    alpha: 0.098,
    information_ratio: 0.87,
    created_at: '2024-12-28T10:30:00Z',
    completed_at: '2024-12-28T10:35:00Z',
  },
  {
    id: 'bt_002',
    strategy_id: 'strat_002',
    strategy_name: 'MACD Trend Follower',
    status: 'completed',
    start_date: '2023-01-01',
    end_date: '2024-12-31',
    initial_capital: 100000,
    final_capital: 131200,
    total_return: 0.312,
    annual_return: 0.245,
    sharpe: 1.67,
    sortino: 2.12,
    max_drawdown: -0.112,
    calmar: 2.19,
    win_rate: 0.52,
    profit_factor: 1.89,
    total_trades: 89,
    avg_trade: 350.56,
    best_trade: 4560.00,
    worst_trade: -2100.25,
    avg_holding_days: 12.5,
    var_95: -0.031,
    cvar_95: -0.042,
    beta: 0.89,
    alpha: 0.134,
    information_ratio: 1.12,
    created_at: '2024-12-27T14:20:00Z',
    completed_at: '2024-12-27T14:28:00Z',
  },
  {
    id: 'bt_003',
    strategy_id: 'strat_003',
    strategy_name: 'Bollinger Band Breakout',
    status: 'completed',
    start_date: '2023-01-01',
    end_date: '2024-12-31',
    initial_capital: 100000,
    final_capital: 115600,
    total_return: 0.156,
    annual_return: 0.124,
    sharpe: 1.12,
    sortino: 1.34,
    max_drawdown: -0.067,
    calmar: 1.85,
    win_rate: 0.54,
    profit_factor: 1.42,
    total_trades: 203,
    avg_trade: 76.85,
    best_trade: 1890.00,
    worst_trade: -890.50,
    avg_holding_days: 2.8,
    var_95: -0.018,
    cvar_95: -0.024,
    beta: 0.58,
    alpha: 0.045,
    information_ratio: 0.62,
    created_at: '2024-12-20T09:15:00Z',
    completed_at: '2024-12-20T09:22:00Z',
  },
  {
    id: 'bt_004',
    strategy_id: 'strat_004',
    strategy_name: 'ML Ensemble Alpha',
    status: 'running',
    start_date: '2023-01-01',
    end_date: '2024-12-31',
    initial_capital: 100000,
    final_capital: 0,
    total_return: 0,
    annual_return: 0,
    sharpe: 0,
    sortino: 0,
    max_drawdown: 0,
    calmar: 0,
    win_rate: 0,
    profit_factor: 0,
    total_trades: 0,
    avg_trade: 0,
    best_trade: 0,
    worst_trade: 0,
    avg_holding_days: 0,
    var_95: 0,
    cvar_95: 0,
    beta: 0,
    alpha: 0,
    information_ratio: 0,
    created_at: '2024-12-30T09:00:00Z',
    completed_at: null,
  },
];

// Monthly returns for heatmap
const generateMonthlyReturns = () => {
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const years = ['2023', '2024'];
  const data: { year: string; month: string; value: string }[] = [];

  years.forEach(year => {
    months.forEach((month) => {
      const value = (Math.random() - 0.45) * 0.08; // Slight positive bias
      data.push({ year, month, value: value.toFixed(4) });
    });
  });

  return data;
};

const monthlyReturnsData = generateMonthlyReturns();

// Drawdown periods
const generateDrawdownPeriods = (): Array<{ start: string; end: string; peak: number; trough: number; drawdown: number; recovery_days: number }> => [
  { start: '2023-02-15', end: '2023-04-20', peak: 105000, trough: 96500, drawdown: -0.081, recovery_days: 45 },
  { start: '2023-07-10', end: '2023-09-25', peak: 112000, trough: 102000, drawdown: -0.089, recovery_days: 58 },
  { start: '2024-01-05', end: '2024-03-18', peak: 118000, trough: 109000, drawdown: -0.076, recovery_days: 42 },
  { start: '2024-06-20', end: '2024-08-10', peak: 125000, trough: 116000, drawdown: -0.072, recovery_days: 35 },
];

// Rolling metrics
const generateRollingMetrics = () => {
  const data: { date: string; sharpe: string; drawdown: string; winRate: string }[] = [];
  let date = new Date('2023-01-01');
  let sharpe = 1.2;
  let dd = -0.03;
  let winRate = 0.55;

  for (let i = 0; i < 104; i++) { // 104 weeks
    sharpe += (Math.random() - 0.5) * 0.15;
    sharpe = Math.max(0.3, Math.min(2.5, sharpe));

    dd += (Math.random() - 0.5) * 0.01;
    dd = Math.max(-0.15, Math.min(-0.01, dd));

    winRate += (Math.random() - 0.5) * 0.03;
    winRate = Math.max(0.4, Math.min(0.7, winRate));

    data.push({
      date: date.toISOString().split('T')[0],
      sharpe: sharpe.toFixed(2),
      drawdown: (dd * 100).toFixed(1),
      winRate: (winRate * 100).toFixed(1),
    });

    date = new Date(date.getTime() + 7 * 24 * 60 * 60 * 1000);
  }

  return data;
};

const rollingMetricsData = generateRollingMetrics();

export function Backtesting() {
  const [backtests] = useState(generateMockBacktests());
  const [activeTab, setActiveTab] = useState<'runs' | 'analytics' | 'compare'>('runs');
  const [selectedBacktest, setSelectedBacktest] = useState<typeof backtests[0] | null>(null);
  const [showNewModal, setShowNewModal] = useState(false);
  const [newBacktestForm, setNewBacktestForm] = useState({
    strategy_id: '',
    start_date: '2023-01-01',
    end_date: new Date().toISOString().split('T')[0],
    initial_capital: 100000,
    commission: 0.001,
    slippage: 0.0005,
  });

  const strategiesQuery = useStrategies(true);
  const strategies = strategiesQuery.data ?? [];
  const createBacktestMutation = useCreateBacktest();

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'completed': return <Badge variant="success" size="sm"><CheckCircle className="w-3 h-3 mr-1" /> Completed</Badge>;
      case 'running': return <Badge variant="info" size="sm"><Loader2 className="w-3 h-3 mr-1 animate-spin" /> Running</Badge>;
      case 'pending': return <Badge variant="warning" size="sm"><Clock className="w-3 h-3 mr-1" /> Pending</Badge>;
      case 'failed': return <Badge variant="danger" size="sm"><XCircle className="w-3 h-3 mr-1" /> Failed</Badge>;
      default: return <Badge variant="neutral" size="sm">{status}</Badge>;
    }
  };

  const handleRunBacktest = () => {
    setShowNewModal(true);
  };

  const handleViewBacktest = (bt: typeof backtests[0]) => {
    setSelectedBacktest(bt);
  };

  const handleDeleteBacktest = (id: string) => {
    if (window.confirm('Delete this backtest run?')) {
      // In real app, call delete API
      console.log('Delete backtest:', id);
    }
  };

  const handleSubmitNewBacktest = async (e: React.FormEvent) => {
    e.preventDefault();
    await createBacktestMutation.mutateAsync({
      strategy_id: newBacktestForm.strategy_id,
      start_date: newBacktestForm.start_date,
      end_date: newBacktestForm.end_date,
      initial_equity: newBacktestForm.initial_capital,
      symbols: [], // Would come from strategy in real app
    });
    setShowNewModal(false);
  };

  // Summary stats
  const completedRuns = backtests.filter(b => b.status === 'completed').length;
  const bestReturn = completedRuns > 0 ? Math.max(...backtests.filter(b => b.status === 'completed').map(b => b.total_return)) : 0;
  const avgSharpe = completedRuns > 0 ? backtests.filter(b => b.status === 'completed').reduce((sum, b) => sum + b.sharpe, 0) / completedRuns : 0;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-accent-green/10 flex items-center justify-center">
            <BarChart2 className="w-5 h-5 text-accent-green" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Backtesting</h1>
            <p className="text-text-muted mt-1">Run and analyze historical strategy performance</p>
          </div>
        </div>
        <Button onClick={handleRunBacktest}>
          <Play className="w-4 h-4 mr-1" aria-hidden="true" />
          New Backtest
        </Button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Total Runs</p>
                <p className="text-2xl font-bold text-text-primary">{backtests.length}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-blue/10 flex items-center justify-center">
                <FileText className="w-5 h-5 text-accent-blue" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Completed</p>
                <p className="text-2xl font-bold text-accent-green">{completedRuns}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-green/10 flex items-center justify-center">
                <CheckCircle className="w-5 h-5 text-accent-green" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Best Return</p>
                <p className="text-2xl font-bold text-accent-green">+{formatPercentage((bestReturn * 100).toString(), 1)}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-yellow/10 flex items-center justify-center">
                <TrendingUp className="w-5 h-5 text-accent-yellow" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Avg Sharpe</p>
                <p className="text-2xl font-bold text-text-primary">{avgSharpe.toFixed(2)}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-purple/10 flex items-center justify-center">
                <BarChart2 className="w-5 h-5 text-accent-purple" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-bg-tertiary rounded-lg p-1" role="tablist">
        <button
          role="tab"
          aria-selected={activeTab === 'runs'}
          onClick={() => setActiveTab('runs')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'runs'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          Backtest Runs
        </button>
        <button
          role="tab"
          aria-selected={activeTab === 'analytics'}
          onClick={() => setActiveTab('analytics')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'analytics'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          Analytics
        </button>
        <button
          role="tab"
          aria-selected={activeTab === 'compare'}
          onClick={() => setActiveTab('compare')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'compare'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          Compare
        </button>
      </div>

      {/* Runs Tab */}
      {activeTab === 'runs' && (
        <Card variant="default">
          <CardContent className="p-0">
            <Table
              columns={[
                {
                  key: 'strategy_name',
                  header: 'Strategy',
                  accessor: (r) => (
                    <div>
                      <p className="font-medium text-text-primary">{r.strategy_name}</p>
                      <p className="text-sm text-text-muted">ID: {r.id}</p>
                    </div>
                  ),
                  width: '200px'
                },
                {
                  key: 'status',
                  header: 'Status',
                  accessor: (r) => getStatusBadge(r.status),
                  width: '120px'
                },
                {
                  key: 'period',
                  header: 'Period',
                  accessor: (r) => (
                    <div className="text-sm">
                      <span className="font-mono">{r.start_date}</span> → <span className="font-mono">{r.end_date}</span>
                    </div>
                  ),
                  width: '180px'
                },
                {
                  key: 'capital',
                  header: 'Capital',
                  accessor: (r) => (
                    <div className="text-right">
                      <p className="font-mono text-text-primary">{formatCurrency(r.initial_capital.toFixed(0))}</p>
                      <p className="text-xs text-text-muted">{formatCurrency(r.final_capital.toFixed(0))} final</p>
                    </div>
                  ),
                  width: '140px',
                  align: 'right'
                },
                {
                  key: 'total_return',
                  header: 'Total Return',
                  accessor: (r) => (
                    <span className={cn('font-mono font-medium', r.total_return >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {r.total_return >= 0 ? '+' : ''}{formatPercentage((r.total_return * 100).toString(), 1)}
                    </span>
                  ),
                  align: 'right',
                  width: '120px'
                },
                {
                  key: 'annual_return',
                  header: 'Annual Return',
                  accessor: (r) => <span className="font-mono text-text-secondary">{formatPercentage((r.annual_return * 100).toString(), 1)}</span>,
                  align: 'right',
                  width: '120px'
                },
                {
                  key: 'sharpe',
                  header: 'Sharpe',
                  accessor: (r) => (
                    <span className={cn('font-mono font-medium', r.sharpe > 1.5 ? 'text-accent-green' : r.sharpe > 1 ? 'text-accent-yellow' : 'text-accent-red')}>
                      {r.sharpe.toFixed(2)}
                    </span>
                  ),
                  align: 'right',
                  width: '90px'
                },
                {
                  key: 'max_drawdown',
                  header: 'Max DD',
                  accessor: (r) => (
                    <span className="font-mono font-medium text-accent-red">
                      {formatPercentage((r.max_drawdown * 100).toString(), 1)}
                    </span>
                  ),
                  align: 'right',
                  width: '90px'
                },
                {
                  key: 'win_rate',
                  header: 'Win Rate',
                  accessor: (r) => <span className={cn('font-mono', r.win_rate > 0.55 ? 'text-accent-green' : 'text-text-primary')}>{formatPercentage((r.win_rate * 100).toString(), 1)}</span>,
                  align: 'right',
                  width: '90px'
                },
                {
                  key: 'total_trades',
                  header: 'Trades',
                  accessor: (r) => <span className="font-mono text-text-secondary">{r.total_trades}</span>,
                  align: 'right',
                  width: '80px'
                },
                {
                  key: 'created_at',
                  header: 'Created',
                  accessor: (r) => <span className="text-sm text-text-muted">{new Date(r.created_at).toLocaleDateString()}</span>,
                  width: '120px'
                },
                {
                  key: 'actions',
                  header: '',
                  accessor: (r) => (
                    <div className="flex items-center justify-end gap-1">
                      <Button variant="ghost" size="icon" onClick={() => handleViewBacktest(r)} aria-label="View details">
                        <FileText className="w-4 h-4" />
                      </Button>
                      <Button variant="ghost" size="icon" onClick={() => handleDeleteBacktest(r.id)} aria-label="Delete" className="text-accent-red hover:text-accent-red">
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  ),
                  width: '100px',
                  align: 'right'
                },
              ]}
              data={backtests}
              keyExtractor={(r) => r.id}
              striped
              hoverable
            />
          </CardContent>
        </Card>
      )}

      {/* Analytics Tab */}
      {activeTab === 'analytics' && selectedBacktest && (
        <div className="space-y-6">
          {/* Backtest Header */}
          <Card variant="default">
            <CardHeader>
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <div>
                  <h3 className="text-xl font-bold text-text-primary">{selectedBacktest.strategy_name}</h3>
                  <p className="text-text-muted mt-1">
                    {selectedBacktest.start_date} to {selectedBacktest.end_date} •
                    {formatCurrency(selectedBacktest.initial_capital.toFixed(0))} initial capital
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {getStatusBadge(selectedBacktest.status)}
                  <Button variant="outline" size="sm">
                    <Download className="w-4 h-4 mr-1" />
                    Export Report
                  </Button>
                </div>
              </div>
            </CardHeader>
          </Card>

          {/* Key Metrics Grid */}
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4">
            {[
              { label: 'Total Return', value: formatPercentage((selectedBacktest.total_return * 100).toString(), 1), color: selectedBacktest.total_return >= 0 ? 'text-accent-green' : 'text-accent-red', icon: TrendingUp },
              { label: 'Annual Return', value: formatPercentage((selectedBacktest.annual_return * 100).toString(), 1), color: 'text-text-primary', icon: TrendingUp },
              { label: 'Sharpe Ratio', value: selectedBacktest.sharpe.toFixed(2), color: selectedBacktest.sharpe > 1.5 ? 'text-accent-green' : selectedBacktest.sharpe > 1 ? 'text-accent-yellow' : 'text-accent-red', icon: BarChart2 },
              { label: 'Sortino Ratio', value: selectedBacktest.sortino.toFixed(2), color: 'text-text-primary', icon: BarChart2 },
              { label: 'Max Drawdown', value: formatPercentage((selectedBacktest.max_drawdown * 100).toString(), 1), color: 'text-accent-red', icon: TrendingDown },
              { label: 'Calmar Ratio', value: selectedBacktest.calmar.toFixed(2), color: 'text-text-primary', icon: BarChart2 },
            ].map((m, i) => (
              <Card key={i} variant="default">
                <CardContent className="py-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-text-muted">{m.label}</p>
                      <p className={cn('text-2xl font-bold', m.color)}>{m.value}</p>
                    </div>
                    <div className="w-10 h-10 rounded-xl bg-bg-tertiary flex items-center justify-center">
                      <m.icon className="w-5 h-5 text-text-muted" />
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>

          {/* Equity Curve & Drawdown */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card variant="default">
              <CardHeader>
                <CardTitle>Equity Curve</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[350px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={generateEquityData(selectedBacktest)} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="equityGradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#10b981" stopOpacity={0.3}/>
                          <stop offset="95%" stopColor="#10b981" stopOpacity={0}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { month: 'short', year: '2-digit' })} interval="preserveStartEnd" />
                      <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => '$' + (v/1000).toFixed(0) + 'k'} width={50} />
                      <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={(label) => new Date(String(label ?? '')).toLocaleDateString()} formatter={(value) => ['$' + (typeof value === 'number' ? value.toLocaleString() : String(value ?? '')), 'Equity']} />
                      <Area type="monotone" dataKey="equity" stroke="#10b981" strokeWidth={2} fillOpacity={1} fill="url(#equityGradient)" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Drawdown</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[350px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={generateDrawdownData(selectedBacktest)} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="ddGradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3}/>
                          <stop offset="95%" stopColor="#ef4444" stopOpacity={0}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { month: 'short', year: '2-digit' })} interval="preserveStartEnd" />
                      <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => (v * 100).toFixed(1) + '%'} width={50} />
                      <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={(label) => new Date(String(label ?? '')).toLocaleDateString()} formatter={(value) => [(typeof value === 'number' ? (value * 100).toFixed(2) : String(value ?? '')) + '%', 'Drawdown']} />
                      <Area type="monotone" dataKey="drawdown" stroke="#ef4444" strokeWidth={2} fillOpacity={1} fill="url(#ddGradient)" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Monthly Returns Heatmap & Rolling Metrics */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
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
                        <th className="text-right p-2 font-medium">Annual</th>
                      </tr>
                    </thead>
                    <tbody>
                      {['2023', '2024'].map(year => {
                        const yearData = monthlyReturnsData.filter(d => d.year === year);
                        const annual = yearData.reduce((sum, d) => sum + parseFloat(d.value), 0);
                        return (
                          <tr key={year}>
                            <td className="p-2 font-medium text-text-primary">{year}</td>
                            {yearData.map(d => (
                              <td key={d.month} className="p-2 text-center">
                                <div className={cn(
                                  'w-full h-8 rounded text-xs flex items-center justify-center font-mono',
                                  parseFloat(d.value) >= 0 ? 'bg-accent-green/20 text-accent-green' : 'bg-accent-red/20 text-accent-red'
                                )}>
                                  {parseFloat(d.value) >= 0 ? '+' : ''}{formatPercentage(d.value, 1)}
                                </div>
                              </td>
                            ))}
                            <td className="p-2 text-right font-mono font-medium">{annual >= 0 ? '+' : ''}{formatPercentage(annual.toFixed(4), 1)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Rolling Metrics (20-week)</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[350px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={rollingMetricsData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { month: 'short' })} interval="preserveStartEnd" />
                      <YAxis yAxisId="left" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => v} width={50} orientation="left" domain={[0, 3]} />
                      <YAxis yAxisId="right" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => v + '%'} width={50} orientation="right" domain={[-15, 0]} />
                      <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={(label) => new Date(String(label ?? '')).toLocaleDateString()} formatter={(value) => [typeof value === 'number' ? value.toFixed(2) : String(value ?? ''), '']} />
                      <Legend />
                      <Line yAxisId="left" type="monotone" dataKey="sharpe" stroke="#3b82f6" strokeWidth={2} dot={false} name="Sharpe Ratio" />
                      <Line yAxisId="right" type="monotone" dataKey="drawdown" stroke="#ef4444" strokeWidth={2} dot={false} name="Max DD %" />
                      <Line yAxisId="right" type="monotone" dataKey="winRate" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 5" dot={false} name="Win Rate %" />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Trade Analysis */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card variant="default">
              <CardHeader>
                <CardTitle>Trade Distribution</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={[
                          { name: 'Wins', value: selectedBacktest.win_rate * selectedBacktest.total_trades },
                          { name: 'Losses', value: (1 - selectedBacktest.win_rate) * selectedBacktest.total_trades },
                        ]}
                        cx="50%"
                        cy="50%"
                        innerRadius={60}
                        outerRadius={100}
                        fill="#8884d8"
                        paddingAngle={2}
                        dataKey="value"
                      >
                        <Cell fill="#10b981" />
                        <Cell fill="#ef4444" />
                      </Pie>
                      <Tooltip formatter={(value, name) => [typeof value === 'number' ? value.toFixed(0) : String(value ?? ''), String(name ?? 'Trades')]} contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <div className="flex justify-center gap-6 mt-4 text-sm">
                  <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-full bg-accent-green" /> Wins: {(selectedBacktest.win_rate * 100).toFixed(1)}%</span>
                  <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-full bg-accent-red" /> Losses: {(100 - selectedBacktest.win_rate * 100).toFixed(1)}%</span>
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Risk Metrics</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-2 gap-4">
                  {[
                    { label: 'VaR (95%)', value: formatPercentage((selectedBacktest.var_95 * 100).toString(), 2), desc: 'Value at Risk' },
                    { label: 'CVaR (95%)', value: formatPercentage((selectedBacktest.cvar_95 * 100).toString(), 2), desc: 'Conditional VaR' },
                    { label: 'Beta', value: selectedBacktest.beta.toFixed(2), desc: 'vs Benchmark' },
                    { label: 'Alpha', value: formatPercentage((selectedBacktest.alpha * 100).toString(), 2), desc: 'Excess Return' },
                    { label: 'Info Ratio', value: selectedBacktest.information_ratio.toFixed(2), desc: 'Alpha/Tracking Error' },
                    { label: 'Avg Holding', value: selectedBacktest.avg_holding_days.toFixed(1) + ' days', desc: 'Per Trade' },
                  ].map((m, i) => (
                    <div key={i} className="p-3 bg-bg-tertiary rounded-lg">
                      <p className="text-xs text-text-muted">{m.label}</p>
                      <p className="font-mono font-medium text-text-primary">{m.value}</p>
                      <p className="text-xs text-text-muted">{m.desc}</p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Drawdown Periods */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Major Drawdown Periods</CardTitle>
            </CardHeader>
            <CardContent>
              <Table
                columns={[
                  { key: 'start', header: 'Start', accessor: (r) => r.start, width: '120px' },
                  { key: 'end', header: 'End', accessor: (r) => r.end, width: '120px' },
                  { key: 'peak', header: 'Peak', accessor: (r) => formatCurrency(r.peak.toFixed(0)), align: 'right', width: '120px' },
                  { key: 'trough', header: 'Trough', accessor: (r) => formatCurrency(r.trough.toFixed(0)), align: 'right', width: '120px' },
                  { key: 'drawdown', header: 'Drawdown', accessor: (r) => <span className="font-mono font-medium text-accent-red">{formatPercentage((r.drawdown * 100).toString(), 1)}</span>, align: 'right', width: '120px' },
                  { key: 'recovery_days', header: 'Recovery (days)', accessor: (r) => r.recovery_days, align: 'right', width: '140px' },
                ]}
                data={generateDrawdownPeriods()}
                keyExtractor={(r: { start: string; end: string; peak: number; trough: number; drawdown: number; recovery_days: number }) => r.start}
                striped
                hoverable
                compact
              />
            </CardContent>
          </Card>
        </div>
      )}

      {/* Compare Tab */}
      {activeTab === 'compare' && (
        <div className="space-y-6">
          <Card variant="default">
            <CardHeader>
              <CardTitle>Strategy Comparison</CardTitle>
              <CardDescription>Select backtests to compare side by side</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-text-muted border-b border-border">
                      <th className="text-left p-3 font-medium">Metric</th>
                      {backtests.filter(b => b.status === 'completed').map(b => (
                        <th key={b.id} className="text-right p-3 font-medium max-w-[140px] truncate">{b.strategy_name}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {[
                      { key: 'total_return', label: 'Total Return', format: (v: number) => formatPercentage((v * 100).toString(), 1), color: (v: number) => v >= 0 ? 'text-accent-green' : 'text-accent-red' },
                      { key: 'annual_return', label: 'Annual Return', format: (v: number) => formatPercentage((v * 100).toString(), 1), color: () => 'text-text-primary' },
                      { key: 'sharpe', label: 'Sharpe Ratio', format: (v: number) => v.toFixed(2), color: (v: number) => v > 1.5 ? 'text-accent-green' : v > 1 ? 'text-accent-yellow' : 'text-accent-red' },
                      { key: 'sortino', label: 'Sortino Ratio', format: (v: number) => v.toFixed(2), color: () => 'text-text-primary' },
                      { key: 'max_drawdown', label: 'Max Drawdown', format: (v: number) => formatPercentage((v * 100).toString(), 1), color: () => 'text-accent-red' },
                      { key: 'calmar', label: 'Calmar Ratio', format: (v: number) => v.toFixed(2), color: () => 'text-text-primary' },
                      { key: 'win_rate', label: 'Win Rate', format: (v: number) => formatPercentage((v * 100).toString(), 1), color: (v: number) => v > 0.55 ? 'text-accent-green' : 'text-text-primary' },
                      { key: 'profit_factor', label: 'Profit Factor', format: (v: number) => v.toFixed(2), color: () => 'text-text-primary' },
                      { key: 'total_trades', label: 'Total Trades', format: (v: number) => v.toString(), color: () => 'text-text-secondary' },
                      { key: 'avg_trade', label: 'Avg Trade', format: (v: number) => formatCurrency(v.toFixed(2)), color: () => 'text-text-secondary' },
                      { key: 'var_95', label: 'VaR (95%)', format: (v: number) => formatPercentage((v * 100).toString(), 2), color: () => 'text-text-secondary' },
                    ].map(row => (
                      <tr key={row.key} className="border-b border-border/50 hover:bg-bg-tertiary/50">
                        <td className="p-3 font-medium text-text-secondary">{row.label}</td>
                        {backtests.filter(b => b.status === 'completed').map(b => (
                          <td key={b.id} className="p-3 text-right">
                            <span className={cn('font-mono', row.color(b[row.key as keyof typeof b] as number))}>
                              {row.format(b[row.key as keyof typeof b] as number)}
                            </span>
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          {/* Equity Curves Comparison */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Equity Curves Comparison</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="h-[400px]">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={generateComparisonEquityData()} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                    <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { month: 'short' })} interval="preserveStartEnd" />
                    <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => (v * 100).toFixed(0) + '%'} width={50} />
                    <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={(label) => new Date(String(label ?? '')).toLocaleDateString()} formatter={(value, name) => [name, (typeof value === 'number' ? (value * 100).toFixed(1) : String(value ?? '')) + '%']} />
                    <Legend />
                    {backtests.filter(b => b.status === 'completed').map((b, i) => (
                      <Line key={b.id} type="monotone" dataKey={b.id} stroke={getComparisonColor(i)} strokeWidth={2} dot={false} name={b.strategy_name} />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* No backtest selected for analytics */}
      {activeTab === 'analytics' && !selectedBacktest && (
        <Card variant="default">
          <CardContent className="py-16 text-center">
            <BarChart2 className="w-16 h-16 mx-auto mb-4 opacity-30" aria-hidden="true" />
            <h3 className="text-lg font-medium text-text-primary mb-1">Select a backtest run</h3>
            <p className="text-text-muted">Choose a completed backtest from the Runs tab to view detailed analytics</p>
          </CardContent>
        </Card>
      )}

      {/* New Backtest Modal */}
      {showNewModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setShowNewModal(false)}>
          <Card variant="elevated" className="w-full max-w-md max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <CardTitle>New Backtest Run</CardTitle>
            </CardHeader>
            <form onSubmit={handleSubmitNewBacktest}>
              <CardContent className="space-y-4">
                <Select
                  label="Strategy"
                  options={strategies.map((s: { id: string; name: string }) => ({ value: s.id, label: s.name }))}
                  value={newBacktestForm.strategy_id}
                  onChange={(value) => setNewBacktestForm({...newBacktestForm, strategy_id: value})}
                  placeholder="Select strategy"
                  required
                />

                <div className="grid grid-cols-2 gap-4">
                  <Input label="Start Date" type="date" value={newBacktestForm.start_date} onChange={(e) => setNewBacktestForm({...newBacktestForm, start_date: e.target.value})} required />
                  <Input label="End Date" type="date" value={newBacktestForm.end_date} onChange={(e) => setNewBacktestForm({...newBacktestForm, end_date: e.target.value})} required />
                </div>

                <Input
                  label="Initial Capital"
                  type="number"
                  min="1000"
                  step="1000"
                  value={newBacktestForm.initial_capital}
                  onChange={(e) => setNewBacktestForm({...newBacktestForm, initial_capital: parseInt(e.target.value)})}
                  required
                />

                <div className="grid grid-cols-2 gap-4">
                  <Input
                    label="Commission (%)"
                    type="number"
                    step="0.0001"
                    min="0"
                    max="0.1"
                    value={newBacktestForm.commission}
                    onChange={(e) => setNewBacktestForm({...newBacktestForm, commission: parseFloat(e.target.value)})}
                  />
                  <Input
                    label="Slippage (%)"
                    type="number"
                    step="0.0001"
                    min="0"
                    max="0.01"
                    value={newBacktestForm.slippage}
                    onChange={(e) => setNewBacktestForm({...newBacktestForm, slippage: parseFloat(e.target.value)})}
                  />
                </div>

                <div className="flex justify-end gap-2 pt-4 border-t border-border">
                  <Button type="button" variant="ghost" onClick={() => setShowNewModal(false)}>Cancel</Button>
                  <Button type="submit" disabled={createBacktestMutation.isPending}>
                    {createBacktestMutation.isPending ? (
                      <>
                        <Loader2 className="w-4 h-4 mr-1 animate-spin" />
                        Running...
                      </>
                    ) : (
                      'Run Backtest'
                    )}
                  </Button>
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
function generateEquityData(bt: any) {
  const data = [];
  const days = Math.ceil((new Date(bt.end_date).getTime() - new Date(bt.start_date).getTime()) / (1000 * 60 * 60 * 24));
  let equity = bt.initial_capital;
  const dailyReturn = bt.total_return / Math.max(1, days / 252); // Approximate
  const dailyVol = 0.01;

  let date = new Date(bt.start_date);
  for (let i = 0; i <= days; i += Math.max(1, Math.floor(days / 200))) {
    const drift = dailyReturn / 252;
    const shock = (Math.random() - 0.5) * dailyVol;
    equity *= (1 + drift + shock);
    data.push({ date: date.toISOString().split('T')[0], equity });
    date = new Date(date.getTime() + Math.max(1, Math.floor(days / 200)) * 24 * 60 * 60 * 1000);
  }

  return data;
}

function generateDrawdownData(bt: any) {
  const equityData = generateEquityData(bt);
  let peak = equityData[0]?.equity || bt.initial_capital;
  return equityData.map(d => {
    peak = Math.max(peak, d.equity);
    const dd = (d.equity - peak) / peak;
    return { date: d.date, drawdown: dd };
  });
}

function generateComparisonEquityData() {
  const data = [];
  const backtests = generateMockBacktests().filter(b => b.status === 'completed');
  let date = new Date('2023-01-01');

  for (let i = 0; i < 104; i++) { // 104 weeks
    const point: any = { date: date.toISOString().split('T')[0] };

    backtests.forEach((b) => {
      const baseReturn = b.total_return / 104;
      const volatility = 0.015;
      const weeklyReturn = baseReturn + (Math.random() - 0.5) * volatility;
      const prevValue = point[b.id] || 0;
      point[b.id] = prevValue + weeklyReturn;
    });

    data.push(point);
    date = new Date(date.getTime() + 7 * 24 * 60 * 60 * 1000);
  }

  return data;
}

function getComparisonColor(index: number) {
  const colors = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ef4444', '#ec4899', '#06b6d4', '#84cc16'];
  return colors[index % colors.length];
}

