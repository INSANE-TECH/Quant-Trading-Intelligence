/** Strategies Page */

import { useState } from 'react';
import { useCreateStrategy, useUpdateStrategy, useDeleteStrategy } from '@api/hooks';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Table } from '@/components/ui/Table';
import { Badge } from '@/components/ui/Badge';
import { formatPercentage } from '@api/client';
import {
  Plus,
  Edit,
  Trash2,
  Play,
  Pause,
  StopCircle,
  Zap,
  BarChart2,
  ChevronDown,
  ExternalLink,
  Loader2,
  AlertTriangle,
  TrendingUp,
  GitBranch,
  Calculator,
  Brain
} from 'lucide-react';
import { cn } from '@utils/cn';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';

// Strategy types
const STRATEGY_TYPES = [
  { value: 'mean_reversion', label: 'Mean Reversion', icon: Zap },
  { value: 'momentum', label: 'Momentum', icon: TrendingUp },
  { value: 'breakout', label: 'Breakout', icon: BarChart2 },
  { value: 'pairs_trading', label: 'Pairs Trading', icon: GitBranch },
  { value: 'statistical_arbitrage', label: 'Stat Arb', icon: Calculator },
  { value: 'ml_based', label: 'ML-Based', icon: Brain },
];

// Mock strategies data
const generateMockStrategies = () => [
  {
    id: 'strat_001',
    name: 'RSI Mean Reversion',
    type: 'mean_reversion',
    description: 'Buys oversold stocks (RSI < 30) and sells overbought (RSI > 70) with 14-day lookback',
    status: 'active',
    symbols: ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA'],
    timeframe: '1D',
    parameters: { rsi_period: 14, oversold: 30, overbought: 70, position_size: 0.1 },
    performance: { total_return: 0.234, sharpe: 1.45, max_drawdown: -0.089, win_rate: 0.58, total_trades: 156 },
    risk: { max_position_pct: 0.15, stop_loss_pct: 0.05, max_daily_loss: 0.02 },
    created_at: '2024-01-15T10:30:00Z',
    updated_at: '2024-12-20T14:22:00Z',
    last_run: '2024-12-30T09:30:00Z',
  },
  {
    id: 'strat_002',
    name: 'MACD Trend Follower',
    type: 'momentum',
    description: 'Follows MACD crossover signals with volume confirmation',
    status: 'active',
    symbols: ['NVDA', 'META', 'NFLX', 'ADBE', 'CRM'],
    timeframe: '4h',
    parameters: { fast_period: 12, slow_period: 26, signal_period: 9, volume_threshold: 1.5 },
    performance: { total_return: 0.312, sharpe: 1.67, max_drawdown: -0.112, win_rate: 0.52, total_trades: 89 },
    risk: { max_position_pct: 0.20, stop_loss_pct: 0.06, max_daily_loss: 0.025 },
    created_at: '2024-03-22T08:15:00Z',
    updated_at: '2024-12-28T11:45:00Z',
    last_run: '2024-12-30T08:00:00Z',
  },
  {
    id: 'strat_003',
    name: 'Bollinger Band Breakout',
    type: 'breakout',
    description: 'Trades breakouts from Bollinger Band squeeze with ATR-based stops',
    status: 'paused',
    symbols: ['JPM', 'BAC', 'WFC', 'C', 'GS'],
    timeframe: '1h',
    parameters: { bb_period: 20, bb_std: 2, atr_period: 14, atr_multiplier: 2.0 },
    performance: { total_return: 0.156, sharpe: 1.12, max_drawdown: -0.067, win_rate: 0.54, total_trades: 203 },
    risk: { max_position_pct: 0.10, stop_loss_pct: 0.04, max_daily_loss: 0.015 },
    created_at: '2024-06-10T14:20:00Z',
    updated_at: '2024-12-15T16:30:00Z',
    last_run: '2024-12-20T10:00:00Z',
  },
  {
    id: 'strat_004',
    name: 'ML Ensemble Alpha',
    type: 'ml_based',
    description: 'Ensemble of LSTM, Transformer, and XGBoost models for directional prediction',
    status: 'active',
    symbols: ['SPY', 'QQQ', 'IWM', 'DIA'],
    timeframe: '1D',
    parameters: { models: ['lstm_v1', 'transformer_v1', 'xgboost_v2'], ensemble_weights: [0.3, 0.4, 0.3], confidence_threshold: 0.65 },
    performance: { total_return: 0.421, sharpe: 2.15, max_drawdown: -0.098, win_rate: 0.63, total_trades: 67 },
    risk: { max_position_pct: 0.25, stop_loss_pct: 0.08, max_daily_loss: 0.03 },
    created_at: '2024-09-01T12:00:00Z',
    updated_at: '2024-12-29T09:15:00Z',
    last_run: '2024-12-30T09:30:00Z',
  },
];

