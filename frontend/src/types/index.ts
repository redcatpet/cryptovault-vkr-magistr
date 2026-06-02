export interface User {
  id: number;
  email: string;
  full_name: string | null;
  display_currency: string;
  is_active: boolean;
  is_superuser: boolean;
  email_verified: boolean;
  totp_enabled: boolean;
  created_at: string;
}

// ---------- Market (MOEX securities) -------------------------------------

export interface SecuritySummary {
  ticker: string;              // MOEX SECID, e.g. 'SBER'
  short_name: string | null;
  name?: string | null;
  latin_name?: string | null;
  isin: string | null;
  price: number | null;
  prev_price: number | null;
  lot_size: number | null;
  currency: string;            // always 'RUB' for TQBR
  value_today: number | null;
  volume_today: number | null;
  updated_at: string | null;
}

export interface SecurityDetail {
  ticker: string;
  short_name: string | null;
  latin_name: string | null;
  full_name: string | null;
  isin: string | null;
  lot_size: number | null;
  currency: string;
  price: number | null;
  prev_price: number | null;
  prev_date: string | null;
  open: number | null;
  low: number | null;
  high: number | null;
  value_today: number | null;
  volume_today: number | null;
  updated_at: string | null;
}

export interface SecuritySearchResult {
  ticker: string;
  short_name: string | null;
  name: string | null;
}

export interface PriceCandle {
  date: string;                // ISO date 'YYYY-MM-DD'
  open: number | null;
  low: number | null;
  high: number | null;
  close: number;
  volume: number | null;
}

export interface PriceHistory {
  ticker: string;
  currency: string;
  days: number;
  candles: PriceCandle[];
}

// ---------- Portfolio ----------------------------------------------------

export interface Portfolio {
  id: number;
  user_id: number;
  name: string;
  description: string | null;
  created_at: string;
}

export type TransactionType = 'BUY' | 'SELL' | 'TRANSFER_IN' | 'TRANSFER_OUT';

export interface Transaction {
  id: number;
  portfolio_id: number;
  ticker: string;
  name: string;
  tx_type: TransactionType;
  quantity: number;
  price: number;
  fee: number;
  notes: string | null;
  executed_at: string;
  created_at: string;
}

export interface Holding {
  id: number;
  portfolio_id: number;
  ticker: string;
  name: string;
  quantity: number;
  avg_buy_price: number;
  total_cost: number;
  current_price: number | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  unrealized_pnl_percent: number | null;
  allocation_percent: number | null;
}

export interface PortfolioSummary {
  portfolio: Portfolio;
  total_cost: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_percent: number;
  holdings: Holding[];
}

// ---------- Alerts -------------------------------------------------------

export type AlertCondition = 'ABOVE' | 'BELOW';
export type AlertStatus = 'ACTIVE' | 'TRIGGERED' | 'DISMISSED' | 'DISABLED';

export interface Alert {
  id: number;
  user_id: number;
  ticker: string;
  name: string;
  condition: AlertCondition;
  threshold_price: number;
  status: AlertStatus;
  notified: boolean;
  triggered_at: string | null;
  triggered_price: number | null;
  created_at: string;
}

// ---------- Watchlist ----------------------------------------------------

export interface WatchlistItem {
  id: number;
  user_id: number;
  ticker: string;
  name: string;
  current_price: number | null;
  price_change_percentage_24h: number | null;
  created_at: string;
}

// ---------- Analytics ----------------------------------------------------

export interface AllocationSlice {
  ticker: string;
  name: string;
  market_value: number;
  allocation_percent: number;
}

export interface AssetPerformance {
  ticker: string;
  name: string;
  volatility: number | null;       // annualised, %
  return_percent: number | null;
  sharpe: number | null;
  max_drawdown: number | null;
}

export interface CorrelationCell {
  a: string;
  b: string;
  value: number;
}

export interface PerformancePoint {
  timestamp: string;
  value: number;
}

export interface PortfolioAnalytics {
  portfolio_id: number;
  window_days: number;
  total_value: number;
  total_cost: number;
  unrealized_pnl: number;
  unrealized_pnl_percent: number;
  allocations: AllocationSlice[];
  per_asset: AssetPerformance[];
  correlation: CorrelationCell[];
  value_series: PerformancePoint[];
}

// ---------- Risk groups & recommendation --------------------------------

export type RiskGroup = 'low' | 'mid' | 'high';

export interface AssetRiskGroup {
  ticker: string;
  risk_group: RiskGroup;
  volatility_annualised: number;
  sample_size_days: number;
  updated_at_run: string;
}

export interface RiskGroupListResponse {
  items: AssetRiskGroup[];
  total: number;
  q33: number | null;
  q67: number | null;
  sigma_max: number | null;
}

export type RiskProfileType = 'CONSERVATIVE' | 'MODERATE' | 'AGGRESSIVE';

export interface HoldingTarget {
  ticker: string;
  name: string;
  quantity: number;
  volatility_annualised: number;
  risk_group: RiskGroup;
  f_coef: number;
  w_tilde: number;
  target_weight: number;
  current_weight: number;
  target_value: number;
  current_value: number;
  delta_weight: number;
}

export interface ActionItem {
  ticker: string;
  name: string;
  action: 'buy' | 'sell';
  shares: number;
  current_price: number;
  amount_currency: number;
  amount_pct: number;
  note: string;
}

export interface RecommendationResponse {
  profile_type: RiskProfileType;
  portfolio_id: number;
  portfolio_value: number;
  sigma_p_max: number;
  universe_q33: number;
  universe_q67: number;
  universe_sigma_max: number;
  holdings: HoldingTarget[];
  actions: ActionItem[];
  all_holdings_exceed_admissible: boolean;
  unclassified_value: number;
  unclassified_tickers: string[];
}
