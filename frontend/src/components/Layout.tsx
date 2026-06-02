import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuthStore } from '@/store/auth';
import { logout as apiLogout, me } from '@/api/auth';
import { pendingAlerts } from '@/api/alerts';
import { setDisplayCurrency } from '@/lib/format';
import TickerTape from '@/components/TickerTape';
import clsx from 'clsx';

const navItems: { to: string; label: string; group?: string }[] = [
  { to: '/dashboard',     label: 'Обзор',         group: 'Аналитика' },
  { to: '/portfolios',    label: 'Портфели' },
  { to: '/market',        label: 'Рынок' },
  { to: '/watchlist',     label: 'Избранное' },
  { to: '/alerts',        label: 'Алерты',        group: 'Уведомления' },
  { to: '/risk-profile',  label: 'Риск-профиль',  group: 'Профиль' },
  { to: '/settings',      label: 'Настройки' },
];

function moscowTimestamp(): string {
  return new Intl.DateTimeFormat('ru-RU', {
    timeZone: 'Europe/Moscow',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(new Date()).replace(',', '');
}

export default function Layout() {
  const navigate = useNavigate();
  const clear = useAuthStore((s) => s.clear);

  const { data: user } = useQuery({ queryKey: ['me'], queryFn: me });

  // Only poll for pending alerts while the tab is visible — mobile battery
  // friendliness and lower MOEX/alert-worker pressure.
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
      <aside className="w-56 bg-white border-r border-neutral-200 flex flex-col">
        <div className="px-4 py-4 border-b border-neutral-200">
          <div className="font-mono font-bold tracking-tight text-neutral-900 text-base">
            RISKVAULT
          </div>
          <div className="text-2xs uppercase tracking-widest text-neutral-500 mt-0.5">
            Управление активами
          </div>
        </div>
        <nav className="flex-1 px-2 py-3">
          {navItems.map((i, idx) => (
            <div key={i.to}>
              {i.group && (
                <div
                  className={clsx(
                    'px-3 text-2xs uppercase tracking-widest text-neutral-400 font-semibold',
                    idx === 0 ? 'pt-1 pb-2' : 'pt-4 pb-2',
                  )}
                >
                  {i.group}
                </div>
              )}
              <NavLink
                to={i.to}
                className={({ isActive }) =>
                  clsx(
                    'flex items-center px-3 py-1.5 text-sm transition-colors border-l-2',
                    isActive
                      ? 'border-neutral-900 bg-neutral-50 text-neutral-900 font-medium'
                      : 'border-transparent text-neutral-700 hover:bg-neutral-50',
                  )
                }
              >
                <span>{i.label}</span>
                {i.to === '/alerts' && pending && pending.length > 0 && (
                  <span className="ml-auto badge badge-down">{pending.length}</span>
                )}
              </NavLink>
            </div>
          ))}
        </nav>
        <div className="border-t border-neutral-200 px-4 py-3">
          <div className="text-2xs uppercase tracking-widest text-neutral-500">Клиент</div>
          <div className="text-xs truncate text-neutral-900 font-mono mt-0.5">
            {user?.email ?? '—'}
          </div>
          <button onClick={logout} className="btn btn-ghost mt-3 w-full">
            Выйти
          </button>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto max-h-screen">
        <div className="sticky top-0 z-10 bg-white">
          <div className="border-b border-neutral-200 px-6 py-2 flex items-center justify-between">
            <div className="text-2xs uppercase tracking-widest text-neutral-500 font-mono">
              MOEX TQBR · {moscowTimestamp()} МСК
            </div>
          </div>
          <TickerTape />
        </div>
        <div className="p-6">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
