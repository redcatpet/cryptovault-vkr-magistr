import { api } from './client';
import type { CoinDetail, CoinSummary, PriceHistory } from '@/types';

export async function listCoins(
  params: { vs_currency?: string; per_page?: number; page?: number } = {}
): Promise<CoinSummary[]> {
  const { data } = await api.get<CoinSummary[]>('/market/coins', { params });
  return data;
}

export async function searchCoins(query: string): Promise<Array<{ id: string; symbol: string; name: string; thumb?: string }>> {
  const { data } = await api.get('/market/search', { params: { query } });
  return data;
}

export async function getCoin(coinId: string, vs_currency: string = 'usd'): Promise<CoinDetail> {
  const { data } = await api.get<CoinDetail>(`/market/coins/${coinId}`, {
    params: { vs_currency },
  });
  return data;
}

export async function getHistory(
  coinId: string,
  days: number = 30,
  vs_currency: string = 'usd'
): Promise<PriceHistory> {
  const { data } = await api.get<PriceHistory>(`/market/coins/${coinId}/history`, {
    params: { days, vs_currency },
  });
  return data;
}
