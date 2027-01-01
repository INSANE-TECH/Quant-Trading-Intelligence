/** API Types - Mirrors backend Pydantic models */

// Enums (const objects to satisfy erasableSyntaxOnly + verbatimModuleSyntax)
export const OrderSide = {
  BUY: 'BUY',
  SELL: 'SELL',
} as const;
export type OrderSide = (typeof OrderSide)[keyof typeof OrderSide];

export const OrderType = {
  MARKET: 'MARKET',
  LIMIT: 'LIMIT',
  STOP: 'STOP',
  STOP_LIMIT: 'STOP_LIMIT',
} as const;
export type OrderType = (typeof OrderType)[keyof typeof OrderType];

export const TimeInForce = {
  DAY: 'DAY',
  GTC: 'GTC',
  IOC: 'IOC',
  FOK: 'FOK',
} as const;
export type TimeInForce = (typeof TimeInForce)[keyof typeof TimeInForce];

export const OrderStatus = {
  PENDING: 'PENDING',
  SUBMITTED: 'SUBMITTED',
  PARTIAL: 'PARTIAL',
  FILLED: 'FILLED',
  CANCELLED: 'CANCELLED',
  REJECTED: 'REJECTED',
  EXPIRED: 'EXPIRED',
} as const;
export type OrderStatus = (typeof OrderStatus)[keyof typeof OrderStatus];

export const PaperTradingRiskAction = {
  APPROVE: 'APPROVE',
  REDUCE: 'REDUCE',
  REJECT: 'REJECT',
  HALT: 'HALT',
} as const;
export type PaperTradingRiskAction = (typeof PaperTradingRiskAction)[keyof typeof PaperTradingRiskAction];

// Base types
export interface DecimalString {
  value: string;
}

export interface TimestampString {
  value: string;
}

// Account
export interface AccountCreateRequest {
  name: string;
  initial_equity: string;
  currency?: string;
  leverage?: string;
  config?: PaperTradingConfig;
}

export interface AccountResponse {
  id: string;
  name: string;
  initial_equity: string;
  cash_balance: string;
  buying_power: string;
  margin_used: string;
  maintenance_margin: string;
  currency: string;
  leverage: string;
  effective_equity: string;
  unrealized_pnl: string;
  realized_pnl: string;
  created_at: string;
  updated_at: string;
  is_active: boolean;
}

export interface PaperTradingConfig {
  slippage?: SlippageConfig;
  commission?: CommissionConfig;
  margin?: MarginConfig;
  max_position_pct_of_equity?: number;
  max_risk_per_trade_pct?: number;
  max_stop_loss_pct?: number;
  max_gross_exposure_pct?: number;
  max_net_exposure_pct?: number;
  max_sector_exposure_pct?: number;
  max_single_position_pct?: number;
  max_concurrent_positions?: number;
  daily_loss_limit_pct?: number;
  weekly_loss_limit_pct?: number;
  monthly_loss_limit_pct?: number;
  max_drawdown_pct?: number;
  max_leverage?: number;
  loss_limit_period?: string;
  auto_reduce_on_drawdown?: boolean;
}

export interface SlippageConfig {
  base_slippage_bps?: number;
  volatility_scaling?: boolean;
  volume_impact?: boolean;
}

export interface CommissionConfig {
  per_share?: number;
  per_trade?: number;
  percentage?: number;
  minimum?: number;
}

export interface MarginConfig {
  initial_margin_pct?: number;
  maintenance_margin_pct?: number;
  leverage?: number;
}

// Orders
export interface OrderCreateRequest {
  symbol: string;
  side: OrderSide;
  order_type?: OrderType;
  time_in_force?: TimeInForce;
  quantity: string;
  limit_price?: string | null;
  stop_price?: string | null;
  client_order_id?: string;
  tags?: Record<string, any>;
}

export interface OrderResponse {
  id: string;
  account_id: string;
  client_order_id: string | null;
  symbol: string;
  side: OrderSide;
  order_type: OrderType;
  time_in_force: TimeInForce;
  quantity: string;
  filled_quantity: string;
  remaining_quantity: string;
  limit_price: string | null;
  stop_price: string | null;
  avg_fill_price: string | null;
  status: OrderStatus;
  submitted_at: string | null;
  updated_at: string;
  filled_at: string | null;
  cancelled_at: string | null;
  rejected_at: string | null;
  rejection_reason: string | null;
  commission?: string;
  created_at?: string;
}

