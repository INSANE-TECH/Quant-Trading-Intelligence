/** Risk Management Page */

import { useState } from 'react';
import { useRiskLimits, useRiskMetrics, useRiskViolations, useUpdateRiskLimits } from '@api/hooks';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@components/ui/Card';
import { Button } from '@components/ui/Button';
import { Input } from '@components/ui/Input';
import { Table } from '@components/ui/Table';
import { Badge } from '@components/ui/Badge';
// import { formatCurrency, formatPercentage } from '@api/client'; // Currently unused
import {
  Shield,
  AlertTriangle,
  AlertCircle,
  CheckCircle,
  BarChart2,
  Gauge,
  Settings,
  RefreshCw,
  FileText,
  Zap,
  Activity,
  History,
  Eye,
  HelpCircle
} from 'lucide-react';
import { cn } from '@utils/cn';
import {
  Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  AreaChart, Area, RadialBarChart, RadialBar,
  Cell
} from 'recharts';

const generateHistoricalVaR = () => {
  const data = [];
  let date = new Date('2024-01-01');
  let var95 = 2.0;
  let var99 = 3.0;

  for (let i = 0; i < 260; i++) { // Trading days
    var95 += (Math.random() - 0.5) * 0.3;
    var95 = Math.max(1.0, Math.min(4.0, var95));

    var99 += (Math.random() - 0.5) * 0.4;
    var99 = Math.max(1.5, Math.min(5.5, var99));

    if (i % 5 === 0) { // Weekly
      data.push({
        date: date.toISOString().split('T')[0],
        var95: var95.toFixed(2),
        var99: var99.toFixed(2),
        limit95: '3.0',
        limit99: '4.0'
      });
    }
    date = new Date(date.getTime() + 24 * 60 * 60 * 1000);
  }

  return data;
};

const historicalVaRData = generateHistoricalVaR();

const generateStressTestData = () => [
  { scenario: '2008 Financial Crisis', portfolio_return: -38.2, benchmark_return: -37.0, max_dd: -42.1, recovery_days: 580 },
  { scenario: '2020 COVID Crash', portfolio_return: -22.5, benchmark_return: -33.9, max_dd: -28.4, recovery_days: 140 },
  { scenario: '2022 Bear Market', portfolio_return: -15.3, benchmark_return: -19.4, max_dd: -18.2, recovery_days: 280 },
  { scenario: 'Rate Shock +200bps', portfolio_return: -8.7, benchmark_return: -12.1, max_dd: -10.5, recovery_days: 120 },
  { scenario: 'Equity -20% / Rates +100bps', portfolio_return: -18.4, benchmark_return: -22.3, max_dd: -21.8, recovery_days: 200 },
  { scenario: 'Volatility Spike (VIX > 40)', portfolio_return: -12.6, benchmark_return: -15.8, max_dd: -14.9, recovery_days: 90 },
  { scenario: 'Sector Rotation (Tech -30%)', portfolio_return: -16.8, benchmark_return: -8.2, max_dd: -19.3, recovery_days: 160 },
  { scenario: 'Liquidity Crisis', portfolio_return: -24.1, benchmark_return: -28.5, max_dd: -27.6, recovery_days: 320 },
];

const generateCorrelationMatrix = () => {
  const sectors = ['Technology', 'Healthcare', 'Financials', 'Consumer', 'Industrial', 'Energy', 'Real Estate'];
  const matrix: number[][] = [];

  for (let i = 0; i < sectors.length; i++) {
    const row: number[] = [];
    for (let j = 0; j < sectors.length; j++) {
      if (i === j) {
        row.push(1.0);
      } else if (i < j) {
        const corr = 0.2 + Math.random() * 0.6;
        row.push(corr);
      } else {
        row.push(matrix[j][i]);
      }
    }
    matrix.push(row);
  }

  return { sectors, matrix };
};

const correlationData = generateCorrelationMatrix();

