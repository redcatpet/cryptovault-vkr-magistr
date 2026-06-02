import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { listSecurities } from '@/api/market';
import { addToWatchlist, listWatchlist, removeFromWatchlist } from '@/api/watchlist';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';

export default function Market() {
  const qc = useQueryClient();

  const { data: secs = [], isLoading, isFetching } = useQuery({
    queryKey: ['market', 'securities'],
    queryFn: () => listSecurities({ limit: 200 }),
    staleTime: 60_000,
    retry: (failureCount, error: any) => {
      if (failureCount >= 3) return false;
      const s = error?.response?.status;
      return s === 503 || s === 502 || !s;
    },
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 8_000),
  });

  const { data: watchlist = [] } = useQuery({
    queryKey: ['watchlist'],
    queryFn: listWatchlist,
  });
  const inWatchlist = new Map(watchlist.map((w) => [w.ticker, w.id]));

  const addMut = useMutation({
    mutationFn: (c: { ticker: string; name: string }) => addToWatchlist(c),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['watchlist'] }),
  });
  const removeMut = useMutation({
    mutationFn: (id: number) => removeFromWatchlist(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['watchlist'] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="h-page flex items-center gap-2">
          Рынок
          {isFetching && secs.length > 0 && (
            <span
              className="w-2 h-2 rounded-full bg-neutral-400 animate-pulse"
              title="Обновление данных"
            />
          )}
        </h1>
        <p className="text-neutral-500 text-sm mt-1">
          Акции основного режима TQBR Московской биржи (кэш 60 с)
        </p>
      </div>

      <div className="card">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th className="text-left pl-2">Тикер</th>
                <th className="text-left">Название</th>
                <th className="text-right">Цена, ₽</th>
                <th className="text-right">Δ к закр.</th>
                <th className="text-right">Лот</th>
                <th className="text-right">Объём, ₽</th>
                <th className="text-right pr-2"></th>
              </tr>
            </thead>
            <tbody>
              {isLoading && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-neutral-500">
                    Загрузка...
                  </td>
                </tr>
              )}
              {secs.map((s) => {
                const wid = inWatchlist.get(s.ticker);
                const changePct =
                  s.price != null && s.prev_price && s.prev_price > 0
                    ? ((s.price - s.prev_price) / s.prev_price) * 100
                    : null;
                return (
                  <tr key={s.ticker} className="table-row">
                    <td className="py-2 pl-2">
                      <Link to={`/securities/${s.ticker}`} className="ticker hover:underline">
                        {s.ticker}
                      </Link>
                    </td>
                    <td className="text-neutral-900">{s.short_name ?? s.ticker}</td>
                    <td className="text-right num">{formatCurrency(s.price)}</td>
                    <td className={`text-right num ${pnlColor(changePct)}`}>
                      {formatPercent(changePct)}
                    </td>
                    <td className="text-right num">{s.lot_size ?? '—'}</td>
                    <td className="text-right num">{formatCurrency(s.value_today)}</td>
                    <td className="text-right pr-2">
                      {wid !== undefined ? (
                        <button
                          onClick={() => removeMut.mutate(wid)}
                          className="text-neutral-900 hover:text-neutral-500 text-lg"
                          title="Убрать из избранного"
                        >
                          ★
                        </button>
                      ) : (
                        <button
                          onClick={() =>
                            addMut.mutate({ ticker: s.ticker, name: s.short_name ?? s.ticker })
                          }
                          className="text-neutral-400 hover:text-neutral-900 text-lg"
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
      </div>
    </div>
  );
}
