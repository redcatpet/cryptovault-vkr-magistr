import { FormEvent, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { format } from 'date-fns';
import {
  createTransaction,
  deleteTransaction,
  getAnalytics,
  getSummary,
  listTransactions,
} from '@/api/portfolio';
import { getSecurity, searchSecurities } from '@/api/market';
import { formatCurrency, formatNumber, formatPercent, pnlColor } from '@/lib/format';
import StatCard from '@/components/StatCard';
import type { SecuritySearchResult, TransactionType } from '@/types';

const PIE_COLORS = ['#3a81f3', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#14b8a6', '#ec4899', '#64748b'];
const VALUE_WINDOWS = [7, 14, 30, 90, 180];

export default function PortfolioDetail() {
  const { portfolioId: raw } = useParams();
  const portfolioId = Number(raw);
  const qc = useQueryClient();
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedSecurity, setSelectedSecurity] =
    useState<SecuritySearchResult | null>(null);
  const [txType, setTxType] = useState<TransactionType>('BUY');
  const [quantity, setQuantity] = useState('');
  const [price, setPrice] = useState('');
  const [fee, setFee] = useState('0');
  const [executedAt, setExecutedAt] = useState(() =>
    new Date().toISOString().slice(0, 16),
  );
  const [selectingTicker, setSelectingTicker] = useState<string | null>(null);
  const [valueWindowDays, setValueWindowDays] = useState(30);

  const summary = useQuery({
    queryKey: ['portfolio', portfolioId, 'summary'],
    queryFn: () => getSummary(portfolioId),
  });
  const txs = useQuery({
    queryKey: ['portfolio', portfolioId, 'transactions'],
    queryFn: () => listTransactions(portfolioId),
  });
  const analytics = useQuery({
    queryKey: ['portfolio', portfolioId, 'analytics', valueWindowDays],
    queryFn: () => getAnalytics(portfolioId, valueWindowDays),
  });
  const securitySearch = useQuery({
    queryKey: ['market', 'search', searchTerm.trim()],
    queryFn: () => searchSecurities(searchTerm.trim()),
    enabled: searchTerm.trim().length >= 2,
    staleTime: 60_000,
  });

  const addTxMut = useMutation({
    mutationFn: () => {
      if (!selectedSecurity) throw new Error('Выберите акцию из списка');
      if (isExitOperation && Number(quantity) > maxAvailable) {
        throw new Error(`В портфеле только ${formatNumber(maxAvailable, 0)} шт. ${selectedSecurity.ticker}`);
      }
      return createTransaction(portfolioId, {
        ticker: selectedSecurity.ticker,
        name:
          selectedSecurity.short_name ||
          selectedSecurity.name ||
          selectedSecurity.ticker,
        tx_type: txType,
        quantity: Number(quantity),
        price: Number(price),
        fee: Number(fee || 0),
        executed_at: new Date(executedAt).toISOString(),
      });
    },
    onSuccess: async () => {
      setSearchTerm('');
      setSelectedSecurity(null);
      setTxType('BUY');
      setQuantity('');
      setPrice('');
      setFee('0');
      setExecutedAt(new Date().toISOString().slice(0, 16));
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['portfolio', portfolioId] }),
        qc.invalidateQueries({ queryKey: ['portfolios'] }),
      ]);
    },
  });

  const delMut = useMutation({
    mutationFn: (txId: number) => deleteTransaction(portfolioId, txId),
    onSuccess: () => qc.invalidateQueries(),
  });

  const chooseSecurity = async (security: SecuritySearchResult) => {
    setSelectingTicker(security.ticker);
    setSelectedSecurity(security);
    setSearchTerm(`${security.ticker} ${security.short_name ?? security.name ?? ''}`.trim());
    try {
      const detail = await getSecurity(security.ticker);
      if (detail.price !== null && detail.price !== undefined) {
        setPrice(String(detail.price));
      }
    } finally {
      setSelectingTicker(null);
    }
  };

  const submitTransaction = (event: FormEvent) => {
    event.preventDefault();
    if (!Number(quantity) || !Number.isInteger(Number(quantity))) {
      addTxMut.reset();
      return;
    }
    addTxMut.mutate();
  };

  if (summary.isLoading) return <div>Загрузка портфеля...</div>;
  if (summary.isError) return <div className="text-down">Портфель не найден</div>;

  const s = summary.data!;
  const isExitOperation = txType === 'SELL' || txType === 'TRANSFER_OUT';
  const selectedHolding = selectedSecurity
    ? s.holdings.find((h) => h.ticker === selectedSecurity.ticker)
    : null;
  const maxAvailable = selectedHolding?.quantity ?? 0;
  const allocations = s.holdings.map((h, i) => ({
    name: h.ticker,
    value: h.market_value ?? 0,
    fill: PIE_COLORS[i % PIE_COLORS.length],
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{s.portfolio.name}</h1>
          <p className="text-slate-500 text-sm">{s.portfolio.description ?? ''}</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <Link
            to={`/portfolios/${portfolioId}/recommendation`}
            className="btn btn-primary"
          >
            Рекомендации
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Стоимость" value={formatCurrency(s.market_value)} icon="💰" />
        <StatCard label="Вложено" value={formatCurrency(s.total_cost)} icon="📥" />
        <StatCard
          label="Прибыль/убыток"
          value={formatCurrency(s.unrealized_pnl)}
          delta={formatPercent(s.unrealized_pnl_percent)}
          deltaClass={pnlColor(s.unrealized_pnl)}
          icon={s.unrealized_pnl >= 0 ? '📈' : '📉'}
        />
        <StatCard label="Активов" value={String(s.holdings.length)} icon="🧩" />
      </div>

      <div className="card">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <h2 className="font-semibold">Стоимость портфеля во времени</h2>
            <p className="text-sm text-neutral-500 mt-1">
              Динамика стоимости по данным MOEX за выбранный период.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {VALUE_WINDOWS.map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => setValueWindowDays(w)}
                className={`btn ${valueWindowDays === w ? 'btn-primary' : 'btn-ghost'}`}
              >
                {w}д
              </button>
            ))}
          </div>
        </div>
        <div className="h-72">
          {analytics.isLoading ? (
            <div className="text-sm text-neutral-500 h-full flex items-center justify-center">
              Загрузка графика...
            </div>
          ) : analytics.data?.value_series && analytics.data.value_series.length > 1 ? (
            <ResponsiveContainer>
              <AreaChart
                data={analytics.data.value_series.map((p) => ({
                  date: p.timestamp,
                  value: p.value,
                }))}
                margin={{ top: 8, right: 16, bottom: 0, left: 0 }}
              >
                <defs>
                  <linearGradient id="portfolioDetailValueFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#16a34a" stopOpacity={0.25} />
                    <stop offset="100%" stopColor="#16a34a" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#f5f5f5" />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 10, fill: '#737373' }}
                  tickFormatter={(d: string) => {
                    try { return format(new Date(d), 'dd.MM'); } catch { return d; }
                  }}
                  minTickGap={50}
                />
                <YAxis
                  tick={{ fontSize: 10, fill: '#737373' }}
                  width={82}
                  domain={['dataMin', 'dataMax']}
                  tickFormatter={(v: number) => formatCurrency(Number(v))}
                />
                <Tooltip
                  contentStyle={{
                    background: '#ffffff',
                    border: '1px solid #d4d4d4',
                    color: '#171717',
                    fontSize: 12,
                  }}
                  labelFormatter={(d) => {
                    try { return format(new Date(d as string), 'dd.MM.yyyy'); } catch { return String(d); }
                  }}
                  formatter={(v: number) => [formatCurrency(v), 'Стоимость']}
                />
                <Area
                  type="monotone"
                  dataKey="value"
                  stroke="#16a34a"
                  strokeWidth={2}
                  fill="url(#portfolioDetailValueFill)"
                />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <div className="text-sm text-neutral-500 h-full flex items-center justify-center text-center">
              Недостаточно исторических данных для графика.
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card lg:col-span-2">
          <h2 className="font-semibold mb-3">Позиции</h2>
          {s.holdings.length === 0 ? (
            <div className="text-sm text-slate-500">
              В портфеле пока нет позиций. Найдите акцию и добавьте сделку в форме ниже.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-slate-500 text-xs uppercase">
                  <tr>
                    <th className="py-2">Актив</th>
                    <th className="text-right">Кол-во</th>
                    <th className="text-right">Ср. цена</th>
                    <th className="text-right">Цена</th>
                    <th className="text-right">Стоимость</th>
                    <th className="text-right">Прибыль/убыток</th>
                    <th className="text-right">Доля</th>
                  </tr>
                </thead>
                <tbody>
                  {s.holdings.map((h) => (
                    <tr key={h.id} className="table-row">
                      <td className="py-2">
                        <Link to={`/securities/${h.ticker}`} className="hover:underline">
                          <span className="ticker">{h.ticker}</span>{' '}
                          <span className="text-neutral-500">{h.name}</span>
                        </Link>
                      </td>
                      <td className="text-right font-mono">{formatNumber(h.quantity, 0)}</td>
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
                    contentStyle={{
                      background: '#ffffff',
                      border: '1px solid #d4d4d4',
                      color: '#171717',
                    }}
                    itemStyle={{ color: '#171717' }}
                    labelStyle={{ color: '#171717' }}
                    formatter={(v: number, name) => [formatCurrency(v), name]}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="text-sm text-slate-500">Нет данных</div>
          )}
        </div>
      </div>

      <form onSubmit={submitTransaction} className="card space-y-4">
        <div>
          <h2 className="font-semibold">Добавить акцию в портфель</h2>
          <p className="text-sm text-neutral-500 mt-1">
            Найдите бумагу MOEX по тикеру или названию и сразу запишите сделку.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-[1.4fr_0.8fr_0.8fr_0.8fr_0.8fr] gap-3">
          <div className="relative">
            <label className="label">Акция</label>
            {isExitOperation ? (
              <select
                className="input"
                value={selectedSecurity?.ticker ?? ''}
                disabled={s.holdings.length === 0}
                onChange={(e) => {
                  const holding = s.holdings.find((h) => h.ticker === e.target.value);
                  if (!holding) {
                    setSelectedSecurity(null);
                    setPrice('');
                    return;
                  }
                  setSelectedSecurity({
                    ticker: holding.ticker,
                    short_name: holding.name,
                    name: holding.name,
                  });
                  setSearchTerm(`${holding.ticker} ${holding.name}`);
                  setPrice(String(holding.current_price ?? holding.avg_buy_price));
                  setQuantity('');
                }}
              >
                <option value="">
                  {s.holdings.length === 0
                    ? 'В портфеле нет акций для продажи'
                    : 'Выберите позицию из портфеля'}
                </option>
                {s.holdings.map((holding) => (
                  <option key={holding.ticker} value={holding.ticker}>
                    {holding.ticker} — {holding.name} ({formatNumber(holding.quantity, 0)} шт.)
                  </option>
                ))}
              </select>
            ) : (
              <>
                <input
                  className="input"
                  value={searchTerm}
                  onChange={(e) => {
                    setSearchTerm(e.target.value);
                    setSelectedSecurity(null);
                  }}
                  placeholder="Например: SBER или Газпром"
                />
                {searchTerm.trim().length >= 2 && !selectedSecurity && (
                  <div className="absolute z-20 mt-1 w-full bg-white border border-neutral-200 rounded-sm shadow-sm max-h-64 overflow-y-auto">
                    {securitySearch.isLoading && (
                      <div className="px-3 py-2 text-sm text-neutral-500">Поиск…</div>
                    )}
                    {securitySearch.data?.map((security) => (
                      <button
                        type="button"
                        key={security.ticker}
                        className="w-full text-left px-3 py-2 hover:bg-neutral-50 border-b border-neutral-100 last:border-b-0"
                        onClick={() => chooseSecurity(security)}
                      >
                        <span className="ticker">{security.ticker}</span>{' '}
                        <span className="text-sm text-neutral-700">
                          {security.short_name || security.name}
                        </span>
                        {selectingTicker === security.ticker && (
                          <span className="text-xs text-neutral-500 ml-2">цена…</span>
                        )}
                      </button>
                    ))}
                    {securitySearch.data && securitySearch.data.length === 0 && (
                      <div className="px-3 py-2 text-sm text-neutral-500">
                        Бумаги не найдены
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </div>

          <div>
            <label className="label">Операция</label>
            <select
              className="input"
              value={txType}
              onChange={(e) => {
                setTxType(e.target.value as TransactionType);
                setSelectedSecurity(null);
                setSearchTerm('');
                setQuantity('');
                setPrice('');
              }}
            >
              <option value="BUY">Покупка</option>
              <option value="SELL">Продажа</option>
              <option value="TRANSFER_IN">Ввод</option>
              <option value="TRANSFER_OUT">Вывод</option>
            </select>
          </div>

          <div>
            <label className="label">Количество</label>
            <input
              className="input"
              type="number"
              min="1"
              max={isExitOperation ? maxAvailable || undefined : undefined}
              step="1"
              inputMode="numeric"
              pattern="[0-9]*"
              value={quantity}
              onChange={(e) => {
                const next = e.target.value;
                if (!/^\d*$/.test(next)) return;
                if (isExitOperation && Number(next) > maxAvailable) {
                  setQuantity(String(Math.trunc(maxAvailable)));
                  return;
                }
                setQuantity(next);
              }}
              placeholder="0"
              required
            />
            <p className="text-xs text-neutral-500 mt-1">
              {isExitOperation && selectedHolding
                ? `Доступно: ${formatNumber(maxAvailable, 0)} шт.`
                : 'Только целое количество ценных бумаг.'}
            </p>
          </div>

          <div>
            <label className="label">Цена, ₽</label>
            <input
              className="input"
              type="number"
              min="0"
              step="0.01"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              placeholder="0,00"
              required
            />
          </div>

          <div>
            <label className="label">Комиссия, ₽</label>
            <input
              className="input"
              type="number"
              min="0"
              step="0.01"
              value={fee}
              onChange={(e) => setFee(e.target.value)}
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-[220px_1fr] gap-3 items-end">
          <div>
            <label className="label">Дата сделки</label>
            <input
              className="input"
              type="datetime-local"
              value={executedAt}
              onChange={(e) => setExecutedAt(e.target.value)}
              required
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              className="btn btn-primary"
              disabled={
                !selectedSecurity ||
                !quantity ||
                !Number.isInteger(Number(quantity)) ||
                Number(quantity) <= 0 ||
                (isExitOperation && Number(quantity) > maxAvailable) ||
                !price ||
                addTxMut.isPending
              }
            >
              {addTxMut.isPending ? 'Добавление…' : 'Добавить сделку'}
            </button>
            {selectedSecurity && (
              <div className="text-sm text-neutral-500">
                Выбрано:{' '}
                <span className="ticker text-neutral-900">
                  {selectedSecurity.ticker}
                </span>
              </div>
            )}
            {addTxMut.error && (
              <div className="text-sm text-down">
                {(addTxMut.error as any)?.response?.data?.detail ??
                  (addTxMut.error as Error).message ??
                  'Не удалось добавить сделку'}
              </div>
            )}
          </div>
        </div>
      </form>

      <div className="card">
        <h2 className="font-semibold mb-3">История транзакций</h2>
        {txs.data && txs.data.length === 0 ? (
          <div className="text-sm text-slate-500">Транзакций пока нет.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-slate-500 text-xs uppercase">
                <tr>
                  <th className="py-2">Дата</th>
                  <th>Тип</th>
                  <th>Актив</th>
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
                      <Link to={`/securities/${t.ticker}`} className="hover:underline">
                        <span className="ticker">{t.ticker}</span>{' '}
                        <span className="text-neutral-500">{t.name}</span>
                      </Link>
                    </td>
                    <td className="text-right font-mono">{formatNumber(t.quantity, 0)}</td>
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
