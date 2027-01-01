/** React Query Hooks for API Data Fetching */

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from './client';
import { queryKeys } from './queryClient';
import type {
  AccountCreateRequest,
  OrderCreateRequest,
  OrderListParams,
  RiskCheckRequest,
  PriceQuote,
  StrategyCreateRequest,
  StrategyUpdateRequest,
  BacktestRunRequest,
  RiskLimits,
  RiskMetrics,
  RiskViolation,
  RiskLimitsUpdateRequest,
  RiskLimitItem,
} from '../types/api';
import { OrderStatus } from '../types/api';

// ============================================
// Health Hooks
// ============================================

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health(),
    queryFn: () => api.health.check(),
    refetchInterval: 30000, // Check every 30 seconds
  });
}

// ============================================
// Account Hooks
// ============================================

export function useAccounts(activeOnly = true) {
  return useQuery({
    queryKey: queryKeys.accounts.list(activeOnly),
    queryFn: () => api.accounts.list(activeOnly),
    select: (response) => response.data,
  });
}

export function useAccount(accountId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.accounts.detail(accountId),
    queryFn: () => api.accounts.get(accountId),
    enabled: enabled && !!accountId,
    refetchInterval: 5000, // Refresh account data every 5 seconds
    select: (response) => response.data,
  });
}

export function useCreateAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: AccountCreateRequest) => api.accounts.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.accounts.all(true) });
      queryClient.invalidateQueries({ queryKey: queryKeys.accounts.all(false) });
    },
  });
}

// ============================================
// Order Hooks
// ============================================

export function useOrders(accountId: string, params?: OrderListParams, enabled = true) {
  return useQuery({
    queryKey: queryKeys.orders.list(accountId, params),
    queryFn: () => api.orders.list(accountId, params),
    enabled: enabled && !!accountId,
    refetchInterval: 3000, // Refresh orders every 3 seconds
    select: (response) => response.data,
  });
}

export function useOrder(accountId: string, orderId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.orders.detail(accountId, orderId),
    queryFn: () => api.orders.get(accountId, orderId),
    enabled: enabled && !!accountId && !!orderId,
  });
}

export function useCreateOrder(accountId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: OrderCreateRequest) => api.orders.create(accountId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.orders.all(accountId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.positions.all(accountId, true) });
      queryClient.invalidateQueries({ queryKey: queryKeys.pnl.detail(accountId) });
    },
  });
}

export function useCancelOrder(accountId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (orderId: string) => api.orders.cancel(accountId, orderId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.orders.all(accountId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.positions.all(accountId, true) });
    },
  });
}

// ============================================
// Position Hooks
// ============================================

export function usePositions(accountId: string, openOnly = true, enabled = true) {
  return useQuery({
    queryKey: queryKeys.positions.list(accountId, openOnly),
    queryFn: () => api.positions.list(accountId, openOnly),
    enabled: enabled && !!accountId,
    refetchInterval: 5000, // Refresh positions every 5 seconds
    select: (response) => response.data,
  });
}

export function usePosition(accountId: string, symbol: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.positions.detail(accountId, symbol),
    queryFn: () => api.positions.get(accountId, symbol),
    enabled: enabled && !!accountId && !!symbol,
  });
}

// ============================================
// P&L Hooks
// ============================================

export function usePnL(accountId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.pnl.detail(accountId),
    queryFn: () => api.pnl.get(accountId),
    enabled: enabled && !!accountId,
    refetchInterval: 5000, // Refresh P&L every 5 seconds
    select: (response) => response.data,
  });
}

// ============================================
// Execution Hooks
// ============================================

export function useStep(accountId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => api.execution.step(accountId),
    onSuccess: () => {
      // Invalidate all related data after step
      queryClient.invalidateQueries({ queryKey: queryKeys.orders.all(accountId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.positions.all(accountId, true) });
      queryClient.invalidateQueries({ queryKey: queryKeys.pnl.detail(accountId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.fills.list(accountId, 1000) });
    },
  });
}

// ============================================
// Risk Hooks
// ============================================

export function useRiskCheck(accountId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: RiskCheckRequest) => api.risk.check(accountId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.risk.events(accountId) });
    },
  });
}

