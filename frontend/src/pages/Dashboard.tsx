import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { listPortfolios, getSummary } from '@/api/portfolio';
import { listCoins } from '@/api/market';
import { me } from '@/api/auth';
import { getMyProfile } from '@/api/riskProfile';
import { listWatchlist } from '@/api/watchlist';
import StatCard from '@/components/StatCard';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';

export default function Dashboard() {
  const { data: portfolios = [] } = useQuery({
    queryKey: ['portfolios'],
    queryFn: listPortfolios,
  });

  const summaries = useQuery({
    queryKey: ['portfolios', 'summaries', portfolios.map((p) => p.id).join(',')],
    queryFn: async () => {
      return Promise.all(portfolios.map((p) => getSummary(p.id)));
    },
    enabled: portfolios.length > 0,
  });

  const { data: user } = useQuery({ queryKey: ['me'], queryFn: me });
  const vs = (user?.display_currency ?? 'USD').toLowerCase();

  // Share the cache bucket with the Market page (also fetches 50) and slice
  // client-side — one upstream call instead of two, and the warmup job keeps
  // this exact bucket pre-warmed.
  const { data: topCoinsAll = [], isFetching: topFetching, error: topError } = useQuery({
    queryKey: ['market', 'coins', 1, 50, vs],
    queryFn: () => listCoins({ per_page: 50, page: 1, vs_currency: vs }),
    staleTime: 60_000,
    placeholderData: keepPreviousData,
    // Retry rate-limit (503) errors with exponential backoff.
    retry: (failureCount, error: any) => {
      if (failureCount >= 3) return false;
      const s = error?.response?.status;
      return s === 503 || s === 502 || !s;
    },
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 8_000),
  });
  const topCoins = topCoinsAll.slice(0, 10);

  const { data: watchlist = [] } = useQuery({
    queryKey: ['watchlist'],
    queryFn: listWatchlist,
  });

  const { data: riskProfile } = useQuery({
    queryKey: ['risk-profile', 'me'],
    queryFn: getMyProfile,
    staleTime: 5 * 60_000,
  });

  const totalValue = summaries.data?.reduce((s, x) => s + x.market_value, 0) ?? 0;
  const totalCost = summaries.data?.reduce((s, x) => s + x.total_cost, 0) ?? 0;
  const pnl = totalValue - totalCost;
  const pnlPct = totalCost > 0 ? (pnl / totalCost) * 100 : 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Обзор</h1>
        <p className="text-slate-400 text-sm">Сводка по вашим портфелям и рынку</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Стоимость портфеля" value={formatCurrency(totalValue)} icon="💰" />
        <StatCard label="Вложено" value={formatCurrency(totalCost)} icon="📥" />
        <StatCard
          label="Нереализованная P&L"
          value={formatCurrency(pnl)}
          delta={formatPercent(pnlPct)}
          deltaClass={pnlColor(pnl)}
          icon={pnl >= 0 ? '📈' : '📉'}
        />
        <StatCard label="Портфелей" value={String(portfolios.length)} icon="💼" />
      </div>

      {/* Risk-profile widget — link or "take the test" prompt */}
      <Link
        to="/risk-profile"
        className={`card flex items-center justify-between hover:border-brand-500/40 transition ${
          riskProfile
            ? 'border-brand-500/30 bg-brand-500/5'
            : 'border-yellow-500/40 bg-yellow-500/5'
        } border`}
      >
        <div className="flex items-start gap-3">
          <span className="text-2xl">🧭</span>
          <div>
            <div className="text-xs uppercase tracking-wider text-slate-400">
              Ваш риск-профиль
            </div>
            <div className="text-lg font-semibold">
              {riskProfile === undefined
                ? '...'
                : riskProfile === null
                ? 'Не пройден'
                : riskProfile.profile_type === 'CONSERVATIVE'
                ? 'Консервативный'
                : riskProfile.profile_type === 'MODERATE'
                ? 'Сбалансированный'
                : 'Агрессивный'}
            </div>
            {riskProfile && (
              <div className="text-xs text-slate-500">
                Балл {riskProfile.score} / 39
              </div>
            )}
            {riskProfile === null && (
              <div className="text-xs text-yellow-200">
                Пройдите 7-вопросный тест, чтобы получать персональные
                рекомендации по структуре портфеля
              </div>
            )}
          </div>
        </div>
        <span className="text-brand-300 hover:text-brand-200 text-sm whitespace-nowrap">
          {riskProfile ? 'Открыть →' : 'Пройти тест →'}
        </span>
      </Link>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold">Ваши портфели</h2>
            <Link to="/portfolios" className="text-sm text-brand-300 hover:text-brand-200">
              Все →
            </Link>
          </div>
          {portfolios.length === 0 ? (
            <div className="text-sm text-slate-400">
              У вас пока нет портфелей.{' '}
              <Link to="/portfolios" className="text-brand-300">
                Создайте первый портфель
              </Link>
              .
            </div>
          ) : (
            <div className="divide-y divide-surface-300/40">
              {portfolios.map((p, idx) => {
                const s = summaries.data?.[idx];
                return (
                  <Link
                    key={p.id}
                    to={`/portfolios/${p.id}`}
                    className="flex items-center justify-between py-3 hover:bg-surface-200/40 px-2 rounded-lg"
                  >
                    <div>
                      <div className="font-medium">{p.name}</div>
                      <div className="text-xs text-slate-400">
                        {p.description ?? 'без описания'}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="font-medium">
                        {s ? formatCurrency(s.market_value) : '—'}
                      </div>
                      <div className={`text-xs ${pnlColor(s?.unrealized_pnl_percent)}`}>
                        {s ? formatPercent(s.unrealized_pnl_percent) : '—'}
                      </div>
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>

        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold">Избранное</h2>
            <Link to="/watchlist" className="text-sm text-brand-300 hover:text-brand-200">
              Все →
            </Link>
          </div>
          {watchlist.length === 0 ? (
            <div className="text-sm text-slate-400">Добавьте монеты из раздела «Рынок».</div>
          ) : (
            <div className="divide-y divide-surface-300/40">
              {watchlist.slice(0, 5).map((w) => (
                <Link
                  key={w.id}
                  to={`/coins/${w.coin_id}`}
                  className="flex items-center justify-between py-3 hover:bg-surface-200/40 px-2 rounded-lg"
                >
                  <div className="flex items-center gap-3">
                    {w.image && <img src={w.image} alt="" className="w-7 h-7 rounded-full" />}
                    <div>
                      <div className="font-medium">{w.name}</div>
                      <div className="text-xs text-slate-400">{w.symbol}</div>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-medium">{formatCurrency(w.current_price)}</div>
                    <div
                      className={`text-xs ${pnlColor(w.price_change_percentage_24h)}`}
                    >
                      {formatPercent(w.price_change_percentage_24h)}
                    </div>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="flex items-center justify-between mb-3">
          <h2 className="font-semibold flex items-center gap-2">
            Топ по капитализации
            {topFetching && topCoins.length > 0 && (
              <span className="w-2 h-2 rounded-full bg-brand-400 animate-pulse" aria-label="обновление" />
            )}
          </h2>
          <Link to="/market" className="text-sm text-brand-300 hover:text-brand-200">
            Открыть рынок →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-slate-400 text-xs uppercase">
              <tr>
                <th className="py-2">#</th>
                <th>Монета</th>
                <th className="text-right">Цена</th>
                <th className="text-right">24h</th>
                <th className="text-right">Капитализация</th>
              </tr>
            </thead>
            <tbody>
              {topCoins.length === 0 && topFetching && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-500 text-sm">
                    Загрузка топа рынка…
                  </td>
                </tr>
              )}
              {topCoins.length === 0 && !topFetching && topError && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-400 text-sm">
                    Не удалось загрузить данные с CoinGecko (возможно, лимит
                    запросов). Попробуем снова через минуту.
                  </td>
                </tr>
              )}
              {topCoins.map((c) => (
                <tr key={c.id} className="table-row">
                  <td className="py-2">{c.market_cap_rank ?? '—'}</td>
                  <td>
                    <Link to={`/coins/${c.id}`} className="flex items-center gap-3 hover:text-brand-300">
                      {c.image && <img src={c.image} alt="" className="w-6 h-6 rounded-full" />}
                      <span className="font-medium">{c.name}</span>
                      <span className="text-xs text-slate-400 uppercase">{c.symbol}</span>
                    </Link>
                  </td>
                  <td className="text-right">{formatCurrency(c.current_price)}</td>
                  <td className={`text-right ${pnlColor(c.price_change_percentage_24h)}`}>
                    {formatPercent(c.price_change_percentage_24h)}
                  </td>
                  <td className="text-right">{formatCurrency(c.market_cap)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
