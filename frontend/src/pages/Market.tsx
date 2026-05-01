import { keepPreviousData, useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { listCoins } from '@/api/market';
import { me } from '@/api/auth';
import { addToWatchlist, listWatchlist, removeFromWatchlist } from '@/api/watchlist';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';

export default function Market() {
  const [page, setPage] = useState(1);
  const perPage = 50;
  const qc = useQueryClient();

  const { data: user } = useQuery({ queryKey: ['me'], queryFn: me });
  const vs = (user?.display_currency ?? 'USD').toLowerCase();

  const { data: coins = [], isLoading, isFetching } = useQuery({
    queryKey: ['market', 'coins', page, perPage, vs],
    queryFn: () => listCoins({ per_page: perPage, page, vs_currency: vs }),
    // Pagination: keep the previous page visible while the next loads.
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    // Retry rate-limit (503) responses with exponential backoff.
    retry: (failureCount, error: any) => {
      if (failureCount >= 3) return false;
      const s = error?.response?.status;
      return s === 503 || s === 502 || !s;
    },
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 8_000),
  });

  // Prefetch the next page in the background so "Вперёд →" is snappy.
  useEffect(() => {
    const next = page + 1;
    qc.prefetchQuery({
      queryKey: ['market', 'coins', next, perPage, vs],
      queryFn: () => listCoins({ per_page: perPage, page: next, vs_currency: vs }),
      staleTime: 60_000,
    });
  }, [page, perPage, vs, qc]);

  const { data: watchlist = [] } = useQuery({
    queryKey: ['watchlist'],
    queryFn: listWatchlist,
  });
  const inWatchlist = new Map(watchlist.map((w) => [w.coin_id, w.id]));

  const addMut = useMutation({
    mutationFn: (c: { coin_id: string; symbol: string; name: string }) =>
      addToWatchlist(c),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['watchlist'] }),
  });
  const removeMut = useMutation({
    mutationFn: (id: number) => removeFromWatchlist(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['watchlist'] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold flex items-center gap-2">
          Рынок
          {isFetching && coins.length > 0 && (
            <span
              className="w-2 h-2 rounded-full bg-brand-400 animate-pulse"
              title="Обновление данных"
            />
          )}
        </h1>
        <p className="text-slate-400 text-sm">
          Топ монет по капитализации (данные CoinGecko, кэш Redis 60с)
        </p>
      </div>

      <div className="card">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-slate-400 text-xs uppercase">
              <tr>
                <th className="py-2 pl-2">#</th>
                <th>Монета</th>
                <th className="text-right">Цена</th>
                <th className="text-right">24h</th>
                <th className="text-right">7d</th>
                <th className="text-right">Капитализация</th>
                <th className="text-right">Объём</th>
                <th className="text-right pr-2"></th>
              </tr>
            </thead>
            <tbody>
              {isLoading && (
                <tr>
                  <td colSpan={8} className="py-6 text-center text-slate-400">
                    Загрузка...
                  </td>
                </tr>
              )}
              {coins.map((c) => {
                const wid = inWatchlist.get(c.id);
                return (
                  <tr key={c.id} className="table-row">
                    <td className="py-2 pl-2">{c.market_cap_rank ?? '—'}</td>
                    <td>
                      <Link
                        to={`/coins/${c.id}`}
                        className="flex items-center gap-3 hover:text-brand-300"
                      >
                        {c.image && <img src={c.image} alt="" className="w-6 h-6 rounded-full" />}
                        <span className="font-medium">{c.name}</span>
                        <span className="text-xs text-slate-400 uppercase">{c.symbol}</span>
                      </Link>
                    </td>
                    <td className="text-right">{formatCurrency(c.current_price)}</td>
                    <td className={`text-right ${pnlColor(c.price_change_percentage_24h)}`}>
                      {formatPercent(c.price_change_percentage_24h)}
                    </td>
                    <td className={`text-right ${pnlColor(c.price_change_percentage_7d_in_currency)}`}>
                      {formatPercent(c.price_change_percentage_7d_in_currency)}
                    </td>
                    <td className="text-right">{formatCurrency(c.market_cap)}</td>
                    <td className="text-right">{formatCurrency(c.total_volume)}</td>
                    <td className="text-right pr-2">
                      {wid !== undefined ? (
                        <button
                          onClick={() => removeMut.mutate(wid)}
                          className="text-yellow-400 hover:text-yellow-300 text-lg"
                          title="Убрать из избранного"
                        >
                          ★
                        </button>
                      ) : (
                        <button
                          onClick={() =>
                            addMut.mutate({ coin_id: c.id, symbol: c.symbol.toUpperCase(), name: c.name })
                          }
                          className="text-slate-500 hover:text-yellow-400 text-lg"
                          title="В избранное"
                        >
                          ☆
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between mt-4">
          <button
            className="btn btn-ghost"
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page <= 1}
          >
            ← Назад
          </button>
          <div className="text-sm text-slate-400">Страница {page}</div>
          <button className="btn btn-ghost" onClick={() => setPage((p) => p + 1)}>
            Вперёд →
          </button>
        </div>
      </div>
    </div>
  );
}