export function useRiskEvents(accountId: string, params?: { severity?: string; event_type?: string; limit?: number }, enabled = true) {
  return useQuery({
    queryKey: queryKeys.risk.events(accountId, params),
    queryFn: () => api.risk.events(accountId, params),
    enabled: enabled && !!accountId,
    refetchInterval: 10000, // Refresh risk events every 10 seconds
    select: (response) => response.data,
  });
}

// Risk Limits - mock implementation (backend doesn't have these endpoints yet)
export function useRiskLimits(accountId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.risk.limits(accountId),
    queryFn: async () => {
      // Return mock risk limits data matching RiskLimitItem structure
      return {
        limits: [
          { id: 'rl_001', name: 'Max Position Size', category: 'position', metric: 'max_position_pct', current_value: 18.5, limit_value: 20.0, unit: '%', status: 'ok', severity: 'low', description: 'Maximum single position as percentage of portfolio' },
          { id: 'rl_002', name: 'Max Sector Exposure', category: 'concentration', metric: 'max_sector_pct', current_value: 42.3, limit_value: 30.0, unit: '%', status: 'breach', severity: 'high', description: 'Maximum exposure to any single sector' },
          { id: 'rl_003', name: 'Max Single Stock', category: 'concentration', metric: 'max_single_stock_pct', current_value: 12.1, limit_value: 10.0, unit: '%', status: 'breach', severity: 'high', description: 'Maximum exposure to any single stock' },
          { id: 'rl_004', name: 'Portfolio VaR (95%)', category: 'var', metric: 'var_95', current_value: 2.34, limit_value: 3.0, unit: '%', status: 'warning', severity: 'medium', description: '1-day Value at Risk at 95% confidence' },
          { id: 'rl_005', name: 'Portfolio CVaR (95%)', category: 'var', metric: 'cvar_95', current_value: 3.12, limit_value: 4.0, unit: '%', status: 'ok', severity: 'low', description: 'Conditional Value at Risk (Expected Shortfall)' },
          { id: 'rl_006', name: 'Max Drawdown', category: 'drawdown', metric: 'max_drawdown', current_value: 8.9, limit_value: 10.0, unit: '%', status: 'ok', severity: 'low', description: 'Maximum peak-to-trough drawdown' },
          { id: 'rl_007', name: 'Current Drawdown', category: 'drawdown', metric: 'current_drawdown', current_value: 3.2, limit_value: 5.0, unit: '%', status: 'ok', severity: 'low', description: 'Current drawdown from recent peak' },
          { id: 'rl_008', name: 'Max Leverage', category: 'leverage', metric: 'max_leverage', current_value: 1.35, limit_value: 2.0, unit: 'x', status: 'ok', severity: 'low', description: 'Maximum portfolio leverage ratio' },
          { id: 'rl_009', name: 'Net Exposure', category: 'leverage', metric: 'net_exposure', current_value: 95.2, limit_value: 100.0, unit: '%', status: 'ok', severity: 'low', description: 'Net long exposure as percentage of equity' },
          { id: 'rl_010', name: 'Gross Exposure', category: 'leverage', metric: 'gross_exposure', current_value: 135.0, limit_value: 150.0, unit: '%', status: 'ok', severity: 'low', description: 'Gross exposure (long + short) as percentage of equity' },
          { id: 'rl_011', name: 'Max Daily Loss', category: 'loss', metric: 'max_daily_loss', current_value: 1.2, limit_value: 2.0, unit: '%', status: 'ok', severity: 'low', description: 'Maximum allowed daily portfolio loss' },
          { id: 'rl_012', name: 'Max Position Loss', category: 'loss', metric: 'max_position_loss', current_value: 0.8, limit_value: 1.5, unit: '%', status: 'ok', severity: 'low', description: 'Maximum allowed single position loss per day' },
          { id: 'rl_013', name: 'Correlation Limit', category: 'correlation', metric: 'max_correlation', current_value: 0.72, limit_value: 0.8, unit: '', status: 'ok', severity: 'low', description: 'Maximum pairwise correlation between positions' },
          { id: 'rl_014', name: 'Liquidity Buffer', category: 'liquidity', metric: 'min_cash_pct', current_value: 4.8, limit_value: 5.0, unit: '%', status: 'warning', severity: 'medium', description: 'Minimum cash as percentage of portfolio' },
          { id: 'rl_015', name: 'Turnover Limit', category: 'turnover', metric: 'max_monthly_turnover', current_value: 85, limit_value: 100, unit: '%', status: 'ok', severity: 'low', description: 'Maximum monthly portfolio turnover' },
        ] as RiskLimitItem[],
      } as RiskLimits;
    },
    enabled: enabled && !!accountId,
    staleTime: 30000,
  });
}

