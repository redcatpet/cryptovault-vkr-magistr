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

export interface CoinSummary {
  id: string;
  symbol: string;
  name: string;
  image: string | null;
  current_price: number | null;
  market_cap: number | null;
  market_cap_rank: number | null;
  price_change_percentage_24h: number | null;
  price_change_percentage_7d_in_currency: number | null;
  total_volume: number | null;
  circulating_supply: number | null;
}

export interface CoinDetail {
  id: string;
  symbol: string;
  name: string;
  description: string | null;
  image: string | null;
  current_price: number | null;
  market_cap: number | null;
  market_cap_rank: number | null;
  total_volume: number | null;
  high_24h: number | null;
  low_24h: number | null;
  price_change_24h: number | null;
  price_change_percentage_24h: number | null;
  price_change_percentage_7d: number | null;
  price_change_percentage_30d: number | null;
  circulating_supply: number | null;
  total_supply: number | null;
  max_supply: number | null;
  ath: number | null;
  atl: number | null;
  homepage: string | null;
}

export interface PriceHistoryPoint {
  timestamp: number;
  price: number;
}

export interface PriceHistory {
  coin_id: string;
  currency: string;
  days: number;
  points: PriceHistoryPoint[];
}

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
  coin_id: string;
  symbol: string;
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
  coin_id: string;
  symbol: string;
  name: string;
  quantity: number;
  avg_buy_price: number;
  total_cost: number;
  current_price: number | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  unrealized_pnl_percent: number | null;
  allocation_percent: number | null;
  image: string | null;
}

export interface PortfolioSummary {
  portfolio: Portfolio;
  total_cost: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_percent: number;
  holdings: Holding[];
}

export type AlertCondition = 'ABOVE' | 'BELOW';
export type AlertStatus = 'ACTIVE' | 'TRIGGERED' | 'DISMISSED' | 'DISABLED';

export interface Alert {
  id: number;
  user_id: number;
  coin_id: string;
  symbol: string;
  name: string;
  condition: AlertCondition;
  threshold_price: number;
  threshold_currency: string;
  status: AlertStatus;
  notified: boolean;
  triggered_at: string | null;
  triggered_price: number | null;
  created_at: string;
}

export interface WatchlistItem {
  id: number;
  user_id: number;
  coin_id: string;
  symbol: string;
  name: string;
  current_price: number | null;
  price_change_percentage_24h: number | null;
  image: string | null;
  created_at: string;
}

export interface AllocationSlice {
  coin_id: string;
  symbol: string;
  name: string;
  market_value: number;
  allocation_percent: number;
}

export interface AssetPerformance {
  coin_id: string;
  symbol: string;
  name: string;
  volatility: number | null;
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
