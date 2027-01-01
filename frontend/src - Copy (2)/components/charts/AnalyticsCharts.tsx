/** Analytics Charts using Recharts */

import {
  Line,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
  ReferenceLine,
  Cell,
} from 'recharts';
import { cn } from '../../utils/cn';
import { formatCurrency, formatPercentage, formatNumber } from '../../api/client';
import { Badge } from '../../components/ui';

// Theme colors for charts
const CHART_COLORS = {
  primary: '#3b82f6',      // accent-blue
  success: '#10b981',      // accent-green
  danger: '#ef4444',       // accent-red
  warning: '#f59e0b',      // accent-yellow
  info: '#06b6d4',         // accent-cyan
  purple: '#8b5cf6',       // accent-purple
  grid: 'rgba(55, 65, 81, 0.3)',
  text: '#9ca3af',
  background: 'transparent',
};

const CHART_GRADIENTS = {
  primary: 'url(#gradient-primary)',
  success: 'url(#gradient-success)',
  danger: 'url(#gradient-danger)',
  warning: 'url(#gradient-warning)',
};

interface EquityCurveData {
  timestamp: string | number;
  equity: number;
  drawdown?: number;
  benchmark?: number;
}

interface DrawdownData {
  timestamp: string | number;
  drawdown: number;
}

interface DistributionData {
  name: string;
  value: number;
  color: string;
}

interface MonthlyReturnsData {
  month: string;
  return: number;
}

interface MetricCardProps {
  title: string;
  value: string | number;
  change?: string | number;
  changePositive?: boolean;
  icon?: React.ReactNode;
  className?: string;
}

export function MetricCard({ title, value, change, changePositive, icon, className }: MetricCardProps) {
  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl p-5 transition-all duration-200 hover:border-border-secondary', className)}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium text-text-muted uppercase tracking-wider mb-1">{title}</p>
          <p className="text-2xl font-bold text-text-primary font-mono">{value}</p>
          {change !== undefined && (
            <p className={cn('text-sm font-medium mt-1 flex items-center gap-1', changePositive ? 'text-accent-green' : 'text-accent-red')}>
              {changePositive ? '▲' : '▼'} {Math.abs(Number(change)).toFixed(2)}%
            </p>
          )}
        </div>
        {icon && <div className="text-text-muted/50">{icon}</div>}
      </div>
    </div>
  );
}

// Equity Curve Chart
interface EquityCurveChartProps {
  data: EquityCurveData[];
  height?: number;
  className?: string;
  showBenchmark?: boolean;
  showDrawdown?: boolean;
}

export function EquityCurveChart({
  data,
  height = 300,
  className,
  showBenchmark = true,
  showDrawdown = false
}: EquityCurveChartProps) {
  if (!data.length) {
    return (
      <div className={cn('bg-bg-secondary border border-border-primary rounded-xl h-[300px] flex items-center justify-center', className)}>
        <p className="text-text-muted">No equity data available</p>
      </div>
    );
  }

  const formattedData = data.map((d, i) => ({
    ...d,
    index: i,
    equity: Number(d.equity),
    drawdown: d.drawdown ? Number(d.drawdown) : 0,
    benchmark: d.benchmark ? Number(d.benchmark) : 0,
    label: typeof d.timestamp === 'number'
      ? new Date(d.timestamp).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
      : String(d.timestamp),
  }));

  const maxEquity = Math.max(...formattedData.map(d => d.equity));
  const minEquity = Math.min(...formattedData.map(d => d.equity));
  const range = maxEquity - minEquity;

  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl p-4', className)} style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <defs>
          <linearGradient id="gradient-primary" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={CHART_COLORS.primary} stopOpacity={0.3} />
            <stop offset="95%" stopColor={CHART_COLORS.primary} stopOpacity={0} />
          </linearGradient>
          <linearGradient id="gradient-success" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={CHART_COLORS.success} stopOpacity={0.3} />
            <stop offset="95%" stopColor={CHART_COLORS.success} stopOpacity={0} />
          </linearGradient>
          <linearGradient id="gradient-danger" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={CHART_COLORS.danger} stopOpacity={0.3} />
            <stop offset="95%" stopColor={CHART_COLORS.danger} stopOpacity={0} />
          </linearGradient>
        </defs>

        <AreaChart data={formattedData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={CHART_COLORS.grid}
            vertical={false}
          />
          <XAxis
            dataKey="label"
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            dy={10}
          />
          <YAxis
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(value) => formatCurrency(value, 'USD', 0)}
            width={60}
            domain={[minEquity - range * 0.05, maxEquity + range * 0.05]}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#111827',
              border: '1px solid #374151',
              borderRadius: '8px',
              boxShadow: '0 10px 25px rgba(0,0,0,0.3)',
            }}
            labelStyle={{ color: '#f3f4f6', fontWeight: 600 }}
            formatter={(value, name) => [typeof value === 'number' ? formatCurrency(value, 'USD', 2) : '', name as string]}
            labelFormatter={(label) => typeof label === 'string' ? label : (typeof label === 'number' ? formattedData[label]?.label || '' : '')}
          />
          <Legend
            wrapperStyle={{ paddingTop: '20px' }}
            formatter={(value) => value}
          />

          {showDrawdown && (
            <Area
              type="monotone"
              dataKey="drawdown"
              stroke={CHART_COLORS.danger}
              strokeWidth={1.5}
              fill={CHART_GRADIENTS.danger}
              fillOpacity={1}
              yAxisId="right"
              name="Drawdown"
              isAnimationActive={false}
            />
          )}

          <Area
            type="monotone"
            dataKey="equity"
            stroke={CHART_COLORS.primary}
            strokeWidth={2}
            fill={CHART_GRADIENTS.primary}
            fillOpacity={1}
            name="Equity"
            isAnimationActive={false}
          />

          {showBenchmark && (
            <Line
              type="monotone"
              dataKey="benchmark"
              stroke={CHART_COLORS.warning}
              strokeWidth={1.5}
              strokeDasharray="5 5"
              dot={false}
              name="Benchmark"
              isAnimationActive={false}
            />
          )}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

