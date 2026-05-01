import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';

import { getRecommendation } from '@/api/recommendation';
import { formatCurrency } from '@/lib/format';

const CLUSTER_COLORS: Record<string, string> = {
  stablecoins: '#10b981',
  blue_chip: '#3a81f3',
  mid_cap: '#f59e0b',
  high_risk: '#ef4444',
};

const CLUSTER_LABEL: Record<string, string> = {
  stablecoins: 'Стейблкоины',
  blue_chip: 'Blue chip',
  mid_cap: 'Mid cap',
  high_risk: 'High risk',
};

export default function PortfolioRecommendationPage() {
  const { portfolioId: raw } = useParams();
  const portfolioId = Number(raw);

  const recQ = useQuery({
    queryKey: ['portfolio', portfolioId, 'recommendation'],
    queryFn: () => getRecommendation(portfolioId),
    enabled: Number.isFinite(portfolioId),
  });

  if (recQ.isLoading) {
    return <div className="text-slate-400">Расчёт рекомендаций…</div>;
  }

  if (recQ.error) {
    const err: any = recQ.error;
    const status = err?.response?.status;
    const detail = err?.response?.data?.detail;

    if (status === 400 && typeof detail === 'string' && detail.includes('риск-профил')) {
      return (
        <div className="card max-w-2xl">
          <h2 className="font-semibold text-lg mb-2">
            Сначала пройдите тест риск-профиля
          </h2>
          <p className="text-sm text-slate-400 mb-4">
            Рекомендации по структуре портфеля рассчитываются на основе
            вашего профиля риска. Это занимает минуту.
          </p>
          <Link to="/risk-profile" className="btn btn-primary">
            Пройти тест →
          </Link>
        </div>
      );
    }

    return (
      <div className="card text-down">
        Не удалось получить рекомендации: {detail || err?.message || 'ошибка'}
      </div>
    );
  }

  const rec = recQ.data!;
  const targetData = rec.target.map((t) => ({
    name: CLUSTER_LABEL[t.label] ?? t.label,
    value: t.weight,
    label: t.label,
  }));
  const currentData = rec.current
    .filter((c) => c.weight > 0.001)
    .map((c) => ({
      name: CLUSTER_LABEL[c.label] ?? c.label,
      value: c.weight,
      label: c.label,
    }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Рекомендации по структуре портфеля</h1>
          <p className="text-slate-400 text-sm">
            Профиль:{' '}
            <span className="text-slate-200 font-medium">
              {rec.profile_type === 'CONSERVATIVE'
                ? 'Консервативный'
                : rec.profile_type === 'MODERATE'
                ? 'Сбалансированный'
                : 'Агрессивный'}
            </span>{' '}
            · Стоимость портфеля:{' '}
            <span className="font-mono">{formatCurrency(rec.portfolio_value)}</span>
          </p>
        </div>
        <Link to={`/portfolios/${portfolioId}`} className="btn btn-ghost">
          ← К портфелю
        </Link>
      </div>

      {/* Two pie charts side by side */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold">Целевая структура</h2>
            <span className="text-xs text-slate-500">по риск-профилю</span>
          </div>
          <PieBlock data={targetData} />
        </div>
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold">Текущая структура</h2>
            <span className="text-xs text-slate-500">по кластерам</span>
          </div>
          {rec.portfolio_value > 0 ? (
            <PieBlock data={currentData} />
          ) : (
            <div className="text-sm text-slate-400 h-64 flex items-center justify-center text-center">
              Портфель пуст — нечего показать. Используйте целевую
              структуру слева как ориентир для покупок.
            </div>
          )}
        </div>
      </div>

      {/* Deviation table */}
      <div className="card">
        <h2 className="font-semibold mb-3">Отклонения от целевой структуры</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-slate-400 text-xs uppercase">
              <tr>
                <th className="py-2">Кластер</th>
                <th className="text-right">Цель</th>
                <th className="text-right">Сейчас</th>
                <th className="text-right">Δ</th>
              </tr>
            </thead>
            <tbody>
              {rec.deviations.map((d) => {
                const sign =
                  d.delta > 0.001 ? '+' : d.delta < -0.001 ? '−' : '';
                const color =
                  d.delta > 0.02
                    ? 'text-up'
                    : d.delta < -0.02
                    ? 'text-down'
                    : 'text-slate-400';
                return (
                  <tr key={d.label} className="table-row">
                    <td className="py-2">
                      <span className="inline-flex items-center gap-2">
                        <span
                          className="w-3 h-3 rounded-full inline-block"
                          style={{ background: CLUSTER_COLORS[d.label] }}
                        />
                        {CLUSTER_LABEL[d.label] ?? d.label}
                      </span>
                    </td>
                    <td className="text-right font-mono">
                      {(d.target * 100).toFixed(1)}%
                    </td>
                    <td className="text-right font-mono">
                      {(d.current * 100).toFixed(1)}%
                    </td>
                    <td className={`text-right font-mono ${color}`}>
                      {sign}
                      {Math.abs(d.delta * 100).toFixed(1)} п.п.
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Action items */}
      <div className="card">
        <h2 className="font-semibold mb-3">Рекомендованные действия</h2>
        {rec.actions.length === 0 ? (
          <div className="text-sm text-slate-400">
            {rec.portfolio_value > 0
              ? 'Текущая структура уже близка к целевой — действий не требуется.'
              : 'Портфель пуст. Когда вы добавите первые позиции, здесь появятся персональные рекомендации.'}
          </div>
        ) : (
          <div className="space-y-2">
            {rec.actions.map((a, idx) => {
              const verbCls =
                a.action === 'sell'
                  ? 'bg-down/20 text-down'
                  : 'bg-up/20 text-up';
              return (
                <div
                  key={idx}
                  className="border border-surface-300/40 rounded-xl p-3 flex items-start gap-3"
                >
                  <span
                    className={`text-xs font-bold uppercase rounded px-2 py-1 ${verbCls}`}
                  >
                    {a.action === 'sell' ? 'Продать' : 'Купить'}
                  </span>
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <span
                        className="w-3 h-3 rounded-full inline-block"
                        style={{ background: CLUSTER_COLORS[a.cluster_label] }}
                      />
                      <span className="font-medium">
                        {CLUSTER_LABEL[a.cluster_label] ?? a.cluster_label}
                      </span>
                      <span className="text-xs text-slate-500">
                        ({a.amount_pct.toFixed(1)} п.п. ·{' '}
                        {formatCurrency(a.amount_currency)})
                      </span>
                    </div>
                    <div className="text-sm text-slate-300">{a.note}</div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {rec.unclassified_value > 0 && (
        <div className="card border-yellow-500/40 bg-yellow-500/5">
          <h3 className="font-semibold text-yellow-200 mb-2">
            Активы вне кластеризации
          </h3>
          <p className="text-sm text-slate-300">
            В вашем портфеле есть монеты, для которых пока нет назначения
            в текущей кластеризации (она обновляется раз в сутки):
            <span className="ml-1 font-mono">
              {rec.unclassified_coin_ids.join(', ')}
            </span>
            . Их суммарная стоимость{' '}
            <span className="font-mono">
              {formatCurrency(rec.unclassified_value)}
            </span>{' '}
            — учтена отдельно и не входит в проценты в таблице выше.
          </p>
        </div>
      )}
    </div>
  );
}

function PieBlock({
  data,
}: {
  data: { name: string; value: number; label: string }[];
}) {
  if (data.length === 0)
    return (
      <div className="h-64 flex items-center justify-center text-slate-500 text-sm">
        Нет данных
      </div>
    );
  return (
    <div className="h-64">
      <ResponsiveContainer>
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            innerRadius={42}
            outerRadius={92}
            paddingAngle={2}
          >
            {data.map((d, i) => (
              <Cell
                key={i}
                fill={CLUSTER_COLORS[d.label] ?? '#888'}
                stroke="#0b1020"
                strokeWidth={2}
              />
            ))}
          </Pie>
          <Tooltip
            contentStyle={{ background: '#121933', border: '1px solid #25345f' }}
            formatter={(v: number, n) => [`${(v * 100).toFixed(1)}%`, n]}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}
