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
        <p className="text-slate-400 text-sm">Отслеживаемые монеты и их текущие цены</p>
      </div>

      <div className="card">
        {items.length === 0 ? (
          <div className="text-sm text-slate-400">
            Список пуст. Добавляйте монеты через кнопку ☆ на странице{' '}
            <Link to="/market" className="text-brand-300 hover:text-brand-200">
              «Рынок»
            </Link>
            .
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-slate-400 text-xs uppercase">
                <tr>
                  <th className="py-2">Монета</th>
                  <th className="text-right">Цена</th>
                  <th className="text-right">24h</th>
                  <th className="text-right"></th>
                </tr>
              </thead>
              <tbody>
                {items.map((w) => (
                  <tr key={w.id} className="table-row">
                    <td className="py-2">
                      <Link to={`/coins/${w.coin_id}`} className="flex items-center gap-3 hover:text-brand-300">
                        {w.image && <img src={w.image} alt="" className="w-6 h-6 rounded-full" />}
                        <span className="font-medium">{w.name}</span>
                        <span className="text-xs text-slate-400 uppercase">{w.symbol}</span>
                      </Link>
                    </td>
                    <td className="text-right">{formatCurrency(w.current_price)}</td>
                    <td className={`text-right ${pnlColor(w.price_change_percentage_24h)}`}>
                      {formatPercent(w.price_change_percentage_24h)}
                    </td>
                    <td className="text-right">
                      <button
                        className="text-slate-500 hover:text-down text-sm"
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
