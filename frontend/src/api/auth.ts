import { api } from './client';
import type { User } from '@/types';

// TokenPair is now internal: the access_token is stored in memory, the
// refresh_token is set as an HttpOnly cookie by the server (and NOT read
// by the SPA).
export interface TokenPair {
  kind?: 'tokens';
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export async function login(
  email: string,
  password: string,
): Promise<LoginResult> {
  const { data } = await api.post<LoginResult>('/auth/login', { email, password });
  return data;
}

export type LoginResult =
  | ({ kind: 'tokens' } & TokenPair)
  | { kind: '2fa_required'; challenge_id: string; expires_in: number };

export async function loginStep2(challenge_id: string, code: string): Promise<TokenPair> {
  const { data } = await api.post<TokenPair>('/auth/login/2fa', { challenge_id, code });
  return data;
}

export async function register(email: string, password: string, fullName?: string): Promise<User> {
  const { data } = await api.post<User>('/auth/register', {
    email,
    password,
    full_name: fullName || null,
  });
  return data;
}

export async function me(): Promise<User> {
  const { data } = await api.get<User>('/users/me');
  return data;
}

export async function updateMe(payload: { full_name?: string; display_currency?: string }): Promise<User> {
  const { data } = await api.patch<User>('/users/me', payload);
  return data;
}

export async function changePassword(current_password: string, new_password: string): Promise<void> {
  await api.post('/auth/change-password', { current_password, new_password });
}

export async function logout(): Promise<void> {
  try {
    await api.post('/auth/logout');
  } catch {
    // Even if the server call fails, we'll clear local state regardless.
  }
}

// ---- Email verification ----

export async function verifyEmail(token: string): Promise<User> {
  const { data } = await api.post<User>('/auth/verify-email', { token });
  return data;
}

export async function resendVerification(email: string): Promise<void> {
  await api.post('/auth/resend-verification', { email });
}

// ---- Password reset ----

export async function forgotPassword(email: string): Promise<void> {
  await api.post('/auth/forgot-password', { email });
}

export async function resetPassword(token: string, new_password: string): Promise<void> {
  await api.post('/auth/reset-password', { token, new_password });
}

// ---- 2FA ----

export interface TwoFactorStatus {
  enabled: boolean;
  has_pending_setup: boolean;
  recovery_codes_remaining: number;
}

export async function get2FAStatus(): Promise<TwoFactorStatus> {
  const { data } = await api.get<TwoFactorStatus>('/auth/2fa/status');
  return data;
}

export interface TwoFactorSetupInit {
  secret: string;
  provisioning_uri: string;
  qr_code: string;
}

export async function start2FASetup(): Promise<TwoFactorSetupInit> {
  const { data } = await api.post<TwoFactorSetupInit>('/auth/2fa/setup/init');
  return data;
}

export async function confirm2FASetup(code: string): Promise<{ recovery_codes: string[] }> {
  const { data } = await api.post<{ recovery_codes: string[] }>('/auth/2fa/setup/verify', {
    code,
  });
  return data;
}

export async function disable2FA(password: string, code: string): Promise<void> {
  await api.post('/auth/2fa/disable', { password, code });
}

export async function regenerateRecoveryCodes(
  password: string,
  code: string,
): Promise<{ recovery_codes: string[] }> {
  const { data } = await api.post<{ recovery_codes: string[] }>(
    '/auth/2fa/recovery-codes/regenerate',
    { password, code },
  );
  return data;
}

// ---- Dev outbox ----

export interface DevMailEntry {
  id: number;
  to: string;
  subject: string;
  body: string;
  link: string | null;
}

export async function devOutboxLast(to?: string): Promise<DevMailEntry | null> {
  const { data } = await api.get<DevMailEntry | null>('/dev/outbox/last', {
    params: to ? { to } : undefined,
  });
  return data;
}

export async function devOutboxList(): Promise<DevMailEntry[]> {
  const { data } = await api.get<DevMailEntry[]>('/dev/outbox');
  return data;
}