export function useUpdateRiskLimits(accountId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: RiskLimitsUpdateRequest) => {
      // Mock update - in real implementation, would call backend
      return data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.risk.limits(accountId) });
    },
  });
}

// Risk Metrics - mock implementation
export function useRiskMetrics(accountId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.risk.metrics(accountId),
    queryFn: async () => {
      // Return mock risk metrics data matching full RiskMetrics structure
      return {
        portfolio_var_95: 2.34,
        portfolio_var_99: 3.67,
        portfolio_cvar_95: 3.12,
        portfolio_cvar_99: 4.89,
        current_drawdown: 3.2,
        max_drawdown: 8.9,
        max_drawdown_duration: 45,
        sharpe_ratio: 1.45,
        sortino_ratio: 1.89,
        calmar_ratio: 2.1,
        beta: 0.89,
        alpha: 0.098,
        tracking_error: 4.2,
        information_ratio: 0.87,
        portfolio_volatility: 15.3,
        downside_volatility: 9.8,
        skewness: -0.23,
        kurtosis: 3.45,
        var_breach_count: 2,
        var_breach_count_99: 0,
        max_position_concentration: 12.1,
        sector_concentration: 42.3,
        correlation_risk: 0.72,
        leverage_ratio: 1.35,
        net_exposure: 95.2,
        gross_exposure: 135.0,
        liquidity_ratio: 4.8,
        turnover_30d: 85,
        risk_score: 72,
      } as RiskMetrics;
    },
    enabled: enabled && !!accountId,
    refetchInterval: 10000,
  });
}

// Risk Violations - mock implementation
export function useRiskViolations(accountId: string, params?: { acknowledged?: boolean; limit?: number }, enabled = true) {
  return useQuery({
    queryKey: queryKeys.risk.violations(accountId, params),
    queryFn: async () => {
      // Return mock risk violations data matching new RiskViolation structure
      return [
        { id: 'rv_001', limit_id: 'rl_002', limit_name: 'Max Sector Exposure', severity: 'high', current_value: 42.3, limit_value: 30.0, unit: '%', breach_pct: 41.0, detected_at: '2024-12-28T09:30:00Z', acknowledged: false, acknowledged_by: null, resolved: false, resolved_at: null },
        { id: 'rv_002', limit_id: 'rl_003', limit_name: 'Max Single Stock', severity: 'high', current_value: 12.1, limit_value: 10.0, unit: '%', breach_pct: 21.0, detected_at: '2024-12-28T09:30:00Z', acknowledged: false, acknowledged_by: null, resolved: false, resolved_at: null },
        { id: 'rv_003', limit_id: 'rl_004', limit_name: 'Portfolio VaR (95%)', severity: 'medium', current_value: 2.34, limit_value: 3.0, unit: '%', breach_pct: -22.0, detected_at: '2024-12-27T16:45:00Z', acknowledged: true, acknowledged_by: 'risk_manager', resolved: true, resolved_at: '2024-12-27T17:15:00Z' },
        { id: 'rv_004', limit_id: 'rl_014', limit_name: 'Liquidity Buffer', severity: 'medium', current_value: 4.8, limit_value: 5.0, unit: '%', breach_pct: -4.0, detected_at: '2024-12-28T09:30:00Z', acknowledged: false, acknowledged_by: null, resolved: false, resolved_at: null },
      ] as RiskViolation[];
    },
    enabled: enabled && !!accountId,
    refetchInterval: 10000,
  });
}

// ============================================
// Market Data Hooks
// ============================================

