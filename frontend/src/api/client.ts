import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from 'axios';
import { useAuthStore } from '@/store/auth';

const BASE_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? '/api/v1';
const DEV = !!import.meta.env.DEV;

export const api: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: 20000,
  withCredentials: true, // send HttpOnly refresh_token cookie
});

// Callback for SPA-friendly redirects (set by App.tsx once router is ready).
type Nav = (path: string, opts?: { replace?: boolean }) => void;
let _navigate: Nav | null = null;
export function setNavigate(fn: Nav | null) {
  _navigate = fn;
}

function goToLogin() {
  if (_navigate) {
    _navigate('/login', { replace: true });
  } else if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
    window.location.href = '/login';
  }
}

// ------------------ Request: attach Authorization header ------------------
api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = useAuthStore.getState().accessToken;
  if (token) {
    config.headers = config.headers ?? {};
    (config.headers as any).Authorization = `Bearer ${token}`;
  }
  return config;
});

// ------------------ Response: handle 401 with refresh token ----------------
let refreshInFlight: Promise<string | null> | null = null;

async function attemptRefresh(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;

  refreshInFlight = (async () => {
    try {
      // Body is empty on purpose — the backend reads refresh_token from the
      // HttpOnly cookie. We still hit the same axios instance so
      // withCredentials is honoured.
      const { data } = await axios.post(
        `${BASE_URL}/auth/refresh`,
        {},
        { withCredentials: true },
      );
      useAuthStore.getState().setAccessToken(data.access_token);
      useAuthStore.getState().setHasRefreshCookie(true);
      return data.access_token as string;
    } catch {
      useAuthStore.getState().clear();
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

/**
 * Called once on app boot: if a refresh cookie exists, swap it for an access
 * token silently. Returns true on success.
 */
export async function hydrateSession(): Promise<boolean> {
  if (useAuthStore.getState().accessToken) return true;
  const token = await attemptRefresh();
  return token !== null;
}

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;

    if (DEV) {
      // eslint-disable-next-line no-console
      console.warn('[api] request failed:', {
        method: original?.method,
        url: original?.url,
        status: error.response?.status,
        data: error.response?.data,
      });
    }

    const url = original?.url ?? '';
    const isAuthEndpoint =
      url.includes('/auth/login') ||
      url.includes('/auth/register') ||
      url.includes('/auth/refresh') ||
      url.includes('/auth/forgot-password') ||
      url.includes('/auth/reset-password') ||
      url.includes('/auth/verify-email');

    if (error.response?.status === 401 && original && !original._retry && !isAuthEndpoint) {
      original._retry = true;
      const newAccess = await attemptRefresh();
      if (newAccess) {
        original.headers = original.headers ?? {};
        (original.headers as any).Authorization = `Bearer ${newAccess}`;
        return api.request(original);
      }
      goToLogin();
    }
    return Promise.reject(error);
  },
);
