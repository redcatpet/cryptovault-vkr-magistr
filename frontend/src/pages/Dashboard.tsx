import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { format, parseISO } from 'date-fns';
import { listPortfolios, getSummary, getAnalytics } from '@/api/portfolio';
import { listSecurities, getHistory } from '@/api/market';
import { listRiskGroups } from '@/api/recommendation';
import { getMyProfile } from '@/api/riskProfile';
import { listWatchlist } from '@/api/watchlist';
import StatCard from '@/components/StatCard';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';
import type { RiskGroup } from '@/types';

const RISK_GROUP_META: Record<RiskGroup, { label: string; color: string }> = {
  low: { label: 'Низкий риск', color: '#16a34a' },
  mid: { label: 'Средний риск', color: '#737373' },
  high: { label: 'Высокий риск', color: '#dc2626' },
};

const RISK_GROUP_ORDER: Record<RiskGroup, number> = {
  low: 0,
  mid: 1,
  high: 2,
};

export default function Dashboard() {
  const { data: portfolios = [] } = useQuery({
    queryKey: ['portfolios'],
    queryFn: listPortfolios,
  });

  const summaries = useQuery({
    queryKey: ['portfolios', 'summaries', portfolios.map((p) => p.id).join(',')],
    queryFn: async () => Promise.all(portfolios.map((p) => getSummary(p.id))),
    enabled: portfolios.length > 0,
  });

  const { data: topSecAll = [], isFetching: topFetching, error: topError } = useQuery({
    queryKey: ['market', 'securities', 'top'],
    queryFn: () => listSecurities({ limit: 50 }),
    staleTime: 60_000,
    retry: (failureCount, error: any) => {
      if (failureCount >= 3) return false;
      const s = error?.response?.status;
      return s === 503 || s === 502 || !s;
    },
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 8_000),
  });
  const topSec = topSecAll.slice(0, 10);

  const { data: watchlist = [] } = useQuery({
    queryKey: ['watchlist'],
    queryFn: listWatchlist,
  });

  const { data: riskProfile } = useQuery({
    queryKey: ['risk-profile', 'me'],
    queryFn: getMyProfile,
    staleTime: 5 * 60_000,
  });

  // --- Sberbank — most liquid Russian stock, treated as a market proxy ---
  const { data: bechmarkHistory } = useQuery({
    queryKey: ['market', 'history', 'SBER', 180],
    queryFn: () => getHistory('SBER', 180),
    staleTime: 5 * 60_000,
  });

  // --- Portfolio value time series (use the first portfolio for now) ---
  const firstPortfolioId = portfolios[0]?.id;
  const { data: analytics } = useQuery({
    queryKey: ['portfolio', firstPortfolioId, 'analytics', 90],
    queryFn: () => getAnalytics(firstPortfolioId!, 90),
    enabled: !!firstPortfolioId,
    staleTime: 5 * 60_000,
  });

  // --- Risk-group distribution across the analysable universe ---
  const { data: riskGroupsData } = useQuery({
    queryKey: ['risk-groups'],
    queryFn: listRiskGroups,
    staleTime: 5 * 60_000,
  });

  const totalValue = summaries.data?.reduce((s, x) => s + x.market_value, 0) ?? 0;
  const totalCost = summaries.data?.reduce((s, x) => s + x.total_cost, 0) ?? 0;
  const pnl = totalValue - totalCost;
  const pnlPct = totalCost > 0 ? (pnl / totalCost) * 100 : 0;
  const riskQ33 = riskGroupsData?.q33 != null ? riskGroupsData.q33 * 100 : null;
  const riskQ67 = riskGroupsData?.q67 != null ? riskGroupsData.q67 * 100 : null;
  const riskChartData = (riskGroupsData?.items ?? []).map((it) => ({
    ticker: it.ticker,
    vol: it.volatility_annualised * 100,
    group: it.risk_group,
  })).sort((a, b) => {
    const groupDiff = RISK_GROUP_ORDER[a.group] - RISK_GROUP_ORDER[b.group];
    if (groupDiff !== 0) return groupDiff;
    return a.vol - b.vol || a.ticker.localeCompare(b.ticker);
  });
  const riskGroupBreaks = riskChartData
    .map((it, index) => ({ group: it.group, index }))
    .filter((it, index, arr) => index > 0 && it.group !== arr[index - 1].group)
    .map((it) => it.index);
  const riskLegendSegments = (['low', 'mid', 'high'] as RiskGroup[])
    .map((group) => ({
      group,
      count: riskChartData.filter((it) => it.group === group).length,
    }))
    .filter((it) => it.count > 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="h-page">Обзор</h1>
        <p className="text-neutral-500 text-sm mt-1">Сводка по портфелям и рынку</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Стоимость портфеля" value={formatCurrency(totalValue)} />
        <StatCard label="Вложено" value={formatCurrency(totalCost)} />
        <StatCard
          label="Нереализованная прибыль/убыток"
          value={formatCurrency(pnl)}
          delta={formatPercent(pnlPct)}
          deltaClass={pnlColor(pnl)}
        />
        <StatCard label="Портфелей" value={String(portfolios.length)} />
      </div>

      {/* Two side-by-side charts: portfolio value + IMOEX index */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <div className="h-section">Стоимость портфеля, 90 дней</div>
            {analytics?.value_series && analytics.value_series.length > 0 && (
              <div className="text-2xs text-neutral-500 font-mono">
                {formatCurrency(
                  analytics.value_series[analytics.value_series.length - 1].value,
                )}
              </div>
            )}
          </div>
          <div className="h-48">
            {analytics?.value_series && analytics.value_series.length > 1 ? (
              <ResponsiveContainer>
                <AreaChart
                  data={analytics.value_series.map((p) => ({
                    date: p.timestamp,
                    value: p.value,
                  }))}
                  margin={{ top: 5, right: 5, left: 0, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="portfolioGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#0a0a0a" stopOpacity={0.15} />
                      <stop offset="100%" stopColor="#0a0a0a" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#f5f5f5" />
                  <XAxis
                    dataKey="date"
                    tick={{ fontSize: 10, fill: '#737373' }}
                    tickFormatter={(d) => {
                      try { return format(parseISO(d), 'dd.MM'); } catch { return d; }
                    }}
                    minTickGap={50}
                  />
                  <YAxis
                    tick={{ fontSize: 10, fill: '#737373' }}
                    width={70}
                    domain={['auto', 'auto']}
                  />
                  <Tooltip
                    contentStyle={{ background: '#fff', border: '1px solid #e5e5e5', fontSize: 12 }}
                    formatter={(v: number) => formatCurrency(v)}
                  />
                  <Area
                    type="monotone"
                    dataKey="value"
                    stroke="#0a0a0a"
                    strokeWidth={1.5}
                    fill="url(#portfolioGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-sm text-neutral-500 h-full flex items-center justify-center text-center">
                {portfolios.length === 0
                  ? 'Добавьте портфель и позиции, чтобы увидеть динамику стоимости.'
                  : 'Недостаточно исторических данных для графика.'}
              </div>
            )}
          </div>
        </div>

        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <div className="h-section">Бенчмарк рынка — Сбербанк (SBER), 180 дней</div>
            {bechmarkHistory && bechmarkHistory.candles.length > 0 && (
              <div className="text-2xs text-neutral-500 font-mono">
                {formatCurrency(
                  bechmarkHistory.candles[bechmarkHistory.candles.length - 1].close,
                  'RUB',
                )}
              </div>
            )}
          </div>
          <div className="h-48">
            {bechmarkHistory && bechmarkHistory.candles.length > 1 ? (
              <ResponsiveContainer>
                <AreaChart
                  data={bechmarkHistory.candles.map((c) => ({
                    date: c.date,
                    value: c.close,
                  }))}
                  margin={{ top: 5, right: 5, left: 0, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="imoexGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#0a0a0a" stopOpacity={0.12} />
                      <stop offset="100%" stopColor="#0a0a0a" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#f5f5f5" />
                  <XAxis
                    dataKey="date"
                    tick={{ fontSize: 10, fill: '#737373' }}
                    tickFormatter={(d) => {
                      try { return format(parseISO(d as any), 'dd.MM'); } catch { return d as any; }
                    }}
                    minTickGap={50}
                  />
                  <YAxis
                    tick={{ fontSize: 10, fill: '#737373' }}
                    width={70}
                    domain={['auto', 'auto']}
                  />
                  <Tooltip
                    contentStyle={{ background: '#fff', border: '1px solid #e5e5e5', fontSize: 12 }}
                  />
                  <Area
                    type="monotone"
                    dataKey="value"
                    stroke="#0a0a0a"
                    strokeWidth={1.5}
                    fill="url(#imoexGrad)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-sm text-neutral-500 h-full flex items-center justify-center">
                Нет данных.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Risk-group distribution */}
      {riskGroupsData && riskGroupsData.total > 0 && (
        <div className="card">
          <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
            <div className="h-section">
              Распределение волатильности по риск-группам (Индекс МосБиржи)
            </div>
            <div className="text-xs text-neutral-500">
              Бумаг в выборке: <span className="num">{riskGroupsData.total}</span>
            </div>
          </div>
          <div
            className="mb-3 flex gap-0 text-xs"
            style={{ marginLeft: 78, marginRight: 18 }}
          >
            {riskLegendSegments.map(({ group, count }, index) => {
              const range =
                group === 'low'
                  ? `до ${riskQ33 != null ? `${riskQ33.toFixed(1)}%` : 'первой границы'}`
                  : group === 'mid'
                  ? riskQ33 != null && riskQ67 != null
                    ? `${riskQ33.toFixed(1)}–${riskQ67.toFixed(1)}%`
                    : 'между границами'
                  : `выше ${riskQ67 != null ? `${riskQ67.toFixed(1)}%` : 'второй границы'}`;

              return (
                <div
                  key={group}
                  className={`flex min-w-0 items-center gap-2 border border-neutral-200 px-2 py-1.5 ${
                    index === 0 ? 'rounded-l-sm' : 'border-l-0'
                  } ${index === riskLegendSegments.length - 1 ? 'rounded-r-sm' : ''}`}
                  style={{ flexGrow: count, flexBasis: 0 }}
                >
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{ background: RISK_GROUP_META[group].color }}
                  />
                  <span className="truncate font-medium text-neutral-900">
                    {RISK_GROUP_META[group].label}
                  </span>
                  <span className="truncate text-neutral-500">{range}</span>
                </div>
              );
            })}
          </div>
          <div
            className="mb-1 text-xs text-neutral-500"
            style={{ marginLeft: 78 }}
          >
            Годовая волатильность, %
          </div>
          <div className="h-56">
            <div className="relative h-full">
              <ResponsiveContainer>
                <BarChart
                  data={riskChartData}
                  margin={{ top: 5, right: 18, left: 28, bottom: 0 }}
                >
                  <CartesianGrid stroke="#f5f5f5" />
                  <XAxis dataKey="ticker" tick={{ fontSize: 10, fill: '#737373' }} interval={0} angle={-30} textAnchor="end" height={50} />
                  <YAxis
                  tick={{ fontSize: 10, fill: '#737373' }}
                  width={50}
                  tickFormatter={(v) => `${v.toFixed(0)}%`}
                />
                  <Tooltip
                    contentStyle={{ background: '#fff', border: '1px solid #e5e5e5', fontSize: 12 }}
                    formatter={(v: number, _name, item: any) => [
                      `${v.toFixed(2)}%`,
                      RISK_GROUP_META[item?.payload?.group as RiskGroup]?.label ?? 'Волатильность',
                    ]}
                    labelFormatter={(l) => `Тикер: ${l}`}
                  />
                  <Bar dataKey="vol">
                    {riskChartData.map((it) => (
                      <Cell
                        key={it.ticker}
                        fill={RISK_GROUP_META[it.group as RiskGroup].color}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              {riskGroupBreaks.map((breakIndex) => {
                const chartLeftPx = 78;
                const chartRightPx = 18;
                const left = `calc(${chartLeftPx}px + (100% - ${chartLeftPx + chartRightPx}px) * ${breakIndex / riskChartData.length})`;
                return (
                  <div
                    key={breakIndex}
                    className="pointer-events-none absolute top-[5px] bottom-[50px] w-px bg-neutral-300"
                    style={{ left }}
                  />
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Risk-profile widget — link or "take the test" prompt */}
      <Link
        to="/risk-profile"
        className={`card flex items-center justify-between transition hover:bg-neutral-50 ${
          riskProfile === null ? 'border-l-2 border-l-down' : ''
        }`}
      >
        <div className="flex items-start gap-3">
          <div>
            <div className="h-section">Ваш риск-профиль</div>
            <div className="text-lg font-semibold text-neutral-900 mt-0.5">
              {riskProfile === undefined
                ? '—'
                : riskProfile === null
                ? 'Не пройден'
                : riskProfile.profile_type === 'CONSERVATIVE'
                ? 'Консервативный'
                : riskProfile.profile_type === 'MODERATE'
                ? 'Сбалансированный'
                : 'Агрессивный'}
            </div>
            {riskProfile && (
              <div className="text-xs text-neutral-500 mt-0.5">
                Балл {riskProfile.score} / 39
              </div>
            )}
            {riskProfile === null && (
              <div className="text-xs text-neutral-600 mt-1 max-w-md">
                Пройдите 7-вопросный тест, чтобы получать персональные
                рекомендации по структуре портфеля.
              </div>
            )}
          </div>
        </div>
        <span className="text-sm font-medium text-neutral-900 whitespace-nowrap underline-offset-2 hover:underline">
          {riskProfile ? 'Открыть →' : 'Пройти тест →'}
        </span>
      </Link>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="h-section">Ваши портфели</h2>
            <Link to="/portfolios" className="text-sm text-neutral-900 hover:underline">
              Все →
            </Link>
          </div>
          {portfolios.length === 0 ? (
            <div className="text-sm text-neutral-500">
              У вас пока нет портфелей.{' '}
              <Link to="/portfolios" className="text-neutral-900 underline">
                Создать первый
              </Link>
              .
            </div>
          ) : (
            <div className="divide-y divide-neutral-200">
              {portfolios.map((p, idx) => {
                const s = summaries.data?.[idx];
                return (
                  <Link
                    key={p.id}
                    to={`/portfolios/${p.id}`}
                    className="flex items-center justify-between py-2.5 hover:bg-neutral-50 px-2"
                  >
                    <div>
                      <div className="font-medium text-neutral-900">{p.name}</div>
                      <div className="text-xs text-neutral-500">
                        {p.description ?? 'без описания'}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="num font-medium">
                        {s ? formatCurrency(s.market_value) : '—'}
                      </div>
                      <div className={`text-xs num ${pnlColor(s?.unrealized_pnl_percent)}`}>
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
            <h2 className="h-section">Избранное</h2>
            <Link to="/watchlist" className="text-sm text-neutral-900 hover:underline">
              Все →
            </Link>
          </div>
          {watchlist.length === 0 ? (
            <div className="text-sm text-neutral-500">
              Добавьте активы из раздела «Рынок».
            </div>
          ) : (
            <div className="divide-y divide-neutral-200">
              {watchlist.slice(0, 5).map((w) => (
                <Link
                  key={w.id}
                  to={`/securities/${w.ticker}`}
                  className="flex items-center justify-between py-2.5 hover:bg-neutral-50 px-2"
                >
                  <div>
                    <div className="ticker text-sm">{w.ticker}</div>
                    <div className="text-xs text-neutral-500">{w.name}</div>
                  </div>
                  <div className="text-right">
                    <div className="num font-medium">{formatCurrency(w.current_price)}</div>
                    <div className={`text-xs num ${pnlColor(w.price_change_percentage_24h)}`}>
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
          <h2 className="h-section flex items-center gap-2">
            Топ по обороту дня
            {topFetching && topSec.length > 0 && (
              <span className="w-2 h-2 rounded-full bg-neutral-400 animate-pulse" />
            )}
          </h2>
          <Link to="/market" className="text-sm text-neutral-900 hover:underline">
            Открыть рынок →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th className="text-left">Тикер</th>
                <th className="text-left">Название</th>
                <th className="text-right">Цена, ₽</th>
                <th className="text-right">Δ к закр.</th>
                <th className="text-right">Объём, ₽</th>
              </tr>
            </thead>
            <tbody>
              {topSec.length === 0 && topFetching && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-neutral-500 text-sm">
                    Загрузка…
                  </td>
                </tr>
              )}
              {topSec.length === 0 && !topFetching && topError && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-neutral-500 text-sm">
                    Не удалось получить данные MOEX. Попробуем снова через минуту.
                  </td>
                </tr>
              )}
              {topSec.map((s) => {
                const changePct =
                  s.price != null && s.prev_price && s.prev_price > 0
                    ? ((s.price - s.prev_price) / s.prev_price) * 100
                    : null;
                return (
                  <tr key={s.ticker} className="table-row">
                    <td className="py-2">
                      <Link to={`/securities/${s.ticker}`} className="ticker hover:underline">
                        {s.ticker}
                      </Link>
                    </td>
                    <td className="text-neutral-900">{s.short_name ?? s.ticker}</td>
                    <td className="text-right num">{formatCurrency(s.price)}</td>
                    <td className={`text-right num ${pnlColor(changePct)}`}>
                      {formatPercent(changePct)}
                    </td>
                    <td className="text-right num">{formatCurrency(s.value_today)}</td>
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