export interface OrderListParams {
  status?: OrderStatus;
  symbol?: string;
  limit?: number;
  offset?: number;
}

// Positions
export interface PositionResponse {
  id: string;
  account_id: string;
  symbol: string;
  quantity: string;
  avg_entry_price: string;
  current_price: string;
  market_value: string;
  unrealized_pnl: string;
  realized_pnl: string;
  total_cost_basis: string;
  is_open: boolean;
  opened_at: string | null;
  updated_at: string;
  closed_at: string | null;
}

// P&L
export interface PnLResponse {
  account_id: string;
  total_equity: string;
  cash_balance: string;
  buying_power: string;
  margin_used: string;
  total_unrealized_pnl: string;
  total_realized_pnl: string;
  total_pnl: string;
  drawdown_pct: string;
  peak_equity: string;
  gross_exposure: string;
  net_exposure: string;
  long_exposure: string;
  short_exposure: string;
  num_positions: number;
  sector_exposure: Record<string, string>;
  currency_exposure: Record<string, string>;
  timestamp: string;
}

// Step Execution
export interface StepResponse {
  account_id: string;
  timestamp: string;
  orders_processed: number;
  fills_generated: number;
  positions_updated: number;
  total_unrealized_pnl: string;
  total_realized_pnl: string;
  risk_events: RiskEvent[];
}

export interface RiskEvent {
  type: string;
  order_id?: string;
  message: string;
  details?: Record<string, any>;
}

// Risk Check
export interface RiskCheckRequest {
  symbol: string;
  side: OrderSide;
  quantity: string;
  order_type?: OrderType;
  limit_price?: string | null;
  stop_price?: string | null;
}

export interface RiskCheckResponse {
  action: PaperTradingRiskAction;
  approved: boolean;
  adjusted_quantity: string | null;
  violations: Array<{
    type: string;
    severity: string;
    message: string;
    details?: Record<string, any>;
  }>;
  warnings: string[];
  message: string;
}

// Market Data
export interface PriceQuote {
  symbol: string;
  bid: string;
  ask: string;
  last: string;
  bid_size: string;
  ask_size: string;
  volume?: number;
  timestamp: string;
  source: string;
}