export function Strategies() {
  const [strategies] = useState(generateMockStrategies());
  const [activeTab, setActiveTab] = useState<'overview' | 'builder' | 'performance'>('overview');
  const [selectedStrategy, setSelectedStrategy] = useState<typeof strategies[0] | null>(null);
  const [showModal, setShowModal] = useState(false);
  const [modalMode, setModalMode] = useState<'create' | 'edit' | 'view'>('create');
  const [formData, setFormData] = useState({
    name: '',
    type: 'mean_reversion',
    description: '',
    symbols: '',
    timeframe: '1D',
    parameters: {},
    risk: { max_position_pct: 0.15, stop_loss_pct: 0.05, max_daily_loss: 0.02 },
  });

  const createStrategyMutation = useCreateStrategy();
  const updateStrategyMutation = useUpdateStrategy();
  const deleteStrategyMutation = useDeleteStrategy();

  // Strategy status colors
  
  const handleCreateStrategy = () => {
    setModalMode('create');
    setFormData({
      name: '',
      type: 'mean_reversion',
      description: '',
      symbols: '',
      timeframe: '1D',
      parameters: {},
      risk: { max_position_pct: 0.15, stop_loss_pct: 0.05, max_daily_loss: 0.02 },
    });
    setShowModal(true);
  };

  const handleEditStrategy = (strategy: typeof strategies[0]) => {
    setModalMode('edit');
    setSelectedStrategy(strategy);
    setFormData({
      name: strategy.name,
      type: strategy.type,
      description: strategy.description,
      symbols: strategy.symbols.join(', '),
      timeframe: strategy.timeframe,
      parameters: strategy.parameters,
      risk: strategy.risk,
    });
    setShowModal(true);
  };

  const handleViewStrategy = (strategy: typeof strategies[0]) => {
    setModalMode('view');
    setSelectedStrategy(strategy);
    setShowModal(true);
  };

  const handleDeleteStrategy = async (id: string) => {
    if (window.confirm('Are you sure you want to delete this strategy?')) {
      await deleteStrategyMutation.mutateAsync(id);
    }
  };

  const handleSubmitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    const symbolsArray = formData.symbols.split(',').map(s => s.trim()).filter(Boolean);
    const payload = { ...formData, symbols: symbolsArray };
    if (modalMode === 'create') {
      await createStrategyMutation.mutateAsync(payload);
    } else if (modalMode === 'edit' && selectedStrategy) {
      await updateStrategyMutation.mutateAsync({ id: selectedStrategy.id, data: { ...payload, id: selectedStrategy.id } });
    }
    setShowModal(false);
  };

  // Summary stats
  const activeStrategies = strategies.filter(s => s.status === 'active').length;
  const totalReturn = strategies.reduce((sum, s) => sum + s.performance.total_return, 0) / strategies.length;
  const avgSharpe = strategies.reduce((sum, s) => sum + s.performance.sharpe, 0) / strategies.length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-accent-blue/10 flex items-center justify-center">
            <Zap className="w-5 h-5 text-accent-blue" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Strategies</h1>
            <p className="text-text-muted mt-1">Create, manage, and monitor trading strategies</p>
          </div>
        </div>
        <Button onClick={handleCreateStrategy}>
          <Plus className="w-4 h-4 mr-1" aria-hidden="true" />
          New Strategy
        </Button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Total Strategies</p>
                <p className="text-2xl font-bold text-text-primary">{strategies.length}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-blue/10 flex items-center justify-center">
                <Zap className="w-5 h-5 text-accent-blue" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Active</p>
                <p className="text-2xl font-bold text-accent-green">{activeStrategies}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-green/10 flex items-center justify-center">
                <Play className="w-5 h-5 text-accent-green" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Avg Return</p>
                <p className="text-2xl font-bold text-text-primary">{formatPercentage((totalReturn * 100).toString(), 1)}</p>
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
          aria-selected={activeTab === 'overview'}
          onClick={() => setActiveTab('overview')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'overview'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          All Strategies
        </button>
        <button
          role="tab"
          aria-selected={activeTab === 'builder'}
          onClick={() => setActiveTab('builder')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'builder'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          Strategy Builder
        </button>
        <button
          role="tab"
          aria-selected={activeTab === 'performance'}
          onClick={() => setActiveTab('performance')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'performance'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          Performance
        </button>
      </div>

      {/* Overview Tab */}
      {activeTab === 'overview' && (
        <Card variant="default">
          <CardContent className="p-0">
            <Table
              columns={[
                {
                  key: 'name',
                  header: 'Strategy',
                  accessor: (r) => (
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-medium text-text-primary">{r.name}</p>
                        {r.status === 'active' ? (
                        <Badge variant="success" size="sm"><Play className="w-3 h-3 mr-1" /> Active</Badge>
                      ) : r.status === 'paused' ? (
                        <Badge variant="warning" size="sm"><Pause className="w-3 h-3 mr-1" /> Paused</Badge>
                      ) : r.status === 'stopped' ? (
                        <Badge variant="danger" size="sm"><StopCircle className="w-3 h-3 mr-1" /> Stopped</Badge>
                      ) : r.status === 'error' ? (
                        <Badge variant="danger" size="sm"><AlertTriangle className="w-3 h-3 mr-1" /> Error</Badge>
                      ) : (
                        <Badge variant="neutral" size="sm">{r.status}</Badge>
                      )}
                      </div>
                      <p className="text-sm text-text-muted truncate max-w-xs">{r.description}</p>
                    </div>
                  ),
                  width: '280px'
                },
                {
                  key: 'type',
                  header: 'Type',
                  accessor: (r) => (
                    <Badge variant="neutral" size="sm">
                      {STRATEGY_TYPES.find(t => t.value === r.type)?.label || r.type}
                    </Badge>
                  ),
                  width: '140px'
                },
                {
                  key: 'symbols',
                  header: 'Symbols',
                  accessor: (r) => (
                    <div className="flex flex-wrap gap-1">
                      {r.symbols.slice(0, 5).map(s => (
                        <Badge key={s} variant="neutral" size="sm">{s}</Badge>
                      ))}
                      {r.symbols.length > 5 && (
                        <Badge variant="neutral" size="sm">+{r.symbols.length - 5} more</Badge>
                      )}
                    </div>
                  ),
                  width: '200px'
                },
                {
                  key: 'timeframe',
                  header: 'Timeframe',
                  accessor: (r) => <Badge variant="neutral" size="sm">{r.timeframe}</Badge>,
                  width: '100px'
                },
                {
                  key: 'total_return',
                  header: 'Total Return',
                  accessor: (r) => (
                    <span className={cn('font-mono font-medium', r.performance.total_return >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {r.performance.total_return >= 0 ? '+' : ''}{formatPercentage((r.performance.total_return * 100).toString(), 1)}
                    </span>
                  ),
                  align: 'right',
                  width: '120px'
                },
                {
                  key: 'sharpe',
                  header: 'Sharpe',
                  accessor: (r) => (
                    <span className={cn('font-mono font-medium', r.performance.sharpe > 1.5 ? 'text-accent-green' : r.performance.sharpe > 1 ? 'text-accent-yellow' : 'text-accent-red')}>
                      {r.performance.sharpe.toFixed(2)}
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
                      {formatPercentage((r.performance.max_drawdown * 100).toString(), 1)}
                    </span>
                  ),
                  align: 'right',
                  width: '90px'
                },
                {
                  key: 'win_rate',
                  header: 'Win Rate',
                  accessor: (r) => (
                    <span className={cn('font-mono font-medium', r.performance.win_rate > 0.55 ? 'text-accent-green' : 'text-text-primary')}>
                      {formatPercentage((r.performance.win_rate * 100).toString(), 1)}
                    </span>
                  ),
                  align: 'right',
                  width: '90px'
                },
                {
                  key: 'total_trades',
                  header: 'Trades',
                  accessor: (r) => <span className="font-mono text-text-secondary">{r.performance.total_trades}</span>,
                  align: 'right',
                  width: '80px'
                },
                {
                  key: 'last_run',
                  header: 'Last Run',
                  accessor: (r) => <span className="text-sm text-text-muted">{new Date(r.last_run).toLocaleDateString()}</span>,
                  width: '120px'
                },
                {
                  key: 'actions',
                  header: '',
                  accessor: (r) => (
                    <div className="flex items-center justify-end gap-1">
                      <Button variant="ghost" size="icon" onClick={() => handleViewStrategy(r)} aria-label="View">
                        <ExternalLink className="w-4 h-4" />
                      </Button>
                      <Button variant="ghost" size="icon" onClick={() => handleEditStrategy(r)} aria-label="Edit">
                        <Edit className="w-4 h-4" />
                      </Button>
                      <Button variant="ghost" size="icon" onClick={() => handleDeleteStrategy(r.id)} aria-label="Delete" className="text-accent-red hover:text-accent-red">
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  ),
                  width: '120px',
                  align: 'right'
                },
              ]}
              data={strategies}
              keyExtractor={(r) => r.id}
              striped
              hoverable
            />
          </CardContent>
        </Card>
      )}

      {/* Strategy Builder Tab */}
      {activeTab === 'builder' && (
        <div className="space-y-6">
          <Card variant="default">
            <CardHeader>
              <CardTitle>Strategy Builder</CardTitle>
              <CardDescription>Create new strategies using visual builder or code editor</CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              {/* Builder Mode Selector */}
              <div className="flex gap-2 bg-bg-tertiary rounded-lg p-1">
                <button className="px-4 py-2 rounded-md text-sm font-medium text-text-primary bg-bg-primary shadow-sm">
                  Visual Builder
                </button>
                <button className="px-4 py-2 rounded-md text-sm font-medium text-text-muted hover:text-text-primary">
                  Code Editor
                </button>
              </div>

              {/* Visual Builder */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                {/* Components Panel */}
                <div className="lg:col-span-1 space-y-4">
                  <h4 className="font-medium text-text-primary">Components</h4>
                  <div className="space-y-2">
                    {[
                      { category: 'Indicators', items: ['RSI', 'MACD', 'Moving Average', 'Bollinger Bands', 'ATR', 'Volume'] },
                      { category: 'Conditions', items: ['Cross Above', 'Cross Below', 'Greater Than', 'Less Than', 'Between'] },
                      { category: 'Actions', items: ['Buy', 'Sell', 'Close Position', 'Set Stop Loss', 'Set Take Profit'] },
                      { category: 'Risk', items: ['Position Size', 'Max Drawdown', 'Daily Loss Limit', 'Correlation Filter'] },
                    ].map(cat => (
                      <div key={cat.category} className="border border-border rounded-lg overflow-hidden">
                        <div className="px-3 py-2 bg-bg-tertiary font-medium text-text-secondary flex items-center justify-between">
                          <span>{cat.category}</span>
                          <ChevronDown className="w-4 h-4" />
                        </div>
                        <div className="p-2 space-y-1 max-h-40 overflow-y-auto">
                          {cat.items.map(item => (
                            <div
                              key={item}
                              className="px-3 py-1.5 text-sm text-text-secondary bg-bg-primary rounded hover:bg-bg-tertiary cursor-grab transition-colors"
                              draggable
                            >
                              {item}
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Canvas */}
                <div className="lg:col-span-2 bg-bg-tertiary/50 rounded-xl border border-border min-h-[500px] flex items-center justify-center">
                  <div className="text-center text-text-muted p-8">
                    <Zap className="w-16 h-16 mx-auto mb-4 opacity-30" aria-hidden="true" />
                    <h3 className="text-lg font-medium mb-2">Drag components to build strategy</h3>
                    <p className="text-sm">Connect indicators, conditions, and actions to create your trading logic</p>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Template Library */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Strategy Templates</CardTitle>
              <CardDescription>Start from proven templates and customize</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                {[
                  { name: 'RSI Mean Reversion', type: 'Mean Reversion', desc: 'Classic RSI oversold/overbought strategy', tags: ['RSI', 'Daily', 'Equities'] },
                  { name: 'MACD Trend Follow', type: 'Momentum', desc: 'MACD crossover with volume filter', tags: ['MACD', '4H', 'Tech'] },
                  { name: 'Bollinger Breakout', type: 'Breakout', desc: 'Squeeze breakout with ATR stops', tags: ['BB', 'Hourly', 'Forex'] },
                  { name: 'Pairs Trading', type: 'Stat Arb', desc: 'Cointegrated pair mean reversion', tags: ['Pairs', 'Daily', 'Market Neutral'] },
                ].map(t => (
                  <Card key={t.name} variant="outlined" className="hover:border-accent-blue/50 transition-colors">
                    <CardContent className="p-4">
                      <div className="flex items-start justify-between mb-2">
                        <h4 className="font-medium text-text-primary">{t.name}</h4>
                        <Badge variant="neutral" size="sm">{t.type}</Badge>
                      </div>
                      <p className="text-sm text-text-muted mb-3">{t.desc}</p>
                      <div className="flex flex-wrap gap-1 mb-4">
                        {t.tags.map(tag => <Badge key={tag} variant="neutral" size="sm">{tag}</Badge>)}
                      </div>
                      <Button variant="ghost" size="sm" className="w-full">Use Template</Button>
                    </CardContent>
                  </Card>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Performance Tab */}
      {activeTab === 'performance' && (
        <div className="space-y-6">
          {/* Equity Curves Comparison */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Strategy Equity Curves</CardTitle>
              <CardDescription>Compare performance across strategies</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[400px]">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={generateEquityCurveData()} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: '#888', fontSize: 11 }}
                      tickFormatter={(value) => new Date(value).toLocaleDateString('en-US', { month: 'short' })}
                      interval="preserveStartEnd"
                    />
                    <YAxis
                      tick={{ fill: '#888', fontSize: 11 }}
                      tickFormatter={(value) => (value * 100).toFixed(0) + '%'}
                      width={50}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#1a1a1a',
                        border: '1px solid #333',
                        borderRadius: '8px',
                      }}
                      labelFormatter={(value) => new Date(value as string | number).toLocaleDateString()}
                      formatter={(value: any, name?: string | number) => `${String(name ?? '')}: ${typeof value === 'number' ? (value * 100).toFixed(1) + '%' : 'N/A'}`}
                    />

                    {strategies.map((s, i) => (
                      <Line
                        key={s.id}
                        type="monotone"
                        dataKey={s.id}
                        stroke={getStrategyColor(i)}
                        strokeWidth={2}
                        dot={false}
                        name={s.name}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Performance Metrics Table */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Detailed Performance Metrics</CardTitle>
            </CardHeader>
            <CardContent>
              <Table
                columns={[
                  { key: 'name', header: 'Strategy', accessor: (r) => <span className="font-medium">{r.name}</span>, width: '180px' },
                  { key: 'total_return', header: 'Total Return', accessor: (r) => <span className={cn('font-mono font-medium', r.performance.total_return >= 0 ? 'text-accent-green' : 'text-accent-red')}>{r.performance.total_return >= 0 ? '+' : ''}{formatPercentage((r.performance.total_return * 100).toString(), 1)}</span>, align: 'right', width: '120px' },
                  { key: 'annual_return', header: 'Annual Return', accessor: (r) => <span className="font-mono text-text-primary">{(r.performance.total_return * 1.5).toFixed(1)}%</span>, align: 'right', width: '120px' },
                  { key: 'sharpe', header: 'Sharpe', accessor: (r) => <span className={cn('font-mono font-medium', r.performance.sharpe > 1.5 ? 'text-accent-green' : r.performance.sharpe > 1 ? 'text-accent-yellow' : 'text-accent-red')}>{r.performance.sharpe.toFixed(2)}</span>, align: 'right', width: '90px' },
                  { key: 'sortino', header: 'Sortino', accessor: (r) => <span className="font-mono text-text-secondary">{(r.performance.sharpe * 1.3).toFixed(2)}</span>, align: 'right', width: '90px' },
                  { key: 'max_drawdown', header: 'Max Drawdown', accessor: (r) => <span className="font-mono font-medium text-accent-red">{formatPercentage((r.performance.max_drawdown * 100).toString(), 1)}</span>, align: 'right', width: '120px' },
                  { key: 'calmar', header: 'Calmar', accessor: (r) => <span className="font-mono text-text-secondary">{(r.performance.total_return / Math.abs(r.performance.max_drawdown)).toFixed(2)}</span>, align: 'right', width: '90px' },
                  { key: 'win_rate', header: 'Win Rate', accessor: (r) => <span className={cn('font-mono font-medium', r.performance.win_rate > 0.55 ? 'text-accent-green' : 'text-text-primary')}>{formatPercentage((r.performance.win_rate * 100).toString(), 1)}</span>, align: 'right', width: '100px' },
                  { key: 'profit_factor', header: 'Profit Factor', accessor: (r) => <span className="font-mono text-text-secondary">{(r.performance.win_rate / (1 - r.performance.win_rate) * 1.2).toFixed(2)}</span>, align: 'right', width: '120px' },
                  { key: 'total_trades', header: 'Total Trades', accessor: (r) => <span className="font-mono text-text-secondary">{r.performance.total_trades}</span>, align: 'right', width: '110px' },
                ]}
                data={strategies}
                keyExtractor={(r) => r.id}
                striped
                hoverable
                compact
              />
            </CardContent>
          </Card>

          {/* Risk Metrics */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Risk Parameters</CardTitle>
            </CardHeader>
            <CardContent>
              <Table
                columns={[
                  { key: 'name', header: 'Strategy', accessor: (r) => <span className="font-medium">{r.name}</span>, width: '180px' },
                  { key: 'max_position_pct', header: 'Max Position %', accessor: (r) => formatPercentage((r.risk.max_position_pct * 100).toString(), 0), align: 'right', width: '130px' },
                  { key: 'stop_loss_pct', header: 'Stop Loss %', accessor: (r) => formatPercentage((r.risk.stop_loss_pct * 100).toString(), 0), align: 'right', width: '110px' },
                  { key: 'max_daily_loss', header: 'Max Daily Loss %', accessor: (r) => formatPercentage((r.risk.max_daily_loss * 100).toString(), 0), align: 'right', width: '140px' },
                  { key: 'symbols_count', header: 'Symbols', accessor: (r) => r.symbols.length, align: 'right', width: '90px' },
                  { key: 'timeframe', header: 'Timeframe', accessor: (r) => <Badge variant="neutral" size="sm">{r.timeframe}</Badge>, width: '100px' },
                ]}
                data={strategies}
                keyExtractor={(r) => r.id}
                striped
                hoverable
                compact
              />
            </CardContent>
          </Card>
        </div>
      )}

      {/* Strategy Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setShowModal(false)}>
          <Card variant="elevated" className="w-full max-w-2xl max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <CardTitle>{modalMode === 'create' ? 'Create Strategy' : modalMode === 'edit' ? 'Edit Strategy' : 'Strategy Details'}</CardTitle>
            </CardHeader>
            <form onSubmit={handleSubmitForm}>
              <CardContent className="space-y-4">
                <Input label="Name" value={formData.name} onChange={(e) => setFormData({...formData, name: e.target.value})} placeholder="My Strategy" required />

                <Select
                  label="Type"
                  options={STRATEGY_TYPES.map(t => ({ value: t.value, label: t.label }))}
                  value={formData.type}
                  onChange={(value) => setFormData({...formData, type: value})}
                  required
                />

                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-1">Description</label>
                  <textarea
                    className="w-full px-3 py-2 bg-bg-primary border border-border rounded-lg text-text-primary placeholder-text-muted focus:outline-none focus:ring-2 focus:ring-accent-blue focus:border-transparent resize-none"
                    rows={3}
                    value={formData.description}
                    onChange={(e) => setFormData({...formData, description: e.target.value})}
                    placeholder="Describe your strategy..."
                  />
                </div>

                <Input
                  label="Symbols (comma-separated)"
                  value={formData.symbols}
                  onChange={(e) => setFormData({...formData, symbols: e.target.value})}
                  placeholder="AAPL, MSFT, GOOGL"
                  required
                />

                <Select
                  label="Timeframe"
                  options={[
                    { value: '1m', label: '1 Minute' },
                    { value: '5m', label: '5 Minutes' },
                    { value: '15m', label: '15 Minutes' },
                    { value: '1h', label: '1 Hour' },
                    { value: '4h', label: '4 Hours' },
                    { value: '1D', label: '1 Day' },
                    { value: '1W', label: '1 Week' },
                  ]}
                  value={formData.timeframe}
                  onChange={(value) => setFormData({...formData, timeframe: value})}
                />

                {/* Risk Parameters */}
                <div className="pt-4 border-t border-border">
                  <h4 className="font-medium text-text-primary mb-3">Risk Parameters</h4>
                  <div className="grid grid-cols-3 gap-4">
                    <Input
                      label="Max Position %"
                      type="number"
                      step="0.01"
                      min="0.01"
                      max="1"
                      value={formData.risk.max_position_pct}
                      onChange={(e) => setFormData({...formData, risk: {...formData.risk, max_position_pct: parseFloat(e.target.value)}})}
                    />
                    <Input
                      label="Stop Loss %"
                      type="number"
                      step="0.01"
                      min="0.01"
                      max="0.5"
                      value={formData.risk.stop_loss_pct}
                      onChange={(e) => setFormData({...formData, risk: {...formData.risk, stop_loss_pct: parseFloat(e.target.value)}})}
                    />
                    <Input
                      label="Max Daily Loss %"
                      type="number"
                      step="0.01"
                      min="0.01"
                      max="0.2"
                      value={formData.risk.max_daily_loss}
                      onChange={(e) => setFormData({...formData, risk: {...formData.risk, max_daily_loss: parseFloat(e.target.value)}})}
                    />
                  </div>
                </div>

                {modalMode !== 'view' && (
                  <div className="flex justify-end gap-2 pt-4 border-t border-border">
                    <Button type="button" variant="ghost" onClick={() => setShowModal(false)}>Cancel</Button>
                    <Button type="submit" disabled={createStrategyMutation.isPending || updateStrategyMutation.isPending}>
                      {createStrategyMutation.isPending || updateStrategyMutation.isPending ? (
                        <>
                          <Loader2 className="w-4 h-4 mr-1 animate-spin" />
                          Saving...
                        </>
                      ) : (
                        'Save Strategy'
                      )}
                    </Button>
                  </div>
                )}
              </CardContent>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}

// Helper functions
function generateEquityCurveData() {
  const data = [];
  const strategies = generateMockStrategies();
  let date = new Date('2024-01-01');

  for (let i = 0; i < 52; i++) { // 52 weeks
    const point: any = { date: date.toISOString().split('T')[0] };

    strategies.forEach((s) => {
      const baseReturn = s.performance.total_return / 52;
      const volatility = 0.02;
      const weeklyReturn = baseReturn + (Math.random() - 0.5) * volatility;
      const prevValue = point[s.id] || 0;
      point[s.id] = prevValue + weeklyReturn;
    });

    data.push(point);
    date = new Date(date.getTime() + 7 * 24 * 60 * 60 * 1000);
  }

  return data;
}

function getStrategyColor(index: number) {
  const colors = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ef4444', '#ec4899', '#06b6d4', '#84cc16'];
  return colors[index % colors.length];
}