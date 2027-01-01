/** Centralized API Client */

import axios, { type AxiosInstance, type AxiosError, type InternalAxiosRequestConfig } from 'axios';
import type {
  AccountCreateRequest,
  AccountResponse,
  OrderCreateRequest,
  OrderResponse,
  OrderListParams,
  PositionResponse,
  PnLResponse,
  StepResponse,
  RiskCheckRequest,
  RiskCheckResponse,
  PriceQuote,
  HistoricalDataResponse,
  BatchQuoteResponse,
  RecoverResponse,
  ReconcileResponse,
  RiskEventResponse,
  FillResponse,
  Strategy,
  StrategyCreateRequest,
  StrategyUpdateRequest,
  BacktestRunRequest,
  BacktestRunResponse,
  BacktestResultsResponse,
} from '../types/api';

// API Configuration
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const API_TIMEOUT = 30000;

// Create axios instance
const createApiClient = (): AxiosInstance => {
  const client = axios.create({
    baseURL: API_BASE_URL,
    timeout: API_TIMEOUT,
    headers: {
      'Content-Type': 'application/json',
    },
  });

  // Request interceptor - add request ID for tracing
  client.interceptors.request.use(
    (config: InternalAxiosRequestConfig) => {
      config.headers['X-Request-ID'] = crypto.randomUUID();
      return config;
    },
    (error) => Promise.reject(error)
  );

  // Response interceptor - handle errors consistently
  client.interceptors.response.use(
    (response) => response,
    (error: AxiosError) => {
      if (error.response) {
        // Server responded with error status
        const status = error.response.status;
        const data = error.response.data as { detail?: string; error?: string } | undefined;

        let message = data?.detail || data?.error || `HTTP ${status}`;

        // Enhance error messages for common cases
        switch (status) {
          case 400:
            message = `Bad Request: ${message}`;
            break;
          case 403:
            message = `Trading Halted: ${message}`;
            break;
          case 404:
            message = `Not Found: ${message}`;
            break;
          case 422:
            message = `Validation Error: ${message}`;
            break;
          case 500:
            message = `Server Error: ${message}`;
            break;
          case 503:
            message = `Service Unavailable: ${message}`;
            break;
        }

        const enhancedError = new Error(message) as Error & {
          status: number;
          data?: any;
          isApiError: boolean
        };
        enhancedError.status = status;
        enhancedError.data = data;
        enhancedError.isApiError = true;

        return Promise.reject(enhancedError);
      } else if (error.request) {
        // Network error
        const networkError = new Error(
          'Network error: Unable to connect to backend. Please check if the server is running.'
        ) as Error & { isNetworkError: boolean };
        networkError.isNetworkError = true;
        return Promise.reject(networkError);
      } else {
        // Other error
        return Promise.reject(error);
      }
    }
  );

  return client;
};

// Singleton instance
export const apiClient = createApiClient();

