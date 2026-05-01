import { create } from 'zustand';

/**
 * Access token is held ONLY in memory — no localStorage — so an XSS cannot
 * exfiltrate it. The refresh token lives in an HttpOnly cookie set by the
 * backend (also inaccessible to JS). On page reload the SPA calls
 * `/auth/refresh` via the cookie to regain an access token silently.
 */
interface AuthState {
  accessToken: string | null;
  hasRefreshCookie: boolean;
  setAccessToken: (token: string | null) => void;
  setHasRefreshCookie: (v: boolean) => void;
  clear: () => void;
  isAuthenticated: () => boolean;
}

export const useAuthStore = create<AuthState>()((set, get) => ({
  accessToken: null,
  // Heuristic flag — we can't read HttpOnly cookies from JS, so this is set
  // after a successful login/refresh and cleared on logout.
  hasRefreshCookie: false,
  setAccessToken: (token) => set({ accessToken: token }),
  setHasRefreshCookie: (v) => set({ hasRefreshCookie: v }),
  clear: () => set({ accessToken: null, hasRefreshCookie: false }),
  isAuthenticated: () => !!get().accessToken,
}));
