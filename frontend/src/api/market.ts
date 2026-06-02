import { api } from './client';
import type {
  PriceHistory,
  SecurityDetail,
  SecuritySearchResult,
  SecuritySummary,
} from '@/types';

export async function listSecurities(
  params: { limit?: number } = {}
): Promise<SecuritySummary[]> {
  const { data } = await api.get<SecuritySummary[]>('/market/securities', { params });
  return data;
}

export async function searchSecurities(
  query: string
): Promise<SecuritySearchResult[]> {
  const { data } = await api.get<SecuritySearchResult[]>('/market/search', {
    params: { query },
  });
  return data;
}

export async function getSecurity(ticker: string): Promise<SecurityDetail> {
  const { data } = await api.get<SecurityDetail>(`/market/securities/${ticker}`);
  return data;
}

export async function getHistory(
  ticker: string,
  days: number = 180
): Promise<PriceHistory> {
  const { data } = await api.get<PriceHistory>(
    `/market/securities/${ticker}/history`,
    { params: { days } }
  );
  return data;
}