// Drawdown Chart
interface DrawdownChartProps {
  data: DrawdownData[];
  height?: number;
  className?: string;
}

export function DrawdownChart({ data, height = 200, className }: DrawdownChartProps) {
  if (!data.length) {
    return (
      <div className={cn('bg-bg-secondary border border-border-primary rounded-xl h-[200px] flex items-center justify-center', className)}>
        <p className="text-text-muted">No drawdown data available</p>
      </div>
    );
  }

  const formattedData = data.map((d) => ({
    ...d,
    drawdown: Number(d.drawdown),
    label: typeof d.timestamp === 'number'
      ? new Date(d.timestamp).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
      : String(d.timestamp),
  }));

  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl p-4', className)} style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <defs>
          <linearGradient id="gradient-drawdown" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={CHART_COLORS.danger} stopOpacity={0.4} />
            <stop offset="95%" stopColor={CHART_COLORS.danger} stopOpacity={0} />
          </linearGradient>
        </defs>

        <AreaChart data={formattedData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={CHART_COLORS.grid}
            vertical={false}
          />
          <XAxis
            dataKey="label"
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            dy={10}
          />
          <YAxis
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(value) => formatPercentage(value, 1)}
            width={50}
            domain={['dataMax', 'dataMin']}
            reversed
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#111827',
              border: '1px solid #374151',
              borderRadius: '8px',
            }}
            labelStyle={{ color: '#f3f4f6' }}
            formatter={(value) => [typeof value === 'number' ? formatPercentage(value, 2) : '', 'Drawdown']}
            labelFormatter={(label) => typeof label === 'string' ? label : (typeof label === 'number' ? formattedData[label]?.label || '' : '')}
          />
          <ReferenceLine y={0} stroke={CHART_COLORS.grid} strokeWidth={1} strokeDasharray="3 3" />

          <Area
            type="monotone"
            dataKey="drawdown"
            stroke={CHART_COLORS.danger}
            strokeWidth={1.5}
            fill="url(#gradient-drawdown)"
            fillOpacity={1}
            name="Drawdown"
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

// Monthly Returns Heatmap
interface MonthlyReturnsChartProps {
  data: MonthlyReturnsData[];
  height?: number;
  className?: string;
}