export function useMarketQuote(symbol: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.market.quote(symbol),
    queryFn: () => api.market.getQuote(symbol),
    enabled: enabled && !!symbol,
    refetchInterval: 15000, // Refresh quotes every 15 seconds (was 5s)
    staleTime: 5000, // Data fresh for 5 seconds, prevents immediate stale on refetch
    refetchOnWindowFocus: false, // Don't refetch on tab switch
    placeholderData: (previousData) => previousData, // Keep previous data visible during refetch
    select: (response) => response.data,
  });
}

export function useSetMarketQuote() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ symbol, quote }: { symbol: string; quote: PriceQuote }) =>
      api.market.setQuote(symbol, quote),
    onSuccess: (_, { symbol }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.market.quote(symbol) });
    },
  });
}

// Timeframe-aware polling intervals (milliseconds)
// Based on Yahoo Finance candle completion intervals
const TIMEFRAME_POLL_INTERVALS: Record<string, number> = {
  '1m': 15 * 1000,    // 15 seconds
  '5m': 30 * 1000,    // 30 seconds
  '15m': 60 * 1000,   // 60 seconds
  '1h': 2 * 60 * 1000,    // 2 minutes
  '4h': 5 * 60 * 1000,    // 5 minutes
  '1D': 15 * 60 * 1000,   // 15 minutes
  '1W': 60 * 60 * 1000,   // 1 hour
  '1M': 60 * 60 * 1000,   // 1 hour
};

// Historical OHLCV data hook with timeframe-aware polling
export function useMarketHistory(symbol: string, timeframe: string = '1D', limit: number = 100, enabled = true) {
  const refetchInterval = TIMEFRAME_POLL_INTERVALS[timeframe] ?? 60 * 1000;

  return useQuery({
    queryKey: [...queryKeys.market.quote(symbol), 'history', timeframe, limit],
    queryFn: () => api.market.getHistory(symbol, timeframe, limit),
    enabled: enabled && !!symbol,
    staleTime: 5 * 60 * 1000, // Historical data fresh for 5 minutes
    gcTime: 10 * 60 * 1000, // Keep in cache for 10 minutes
    refetchInterval, // Timeframe-aware polling
    refetchOnWindowFocus: false, // Don't refetch on tab switch
    placeholderData: (previousData) => previousData, // Keep previous data visible during refetch
    select: (response) => response.data,
  });
}

// Batch quotes for multiple symbols (for market overview table)
export function useMarketQuotes(symbols: string[], enabled = true) {
  return useQuery({
    queryKey: queryKeys.market.batch(symbols),
    queryFn: () => api.market.getQuotes(symbols),
    enabled: enabled && symbols.length > 0,
    staleTime: 15000, // Fresh for 15 seconds (was 5s)
    refetchInterval: 30000, // Refetch every 30 seconds (was 10s)
    refetchOnWindowFocus: false, // Don't refetch on tab switch
    placeholderData: (previousData) => previousData, // Keep previous data during refetch
    select: (response) => response.data,
  });
}

// ============================================
// Recovery & Reconciliation Hooks
// ============================================

export function useRecover(accountId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => api.recovery.recover(accountId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.recovery.detail(accountId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.accounts.detail(accountId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.positions.all(accountId, true) });
      queryClient.invalidateQueries({ queryKey: queryKeys.pnl.detail(accountId) });
    },
  });
}

export function useReconcile(accountId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => api.recovery.reconcile(accountId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.reconcile.detail(accountId) });
    },
  });
}

// ============================================
// Fills Hooks
// ============================================

export function useFills(accountId: string, limit = 1000, enabled = true) {
  return useQuery({
    queryKey: queryKeys.fills.list(accountId, limit),
    queryFn: () => api.fills.list(accountId, limit),
    enabled: enabled && !!accountId,
    refetchInterval: 10000, // Refresh fills every 10 seconds
    select: (response) => response.data,
  });
}

// ============================================
// Combined Hooks for Pages
// ============================================

// Hook for Portfolio page - gets all portfolio data
export function usePortfolioData(accountId: string, enabled = true) {
  const account = useAccount(accountId, enabled);
  const positions = usePositions(accountId, true, enabled);
  const pnl = usePnL(accountId, enabled);
  const orders = useOrders(accountId, { status: OrderStatus.PENDING }, enabled);

  return {
    account: account.data,
    positions: positions.data ?? [],
    pnl: pnl.data,
    orders: orders.data ?? [],
    isLoading: account.isLoading || positions.isLoading || pnl.isLoading || orders.isLoading,
    isError: account.isError || positions.isError || pnl.isError || orders.isError,
    error: account.error || positions.error || pnl.error || orders.error,
    refetch: () => {
      account.refetch();
      positions.refetch();
      pnl.refetch();
      orders.refetch();
    },
  };
}