// Type-safe API methods
export const api = {
  // Health
  health: {
    check: () => apiClient.get<{ status: string; service: string }>('/health'),
  },

  // Accounts
  accounts: {
    create: (data: AccountCreateRequest) =>
      apiClient.post<AccountResponse>('/paper/account', data),

    get: (accountId: string) =>
      apiClient.get<AccountResponse>(`/paper/account/${accountId}`),

    list: (activeOnly = true) =>
      apiClient.get<AccountResponse[]>('/paper/account', { params: { active_only: activeOnly } }),
  },

  // Orders
  orders: {
    create: (accountId: string, data: OrderCreateRequest) =>
      apiClient.post<OrderResponse>(`/paper/account/${accountId}/orders`, data),

    list: (accountId: string, params?: OrderListParams) =>
      apiClient.get<OrderResponse[]>(`/paper/account/${accountId}/orders`, { params }),

    get: (accountId: string, orderId: string) =>
      apiClient.get<OrderResponse>(`/paper/account/${accountId}/orders/${orderId}`),

    cancel: (accountId: string, orderId: string) =>
      apiClient.post<OrderResponse>(`/paper/account/${accountId}/orders/${orderId}/cancel`),
  },

  // Positions
  positions: {
    list: (accountId: string, openOnly = true) =>
      apiClient.get<PositionResponse[]>(`/paper/account/${accountId}/positions`, {
        params: { open_only: openOnly }
      }),

    get: (accountId: string, symbol: string) =>
      apiClient.get<PositionResponse>(`/paper/account/${accountId}/positions/${symbol}`),
  },

  // P&L
  pnl: {
    get: (accountId: string) =>
      apiClient.get<PnLResponse>(`/paper/account/${accountId}/pnl`),
  },

  // Execution Step
  execution: {
    step: (accountId: string) =>
      apiClient.post<StepResponse>(`/paper/account/${accountId}/step`),
  },

  // Risk Check
  risk: {
    check: (accountId: string, data: RiskCheckRequest) =>
      apiClient.post<RiskCheckResponse>(`/paper/account/${accountId}/risk/check`, data),

    events: (accountId: string, params?: { severity?: string; event_type?: string; limit?: number }) =>
      apiClient.get<RiskEventResponse[]>(`/paper/account/${accountId}/risk/events`, { params }),
  },

  // Market Data
  market: {
    setQuote: (symbol: string, quote: { bid: string; ask: string; last: string; bid_size?: string; ask_size?: string; source?: string }) =>
      apiClient.post<{ status: string; symbol: string }>('/paper/market/quote', { symbol, ...quote }),

    getQuote: (symbol: string) =>
      apiClient.get<PriceQuote>(`/paper/market/quote/${symbol}`),

    // Historical OHLCV data
    getHistory: (symbol: string, timeframe: string, limit?: number) =>
      apiClient.get<HistoricalDataResponse>(`/api/v1/market/historical/${symbol}`, {
        params: { timeframe, limit },
      }),

    // Batch quotes for multiple symbols
    getQuotes: (symbols: string[]) =>
      apiClient.post<BatchQuoteResponse>('/api/v1/market/quotes/batch', { symbols }),
  },

  // Recovery & Reconciliation
  recovery: {
    recover: (accountId: string) =>
      apiClient.post<RecoverResponse>(`/paper/account/${accountId}/recover`),

    reconcile: (accountId: string) =>
      apiClient.get<ReconcileResponse>(`/paper/account/${accountId}/reconcile`),
  },

  // Fills
  fills: {
    list: (accountId: string, limit = 1000) =>
      apiClient.get<FillResponse[]>(`/paper/account/${accountId}/fills`, { params: { limit } }),
  },

  // Strategies
  strategies: {
    list: () =>
      apiClient.get<Strategy[]>('/strategies'),

    get: (id: string) =>
      apiClient.get<Strategy>(`/strategies/${id}`),

    create: (data: StrategyCreateRequest) =>
      apiClient.post<Strategy>('/strategies', data),

    update: (id: string, data: StrategyUpdateRequest) =>
      apiClient.put<Strategy>(`/strategies/${id}`, data),

    delete: (id: string) =>
      apiClient.delete<void>(`/strategies/${id}`),
  },

  // Backtesting
  backtest: {
    run: (data: BacktestRunRequest) =>
      apiClient.post<BacktestRunResponse>('/backtest/run', data),

    getResults: (runId: string) =>
      apiClient.get<BacktestResultsResponse>(`/backtest/results/${runId}`),

    list: () =>
      apiClient.get<BacktestRunResponse[]>('/backtest/runs'),
  },
};

// Utility: Format decimal for display
export const formatDecimal = (value: string | number, decimals = 2): string => {
  const num = typeof value === 'string' ? parseFloat(value) : value;
  if (isNaN(num)) return '0.00';
  return num.toFixed(decimals);
};

export const formatCurrency = (value: string | number, currency = 'USD', decimals = 2): string => {
  const num = typeof value === 'string' ? parseFloat(value) : value;
  if (isNaN(num)) return `$0.00`;
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(num);
};

export const formatPercentage = (value: string | number, decimals = 2): string => {
  const num = typeof value === 'string' ? parseFloat(value) : value;
  if (isNaN(num)) return '0.00%';
  return `${(num * 100).toFixed(decimals)}%`;
};

export const formatNumber = (value: string | number, decimals = 0): string => {
  const num = typeof value === 'string' ? parseFloat(value) : value;
  if (isNaN(num)) return '0';
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(num);
};

export const parseDecimal = (value: string | number): string => {
  const num = typeof value === 'string' ? parseFloat(value) : value;
  return isNaN(num) ? '0' : num.toString();
};

// Connection status checker
let connectionStatus: 'connected' | 'disconnected' | 'checking' = 'checking';
let connectionListeners: Set<(status: 'connected' | 'disconnected' | 'checking') => void> = new Set();

// Import Zustand store dynamically to avoid circular dependency
let setConnectionStatusStore: ((status: 'connected' | 'disconnected' | 'checking') => void) | null = null;

export const connection = {
  getStatus: () => connectionStatus,

  subscribe: (listener: (status: 'connected' | 'disconnected' | 'checking') => void) => {
    connectionListeners.add(listener);
    listener(connectionStatus);
    return () => connectionListeners.delete(listener);
  },

  // Initialize the Zustand store setter (called once during app startup)
  initStore: (setter: (status: 'connected' | 'disconnected' | 'checking') => void) => {
    setConnectionStatusStore = setter;
  },

  check: async () => {
    connectionStatus = 'checking';
    connectionListeners.forEach(l => l(connectionStatus));
    setConnectionStatusStore?.('checking');

    try {
      await api.health.check();
      connectionStatus = 'connected';
    } catch {
      connectionStatus = 'disconnected';
    }

    connectionListeners.forEach(l => l(connectionStatus));
    setConnectionStatusStore?.(connectionStatus);
    return connectionStatus;
  },
};

// Initialize connection check
connection.check();

// Periodic health check (every 30 seconds)
setInterval(() => connection.check(), 30000);

export default api;