export function RiskManagement() {
  const [activeTab, setActiveTab] = useState<'limits' | 'metrics' | 'violations' | 'stress' | 'correlation'>('limits');
  const [showEditModal, setShowEditModal] = useState<{ id: string; name: string; limit_value: number; current_value: number; unit: string } | null>(null);
  const [editForm, setEditForm] = useState({ limit_value: 0 });

  const { data: riskLimitsData } = useRiskLimits('default', true);
  const { data: riskMetrics } = useRiskMetrics('default', true);
  const { data: riskViolations = [] } = useRiskViolations('default', undefined, true);
  const updateRiskLimitsMutation = useUpdateRiskLimits('default');

  // Extract limits array from the response
  const limits = riskLimitsData?.limits ?? [];

  // Summary counts
  const breachCount = limits.filter((l) => l.status === 'breach').length;
  const warningCount = limits.filter((l) => l.status === 'warning').length;
  const okCount = limits.filter((l) => l.status === 'ok').length;
  const activeViolations = riskViolations.filter((v) => !v.resolved).length;
  const criticalViolations = riskViolations.filter((v) => v.severity === 'high' && !v.resolved).length;

  const getStatusConfig = (status: string) => {
    switch (status) {
      case 'ok': return { color: 'text-accent-green', bg: 'bg-accent-green/10', border: 'border-accent-green/20', icon: CheckCircle, label: 'OK' };
      case 'warning': return { color: 'text-accent-yellow', bg: 'bg-accent-yellow/10', border: 'border-accent-yellow/20', icon: AlertTriangle, label: 'Warning' };
      case 'breach': return { color: 'text-accent-red', bg: 'bg-accent-red/10', border: 'border-accent-red/20', icon: AlertCircle, label: 'Breach' };
      default: return { color: 'text-text-muted', bg: 'bg-bg-tertiary', border: 'border-border', icon: HelpCircle, label: 'Unknown' };
    }
  };

  const getSeverityConfig = (severity: string) => {
    switch (severity) {
      case 'high': return { color: 'text-accent-red', bg: 'bg-accent-red/10', label: 'Critical' };
      case 'medium': return { color: 'text-accent-yellow', bg: 'bg-accent-yellow/10', label: 'High' };
      case 'low': return { color: 'text-accent-blue', bg: 'bg-accent-blue/10', label: 'Medium' };
      default: return { color: 'text-text-muted', bg: 'bg-bg-tertiary', label: 'Low' };
    }
  };

  const handleEditLimit = (limit: typeof limits[0]) => {
    setShowEditModal({
      id: limit.id,
      name: limit.name,
      limit_value: limit.limit_value,
      current_value: limit.current_value,
      unit: limit.unit,
    });
    setEditForm({ limit_value: limit.limit_value });
  };

  const handleSaveLimit = async () => {
    if (showEditModal) {
      await updateRiskLimitsMutation.mutateAsync({
        limit_id: showEditModal.id,
        limit_value: editForm.limit_value,
      });
      setShowEditModal(null);
    }
  };

  const handleAcknowledgeViolation = (_violationId: string) => {
    // In real app, call acknowledge API
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-accent-red/10 flex items-center justify-center">
            <Shield className="w-5 h-5 text-accent-red" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Risk Management</h1>
            <p className="text-text-muted mt-1">Monitor risk limits, violations, and portfolio risk metrics</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm">
            <RefreshCw className="w-4 h-4 mr-1" />
            Refresh
          </Button>
          <Button variant="outline" size="sm">
            <FileText className="w-4 h-4 mr-1" />
            Export Report
          </Button>
        </div>
      </div>

      {/* Risk Score & Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div className="text-center">
                <p className="text-sm text-text-muted">Risk Score</p>
                <div className="flex items-center justify-center gap-1">
                  <div className="relative w-16 h-16">
                    <svg className="w-16 h-16 transform -rotate-90">
                      <circle
                        cx="24" cy="24" r="20"
                        fill="none" stroke="#2a2a2a" strokeWidth="4"
                      />
                      <circle
                        cx="24" cy="24" r="20"
                        fill="none" stroke={(riskMetrics?.risk_score ?? 0) >= 80 ? '#ef4444' : (riskMetrics?.risk_score ?? 0) >= 60 ? '#f59e0b' : '#10b981'}
                        strokeWidth="4"
                        strokeDasharray={`${((riskMetrics?.risk_score ?? 0) / 100) * 125.6} 125.6`}
                        strokeLinecap="round"
                        className="transition-all duration-500"
                      />
                    </svg>
                    <div className="absolute inset-0 flex items-center justify-center">
                      <span className="text-2xl font-bold text-text-primary">{riskMetrics?.risk_score ?? 0}</span>
                    </div>
                  </div>
                </div>
                <p className="text-xs text-text-muted mt-1">
                  {(riskMetrics?.risk_score ?? 0) >= 80 ? 'High Risk' : (riskMetrics?.risk_score ?? 0) >= 60 ? 'Moderate Risk' : 'Low Risk'}
                </p>
              </div>
              <div className="w-12 h-12 rounded-xl bg-accent-red/10 flex items-center justify-center">
                <Gauge className="w-6 h-6 text-accent-red" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Active Breaches</p>
                <p className="text-2xl font-bold text-accent-red">{breachCount}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-red/10 flex items-center justify-center">
                <AlertCircle className="w-5 h-5 text-accent-red" />
              </div>
            </div>
            <p className="text-xs text-text-muted mt-1">Requires immediate attention</p>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Warnings</p>
                <p className="text-2xl font-bold text-accent-yellow">{warningCount}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-yellow/10 flex items-center justify-center">
                <AlertTriangle className="w-5 h-5 text-accent-yellow" />
              </div>
            </div>
            <p className="text-xs text-text-muted mt-1">Approaching limits</p>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Active Violations</p>
                <p className="text-2xl font-bold text-accent-orange">{activeViolations}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-orange/10 flex items-center justify-center">
                <History className="w-5 h-5 text-accent-orange" />
              </div>
            </div>
            <p className="text-xs text-text-muted mt-1">{criticalViolations} critical unresolved</p>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">OK Limits</p>
                <p className="text-2xl font-bold text-accent-green">{okCount}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-green/10 flex items-center justify-center">
                <CheckCircle className="w-5 h-5 text-accent-green" />
              </div>
            </div>
            <p className="text-xs text-text-muted mt-1">Within acceptable range</p>
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-bg-tertiary rounded-lg p-1" role="tablist">
        {[
          { key: 'limits', label: 'Risk Limits', icon: Shield, badge: breachCount > 0 ? breachCount : null, badgeColor: 'bg-accent-red' },
          { key: 'metrics', label: 'Risk Metrics', icon: BarChart2 },
          { key: 'violations', label: 'Violations', icon: AlertTriangle, badge: activeViolations > 0 ? activeViolations : null, badgeColor: 'bg-accent-orange' },
          { key: 'stress', label: 'Stress Tests', icon: Zap },
          { key: 'correlation', label: 'Correlation', icon: Activity },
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
              <span className={cn('absolute -top-1 -right-1 w-5 h-5 rounded-full text-xs flex items-center justify-center', tab.badgeColor)}>
                {tab.badge}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Limits Tab */}
      {activeTab === 'limits' && (
        <Card variant="default">
          <CardHeader>
            <CardTitle>Risk Limits</CardTitle>
            <CardDescription>Configure and monitor portfolio risk limits</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <Table
              columns={[
                {
                  key: 'name',
                  header: 'Limit',
                  accessor: (l: typeof limits[0]) => (
                    <div>
                      <p className="font-medium text-text-primary">{l.name}</p>
                      <p className="text-xs text-text-muted">{l.description}</p>
                    </div>
                  ),
                  width: '280px'
                },
                {
                  key: 'category',
                  header: 'Category',
                  accessor: (l: typeof limits[0]) => (
                    <Badge variant="neutral" size="sm" className="capitalize">{l.category}</Badge>
                  ),
                  width: '120px'
                },
                {
                  key: 'current',
                  header: 'Current',
                  accessor: (l: typeof limits[0]) => (
                    <span className="font-mono font-medium text-text-primary">
                      {l.current_value.toFixed(l.unit === 'x' || l.unit === '' ? 2 : 1)}{l.unit}
                    </span>
                  ),
                  align: 'right',
                  width: '110px'
                },
                {
                  key: 'limit',
                  header: 'Limit',
                  accessor: (l: typeof limits[0]) => (
                    <span className="font-mono text-text-secondary">
                      {l.limit_value.toFixed(l.unit === 'x' || l.unit === '' ? 2 : 1)}{l.unit}
                    </span>
                  ),
                  align: 'right',
                  width: '110px'
                },
                {
                  key: 'utilization',
                  header: 'Utilization',
                  accessor: (l: typeof limits[0]) => {
                    const util = (l.current_value / l.limit_value) * 100;
                    return (
                      <div className="flex items-center gap-2 w-48">
                        <div className="flex-1 h-2 bg-bg-tertiary rounded-full overflow-hidden">
                          <div
                            className="h-full rounded-full transition-all"
                            style={{ width: `${Math.min(100, util)}%`, backgroundColor: util >= 100 ? '#ef4444' : util >= 80 ? '#f59e0b' : '#3b82f6' }}
                          />
                        </div>
                        <span className={cn('font-mono text-xs', util >= 100 ? 'text-accent-red' : util >= 80 ? 'text-accent-yellow' : 'text-text-secondary')}>
                          {util.toFixed(0)}%
                        </span>
                      </div>
                    );
                  },
                  width: '160px'
                },
                {
                  key: 'status',
                  header: 'Status',
                  accessor: (l: typeof limits[0]) => {
                    const config = getStatusConfig(l.status);
                    const Icon = config.icon;
                    return (
                      <Badge variant={l.status === 'breach' ? 'danger' : l.status === 'warning' ? 'warning' : 'success'} size="sm">
                        <Icon className="w-3 h-3 mr-1" />
                        {config.label}
                      </Badge>
                    );
                  },
                  width: '110px'
                },
                {
                  key: 'actions',
                  header: '',
                  accessor: (l: typeof limits[0]) => (
                    <Button variant="ghost" size="icon" onClick={() => handleEditLimit(l)} aria-label="Edit limit">
                      <Settings className="w-4 h-4" />
                    </Button>
                  ),
                  width: '60px',
                  align: 'right'
                },
              ]}
              data={limits}
              keyExtractor={(l) => l.id}
              striped
              hoverable
            />
          </CardContent>
        </Card>
      )}

      {/* Metrics Tab */}
      {activeTab === 'metrics' && (
        <div className="space-y-6">
          {/* VaR & CVaR */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card variant="default">
              <CardHeader>
                <CardTitle>Value at Risk (Historical)</CardTitle>
                <CardDescription>Portfolio VaR at 95% and 99% confidence levels</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-[350px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={historicalVaRData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="var95Gradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.3}/>
                          <stop offset="95%" stopColor="#f59e0b" stopOpacity={0}/>
                        </linearGradient>
                        <linearGradient id="var99Gradient" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3}/>
                          <stop offset="95%" stopColor="#ef4444" stopOpacity={0}/>
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                      <XAxis dataKey="date" tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v: any) => v ? new Date(v).toLocaleDateString('en-US', { month: 'short' }) : ''} interval="preserveStartEnd" />
                      <YAxis tick={{ fill: '#888', fontSize: 11 }} tickFormatter={(v: any) => v + '%'} width={50} />
                      <Tooltip contentStyle={{ backgroundColor: '#1a1a1a', border: '1px solid #333', borderRadius: '8px' }} labelFormatter={(v: any) => v ? new Date(v).toLocaleDateString() : ''} formatter={(v: any, name: any) => [name, v ? v + '%' : 'N/A']} />
                      <Area type="monotone" dataKey="var95" stroke="#f59e0b" strokeWidth={2} fillOpacity={1} fill="url(#var95Gradient)" name="VaR 95%" />
                      <Area type="monotone" dataKey="var99" stroke="#ef4444" strokeWidth={2} fillOpacity={1} fill="url(#var99Gradient)" name="VaR 99%" />
                      <Line type="monotone" dataKey="limit95" stroke="#f59e0b" strokeWidth={1} strokeDasharray="5 5" dot={false} name="Limit 95%" />
                      <Line type="monotone" dataKey="limit99" stroke="#ef4444" strokeWidth={1} strokeDasharray="5 5" dot={false} name="Limit 99%" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Key Risk Metrics</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  {[
                    { label: 'Portfolio VaR (95%)', value: (riskMetrics?.portfolio_var_95 ?? 0).toFixed(2) + '%', trend: (riskMetrics?.portfolio_var_95 ?? 0) < 3 ? 'good' : 'bad' },
                    { label: 'Portfolio VaR (99%)', value: (riskMetrics?.portfolio_var_99 ?? 0).toFixed(2) + '%', trend: (riskMetrics?.portfolio_var_99 ?? 0) < 4 ? 'good' : 'bad' },
                    { label: 'Portfolio CVaR (95%)', value: (riskMetrics?.portfolio_cvar_95 ?? 0).toFixed(2) + '%', trend: (riskMetrics?.portfolio_cvar_95 ?? 0) < 4 ? 'good' : 'bad' },
                    { label: 'Portfolio CVaR (99%)', value: (riskMetrics?.portfolio_cvar_99 ?? 0).toFixed(2) + '%', trend: (riskMetrics?.portfolio_cvar_99 ?? 0) < 5 ? 'good' : 'bad' },
                    { label: 'Current Drawdown', value: (riskMetrics?.current_drawdown ?? 0).toFixed(1) + '%', trend: (riskMetrics?.current_drawdown ?? 0) < 5 ? 'good' : 'bad' },
                    { label: 'Max Drawdown', value: (riskMetrics?.max_drawdown ?? 0).toFixed(1) + '%', trend: (riskMetrics?.max_drawdown ?? 0) < 10 ? 'good' : 'bad' },
                    { label: 'Max DD Duration', value: (riskMetrics?.max_drawdown_duration ?? 0) + ' days', trend: 'neutral' },
                    { label: 'Portfolio Volatility', value: (riskMetrics?.portfolio_volatility ?? 0).toFixed(1) + '%', trend: 'neutral' },
                    { label: 'Downside Volatility', value: (riskMetrics?.downside_volatility ?? 0).toFixed(1) + '%', trend: 'neutral' },
                    { label: 'Skewness', value: (riskMetrics?.skewness ?? 0).toFixed(2), trend: (riskMetrics?.skewness ?? 0) > -0.5 ? 'good' : 'bad' },
                    { label: 'Kurtosis', value: (riskMetrics?.kurtosis ?? 0).toFixed(2), trend: (riskMetrics?.kurtosis ?? 0) < 4 ? 'good' : 'bad' },
                    { label: 'Liquidity Ratio', value: (riskMetrics?.liquidity_ratio ?? 0).toFixed(1) + '%', trend: (riskMetrics?.liquidity_ratio ?? 0) > 5 ? 'good' : 'bad' },
                  ].map((m, i) => (
                    <div key={i} className="p-4 bg-bg-tertiary/50 rounded-lg">
                      <p className="text-xs text-text-muted">{m.label}</p>
                      <p className={cn('text-xl font-bold font-mono mt-1', m.trend === 'good' ? 'text-accent-green' : m.trend === 'bad' ? 'text-accent-red' : 'text-text-primary')}>{m.value}</p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Risk-Adjusted Returns */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card variant="default">
              <CardHeader>
                <CardTitle>Risk-Adjusted Performance</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <RadialBarChart cx="50%" cy="50%" innerRadius="60" outerRadius="100" data={[
                      { name: 'Sharpe', value: Math.min(100, ((riskMetrics?.sharpe_ratio ?? 0) / 2) * 100), color: '#3b82f6', max: 2 },
                      { name: 'Sortino', value: Math.min(100, ((riskMetrics?.sortino_ratio ?? 0) / 2.5) * 100), color: '#10b981', max: 2.5 },
                      { name: 'Calmar', value: Math.min(100, ((riskMetrics?.calmar_ratio ?? 0) / 3) * 100), color: '#f59e0b', max: 3 },
                      { name: 'Info Ratio', value: Math.min(100, ((riskMetrics?.information_ratio ?? 0) / 1.5) * 100), color: '#8b5cf6', max: 1.5 },
                    ]}>
                      <RadialBar
                        dataKey="value"
                        background={{ fill: '#2a2a2a', opacity: 1 }}
                      >
                        {['Sharpe', 'Sortino', 'Calmar', 'Info Ratio'].map((name, index) => (
                          <Cell key={name} fill={['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6'][index]} />
                        ))}
                      </RadialBar>
                    </RadialBarChart>
                  </ResponsiveContainer>
                </div>
                <div className="grid grid-cols-4 gap-4 mt-6 text-center">
                  {[
                    { label: 'Sharpe', value: (riskMetrics?.sharpe_ratio ?? 0).toFixed(2), color: '#3b82f6' },
                    { label: 'Sortino', value: (riskMetrics?.sortino_ratio ?? 0).toFixed(2), color: '#10b981' },
                    { label: 'Calmar', value: (riskMetrics?.calmar_ratio ?? 0).toFixed(2), color: '#f59e0b' },
                    { label: 'Info Ratio', value: (riskMetrics?.information_ratio ?? 0).toFixed(2), color: '#8b5cf6' },
                  ].map((m) => (
                    <div key={m.label} style={{ borderTopColor: m.color }} className="border-t-2 pt-3">
                      <p className="text-xs text-text-muted">{m.label}</p>
                      <p className="text-xl font-bold font-mono text-text-primary">{m.value}</p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>Market Risk Metrics</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  {[
                    { label: 'Beta (vs SPY)', value: (riskMetrics?.beta ?? 0).toFixed(2), desc: 'Market sensitivity' },
                    { label: 'Alpha (Ann.)', value: ((riskMetrics?.alpha ?? 0) * 100).toFixed(2) + '%', desc: 'Excess return' },
                    { label: 'Tracking Error', value: (riskMetrics?.tracking_error ?? 0).toFixed(1) + '%', desc: 'Active risk' },
                    { label: 'Information Ratio', value: (riskMetrics?.information_ratio ?? 0).toFixed(2), desc: 'Alpha / TE' },
                    { label: 'Correlation Risk', value: (riskMetrics?.correlation_risk ?? 0).toFixed(2), desc: 'Max pairwise corr' },
                    { label: 'Leverage Ratio', value: (riskMetrics?.leverage_ratio ?? 0).toFixed(2) + 'x', desc: 'Gross / Equity' },
                    { label: 'Net Exposure', value: (riskMetrics?.net_exposure ?? 0).toFixed(1) + '%', desc: 'Long - Short' },
                    { label: 'Gross Exposure', value: (riskMetrics?.gross_exposure ?? 0).toFixed(1) + '%', desc: 'Long + Short' },
                  ].map((m, i) => (
                    <div key={i} className="p-4 bg-bg-tertiary/50 rounded-lg">
                      <p className="text-xs text-text-muted">{m.label}</p>
                      <p className="text-xl font-bold font-mono text-text-primary mt-1">{m.value}</p>
                      <p className="text-xs text-text-muted">{m.desc}</p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {/* Violations Tab */}
      {activeTab === 'violations' && (
        <Card variant="default">
          <CardHeader>
            <CardTitle>Risk Violations</CardTitle>
            <CardDescription>{riskViolations.length} total violations • {activeViolations} active</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {riskViolations.length > 0 ? (
              <Table
                columns={[
                  {
                    key: 'limit_name',
                    header: 'Limit',
                    accessor: (v: typeof riskViolations[0]) => (
                      <div>
                        <p className="font-medium text-text-primary">{v.limit_name}</p>
                        <p className="text-xs text-text-muted">Detected: {new Date(v.detected_at).toLocaleString()}</p>
                      </div>
                    ),
                    width: '250px'
                  },
                  {
                    key: 'severity',
                    header: 'Severity',
                    accessor: (v: typeof riskViolations[0]) => {
                      const config = getSeverityConfig(v.severity);
                      return (
                        <Badge variant={v.severity === 'high' ? 'danger' : 'warning'} size="sm">
                          {config.label}
                        </Badge>
                      );
                    },
                    width: '100px'
                  },
                  {
                    key: 'current',
                    header: 'Current',
                    accessor: (v: typeof riskViolations[0]) => <span className="font-mono font-medium text-text-primary">{v.current_value.toFixed(1)}{v.unit}</span>,
                    align: 'right',
                    width: '100px'
                  },
                  {
                    key: 'limit',
                    header: 'Limit',
                    accessor: (v: typeof riskViolations[0]) => <span className="font-mono text-text-secondary">{v.limit_value.toFixed(1)}{v.unit}</span>,
                    align: 'right',
                    width: '100px'
                  },
                  {
                    key: 'breach',
                    header: 'Breach',
                    accessor: (v: typeof riskViolations[0]) => (
                      <span className={cn('font-mono font-medium', v.breach_pct > 0 ? 'text-accent-red' : 'text-accent-green')}>
                        {v.breach_pct > 0 ? '+' : ''}{v.breach_pct.toFixed(1)}%
                      </span>
                    ),
                    align: 'right',
                    width: '100px'
                  },
                  {
                    key: 'status',
                    header: 'Status',
                    accessor: (v: typeof riskViolations[0]) => (
                      <div className="flex items-center gap-2">
                        {v.resolved ? (
                          <Badge variant="success" size="sm"><CheckCircle className="w-3 h-3 mr-1" /> Resolved</Badge>
                        ) : v.acknowledged ? (
                          <Badge variant="warning" size="sm"><AlertTriangle className="w-3 h-3 mr-1" /> Acknowledged</Badge>
                        ) : (
                          <Badge variant="danger" size="sm"><AlertCircle className="w-3 h-3 mr-1" /> Active</Badge>
                        )}
                      </div>
                    ),
                    width: '140px'
                  },
                  {
                    key: 'actions',
                    header: '',
                    accessor: (v: typeof riskViolations[0]) => (
                      <div className="flex items-center justify-end gap-1">
                        {!v.acknowledged && !v.resolved && (
                          <Button variant="ghost" size="icon" onClick={() => handleAcknowledgeViolation(v.id)} aria-label="Acknowledge">
                            <CheckCircle className="w-4 h-4" />
                          </Button>
                        )}
                        <Button variant="ghost" size="icon" aria-label="View details">
                          <Eye className="w-4 h-4" />
                        </Button>
                      </div>
                    ),
                    width: '100px',
                    align: 'right'
                  },
                ]}
                data={riskViolations}
                keyExtractor={(v) => v.id}
                striped
                hoverable
              />
            ) : (
              <div className="py-16 text-center">
                <CheckCircle className="w-16 h-16 mx-auto mb-4 text-accent-green" />
                <h3 className="text-lg font-medium text-text-primary mb-1">No violations</h3>
                <p className="text-text-muted">All risk limits are within acceptable ranges</p>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Stress Tests Tab */}
      {activeTab === 'stress' && (
        <div className="space-y-6">
          <Card variant="default">
            <CardHeader>
              <CardTitle>Stress Test Scenarios</CardTitle>
              <CardDescription>Historical and hypothetical scenario analysis</CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              <Table
                columns={[
                  { key: 'scenario', header: 'Scenario', accessor: (s) => <span className="font-medium text-text-primary">{s.scenario}</span>, width: '250px' },
                  { key: 'portfolio_return', header: 'Portfolio Return', accessor: (s) => <span className={cn('font-mono font-medium', s.portfolio_return >= 0 ? 'text-accent-green' : 'text-accent-red')}>{s.portfolio_return >= 0 ? '+' : ''}{s.portfolio_return.toFixed(1)}%</span>, align: 'right', width: '150px' },
                  { key: 'benchmark_return', header: 'Benchmark Return', accessor: (s) => <span className={cn('font-mono', s.benchmark_return >= 0 ? 'text-accent-green' : 'text-accent-red')}>{s.benchmark_return >= 0 ? '+' : ''}{s.benchmark_return.toFixed(1)}%</span>, align: 'right', width: '150px' },
                  { key: 'excess_return', header: 'Excess Return', accessor: (s) => <span className={cn('font-mono font-medium', s.portfolio_return - s.benchmark_return >= 0 ? 'text-accent-green' : 'text-accent-red')}>{(s.portfolio_return - s.benchmark_return) >= 0 ? '+' : ''}{(s.portfolio_return - s.benchmark_return).toFixed(1)}%</span>, align: 'right', width: '140px' },
                  { key: 'max_dd', header: 'Max Drawdown', accessor: (s) => <span className="font-mono font-medium text-accent-red">{s.max_dd.toFixed(1)}%</span>, align: 'right', width: '140px' },
                  { key: 'recovery', header: 'Recovery (days)', accessor: (s) => <span className="font-mono text-text-secondary">{s.recovery_days}</span>, align: 'right', width: '140px' },
                ]}
                data={generateStressTestData()}
                keyExtractor={(s) => s.scenario}
                striped
                hoverable
              />
            </CardContent>
          </Card>

          <Card variant="default">
            <CardHeader>
              <CardTitle>Worst-Case Scenario Analysis</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                {[
                  { label: 'Worst Portfolio Return', value: '-38.2%', desc: '2008 Financial Crisis', color: 'text-accent-red' },
                  { label: 'Worst Max Drawdown', value: '-42.1%', desc: '2008 Financial Crisis', color: 'text-accent-red' },
                  { label: 'Longest Recovery', value: '580 days', desc: '2008 Financial Crisis', color: 'text-accent-yellow' },
                  { label: 'Avg Excess Return', value: '+4.2%', desc: 'Across all scenarios', color: 'text-accent-green' },
                ].map((m) => (
                  <Card key={m.label} variant="default">
                    <CardContent className="py-4 text-center">
                      <p className="text-sm text-text-muted">{m.label}</p>
                      <p className={cn('text-3xl font-bold font-mono mt-1', m.color)}>{m.value}</p>
                      <p className="text-xs text-text-muted mt-1">{m.desc}</p>
                    </CardContent>
                  </Card>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Correlation Tab */}
      {activeTab === 'correlation' && (
        <div className="space-y-6">
          <Card variant="default">
            <CardHeader>
              <CardTitle>Sector Correlation Matrix</CardTitle>
              <CardDescription>Pairwise correlations between sector exposures</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr>
                      <th className="text-left p-3 font-medium w-32"></th>
                      {correlationData.sectors.map(sector => (
                        <th key={sector} className="text-center p-3 font-medium text-text-secondary w-24">{sector}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {correlationData.sectors.map((sector, i) => (
                      <tr key={sector}>
                        <td className="p-3 font-medium text-text-primary w-32">{sector}</td>
                        {correlationData.matrix[i].map((corr, j) => (
                          <td key={j} className="p-3 text-center">
                            <div className={cn(
                              'w-full h-10 rounded text-xs flex items-center justify-center font-mono',
                              corr >= 0.7 ? 'bg-accent-red/20 text-accent-red' :
                              corr >= 0.5 ? 'bg-accent-yellow/20 text-accent-yellow' :
                              corr >= 0.3 ? 'bg-accent-blue/20 text-accent-blue' :
                              'bg-accent-green/20 text-accent-green'
                            )}>
                              {i === j ? '—' : corr.toFixed(2)}
                            </div>
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex items-center gap-4 mt-4 text-sm text-text-muted">
                <div className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-accent-red/20" /> ≥ 0.70 High</div>
                <div className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-accent-yellow/20" /> 0.50-0.69 Moderate</div>
                <div className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-accent-blue/20" /> 0.30-0.49 Low</div>
                <div className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-accent-green/20" /> {'< 0.30 Very Low'}</div>
              </div>
            </CardContent>
          </Card>

          <Card variant="default">
            <CardHeader>
              <CardTitle>Concentration Risk</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div>
                  <h4 className="font-medium text-text-primary mb-4">Top Position Concentrations</h4>
                  <div className="space-y-3">
                    {[
                      { symbol: 'AAPL', weight: 12.1, sector: 'Technology', limit: 10.0 },
                      { symbol: 'MSFT', weight: 9.8, sector: 'Technology', limit: 10.0 },
                      { symbol: 'NVDA', weight: 8.5, sector: 'Technology', limit: 10.0 },
                      { symbol: 'GOOGL', weight: 6.2, sector: 'Technology', limit: 10.0 },
                      { symbol: 'JPM', weight: 5.8, sector: 'Financials', limit: 10.0 },
                    ].map((p) => (
                      <div key={p.symbol} className="p-3 bg-bg-tertiary/50 rounded-lg">
                        <div className="flex items-center justify-between mb-2">
                          <span className="font-medium text-text-primary">{p.symbol}</span>
                          <span className={cn('font-mono', p.weight > p.limit ? 'text-accent-red' : 'text-text-primary')}>{p.weight.toFixed(1)}%</span>
                        </div>
                        <div className="h-2 bg-bg-secondary rounded-full overflow-hidden">
                          <div
                            className="h-full rounded-full transition-all"
                            style={{ width: `${Math.min(100, (p.weight / p.limit) * 100)}%`, backgroundColor: p.weight > p.limit ? '#ef4444' : '#3b82f6' }}
                          />
                        </div>
                        <div className="flex justify-between text-xs text-text-muted mt-1">
                          <span>{p.sector}</span>
                          <span>Limit: {p.limit}%</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h4 className="font-medium text-text-primary mb-4">Sector Concentrations</h4>
                  <div className="space-y-3">
                    {[
                      { sector: 'Technology', weight: 42.3, limit: 30.0 },
                      { sector: 'Healthcare', weight: 18.2, limit: 30.0 },
                      { sector: 'Financials', weight: 15.7, limit: 30.0 },
                      { sector: 'Consumer', weight: 12.3, limit: 30.0 },
                      { sector: 'Industrial', weight: 8.9, limit: 30.0 },
                    ].map((s) => (
                      <div key={s.sector} className="p-3 bg-bg-tertiary/50 rounded-lg">
                        <div className="flex items-center justify-between mb-2">
                          <span className="font-medium text-text-primary">{s.sector}</span>
                          <span className={cn('font-mono', s.weight > s.limit ? 'text-accent-red' : 'text-text-primary')}>{s.weight.toFixed(1)}%</span>
                        </div>
                        <div className="h-2 bg-bg-secondary rounded-full overflow-hidden">
                          <div
                            className="h-full rounded-full transition-all"
                            style={{ width: `${Math.min(100, (s.weight / s.limit) * 100)}%`, backgroundColor: s.weight > s.limit ? '#ef4444' : '#10b981' }}
                          />
                        </div>
                        <div className="flex justify-between text-xs text-text-muted mt-1">
                          <span>Limit: {s.limit}%</span>
                          <span>{s.weight > s.limit ? 'OVER LIMIT' : 'Within limit'}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Edit Limit Modal */}
      {showEditModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => setShowEditModal(null)}>
          <Card variant="elevated" className="w-full max-w-md" onClick={(e) => e.stopPropagation()}>
            <CardHeader>
              <CardTitle>Edit Risk Limit</CardTitle>
              <CardDescription>{showEditModal.name}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-text-secondary mb-1">Current Value</label>
                <p className="font-mono text-text-primary">{showEditModal.current_value.toFixed(1)}{showEditModal.unit}</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-text-secondary mb-1">Current Limit</label>
                <p className="font-mono text-text-secondary">{showEditModal.limit_value.toFixed(1)}{showEditModal.unit}</p>
              </div>
              <Input
                label="New Limit Value"
                type="number"
                step={showEditModal.unit === 'x' || showEditModal.unit === '' ? '0.01' : '0.1'}
                min="0"
                value={editForm.limit_value}
                onChange={(e) => setEditForm({...editForm, limit_value: parseFloat(e.target.value)})}
                required
              />
              <div className="flex justify-end gap-2 pt-4 border-t border-border">
                <Button type="button" variant="ghost" onClick={() => setShowEditModal(null)}>Cancel</Button>
                <Button type="button" onClick={handleSaveLimit} disabled={updateRiskLimitsMutation.isPending}>
                  {updateRiskLimitsMutation.isPending ? 'Saving...' : 'Save Limit'}
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}