// Hook for Paper Trading page - gets all paper trading data
export function usePaperTradingData(accountId: string, enabled = true) {
  const account = useAccount(accountId, enabled);
  const positions = usePositions(accountId, true, enabled);
  const pnl = usePnL(accountId, enabled);
  const orders = useOrders(accountId, { limit: 50 }, enabled);
  const fills = useFills(accountId, 100, enabled);
  const riskEvents = useRiskEvents(accountId, { limit: 20 }, enabled);

  return {
    account: account.data,
    positions: positions.data ?? [],
    pnl: pnl.data,
    orders: orders.data ?? [],
    fills: fills.data ?? [],
    riskEvents: riskEvents.data ?? [],
    isLoading: account.isLoading || positions.isLoading || pnl.isLoading || orders.isLoading,
    isError: account.isError || positions.isError || pnl.isError || orders.isError,
    error: account.error || positions.error || pnl.error || orders.error,
    refetch: () => {
      account.refetch();
      positions.refetch();
      pnl.refetch();
      orders.refetch();
      fills.refetch();
      riskEvents.refetch();
    },
  };
}

// Hook for Risk Management page
export function useRiskManagementData(accountId: string, enabled = true) {
  const account = useAccount(accountId, enabled);
  const positions = usePositions(accountId, true, enabled);
  const pnl = usePnL(accountId, enabled);
  const riskEvents = useRiskEvents(accountId, { limit: 100 }, enabled);

  return {
    account: account.data,
    positions: positions.data ?? [],
    pnl: pnl.data,
    riskEvents: riskEvents.data ?? [],
    isLoading: account.isLoading || positions.isLoading || pnl.isLoading || riskEvents.isLoading,
    isError: account.isError || positions.isError || pnl.isError || riskEvents.isError,
    error: account.error || positions.error || pnl.error || riskEvents.error,
    refetch: () => {
      account.refetch();
      positions.refetch();
      pnl.refetch();
      riskEvents.refetch();
    },
  };
}

// ============================================
// Strategy Hooks
// ============================================

export function useStrategies(enabled = true) {
  return useQuery({
    queryKey: queryKeys.strategies.list(),
    queryFn: () => api.strategies.list(),
    enabled,
    select: (response) => response.data,
  });
}

export function useStrategy(id: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.strategies.detail(id),
    queryFn: () => api.strategies.get(id),
    enabled: enabled && !!id,
  });
}

export function useCreateStrategy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: StrategyCreateRequest) => api.strategies.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies.all() });
    },
  });
}

export function useUpdateStrategy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: StrategyUpdateRequest }) =>
      api.strategies.update(id, data),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies.all() });
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies.detail(id) });
    },
  });
}

export function useDeleteStrategy() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) => api.strategies.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.strategies.all() });
    },
  });
}

// ============================================
// Backtest Hooks
// ============================================

export function useBacktestRuns(enabled = true) {
  return useQuery({
    queryKey: queryKeys.backtest.runs(),
    queryFn: () => api.backtest.list(),
    enabled,
  });
}

export function useBacktestResults(runId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.backtest.results(runId),
    queryFn: () => api.backtest.getResults(runId),
    enabled: enabled && !!runId,
  });
}

export function useCreateBacktest() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: BacktestRunRequest) => api.backtest.run(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.backtest.all() });
    },
  });
}

// Hook for Strategies page
export function useStrategiesPageData(enabled = true) {
  const strategies = useStrategies(enabled);

  return {
    strategies,
    isLoading: strategies.isLoading,
    isError: strategies.isError,
    error: strategies.error,
    refetch: () => strategies.refetch(),
  };
}

// Hook for Backtesting page
export function useBacktestingPageData(enabled = true) {
  const runs = useBacktestRuns(enabled);

  return {
    runs,
    isLoading: runs.isLoading,
    isError: runs.isError,
    error: runs.error,
    refetch: () => runs.refetch(),
  };
}