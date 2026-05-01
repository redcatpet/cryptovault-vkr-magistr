import { api } from './client';
import type { Alert, AlertCondition, AlertStatus } from '@/types';

export async function listAlerts(): Promise<Alert[]> {
  const { data } = await api.get<Alert[]>('/alerts');
  return data;
}

export async function createAlert(payload: {
  coin_id: string;
  symbol: string;
  name: string;
  condition: AlertCondition;
  threshold_price: number;
  threshold_currency?: string;
}): Promise<Alert> {
  const { data } = await api.post<Alert>('/alerts', payload);
  return data;
}

export async function updateAlert(id: number, payload: {
  threshold_price?: number;
  condition?: AlertCondition;
  status?: AlertStatus;
}): Promise<Alert> {
  const { data } = await api.patch<Alert>(`/alerts/${id}`, payload);
  return data;
}

export async function deleteAlert(id: number): Promise<void> {
  await api.delete(`/alerts/${id}`);
}

export async function pendingAlerts(): Promise<Alert[]> {
  const { data } = await api.get<Alert[]>('/alerts/pending');
  return data;
}

export async function acknowledgeAlert(id: number): Promise<Alert> {
  const { data } = await api.post<Alert>(`/alerts/${id}/acknowledge`);
  return data;
}
