import { api } from './client';
import type {
  Portfolio,
  PortfolioAnalytics,
  PortfolioSummary,
  Transaction,
  TransactionType,
} from '@/types';

export async function listPortfolios(): Promise<Portfolio[]> {
  const { data } = await api.get<Portfolio[]>('/portfolios');
  return data;
}

export async function createPortfolio(payload: { name: string; description?: string }): Promise<Portfolio> {
  const { data } = await api.post<Portfolio>('/portfolios', payload);
  return data;
}

export async function updatePortfolio(id: number, payload: { name?: string; description?: string }): Promise<Portfolio> {
  const { data } = await api.patch<Portfolio>(`/portfolios/${id}`, payload);
  return data;
}

export async function deletePortfolio(id: number): Promise<void> {
  await api.delete(`/portfolios/${id}`);
}

export async function getSummary(id: number): Promise<PortfolioSummary> {
  const { data } = await api.get<PortfolioSummary>(`/portfolios/${id}/summary`);
  return data;
}

export async function listTransactions(portfolioId: number): Promise<Transaction[]> {
  const { data } = await api.get<Transaction[]>(`/portfolios/${portfolioId}/transactions`);
  return data;
}

export interface CreateTxPayload {
  coin_id: string;
  symbol: string;
  name: string;
  tx_type: TransactionType;
  quantity: number;
  price: number;
  fee?: number;
  notes?: string;
  executed_at: string;
}

export async function createTransaction(portfolioId: number, payload: CreateTxPayload): Promise<Transaction> {
  const { data } = await api.post<Transaction>(`/portfolios/${portfolioId}/transactions`, payload);
  return data;
}

export async function deleteTransaction(portfolioId: number, txId: number): Promise<void> {
  await api.delete(`/portfolios/${portfolioId}/transactions/${txId}`);
}

export async function getAnalytics(portfolioId: number, windowDays: number = 30): Promise<PortfolioAnalytics> {
  const { data } = await api.get<PortfolioAnalytics>(`/analytics/portfolios/${portfolioId}`, {
    params: { window_days: windowDays },
  });
  return data;
}
