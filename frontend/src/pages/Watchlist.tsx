import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { listWatchlist, removeFromWatchlist } from '@/api/watchlist';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';

export default function Watchlist() {
  const qc = useQueryClient();
  const { data: items = [] } = useQuery({ queryKey: ['watchlist'], queryFn: listWatchlist });
  const rem = useMutation({
    mutationFn: (id: number) => removeFromWatchlist(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['watchlist'] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Избранное</h1>
        <p className="text-slate-500 text-sm">Отслеживаемые активы и их текущие цены</p>
      </div>

      <div className="card">
        {items.length === 0 ? (
          <div className="text-sm text-slate-500">
            Список пуст. Добавляйте активы через кнопку ☆ на странице{' '}
            <Link to="/market" className="text-brand-700 hover:text-brand-700">
              «Рынок»
            </Link>
            .
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-slate-500 text-xs uppercase">
                <tr>
                  <th className="py-2">Актив</th>
                  <th className="text-right">Цена</th>
                  <th className="text-right">24h</th>
                  <th className="text-right"></th>
                </tr>
              </thead>
              <tbody>
                {items.map((w) => (
                  <tr key={w.id} className="table-row">
                    <td className="py-2">
                      <Link to={`/securities/${w.ticker}`} className="flex items-center gap-3 hover:underline">
                        <span className="ticker">{w.ticker}</span>
                        <span className="text-neutral-500">{w.name}</span>
                      </Link>
                    </td>
                    <td className="text-right num">{formatCurrency(w.current_price)}</td>
                    <td className={`text-right num ${pnlColor(w.price_change_percentage_24h)}`}>
                      {formatPercent(w.price_change_percentage_24h)}
                    </td>
                    <td className="text-right">
                      <button
                        className="text-neutral-500 hover:text-down text-sm"
                        onClick={() => rem.mutate(w.id)}
                      >
                        ✕
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
