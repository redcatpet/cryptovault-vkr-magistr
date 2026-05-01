import { useParams, Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { format } from 'date-fns';
import { getAnalytics } from '@/api/portfolio';
import { formatCurrency, formatNumber, formatPercent, pnlColor } from '@/lib/format';

const WINDOWS = [7, 14, 30, 90, 180];

export default function Analytics() {
  const { portfolioId: raw } = useParams();
  const portfolioId = Number(raw);
  const [windowDays, setWindowDays] = useState(30);

  const { data, isLoading } = useQuery({
    queryKey: ['portfolio', portfolioId, 'analytics', windowDays],
    queryFn: () => getAnalytics(portfolioId, windowDays),
  });

  if (isLoading) return <div>Загрузка аналитики...</div>;
  if (!data) return <div className="text-down">Ошибка загрузки аналитики</div>;

  const valueSeries = data.value_series.map((p) => ({
    ts: new Date(p.timestamp).getTime(),
    value: p.value,
  }));

  // Build correlation matrix symmetrically.
  const coinIds = Array.from(
    new Set(data.correlation.flatMap((c) => [c.a, c.b]))
  );
  const lookup = new Map(data.correlation.map((c) => [`${c.a}|${c.b}`, c.value]));
  const corrValue = (a: string, b: string) => {
    if (a === b) return 1;
    return lookup.get(`${a}|${b}`) ?? lookup.get(`${b}|${a}`) ?? 0;
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Аналитика портфеля</h1>
          <p className="text-slate-400 text-sm">
            Окно анализа — {windowDays} дней (данные CoinGecko)
          </p>
        </div>
        <div className="flex gap-2">
          <Link to={`/portfolios/${portfolioId}`} className="btn btn-ghost">
            ← К портфелю
          </Link>
          {WINDOWS.map((w) => (
            <button
              key={w}
              onClick={() => setWindowDays(w)}
              className={`btn ${windowDays === w ? 'btn-primary' : 'btn-ghost'}`}
            >
              {w}д
            </button>
          ))}
        </div>
      </div>

      <div className="card">
        <h2 className="font-semibold mb-3">Стоимость портфеля во времени</h2>
        <div className="h-80">
          <ResponsiveContainer>
            <AreaChart data={valueSeries} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="valFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#10b981" stopOpacity={0.55} />
                  <stop offset="100%" stopColor="#10b981" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1d284e" />
              <XAxis
                dataKey="ts"
                tickFormatter={(t) => format(new Date(t), 'dd.MM')}
                stroke="#94a3b8"
                fontSize={11}
              />
              <YAxis
                domain={['dataMin', 'dataMax']}
                stroke="#94a3b8"
                fontSize={11}
                tickFormatter={(v) => formatCurrency(v)}
              />
              <Tooltip
                contentStyle={{ background: '#121933', border: '1px solid #25345f' }}
                labelFormatter={(t) => format(new Date(Number(t)), 'dd MMM yyyy')}
                formatter={(v: number) => [formatCurrency(v), 'Стоимость']}
              />
              <Area type="monotone" dataKey="value" stroke="#10b981" fill="url(#valFill)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="card">
        <h2 className="font-semibold mb-3">Метрики по активам</h2>
        {data.per_asset.length === 0 ? (
          <div className="text-sm text-slate-400">
            Нет активов для анализа. Добавьте позиции в портфель.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-slate-400 text-xs uppercase">
                <tr>
                  <th className="py-2">Монета</th>
                  <th className="text-right">Доходность</th>
                  <th className="text-right">Волатильность (год.)</th>
                  <th className="text-right">Макс. просадка</th>
                  <th className="text-right">Sharpe (ориент.)</th>
                </tr>
              </thead>
              <tbody>
                {data.per_asset.map((a) => (
                  <tr key={a.coin_id} className="table-row">
                    <td className="py-2 font-medium">
                      {a.name} <span className="text-xs text-slate-400 uppercase">{a.symbol}</span>
                    </td>
                    <td className={`text-right ${pnlColor(a.return_percent)}`}>
                      {formatPercent(a.return_percent)}
                    </td>
                    <td className="text-right">{formatPercent(a.volatility, 1)}</td>
                    <td className="text-right text-down">{formatPercent(a.max_drawdown, 1)}</td>
                    <td className="text-right">{formatNumber(a.sharpe, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {coinIds.length <= 1 && data.per_asset.length >= 1 && (
        <div className="card text-sm text-slate-400">
          Для расчёта матрицы корреляций нужно минимум 2 актива с историческими данными.
        </div>
      )}

      {coinIds.length > 1 && (
        <div className="card">
          <h2 className="font-semibold mb-3">Матрица корреляций (дневные доходности)</h2>
          <div className="overflow-x-auto">
            <table className="text-xs">
              <thead>
                <tr>
                  <th></th>
                  {coinIds.map((c) => (
                    <th key={c} className="px-2 py-1 text-slate-400 uppercase">
                      {data.per_asset.find((x) => x.coin_id === c)?.symbol ?? c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {coinIds.map((r) => (
                  <tr key={r}>
                    <th className="px-2 py-1 text-slate-400 uppercase text-right">
                      {data.per_asset.find((x) => x.coin_id === r)?.symbol ?? r}
                    </th>
                    {coinIds.map((c) => {
                      const v = corrValue(r, c);
                      const bg =
                        v > 0
                          ? `rgba(16, 185, 129, ${Math.min(1, v)})`
                          : `rgba(239, 68, 68, ${Math.min(1, Math.abs(v))})`;
                      return (
                        <td
                          key={c}
                          className="px-2 py-1 text-center font-mono"
                          style={{ background: bg, color: Math.abs(v) > 0.6 ? '#0b1020' : '#f1f5f9' }}
                        >
                          {v.toFixed(2)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-slate-400 mt-2">
            Значения от -1 (обратная) до +1 (прямая). Для снижения риска портфеля выбирайте
            активы с низкой взаимной корреляцией.
          </p>
        </div>
      )}
    </div>
  );
}
