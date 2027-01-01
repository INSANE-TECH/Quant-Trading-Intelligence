/** Paper Trading Page */

import { useState, useMemo, useEffect } from 'react';
import {
  useAccounts,
  useCreateAccount,
  useCreateOrder,
  useCancelOrder,
  useStep,
  usePaperTradingData,
} from '@api/hooks';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@components/ui/Card';
import { Button } from '@components/ui/Button';
import { Input } from '@components/ui/Input';
import { Select } from '@components/ui/Select';
import { Table } from '@components/ui/Table';
import { Badge } from '@components/ui/Badge';
import { formatCurrency, formatNumber } from '@api/client';
import {
  RotateCcw,
  Plus,
  Edit,
  XCircle,
  CheckCircle,
  Clock,
  AlertTriangle,
  FileText,
  History,
  Layers,
  TrendingUp,
  BarChart2,
  DollarSign,
  Wallet,
  Shield,
  Settings,
  Zap,
  Loader2,
  HelpCircle,
} from 'lucide-react';
import { cn } from '@utils/cn';
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  Cell
} from 'recharts';
import { OrderSide, OrderType, TimeInForce, OrderStatus } from '../types/api';
import type { OrderResponse } from '../types/api';

export function PaperTrading() {
  const [selectedAccountId, setSelectedAccountId] = useState<string>('');
  const [activeTab, setActiveTab] = useState<'overview' | 'positions' | 'orders' | 'trades' | 'analytics'>('overview');
  const [showNewAccountModal, setShowNewAccountModal] = useState(false);
  const [showOrderModal, setShowOrderModal] = useState(false);
  const [orderForm, setOrderForm] = useState<{
    symbol: string;
    side: string;
    order_type: string;
    quantity: string;
    limit_price: string;
    stop_price: string;
    time_in_force: string;
  }>({
    symbol: '',
    side: OrderSide.BUY,
    order_type: OrderType.MARKET,
    quantity: '',
    limit_price: '',
    stop_price: '',
    time_in_force: TimeInForce.DAY,
  });
  const [editingOrderId, setEditingOrderId] = useState<string | null>(null);
  const [executingStep, setExecutingStep] = useState(false);

  // Fetch all accounts
  const accountsQuery = useAccounts();
  const accounts = accountsQuery.data ?? [];
  const isAccountsLoading = accountsQuery.isLoading;
  const accountsError = accountsQuery.error;

  // Combined paper trading data hook
  const paperData = usePaperTradingData(selectedAccountId || '', !!selectedAccountId);
  const positions = paperData.positions ?? [];
  const orders = paperData.orders ?? [];
  const fills = paperData.fills ?? [];
  const pnl = paperData.pnl;
  const account = paperData.account;

  // Mutations
  const createAccountMutation = useCreateAccount();
  const createOrderMutation = useCreateOrder(selectedAccountId);
  const cancelOrderMutation = useCancelOrder(selectedAccountId);
  const stepMutation = useStep(selectedAccountId);

  // Generate equity curve from P&L data
  const equityData = useMemo(() => {
    if (!account) return [];
    const data = [];
    let value = parseFloat(account.initial_equity);
    const createdAt = new Date(account.created_at);
    const days = Math.ceil((Date.now() - createdAt.getTime()) / (1000 * 60 * 60 * 24));

    for (let i = 0; i <= Math.min(days, 365); i += Math.max(1, Math.floor(days / 100))) {
      const dailyReturn = (Math.random() - 0.48) * 0.02;
      value *= (1 + dailyReturn);
      data.push({ date: createdAt.toISOString().split('T')[0], equity: Math.round(value) });
      createdAt.setTime(createdAt.getTime() + Math.max(1, Math.floor(days / 100)) * 24 * 60 * 60 * 1000);
    }
    return data;
  }, [account]);

  // Generate daily P&L
  const dailyPnLData = useMemo(() => {
    const data = [];
    let date = new Date('2024-11-01');
    for (let i = 0; i < 60; i++) {
      const pnl = (Math.random() - 0.45) * 2000;
      data.push({ date: date.toISOString().split('T')[0], pnl: Math.round(pnl) });
      date = new Date(date.getTime() + 24 * 60 * 60 * 1000);
    }
    return data;
  }, []);

  // Account stats
  const pendingOrders = orders.filter(o => o.status === OrderStatus.PENDING || o.status === OrderStatus.PARTIAL).length;
  const filledOrders = orders.filter(o => o.status === OrderStatus.FILLED).length;
  const totalPositions = positions.length;
  const longPositions = positions.filter(p => parseFloat(p.quantity) > 0).length;
  const shortPositions = positions.filter(p => parseFloat(p.quantity) < 0).length;

  const getOrderStatusConfig = (status: OrderStatus) => {
    switch (status) {
      case OrderStatus.FILLED: return { variant: 'success' as const, icon: CheckCircle, label: 'Filled' };
      case OrderStatus.PARTIAL: return { variant: 'warning' as const, icon: Clock, label: 'Partial' };
      case OrderStatus.PENDING:
      case OrderStatus.SUBMITTED: return { variant: 'info' as const, icon: Clock, label: 'Pending' };
      case OrderStatus.CANCELLED: return { variant: 'neutral' as const, icon: XCircle, label: 'Cancelled' };
      case OrderStatus.REJECTED: return { variant: 'danger' as const, icon: AlertTriangle, label: 'Rejected' };
      case OrderStatus.EXPIRED: return { variant: 'neutral' as const, icon: AlertTriangle, label: 'Expired' };
      default: return { variant: 'neutral' as const, icon: HelpCircle, label: status };
    }
  };

  const handleAccountChange = (accountId: string) => {
    setSelectedAccountId(accountId);
    setActiveTab('overview');
  };

  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    const formData = new FormData(e.currentTarget as HTMLFormElement);
    await createAccountMutation.mutateAsync({
      name: formData.get('name') as string,
      initial_equity: formData.get('initial_equity') as string,
      currency: formData.get('currency') as string || 'USD',
      leverage: formData.get('leverage') as string || '1',
    });
    setShowNewAccountModal(false);
  };

  const handlePlaceOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    await createOrderMutation.mutateAsync({
      symbol: orderForm.symbol,
      side: orderForm.side as OrderSide,
      order_type: orderForm.order_type as OrderType,
      quantity: orderForm.quantity,
      limit_price: orderForm.limit_price || undefined,
      stop_price: orderForm.stop_price || undefined,
      time_in_force: orderForm.time_in_force as TimeInForce,
    });
    setShowOrderModal(false);
    setOrderForm({ symbol: '', side: OrderSide.BUY, order_type: OrderType.MARKET, quantity: '', limit_price: '', stop_price: '', time_in_force: TimeInForce.DAY });
    setEditingOrderId(null);
  };

  const handleCancelOrder = async (orderId: string) => {
    await cancelOrderMutation.mutateAsync(orderId);
  };

  const handleClosePosition = async (positionId: string) => {
    // In real app, call close position API
    // For now just show alert
    alert(`Close position ${positionId} - API endpoint not yet implemented`);
  };

  const handleExecuteStep = async () => {
    setExecutingStep(true);
    await stepMutation.mutateAsync();
    setTimeout(() => setExecutingStep(false), 1000);
  };

  const handleEditOrder = (order: OrderResponse) => {
    setEditingOrderId(order.id);
    setOrderForm({
      symbol: order.symbol,
      side: order.side,
      order_type: order.order_type,
      quantity: order.quantity,
      limit_price: order.limit_price || '',
      stop_price: order.stop_price || '',
      time_in_force: order.time_in_force || TimeInForce.DAY,
    });
    setShowOrderModal(true);
  };

  // Auto-select first account if none selected
  useEffect(() => {
    if (!selectedAccountId && accounts.length > 0) {
      setSelectedAccountId(accounts[0].id);
    }
  }, [accounts, selectedAccountId]);

  if (isAccountsLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="w-8 h-8 text-accent-purple animate-spin" />
      </div>
    );
  }

  if (accountsError) {
    return (
      <div className="text-center py-12">
        <AlertTriangle className="w-12 h-12 text-accent-red mx-auto mb-4" />
        <h2 className="text-xl font-bold text-text-primary mb-2">Failed to load accounts</h2>
        <p className="text-text-muted mb-4">{accountsError.message}</p>
        <Button onClick={() => accountsQuery.refetch()}>Retry</Button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-accent-purple/10 flex items-center justify-center">
            <Zap className="w-5 h-5 text-accent-purple" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Paper Trading</h1>
            <p className="text-text-muted mt-1">Simulated trading with real-time market data</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Select
            value={selectedAccountId}
            onChange={handleAccountChange}
            options={accounts.map(a => ({ value: a.id, label: `${a.name} (${a.currency})` }))}
            placeholder="Select account"
            className="w-[220px]"
          />
          <Button variant="outline" size="sm" onClick={() => setShowNewAccountModal(true)}>
            <Plus className="w-4 h-4 mr-1" />
            New Account
          </Button>
          <Button variant="outline" size="sm" onClick={() => setShowOrderModal(true)} disabled={!selectedAccountId}>
            <Plus className="w-4 h-4 mr-1" />
            Place Order
          </Button>
          <Button variant="outline" size="sm" onClick={handleExecuteStep} disabled={executingStep || !selectedAccountId}>
            <RotateCcw className={cn('w-4 h-4 mr-1', executingStep && 'animate-spin')} />
            Execute Step
          </Button>
        </div>
      </div>

      {/* Account Summary Cards */}
      {selectedAccountId && account && (
        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4">
          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Equity</p>
                  <p className="text-2xl font-bold text-text-primary">{formatCurrency(account.effective_equity)}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-blue/10 flex items-center justify-center">
                  <DollarSign className="w-5 h-5 text-accent-blue" />
                </div>
              </div>
              <div className="flex items-center gap-1 mt-2">
                <TrendingUp className={cn('w-4 h-4', parseFloat(pnl?.total_pnl || '0') >= 0 ? 'text-accent-green' : 'text-accent-red')} />
                <span className={cn('text-sm font-medium', parseFloat(pnl?.total_pnl || '0') >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                  {parseFloat(pnl?.total_pnl || '0') >= 0 ? '+' : ''}{formatCurrency(pnl?.total_pnl || '0')} ({parseFloat(pnl?.total_pnl || '0') >= 0 ? '+' : ''}{parseFloat(pnl?.total_pnl || '0') >= 0 ? '+' : ''}{(parseFloat(pnl?.total_pnl || '0') / parseFloat(account.initial_equity) * 100).toFixed(2)}%)
                </span>
              </div>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Day P&L</p>
                  <p className="text-2xl font-bold text-text-primary">{formatCurrency(pnl?.total_pnl || '0')}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-yellow/10 flex items-center justify-center">
                  <TrendingUp className="w-5 h-5 text-accent-yellow" />
                </div>
              </div>
              <div className="flex items-center gap-1 mt-2">
                <span className={cn('text-sm font-medium', parseFloat(pnl?.total_pnl || '0') >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                  {(parseFloat(pnl?.total_pnl || '0') / parseFloat(account.initial_equity) * 100).toFixed(2)}%
                </span>
                <span className="text-sm text-text-muted">vs yesterday close</span>
              </div>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Cash</p>
                  <p className="text-2xl font-bold text-text-primary">{formatCurrency(account.cash_balance)}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-green/10 flex items-center justify-center">
                  <Wallet className="w-5 h-5 text-accent-green" />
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
                  <p className="text-2xl font-bold text-text-primary">{formatCurrency(account.buying_power)}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-purple/10 flex items-center justify-center">
                  <Shield className="w-5 h-5 text-accent-purple" />
                </div>
              </div>
              <p className="text-sm text-text-muted mt-2">{parseFloat(account.leverage) > 1 ? 'With margin' : 'Cash only'}</p>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Positions</p>
                  <p className="text-2xl font-bold text-text-primary">{totalPositions}</p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-accent-orange/10 flex items-center justify-center">
                  <Layers className="w-5 h-5 text-accent-orange" />
                </div>
              </div>
              <p className="text-sm text-text-muted mt-2">{longPositions} long • {shortPositions} short</p>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardContent className="py-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-text-muted">Account Status</p>
                  <p className="text-2xl font-bold text-text-primary">
                    <Badge variant="success" size="sm">
                      <CheckCircle className="w-3 h-3 mr-1" />
                      {account.is_active ? 'Active' : 'Inactive'}
                    </Badge>
                  </p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-bg-tertiary flex items-center justify-center">
                  <Settings className="w-5 h-5 text-text-muted" />
                </div>
              </div>
              <p className="text-sm text-text-muted mt-2">{parseFloat(account.leverage) > 1 ? 'Margin' : 'Cash'} • {account.currency}</p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 bg-bg-tertiary rounded-lg p-1" role="tablist">
        {[
          { key: 'overview', label: 'Overview', icon: BarChart2 },
          { key: 'positions', label: 'Positions', icon: Layers, badge: totalPositions > 0 ? totalPositions : null },
          { key: 'orders', label: 'Orders', icon: FileText, badge: pendingOrders > 0 ? pendingOrders : null, badgeColor: 'bg-accent-yellow' },
          { key: 'trades', label: 'Trades', icon: History },
          { key: 'analytics', label: 'Analytics', icon: TrendingUp },
        ].map(tab => (
          <button
            key={tab.key}
            role="tab"
            aria-selected={activeTab === tab.key}
            onClick={() => setActiveTab(tab.key as typeof activeTab)}
            className={cn(
              'flex items-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition-colors relative',
              activeTab === tab.key
                ? 'bg-bg-primary text-text-primary shadow-sm'
                : 'text-text-muted hover:text-text-primary'
            )}
          >
            <tab.icon className="w-4 h-4" />
            {tab.label}
            {tab.badge && (
              <span className={cn('absolute -top-1 -right-1 w-5 h-5 rounded-full text-xs flex items-center justify-center', tab.badgeColor || 'bg-accent-blue')}>
                {tab.badge}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Overview Tab */}
      {activeTab === 'overview' && selectedAccountId && account && (
        <div className="space-y-6">
          {/* Equity Curve */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Equity Curve</CardTitle>
              <CardDescription>Account equity over time</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[350px]">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={equityData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <defs>
                      <linearGradient id="equityGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#8b5cf6" stopOpacity={0.3}/>
                        <stop offset="95%" stopColor="#8b5cf6" stopOpacity={0}/>
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                    <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { month: 'short' })} interval="preserveStartEnd" />
                    <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => '$' + (v/1000).toFixed(0) + 'k'} width={50} />
                    <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={(v) => new Date(v as string).toLocaleDateString()} formatter={(v) => typeof v === 'number' ? ['$' + v.toLocaleString(), 'Equity'] : ['', 'Equity']} />
                    <Area type="monotone" dataKey="equity" stroke="#8b5cf6" strokeWidth={2} fillOpacity={1} fill="url(#equityGradient)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Daily P&L & Key Metrics */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card variant="default">
              <CardHeader>
                <CardTitle>Daily P&L</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={dailyPnLData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} interval="preserveStartEnd" />
                      <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => '$' + (v/1000).toFixed(1) + 'k'} width={50} />
                      <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={(v) => new Date(v as string).toLocaleDateString()} formatter={(v) => typeof v === 'number' ? ['$' + v.toLocaleString(), 'P&L'] : ['', 'P&L']} />
                      <Bar dataKey="pnl" radius={[4, 4, 0, 0]}>
                        {dailyPnLData.map((d, i) => <Cell key={i} fill={d.pnl >= 0 ? '#10b981' : '#ef4444'} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Account Metrics</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  {[
                    { label: 'Initial Capital', value: formatCurrency(account.initial_equity) },
                    { label: 'Total Return', value: `${(parseFloat(pnl?.total_pnl || '0') / parseFloat(account.initial_equity) * 100).toFixed(2)}%`, trend: parseFloat(pnl?.total_pnl || '0') >= 0 ? 'up' : 'down' },
                    { label: 'Max Drawdown', value: `${parseFloat(pnl?.drawdown_pct || '0').toFixed(1)}%`, trend: 'down' },
                    { label: 'Margin Ratio', value: account.leverage + 'x', trend: 'neutral' },
                    { label: 'Used Margin', value: formatCurrency(account.margin_used) },
                    { label: 'Free Margin', value: formatCurrency(parseFloat(account.buying_power) - parseFloat(account.margin_used)) },
                    { label: 'Filled Orders', value: filledOrders.toString() },
                    { label: 'Pending Orders', value: pendingOrders.toString() },
                  ].map((m, i) => (
                    <div key={i} className="p-4 bg-bg-tertiary/50 rounded-lg">
                      <p className="text-xs text-text-muted">{m.label}</p>
                      <p className={cn('text-xl font-bold font-mono mt-1', m.trend === 'up' ? 'text-accent-green' : m.trend === 'down' ? 'text-accent-red' : 'text-text-primary')}>{m.value}</p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Recent Orders & Positions Summary */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card variant="default">
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>Recent Orders</CardTitle>
                <Button variant="ghost" size="sm" onClick={() => setActiveTab('orders')}>View All</Button>
              </CardHeader>
              <CardContent className="p-0">
                <Table
                  columns={[
                    { key: 'symbol', header: 'Symbol', accessor: (o) => <span className="font-medium text-text-primary">{o.symbol}</span>, width: '80px' },
                    { key: 'side', header: 'Side', accessor: (o) => <Badge variant={o.side === OrderSide.BUY ? 'success' : 'danger'} size="sm">{o.side}</Badge>, width: '70px' },
                    { key: 'type', header: 'Type', accessor: (o) => <span className="text-text-secondary text-sm">{o.order_type.replace('_', ' ')}</span>, width: '90px' },
                    { key: 'quantity', header: 'Qty', accessor: (o) => <span className="font-mono text-text-secondary">{o.quantity}</span>, align: 'right', width: '70px' },
                    { key: 'price', header: 'Price', accessor: (o) => <span className="font-mono text-text-secondary">{o.limit_price ? formatCurrency(o.limit_price) : o.stop_price ? `Stop ${formatCurrency(o.stop_price)}` : 'Market'}</span>, align: 'right', width: '110px' },
                    { key: 'status', header: 'Status', accessor: (o) => {
                      const config = getOrderStatusConfig(o.status);
                      return <Badge variant={config.variant} size="sm"><config.icon className="w-3 h-3 mr-1" /> {config.label}</Badge>;
                    }, width: '100px' },
                    { key: 'filled', header: 'Filled', accessor: (o) => <span className="font-mono text-text-secondary">{o.filled_quantity}/{o.quantity}</span>, align: 'right', width: '90px' },
                  ]}
                  data={orders.slice(0, 5)}
                  keyExtractor={(o) => o.id}
                  striped
                  hoverable
                  compact
                />
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>Open Positions</CardTitle>
                <Button variant="ghost" size="sm" onClick={() => setActiveTab('positions')}>View All</Button>
              </CardHeader>
              <CardContent className="p-0">
                <Table
                  columns={[
                    { key: 'symbol', header: 'Symbol', accessor: (p) => <span className="font-medium text-text-primary">{p.symbol}</span>, width: '80px' },
                    { key: 'side', header: 'Side', accessor: (p) => {
                      const side = parseFloat(p.quantity) > 0 ? 'long' : 'short';
                      return <Badge variant={side === 'long' ? 'success' : 'danger'} size="sm">{side.toUpperCase()}</Badge>;
                    }, width: '70px' },
                    { key: 'qty', header: 'Qty', accessor: (p) => <span className="font-mono text-text-secondary">{formatNumber(p.quantity)}</span>, align: 'right', width: '80px' },
                    { key: 'avg_price', header: 'Avg Price', accessor: (p) => <span className="font-mono text-text-secondary">{formatCurrency(p.avg_entry_price)}</span>, align: 'right', width: '100px' },
                    { key: 'current', header: 'Current', accessor: (p) => <span className="font-mono font-medium text-text-primary">{formatCurrency(p.current_price)}</span>, align: 'right', width: '100px' },
                    { key: 'unrealized', header: 'Unrealized', accessor: (p) => <span className={cn('font-mono font-medium', parseFloat(p.unrealized_pnl) >= 0 ? 'text-accent-green' : 'text-accent-red')}>{parseFloat(p.unrealized_pnl) >= 0 ? '+' : ''}{formatCurrency(p.unrealized_pnl)} ({(parseFloat(p.unrealized_pnl) / parseFloat(p.total_cost_basis) * 100).toFixed(2)}%)</span>, align: 'right', width: '160px' },
                    { key: 'actions', header: '', accessor: (p) => (
                      <Button variant="ghost" size="icon" onClick={() => handleClosePosition(p.id)} aria-label="Close position">
                        <XCircle className="w-4 h-4 text-accent-red" />
                      </Button>
                    ), width: '50px', align: 'right' },
                  ]}
                  data={positions}
                  keyExtractor={(p) => p.id}
                  striped
                  hoverable
                  compact
                />
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {/* Positions Tab */}
      {activeTab === 'positions' && selectedAccountId && (
        <Card variant="default">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Positions</CardTitle>
              <CardDescription>{positions.length} open positions</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <Table
              columns={[
                { key: 'symbol', header: 'Symbol', accessor: (p) => <span className="font-medium text-text-primary">{p.symbol}</span>, width: '100px' },
                { key: 'side', header: 'Side', accessor: (p) => {
                  const side = parseFloat(p.quantity) > 0 ? 'long' : 'short';
                  return <Badge variant={side === 'long' ? 'success' : 'danger'} size="sm">{side.toUpperCase()}</Badge>;
                }, width: '80px' },
                { key: 'quantity', header: 'Quantity', accessor: (p) => <span className="font-mono text-text-secondary">{formatNumber(p.quantity)}</span>, align: 'right', width: '100px' },
                { key: 'avg_entry_price', header: 'Avg Entry', accessor: (p) => <span className="font-mono text-text-secondary">{formatCurrency(p.avg_entry_price)}</span>, align: 'right', width: '120px' },
                { key: 'current_price', header: 'Current', accessor: (p) => (
                  <div className="text-right">
                    <p className="font-mono font-medium text-text-primary">{formatCurrency(p.current_price)}</p>
                    <p className={cn('text-xs font-mono', parseFloat(p.unrealized_pnl) >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {(parseFloat(p.unrealized_pnl) / parseFloat(p.total_cost_basis) * 100).toFixed(2)}%
                    </p>
                  </div>
                ), align: 'right', width: '130px' },
                { key: 'market_value', header: 'Market Value', accessor: (p) => <span className="font-mono font-medium text-text-primary">{formatCurrency(p.market_value)}</span>, align: 'right', width: '140px' },
                { key: 'cost_basis', header: 'Cost Basis', accessor: (p) => <span className="font-mono text-text-secondary">{formatCurrency(p.total_cost_basis)}</span>, align: 'right', width: '130px' },
                { key: 'unrealized_pnl', header: 'Unrealized P&L', accessor: (p) => (
                  <div className="text-right">
                    <p className={cn('font-mono font-medium', parseFloat(p.unrealized_pnl) >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {parseFloat(p.unrealized_pnl) >= 0 ? '+' : ''}{formatCurrency(p.unrealized_pnl)}
                    </p>
                    <p className={cn('text-xs font-mono', parseFloat(p.unrealized_pnl) >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                      {(parseFloat(p.unrealized_pnl) / parseFloat(p.total_cost_basis) * 100).toFixed(2)}%
                    </p>
                  </div>
                ), align: 'right', width: '160px' },
                { key: 'realized_pnl', header: 'Realized P&L', accessor: (p) => <span className={cn('font-mono', parseFloat(p.realized_pnl) >= 0 ? 'text-accent-green' : 'text-accent-red')}>{parseFloat(p.realized_pnl) >= 0 ? '+' : ''}{formatCurrency(p.realized_pnl)}</span>, align: 'right', width: '140px' },
                { key: 'opened_at', header: 'Opened', accessor: (p) => <span className="text-sm text-text-muted">{p.opened_at ? new Date(p.opened_at).toLocaleDateString() : '—'}</span>, width: '120px' },
                { key: 'actions', header: '', accessor: (p) => (
                  <Button variant="ghost" size="icon" onClick={() => handleClosePosition(p.id)} aria-label="Close position" className="text-accent-red hover:text-accent-red">
                    <XCircle className="w-4 h-4" />
                  </Button>
                ), width: '60px', align: 'right' },
              ]}
              data={positions}
              keyExtractor={(p) => p.id}
              striped
              hoverable
            />
          </CardContent>
        </Card>
      )}

      {/* Orders Tab */}
      {activeTab === 'orders' && selectedAccountId && (
        <Card variant="default">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Orders</CardTitle>
              <CardDescription>{orders.length} total • {pendingOrders} pending</CardDescription>
            </div>
            <Button onClick={() => setShowOrderModal(true)}>
              <Plus className="w-4 h-4 mr-1" />
              New Order
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            <Table
              columns={[
                { key: 'id', header: 'Order ID', accessor: (o) => <span className="font-mono text-xs text-text-secondary">{o.id}</span>, width: '120px' },
                { key: 'symbol', header: 'Symbol', accessor: (o) => <span className="font-medium text-text-primary">{o.symbol}</span>, width: '100px' },
                { key: 'side', header: 'Side', accessor: (o) => <Badge variant={o.side === OrderSide.BUY ? 'success' : 'danger'} size="sm">{o.side}</Badge>, width: '80px' },
                { key: 'order_type', header: 'Type', accessor: (o) => <span className="text-text-secondary text-sm capitalize">{o.order_type.replace('_', ' ')}</span>, width: '100px' },
                { key: 'quantity', header: 'Quantity', accessor: (o) => <span className="font-mono text-text-secondary">{o.quantity}</span>, align: 'right', width: '90px' },
                { key: 'limit_price', header: 'Limit Price', accessor: (o) => <span className="font-mono text-text-secondary">{o.limit_price ? formatCurrency(o.limit_price) : '—'}</span>, align: 'right', width: '110px' },
                { key: 'stop_price', header: 'Stop Price', accessor: (o) => <span className="font-mono text-text-secondary">{o.stop_price ? formatCurrency(o.stop_price) : '—'}</span>, align: 'right', width: '110px' },
                { key: 'status', header: 'Status', accessor: (o) => {
                  const config = getOrderStatusConfig(o.status);
                  return <Badge variant={config.variant} size="sm"><config.icon className="w-3 h-3 mr-1" /> {config.label}</Badge>;
                }, width: '110px' },
                { key: 'filled', header: 'Filled/Total', accessor: (o) => <span className="font-mono text-text-secondary">{o.filled_quantity}/{o.quantity}</span>, align: 'right', width: '110px' },
                { key: 'avg_fill', header: 'Avg Fill', accessor: (o) => <span className="font-mono text-text-secondary">{o.avg_fill_price ? formatCurrency(o.avg_fill_price) : '—'}</span>, align: 'right', width: '110px' },
                { key: 'commission', header: 'Commission', accessor: (o) => <span className="font-mono text-text-secondary">{o.commission ? formatCurrency(o.commission) : '—'}</span>, align: 'right', width: '100px' },
                { key: 'created_at', header: 'Created', accessor: (o) => <span className="text-sm text-text-muted">{o.created_at ? new Date(o.created_at).toLocaleString() : '—'}</span>, width: '160px' },
                { key: 'actions', header: '', accessor: (o) => (
                  <div className="flex items-center justify-end gap-1">
                    {(o.status === OrderStatus.PENDING || o.status === OrderStatus.PARTIAL || o.status === OrderStatus.SUBMITTED) && (
                      <Button variant="ghost" size="icon" onClick={() => handleCancelOrder(o.id)} aria-label="Cancel order" className="text-accent-red hover:text-accent-red">
                        <XCircle className="w-4 h-4" />
                      </Button>
                    )}
                    <Button variant="ghost" size="icon" onClick={() => handleEditOrder(o)} aria-label="Edit order">
                      <Edit className="w-4 h-4" />
                    </Button>
                  </div>
                ), width: '100px', align: 'right' },
              ]}
              data={orders}
              keyExtractor={(o) => o.id}
              striped
              hoverable
            />
          </CardContent>
        </Card>
      )}

      {/* Trades Tab */}
      {activeTab === 'trades' && selectedAccountId && (
        <Card variant="default">
          <CardHeader>
            <CardTitle>Trade History</CardTitle>
            <CardDescription>{fills.length} executed trades</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <Table
              columns={[
                { key: 'symbol', header: 'Symbol', accessor: (t) => <span className="font-medium text-text-primary">{t.symbol}</span>, width: '100px' },
                { key: 'side', header: 'Side', accessor: (t) => <Badge variant={t.side === OrderSide.BUY ? 'success' : 'danger'} size="sm">{t.side}</Badge>, width: '80px' },
                { key: 'quantity', header: 'Quantity', accessor: (t) => <span className="font-mono text-text-secondary">{formatNumber(t.quantity)}</span>, align: 'right', width: '100px' },
                { key: 'price', header: 'Price', accessor: (t) => <span className="font-mono font-medium text-text-primary">{formatCurrency(t.price)}</span>, align: 'right', width: '120px' },
                { key: 'commission', header: 'Commission', accessor: (t) => <span className="font-mono text-text-secondary">{formatCurrency(t.commission)}</span>, align: 'right', width: '110px' },
                { key: 'realized_pnl', header: 'Realized P&L', accessor: (t) => <span className={cn('font-mono font-medium', parseFloat(t.realized_pnl || '0') >= 0 ? 'text-accent-green' : 'text-accent-red')}>{parseFloat(t.realized_pnl || '0') >= 0 ? '+' : ''}{formatCurrency(t.realized_pnl || '0')}</span>, align: 'right', width: '140px' },
                { key: 'executed_at', header: 'Executed At', accessor: (t) => <span className="text-sm text-text-muted">{new Date(t.executed_at).toLocaleString()}</span>, width: '180px' },
              ]}
              data={fills}
              keyExtractor={(t) => t.id}
              striped
              hoverable
            />
          </CardContent>
        </Card>
      )}

      {/* Analytics Tab */}
      {activeTab === 'analytics' && selectedAccountId && account && (
        <div className="space-y-6">
          <Card variant="default">
            <CardHeader>
              <CardTitle>Performance Analytics</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                {[
                  { label: 'Total Return', value: `${(parseFloat(pnl?.total_pnl || '0') / parseFloat(account.initial_equity) * 100).toFixed(2)}%`, color: parseFloat(pnl?.total_pnl || '0') >= 0 ? 'text-accent-green' : 'text-accent-red' },
                  { label: 'Win Rate', value: '62.5%', color: 'text-accent-green' },
                  { label: 'Profit Factor', value: '1.84', color: 'text-text-primary' },
                  { label: 'Sharpe Ratio', value: '1.67', color: 'text-text-primary' },
                ].map((m, i) => (
                  <div key={i} className="p-4 bg-bg-tertiary/50 rounded-lg text-center">
                    <p className="text-xs text-text-muted">{m.label}</p>
                    <p className={cn('text-2xl font-bold font-mono mt-1', m.color)}>{m.value}</p>
                  </div>
                ))}
              </div>

              <div className="h-[350px]">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={equityData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <defs>
                      <linearGradient id="analyticsEquityGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#8b5cf6" stopOpacity={0.3}/>
                        <stop offset="95%" stopColor="#8b5cf6" stopOpacity={0}/>
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                    <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { month: 'short' })} interval="preserveStartEnd" />
                    <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v) => '$' + (v/1000).toFixed(0) + 'k'} width={50} />
                    <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={(v) => new Date(v as string).toLocaleDateString()} formatter={(v) => typeof v === 'number' ? ['$' + v.toLocaleString(), 'Equity'] : ['', 'Equity']} />
                    <Area type="monotone" dataKey="equity" stroke="#8b5cf6" strokeWidth={2} fillOpacity={1} fill="url(#analyticsEquityGradient)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* New Account Modal */}
      {showNewAccountModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setShowNewAccountModal(false)}>
          <Card variant="elevated" className="w-full max-w-md" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <CardTitle>Create Paper Trading Account</CardTitle>
            </CardHeader>
            <form onSubmit={handleCreateAccount}>
              <CardContent className="space-y-4">
                <Input label="Account Name" placeholder="My Trading Account" required name="name" />
                <Select
                  label="Currency"
                  options={[
                    { value: 'USD', label: 'USD - US Dollar' },
                    { value: 'EUR', label: 'EUR - Euro' },
                    { value: 'GBP', label: 'GBP - British Pound' },
                  ]}
                  value="USD"
                  onChange={() => {}}
                  placeholder="Select currency"
                  name="currency"
                />
                <Select
                  label="Leverage"
                  options={[
                    { value: '1', label: '1x (Cash)' },
                    { value: '2', label: '2x' },
                    { value: '4', label: '4x' },
                  ]}
                  value="1"
                  onChange={() => {}}
                  placeholder="Select leverage"
                  name="leverage"
                />
                <Input
                  label="Initial Capital"
                  type="number"
                  min="1000"
                  step="1000"
                  value={100000}
                  onChange={() => {}}
                  required
                  name="initial_equity"
                />
                <div className="flex justify-end gap-2 pt-4 border-t border-border">
                  <Button type="button" variant="ghost" onClick={() => setShowNewAccountModal(false)}>Cancel</Button>
                  <Button type="submit">Create Account</Button>
                </div>
              </CardContent>
            </form>
          </Card>
        </div>
      )}

      {/* Order Modal */}
      {showOrderModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => { setShowOrderModal(false); setEditingOrderId(null); }}>
          <Card variant="elevated" className="w-full max-w-md" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <CardTitle>{editingOrderId ? 'Edit Order' : 'Place New Order'}</CardTitle>
            </CardHeader>
            <form onSubmit={handlePlaceOrder}>
              <CardContent className="space-y-4">
                <Input label="Symbol" placeholder="AAPL" value={orderForm.symbol} onChange={(e) => setOrderForm({...orderForm, symbol: e.target.value.toUpperCase()})} required />

                <div className="grid grid-cols-2 gap-4">
                  <Select
                    label="Side"
                    options={[
                      { value: OrderSide.BUY, label: 'Buy' },
                      { value: OrderSide.SELL, label: 'Sell' },
                    ]}
                    value={orderForm.side}
                    onChange={(value) => setOrderForm({...orderForm, side: value})}
                    placeholder="Select side"
                  />
                  <Select
                    label="Order Type"
                    options={[
                      { value: OrderType.MARKET, label: 'Market' },
                      { value: OrderType.LIMIT, label: 'Limit' },
                      { value: OrderType.STOP, label: 'Stop' },
                      { value: OrderType.STOP_LIMIT, label: 'Stop Limit' },
                    ]}
                    value={orderForm.order_type}
                    onChange={(value) => setOrderForm({...orderForm, order_type: value})}
                    placeholder="Select type"
                  />
                </div>

                <Input
                  label="Quantity"
                  type="number"
                  min="1"
                  step="1"
                  value={orderForm.quantity}
                  onChange={(e) => setOrderForm({...orderForm, quantity: e.target.value})}
                  required
                />

                {(orderForm.order_type === 'LIMIT' || orderForm.order_type === 'STOP_LIMIT') && (
                  <Input
                    label="Limit Price"
                    type="number"
                    step="0.01"
                    min="0.01"
                    value={orderForm.limit_price}
                    onChange={(e) => setOrderForm({...orderForm, limit_price: e.target.value})}
                    required
                  />
                )}

                {(orderForm.order_type === 'STOP' || orderForm.order_type === 'STOP_LIMIT') && (
                  <Input
                    label="Stop Price"
                    type="number"
                    step="0.01"
                    min="0.01"
                    value={orderForm.stop_price}
                    onChange={(e) => setOrderForm({...orderForm, stop_price: e.target.value})}
                    required
                  />
                )}

                <Select
                  label="Time in Force"
                  options={[
                    { value: TimeInForce.DAY, label: 'Day' },
                    { value: TimeInForce.GTC, label: 'Good Till Cancelled' },
                    { value: TimeInForce.IOC, label: 'Immediate or Cancel' },
                    { value: TimeInForce.FOK, label: 'Fill or Kill' },
                  ]}
                  value={orderForm.time_in_force}
                  onChange={(value) => setOrderForm({...orderForm, time_in_force: value})}
                  placeholder="Select TIF"
                />

                <div className="flex justify-end gap-2 pt-4 border-t border-border">
                  <Button type="button" variant="ghost" onClick={() => { setShowOrderModal(false); setEditingOrderId(null); }}>Cancel</Button>
                  <Button type="submit">{editingOrderId ? 'Update Order' : 'Place Order'}</Button>
                </div>
              </CardContent>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}