export function MonthlyReturnsChart({ data, height = 200, className }: MonthlyReturnsChartProps) {
  if (!data.length) {
    return (
      <div className={cn('bg-bg-secondary border border-border-primary rounded-xl flex items-center justify-center', className)} style={{ height }}>
        <p className="text-text-muted">No monthly returns data</p>
      </div>
    );
  }

  // Transform data for heatmap
  const years = [...new Set(data.map(d => new Date(d.month).getFullYear()))].sort();

  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl p-4', className)} style={{ height }}>
      <h4 className="text-sm font-medium text-text-primary mb-4">Monthly Returns (%)</h4>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="text-left py-2 px-3 text-text-muted font-medium">Year</th>
              {['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'].map((m) => (
                <th key={m} className="text-center py-2 px-2 text-text-muted font-medium">{m}</th>
              ))}
              <th className="text-right py-2 px-3 text-text-muted font-medium">YTD</th>
            </tr>
          </thead>
          <tbody>
            {years.map((year) => {
              const yearData = data.filter(d => new Date(d.month).getFullYear() === year);
              const ytd = yearData.reduce((sum, d) => sum + d.return, 0);

              return (
                <tr key={year}>
                  <td className="py-2 px-3 text-text-secondary font-medium">{year}</td>
                  {['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'].map((month, i) => {
                    const monthData = yearData.find(d => new Date(d.month).getMonth() === i);
                    const value = monthData?.return || 0;
                    const isPositive = value >= 0;

                    return (
                      <td key={month} className="text-center py-1.5 px-1">
                        <div className={cn(
                          'w-full h-8 flex items-center justify-center rounded text-xs font-mono font-medium',
                          isPositive ? 'bg-accent-green/20 text-accent-green' : 'bg-accent-red/20 text-accent-red',
                          value === 0 && 'bg-bg-tertiary text-text-muted'
                        )}>
                          {value !== 0 ? formatPercentage(value, 1) : '—'}
                        </div>
                      </td>
                    );
                  })}
                  <td className={cn('py-2 px-3 text-right font-mono font-medium', ytd >= 0 ? 'text-accent-green' : 'text-accent-red')}>
                    {formatPercentage(ytd, 2)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// Returns Distribution Chart
interface ReturnsDistributionChartProps {
  data: DistributionData[];
  height?: number;
  className?: string;
}

export function ReturnsDistributionChart({ data, height = 250, className }: ReturnsDistributionChartProps) {
  if (!data.length) {
    return (
      <div className={cn('bg-bg-secondary border border-border-primary rounded-xl h-[250px] flex items-center justify-center', className)}>
        <p className="text-text-muted">No distribution data</p>
      </div>
    );
  }

  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl p-4', className)} style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={CHART_COLORS.grid}
            vertical={false}
          />
          <XAxis
            dataKey="name"
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={{ stroke: CHART_COLORS.grid }}
            tickLine={false}
            dy={10}
          />
          <YAxis
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            width={40}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#111827',
              border: '1px solid #374151',
              borderRadius: '8px',
            }}
            formatter={(value) => [typeof value === 'number' ? formatNumber(value) : '', 'Trades']}
          />
          <Bar
            dataKey="value"
            radius={[4, 4, 0, 0]}
            name="Frequency"
          >
            {data.map((entry, index) => (
              <Cell key={`cell-${index}`} fill={entry.color || CHART_COLORS.primary} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// P&L Waterfall Chart
interface WaterfallData {
  name: string;
  value: number;
  type: 'positive' | 'negative' | 'total';
}

interface WaterfallChartProps {
  data: WaterfallData[];
  height?: number;
  className?: string;
}

export function WaterfallChart({ data, height = 250, className }: WaterfallChartProps) {
  if (!data.length) {
    return (
      <div className={cn('bg-bg-secondary border border-border-primary rounded-xl h-[250px] flex items-center justify-center', className)}>
        <p className="text-text-muted">No waterfall data</p>
      </div>
    );
  }

  // Calculate running totals
  let runningTotal = 0;
  const chartData = data.map((d, i) => {
    const isTotal = d.type === 'total';
    const start = isTotal ? 0 : runningTotal;
    const end = isTotal ? d.value : runningTotal + d.value;

    if (!isTotal) runningTotal += d.value;

    return {
      ...d,
      start,
      end,
      value: d.value,
      index: i,
    };
  });

  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl p-4', className)} style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={CHART_COLORS.grid}
            horizontal={false}
          />
          <XAxis
            type="number"
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(value) => formatCurrency(value, 'USD', 0)}
            width={50}
          />
          <YAxis
            dataKey="name"
            type="category"
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            width={120}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#111827',
              border: '1px solid #374151',
              borderRadius: '8px',
            }}
            formatter={(value) => [typeof value === 'number' ? formatCurrency(value, 'USD', 2) : '', 'P&L']}
          />
          <Bar
            dataKey="end"
            name="Value"
            radius={[0, 4, 4, 0]}
          >
            {chartData.map((entry, index) => (
              <Cell
                key={`cell-${index}`}
                fill={entry.type === 'positive' ? CHART_COLORS.success :
                      entry.type === 'negative' ? CHART_COLORS.danger :
                      CHART_COLORS.primary}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// Rolling Metrics Chart
interface RollingMetricData {
  timestamp: string | number;
  sharpe?: number;
  sortino?: number;
  calmar?: number;
  volatility?: number;
}

interface RollingMetricsChartProps {
  data: RollingMetricData[];
  metric: 'sharpe' | 'sortino' | 'calmar' | 'volatility';
  height?: number;
  className?: string;
}

export function RollingMetricsChart({ data, metric, height = 200, className }: RollingMetricsChartProps) {
  if (!data.length) {
    return (
      <div className={cn('bg-bg-secondary border border-border-primary rounded-xl h-[200px] flex items-center justify-center', className)}>
        <p className="text-text-muted">No rolling metric data</p>
      </div>
    );
  }

  const formattedData = data.map((d) => ({
    ...d,
    value: Number(d[metric] || 0),
    label: typeof d.timestamp === 'number'
      ? new Date(d.timestamp).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
      : String(d.timestamp),
  }));

  const metricColors = {
    sharpe: CHART_COLORS.primary,
    sortino: CHART_COLORS.success,
    calmar: CHART_COLORS.warning,
    volatility: CHART_COLORS.danger,
  };

  const metricNames = {
    sharpe: 'Sharpe Ratio',
    sortino: 'Sortino Ratio',
    calmar: 'Calmar Ratio',
    volatility: 'Volatility',
  };

  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl p-4', className)} style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <defs>
          <linearGradient id={`gradient-${metric}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={metricColors[metric]} stopOpacity={0.3} />
            <stop offset="95%" stopColor={metricColors[metric]} stopOpacity={0} />
          </linearGradient>
        </defs>

        <AreaChart data={formattedData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke={CHART_COLORS.grid}
            vertical={false}
          />
          <XAxis
            dataKey="label"
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            dy={10}
          />
          <YAxis
            tick={{ fill: CHART_COLORS.text, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(value) => value.toFixed(2)}
            width={50}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#111827',
              border: '1px solid #374151',
              borderRadius: '8px',
            }}
            labelStyle={{ color: '#f3f4f6' }}
            formatter={(value) => [typeof value === 'number' ? value.toFixed(2) : '', metricNames[metric]]}
          />
          <ReferenceLine y={0} stroke={CHART_COLORS.grid} strokeWidth={1} strokeDasharray="3 3" />

          <Area
            type="monotone"
            dataKey="value"
            stroke={metricColors[metric]}
            strokeWidth={2}
            fill={`url(#gradient-${metric})`}
            fillOpacity={1}
            name={metricNames[metric]}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

// Position Allocation Pie Chart (using simple bar chart for allocation)
interface AllocationData {
  symbol: string;
  value: number;
  percentage: number;
  color: string;
  side: 'long' | 'short';
}

interface PositionAllocationChartProps {
  data: AllocationData[];
  height?: number;
  className?: string;
}

export function PositionAllocationChart({ data, height = 250, className }: PositionAllocationChartProps) {
  if (!data.length) {
    return (
      <div className={cn('bg-bg-secondary border border-border-primary rounded-xl h-[250px] flex items-center justify-center', className)}>
        <p className="text-text-muted">No positions to display</p>
      </div>
    );
  }

  const totalValue = data.reduce((sum, d) => sum + Math.abs(d.value), 0);

  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl p-4', className)} style={{ height }}>
      <h4 className="text-sm font-medium text-text-primary mb-4">Position Allocation</h4>
      <div className="space-y-3">
        {data.map((position) => (
          <div key={position.symbol} className="flex items-center gap-3">
            <div
              className="w-8 h-8 rounded-lg flex items-center justify-center text-white text-xs font-medium flex-shrink-0"
              style={{ backgroundColor: position.color }}
            >
              {position.symbol.slice(0, 2).toUpperCase()}
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between text-sm mb-1">
                <span className="font-medium text-text-primary truncate pr-2">{position.symbol}</span>
                <span className="text-text-secondary font-mono">{formatCurrency(position.value, 'USD', 2)}</span>
              </div>
              <div className="h-2 bg-bg-tertiary rounded-full overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-500"
                  style={{
                    width: `${Math.abs(position.percentage)}%`,
                    backgroundColor: position.color
                  }}
                />
              </div>
            </div>
            <div className="flex items-center gap-2 text-right min-w-[100px]">
              <Badge variant={position.side === 'long' ? 'success' : 'danger'} size="sm">
                {position.side.toUpperCase()}
              </Badge>
              <span className="text-sm font-mono font-medium text-text-primary">{formatPercentage(position.percentage / 100, 1)}</span>
            </div>
          </div>
        ))}
        <div className="pt-2 border-t border-border-primary flex items-center justify-between">
          <span className="text-sm font-medium text-text-secondary">Total</span>
          <span className="text-sm font-mono font-bold text-text-primary">{formatCurrency(totalValue, 'USD', 2)}</span>
        </div>
      </div>
    </div>
  );
}