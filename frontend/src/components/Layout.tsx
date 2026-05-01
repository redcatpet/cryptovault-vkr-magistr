import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuthStore } from '@/store/auth';
import { logout as apiLogout, me } from '@/api/auth';
import { pendingAlerts } from '@/api/alerts';
import { setDisplayCurrency } from '@/lib/format';
import clsx from 'clsx';

const navItems = [
  { to: '/dashboard', label: 'Обзор', icon: '📊' },
  { to: '/portfolios', label: 'Портфели', icon: '💼' },
  { to: '/market', label: 'Рынок', icon: '📈' },
  { to: '/watchlist', label: 'Избранное', icon: '⭐' },
  { to: '/alerts', label: 'Алерты', icon: '🔔' },
  { to: '/risk-profile', label: 'Риск-профиль', icon: '🧭' },
  { to: '/settings', label: 'Настройки', icon: '⚙️' },
];

export default function Layout() {
  const navigate = useNavigate();
  const clear = useAuthStore((s) => s.clear);

  const { data: user } = useQuery({ queryKey: ['me'], queryFn: me });

  // Only poll for pending alerts while the tab is visible — mobile battery
  // friendliness and lower CoinGecko pressure.
  const [isVisible, setIsVisible] = useState(
    typeof document === 'undefined' ? true : document.visibilityState === 'visible',
  );
  useEffect(() => {
    const handler = () => setIsVisible(document.visibilityState === 'visible');
    document.addEventListener('visibilitychange', handler);
    return () => document.removeEventListener('visibilitychange', handler);
  }, []);

  const { data: pending } = useQuery({
    queryKey: ['alerts', 'pending'],
    queryFn: pendingAlerts,
    refetchInterval: isVisible ? 30_000 : false,
  });

  // Keep the global currency formatter in sync with the user's setting so
  // switching RUB ⇄ USD ⇄ EUR in Settings re-formats every card and table.
  useEffect(() => {
    if (user?.display_currency) setDisplayCurrency(user.display_currency);
  }, [user?.display_currency]);

  const logout = async () => {
    await apiLogout();
    clear();
    navigate('/login', { replace: true });
  };

  return (
    <div className="min-h-screen flex">
      <aside className="w-60 bg-surface-50/70 border-r border-surface-300/40 p-4 flex flex-col">
        <div className="flex items-center gap-2 px-2 py-3 mb-4">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center font-bold">
            ₿
          </div>
          <div>
            <div className="font-semibold">CryptoVault</div>
            <div className="text-xs text-slate-400">B2C-платформа</div>
          </div>
        </div>
        <nav className="flex-1 space-y-1">
          {navItems.map((i) => (
            <NavLink
              key={i.to}
              to={i.to}
              className={({ isActive }) =>
                clsx(
                  'flex items-center gap-3 px-3 py-2 rounded-xl text-sm transition',
                  isActive
                    ? 'bg-brand-600/20 text-brand-200 border border-brand-500/40'
                    : 'text-slate-300 hover:bg-surface-200/60'
                )
              }
            >
              <span>{i.icon}</span>
              <span>{i.label}</span>
              {i.to === '/alerts' && pending && pending.length > 0 && (
                <span className="ml-auto text-[10px] bg-down/80 text-white px-1.5 py-0.5 rounded-full">
                  {pending.length}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-surface-300/40 pt-3 mt-3">
          <div className="text-xs text-slate-400 px-2">Авторизован как</div>
          <div className="text-sm px-2 truncate">{user?.email ?? '...'}</div>
          <button onClick={logout} className="btn btn-ghost mt-3 w-full">
            Выйти
          </button>
        </div>
      </aside>
      <main className="flex-1 p-6 overflow-y-auto max-h-screen">
        <Outlet />
      </main>
    </div>
  );
}