export interface HistoricalCandle {
  time: string; // ISO date string or timestamp
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface HistoricalDataResponse {
  symbol: string;
  timeframe: string;
  candles: HistoricalCandle[];
  count: number;
  source: string;
  fetched_at: string;
}

export interface BatchQuoteResponse {
  quotes: PriceQuote[];
  timestamp: string;
  source: string;
}

// Recovery & Reconciliation
export interface RecoverResponse {
  account_id: string;
  success: boolean;
  positions_restored: number;
  orders_restored: number;
  risk_state_restored: boolean;
  message: string;
}

export interface ReconcileResponse {
  account_id: string;
  total_fills_checked: number;
  discrepancies_found: number;
  discrepancies: Array<{
    type: string;
    fill_id: string;
    symbol: string;
    side: string;
    quantity: string;
    price: string;
    message: string;
    db_quantity?: string;
    portfolio_quantity?: string;
    db_price?: string;
    portfolio_price?: string;
  }>;
  status: 'RECONCILED' | 'DISCREPANCIES_FOUND';
}

// Risk Events
export interface RiskEventResponse {
  id: string;
  account_id: string;
  event_type: string;
  severity: string;
  message: string;
  details_json: string | null;
  created_at: string;
  acknowledged: boolean;
  acknowledged_at: string | null;
}

// Fills
export interface FillResponse {
  id: string;
  order_id: string;
  account_id: string;
  symbol: string;
  side: OrderSide;
  quantity: string;
  price: string;
  commission: string;
  slippage: string;
  trade_id: string | null;
  executed_at: string;
  liquidity: string | null;
  realized_pnl?: string;
}

// Generic API Response
export interface ApiError {
  detail: string;
  error?: string;
}

// Strategy Types
export interface Strategy {
  id: string;
  name: string;
  type: string;
  description: string;
  status: 'active' | 'paused' | 'stopped' | 'error';
  symbols: string[];
  timeframe: string;
  parameters: Record<string, any>;
  performance: {
    total_return: number;
    sharpe: number;
    max_drawdown: number;
    win_rate: number;
    total_trades: number;
  };
  risk: {
    max_position_pct: number;
    stop_loss_pct: number;
    max_daily_loss: number;
  };
  created_at: string;
  updated_at: string;
  last_run: string;
}

export interface StrategyCreateRequest {
  name: string;
  type: string;
  description: string;
  symbols: string[];
  timeframe: string;
  parameters: Record<string, any>;
  risk: {
    max_position_pct: number;
    stop_loss_pct: number;
    max_daily_loss: number;
  };
}

export interface StrategyUpdateRequest extends Partial<StrategyCreateRequest> {
  id: string;
}

export interface MLModel {
  id: string;
  name: string;
  type: string;
  description: string;
  accuracy: number;
  sharpe: number;
}

export interface PredictionPoint {
  date: string;
  predicted: string;
  lower: string;
  upper: string;
  confidence: string;
  direction: 'up' | 'down';
  magnitude: number;
}

export interface HistoricalPrediction {
  date: string;
  actual: string;
  predicted: string;
  directionActual: 'up' | 'down';
  directionPredicted: 'up' | 'down';
  correct: boolean;
}

export interface BacktestRunRequest {
  strategy_id: string;
  start_date: string;
  end_date: string;
  initial_equity: number;
  symbols: string[];
}

export interface BacktestRunResponse {
  run_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  progress: number;
  message?: string;
}

export interface BacktestResultsResponse {
  run_id: string;
  strategy_id: string;
  status: 'completed' | 'failed';
  total_return: number;
  annual_return: number;
  sharpe: number;
  sortino: number;
  max_drawdown: number;
  calmar: number;
  win_rate: number;
  profit_factor: number;
  total_trades: number;
  equity_curve: Array<{ date: string; equity: number }>;
  drawdown_curve: Array<{ date: string; drawdown: number }>;
  monthly_returns: Record<string, number>;
  trades: Array<{
    entry_date: string;
    exit_date: string;
    symbol: string;
    side: string;
    quantity: number;
    entry_price: number;
    exit_price: number;
    pnl: number;
    pnl_pct: number;
  }>;
  created_at: string;
  completed_at: string;
}

// Generic API Response
export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

// Risk Management Types - Extended to match RiskManagement page mock data structure
export interface RiskLimitItem {
  id: string;
  name: string;
  category: string;
  metric: string;
  current_value: number;
  limit_value: number;
  unit: string;
  status: 'ok' | 'warning' | 'breach';
  severity: 'low' | 'medium' | 'high';
  description: string;
}

export interface RiskLimits {
  limits: RiskLimitItem[];
}

export interface RiskLimitsUpdateRequest {
  limit_id: string;
  limit_value: number;
  enabled?: boolean;
}

export interface RiskMetrics {
  // Core risk metrics
  portfolio_var_95: number;
  portfolio_var_99: number;
  portfolio_cvar_95: number;
  portfolio_cvar_99: number;
  current_drawdown: number;
  max_drawdown: number;
  max_drawdown_duration: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  calmar_ratio: number;
  beta: number;
  alpha: number;
  tracking_error: number;
  information_ratio: number;
  portfolio_volatility: number;
  downside_volatility: number;
  skewness: number;
  kurtosis: number;
  var_breach_count: number;
  var_breach_count_99: number;
  max_position_concentration: number;
  sector_concentration: number;
  correlation_risk: number;
  leverage_ratio: number;
  net_exposure: number;
  gross_exposure: number;
  liquidity_ratio: number;
  turnover_30d: number;
  risk_score: number;
}

export interface RiskViolation {
  id: string;
  limit_id: string;
  limit_name: string;
  severity: 'low' | 'medium' | 'high';
  current_value: number;
  limit_value: number;
  unit: string;
  breach_pct: number;
  detected_at: string;
  acknowledged: boolean;
  acknowledged_by: string | null;
  resolved: boolean;
  resolved_at: string | null;
}
