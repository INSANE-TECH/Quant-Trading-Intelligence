/** React Query Configuration & Provider */

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';

// Create a single QueryClient instance
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Stale time: 5 seconds for real-time trading data
      staleTime: 5000,
      // Cache time: 5 minutes
      gcTime: 5 * 60 * 1000,
      // Retry failed requests up to 3 times
      retry: 3,
      // Retry delay with exponential backoff
      retryDelay: (attemptIndex) => Math.min(1000 * 2 ** attemptIndex, 30000),
      // Don't refetch on window focus for trading data (we control refresh)
      refetchOnWindowFocus: false,
      // Refetch on reconnect
      refetchOnReconnect: 'always',
      // Throw errors for error boundaries
      throwOnError: false,
    },
    mutations: {
      // Retry mutations once
      retry: 1,
      // Don't throw on error, handle in UI
      throwOnError: false,
    },
  },
});

// Query Keys Factory
export const queryKeys = {
  // Health
  health: () => ['health'] as const,

  // Accounts
  accounts: {
    all: (activeOnly: boolean) => ['accounts', { activeOnly }] as const,
    list: (activeOnly: boolean) => [...queryKeys.accounts.all(activeOnly), 'list'] as const,
    detail: (accountId: string) => ['accounts', accountId] as const,
  },

  // Orders
  orders: {
    all: (accountId: string, params?: Record<string, any>) =>
      ['orders', accountId, params] as const,
    list: (accountId: string, params?: Record<string, any>) =>
      [...queryKeys.orders.all(accountId, params), 'list'] as const,
    detail: (accountId: string, orderId: string) =>
      ['orders', accountId, orderId] as const,
  },

  // Positions
  positions: {
    all: (accountId: string, openOnly: boolean) =>
      ['positions', accountId, { openOnly }] as const,
    list: (accountId: string, openOnly: boolean) =>
      [...queryKeys.positions.all(accountId, openOnly), 'list'] as const,
    detail: (accountId: string, symbol: string) =>
      ['positions', accountId, symbol] as const,
  },

  // P&L
  pnl: {
    detail: (accountId: string) => ['pnl', accountId] as const,
  },

  // Risk
  risk: {
    events: (accountId: string, params?: Record<string, any>) =>
      ['risk', 'events', accountId, params] as const,
    limits: (accountId: string) => ['risk', 'limits', accountId] as const,
    metrics: (accountId: string) => ['risk', 'metrics', accountId] as const,
    violations: (accountId: string, params?: Record<string, any>) =>
      ['risk', 'violations', accountId, params] as const,
  },

  // Market Data
  market: {
    quote: (symbol: string) => ['market', 'quote', symbol] as const,
    all: ['market'] as const,
    batch: (symbols: string[]) => ['market', 'quotes', symbols.sort().join(',')] as const,
  },

  // Fills
  fills: {
    list: (accountId: string, limit: number) =>
      ['fills', accountId, limit] as const,
  },

  // Recovery
  recovery: {
    detail: (accountId: string) => ['recovery', accountId] as const,
  },

  // Reconciliation
  reconcile: {
    detail: (accountId: string) => ['reconcile', accountId] as const,
  },

  // Strategies
  strategies: {
    all: () => ['strategies'] as const,
    list: () => [...queryKeys.strategies.all(), 'list'] as const,
    detail: (id: string) => ['strategies', id] as const,
  },

  // Backtesting
  backtest: {
    all: () => ['backtest'] as const,
    runs: () => [...queryKeys.backtest.all(), 'runs'] as const,
    results: (runId: string) => ['backtest', 'results', runId] as const,
  },
} as const;

// QueryClientProvider Component
interface QueryProviderProps {
  children: ReactNode;
  client?: QueryClient;
}

export function QueryProvider({ children, client = queryClient }: QueryProviderProps) {
  return (
    <QueryClientProvider client={client}>
      {children}
    </QueryClientProvider>
  );
}

// Helper: Invalidate queries by prefix
export function invalidateQueriesByPrefix(keyPrefix: readonly unknown[]) {
  return queryClient.invalidateQueries({ queryKey: keyPrefix });
}

// Helper: Prefetch query
export function prefetchQueryByKey<T>(key: readonly unknown[], fetcher: () => Promise<T>) {
  return queryClient.prefetchQuery({ queryKey: key, queryFn: fetcher });
}

// Helper: Set query data directly (for optimistic updates)
export function setQueryDataByKey<T>(key: readonly unknown[], data: T) {
  queryClient.setQueryData(key, data);
}

// Helper: Get query data
export function getQueryDataByKey<T>(key: readonly unknown[]): T | undefined {
  return queryClient.getQueryData<T>(key);
}

// Helper: Remove query data
export function removeQueryDataByKey(key: readonly unknown[]) {
  queryClient.removeQueries({ queryKey: key });
}

// Mutation helpers for common patterns
export function createInvalidationInvalidator(...keys: readonly unknown[][]) {
  return async () => {
    await Promise.all(keys.map(key => queryClient.invalidateQueries({ queryKey: key })));
  };
}

// Export commonly used query client methods
export const {
  invalidateQueries,
  prefetchQuery,
  setQueryData,
  getQueryData,
  removeQueries,
  cancelQueries,
  fetchQuery,
} = queryClient;