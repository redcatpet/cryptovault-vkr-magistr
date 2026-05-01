import { useParams, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import { format } from 'date-fns';
import {
  deleteTransaction,
  getAnalytics,
  getSummary,
  listTransactions,
} from '@/api/portfolio';
import { formatCurrency, formatNumber, formatPercent, pnlColor } from '@/lib/format';
import StatCard from '@/components/StatCard';

const PIE_COLORS = ['#3a81f3', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#14b8a6', '#ec4899', '#64748b'];

export default function PortfolioDetail() {
  const { portfolioId: raw } = useParams();
  const portfolioId = Number(raw);
  const qc = useQueryClient();

  const summary = useQuery({
    queryKey: ['portfolio', portfolioId, 'summary'],
    queryFn: () => getSummary(portfolioId),
  });
  const txs = useQuery({
    queryKey: ['portfolio', portfolioId, 'transactions'],
    queryFn: () => listTransactions(portfolioId),
  });
  const analytics = useQuery({
    queryKey: ['portfolio', portfolioId, 'analytics', 30],
    queryFn: () => getAnalytics(portfolioId, 30),
  });

  const delMut = useMutation({
    mutationFn: (txId: number) => deleteTransaction(portfolioId, txId),
    onSuccess: () => qc.invalidateQueries(),
  });

  if (summary.isLoading) return <div>Загрузка портфеля...</div>;
  if (summary.isError) return <div className="text-down">Портфель не найден</div>;

  const s = summary.data!;
  const allocations = s.holdings.map((h, i) => ({
    name: h.symbol,
    value: h.market_value ?? 0,
    fill: PIE_COLORS[i % PIE_COLORS.length],
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{s.portfolio.name}</h1>
          <p className="text-slate-400 text-sm">{s.portfolio.description ?? ''}</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <Link
            to={`/portfolios/${portfolioId}/recommendation`}
            className="btn btn-ghost"
          >
            🧭 Рекомендации
          </Link>
          <Link to={`/analytics/${portfolioId}`} className="btn btn-primary">
            🔎 Подробная аналитика
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Стоимость" value={formatCurrency(s.market_value)} icon="💰" />
        <StatCard label="Вложено" value={formatCurrency(s.total_cost)} icon="📥" />
        <StatCard
          label="P&L"
          value={formatCurrency(s.unrealized_pnl)}
          delta={formatPercent(s.unrealized_pnl_percent)}
          deltaClass={pnlColor(s.unrealized_pnl)}
          icon={s.unrealized_pnl >= 0 ? '📈' : '📉'}
        />
        <StatCard label="Активов" value={String(s.holdings.length)} icon="🧩" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card lg:col-span-2">
          <h2 className="font-semibold mb-3">Позиции</h2>
          {s.holdings.length === 0 ? (
            <div className="text-sm text-slate-400">
              В портфеле пока нет позиций. Добавьте транзакцию со страницы монеты.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-slate-400 text-xs uppercase">
                  <tr>
                    <th className="py-2">Монета</th>
                    <th className="text-right">Кол-во</th>
                    <th className="text-right">Ср. цена</th>
                    <th className="text-right">Цена</th>
                    <th className="text-right">Стоимость</th>
                    <th className="text-right">P&L</th>
                    <th className="text-right">Доля</th>
                  </tr>
                </thead>
                <tbody>
                  {s.holdings.map((h) => (
                    <tr key={h.id} className="table-row">
                      <td className="py-2">
                        <Link to={`/coins/${h.coin_id}`} className="flex items-center gap-2 hover:text-brand-300">
                          {h.image && <img src={h.image} alt="" className="w-5 h-5 rounded-full" />}
                          <span className="font-medium">{h.name}</span>
                          <span className="text-xs text-slate-400 uppercase">{h.symbol}</span>
                        </Link>
                      </td>
                      <td className="text-right font-mono">{formatNumber(h.quantity, 6)}</td>
                      <td className="text-right">{formatCurrency(h.avg_buy_price)}</td>
                      <td className="text-right">{formatCurrency(h.current_price)}</td>
                      <td className="text-right">{formatCurrency(h.market_value)}</td>
                      <td className={`text-right ${pnlColor(h.unrealized_pnl)}`}>
                        {formatCurrency(h.unrealized_pnl)}{' '}
                        <span className="text-xs">
                          ({formatPercent(h.unrealized_pnl_percent)})
                        </span>
                      </td>
                      <td className="text-right">{formatPercent(h.allocation_percent, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          <h2 className="font-semibold mb-3">Распределение</h2>
          {allocations.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={allocations} dataKey="value" nameKey="name" innerRadius={40} outerRadius={90} paddingAngle={2}>
                    {allocations.map((a, i) => (
                      <Cell key={i} fill={a.fill} stroke="#0b1020" strokeWidth={2} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ background: '#121933', border: '1px solid #25345f' }}
                    formatter={(v: number, name) => [formatCurrency(v), name]}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="text-sm text-slate-400">Нет данных</div>
          )}
        </div>
      </div>

      <div className="card">
        <h2 className="font-semibold mb-3">История транзакций</h2>
        {txs.data && txs.data.length === 0 ? (
          <div className="text-sm text-slate-400">Транзакций пока нет.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-slate-400 text-xs uppercase">
                <tr>
                  <th className="py-2">Дата</th>
                  <th>Тип</th>
                  <th>Монета</th>
                  <th className="text-right">Кол-во</th>
                  <th className="text-right">Цена</th>
                  <th className="text-right">Сумма</th>
                  <th className="text-right"></th>
                </tr>
              </thead>
              <tbody>
                {txs.data?.map((t) => (
                  <tr key={t.id} className="table-row">
                    <td className="py-2">{format(new Date(t.executed_at), 'dd.MM.yyyy HH:mm')}</td>
                    <td>
                      <span
                        className={`px-2 py-0.5 rounded-full text-xs ${
                          t.tx_type === 'BUY' || t.tx_type === 'TRANSFER_IN'
                            ? 'bg-up/20 text-up'
                            : 'bg-down/20 text-down'
                        }`}
                      >
                        {t.tx_type}
                      </span>
                    </td>
                    <td>
                      <Link to={`/coins/${t.coin_id}`} className="hover:text-brand-300">
                        {t.name} <span className="text-xs text-slate-400">{t.symbol}</span>
                      </Link>
                    </td>
                    <td className="text-right font-mono">{formatNumber(t.quantity, 6)}</td>
                    <td className="text-right">{formatCurrency(t.price)}</td>
                    <td className="text-right">{formatCurrency(t.price * t.quantity)}</td>
                    <td className="text-right">
                      <button
                        className="text-slate-500 hover:text-down text-xs"
                        onClick={() => {
                          if (confirm('Удалить транзакцию?')) delMut.mutate(t.id);
                        }}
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
