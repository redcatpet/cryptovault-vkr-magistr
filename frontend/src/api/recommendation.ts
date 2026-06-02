import { api } from './client';
import type { RecommendationResponse, RiskGroupListResponse } from '@/types';

export type Recommendation = RecommendationResponse;
export type { HoldingTarget, ActionItem } from '@/types';

export async function getRecommendation(portfolioId: number): Promise<Recommendation> {
  const { data } = await api.get<Recommendation>(
    `/portfolios/${portfolioId}/recommendation`,
  );
  return data;
}

export async function listRiskGroups(): Promise<RiskGroupListResponse> {
  const { data } = await api.get<RiskGroupListResponse>('/risk-groups');
  return data;
}
