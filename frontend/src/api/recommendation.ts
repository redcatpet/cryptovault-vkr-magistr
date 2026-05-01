import { api } from './client';
import type { ProfileType } from './riskProfile';

export interface ClusterAllocation {
  label: string;
  weight: number;
  market_value: number;
}

export interface ClusterDeviation {
  label: string;
  target: number;
  current: number;
  delta: number;
}

export interface ActionItem {
  cluster_label: string;
  action: 'buy' | 'sell';
  amount_currency: number;
  amount_pct: number;
  note: string;
}

export interface Recommendation {
  profile_type: ProfileType;
  portfolio_id: number;
  portfolio_value: number;
  target: ClusterAllocation[];
  current: ClusterAllocation[];
  deviations: ClusterDeviation[];
  actions: ActionItem[];
  unclassified_value: number;
  unclassified_coin_ids: string[];
}

export async function getRecommendation(portfolioId: number): Promise<Recommendation> {
  const { data } = await api.get<Recommendation>(
    `/portfolios/${portfolioId}/recommendation`,
  );
  return data;
}
