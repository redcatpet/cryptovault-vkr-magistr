import { api } from './client';
import type { WatchlistItem } from '@/types';

export async function listWatchlist(): Promise<WatchlistItem[]> {
  const { data } = await api.get<WatchlistItem[]>('/watchlist');
  return data;
}

export async function addToWatchlist(payload: { coin_id: string; symbol: string; name: string }): Promise<WatchlistItem> {
  const { data } = await api.post<WatchlistItem>('/watchlist', payload);
  return data;
}

export async function removeFromWatchlist(id: number): Promise<void> {
  await api.delete(`/watchlist/${id}`);
}
