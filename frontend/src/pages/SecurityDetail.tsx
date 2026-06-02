import { FormEvent, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { format, parseISO } from 'date-fns';

import { getSecurity, getHistory } from '@/api/market';
import { listPortfolios, createTransaction } from '@/api/portfolio';
import { createAlert } from '@/api/alerts';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';

const WINDOWS: { label: string; days: number }[] = [
  { label: '1М', days: 30 },
  { label: '3М', days: 90 },
  { label: '6М', days: 180 },
  { label: '1Г', days: 365 },
];

export default function SecurityDetail() {
  const { ticker: raw } = useParams();
  const ticker = (raw ?? '').toUpperCase();
  const qc = useQueryClient();

  const [days, setDays] = useState(180);

  const detailQ = useQuery({
    queryKey: ['security', ticker],
    queryFn: () => getSecurity(ticker),
    enabled: !!ticker,
    staleTime: 60_000,
  });

  const historyQ = useQuery({
    queryKey: ['security', ticker, 'history', days],
    queryFn: () => getHistory(ticker, days),
    enabled: !!ticker,
    staleTime: 60_000,
  });

  const portfoliosQ = useQuery({ queryKey: ['portfolios'], queryFn: listPortfolios });

  // --- Add transaction form ---
  const [txOpen, setTxOpen] = useState(false);
  const [portfolioId, setPortfolioId] = useState<number | null>(null);
  const [qty, setQty] = useState('');
  const [price, setPrice] = useState('');
  const txMut = useMutation({
    mutationFn: () => {
      if (!portfolioId) throw new Error('Выберите портфель');
      const detail = detailQ.data;
      return createTransaction(portfolioId, {
        ticker,
        name: detail?.short_name ?? detail?.full_name ?? ticker,
        tx_type: 'BUY',
        quantity: Number(qty),
        price: Number(price),
        executed_at: new Date().toISOString(),
      });
    },
    onSuccess: () => {
      setTxOpen(false);
      setQty('');
      setPrice('');
      qc.invalidateQueries({ queryKey: ['portfolios'] });
    },
  });
  const submitTx = (e: FormEvent) => {
    e.preventDefault();
    txMut.mutate();
  };

  // --- Add alert form ---
  const [alertOpen, setAlertOpen] = useState(false);
  const [alertPrice, setAlertPrice] = useState('');
  const [alertCond, setAlertCond] = useState<'ABOVE' | 'BELOW'>('ABOVE');
  const alertMut = useMutation({
    mutationFn: () => {
      const detail = detailQ.data;
      return createAlert({
        ticker,
        name: detail?.short_name ?? detail?.full_name ?? ticker,
        condition: alertCond,
        threshold_price: Number(alertPrice),
      });
    },
    onSuccess: () => {
      setAlertOpen(false);
      setAlertPrice('');
    },
  });

  if (detailQ.isLoading) {
    return <div className="text-neutral-500">Загрузка…</div>;
  }
  if (detailQ.isError || !detailQ.data) {
    return (
      <div className="card text-down">
        Не удалось загрузить данные по {ticker}.
      </div>
    );
  }

  const d = detailQ.data;
  const changePct =
    d.price != null && d.prev_price && d.prev_price > 0
      ? ((d.price - d.prev_price) / d.prev_price) * 100
      : null;

  const chart =
    historyQ.data?.candles.map((c) => ({
      date: c.date,
      price: c.close,
    })) ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="h-page flex items-baseline gap-3">
            <span className="ticker text-2xl">{ticker}</span>
            <span className="text-base font-normal text-neutral-500">
              {d.short_name ?? d.full_name}
            </span>
          </h1>
          <p className="text-xs text-neutral-500 mt-1">
            ISIN {d.isin ?? '—'} · лот {d.lot_size ?? '—'} · {d.currency}
          </p>
        </div>
        <Link to="/market" className="btn btn-ghost">← К рынку</Link>
      </div>

      {/* Price summary */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="card-tight">
          <div className="h-section">Цена</div>
          <div className="num-lg">{formatCurrency(d.price)}</div>
          {changePct !== null && (
            <div className={`text-xs num mt-0.5 ${pnlColor(changePct)}`}>
              {formatPercent(changePct)} к закрытию
            </div>
          )}
        </div>
        <div className="card-tight">
          <div className="h-section">Открытие</div>
          <div className="num-lg">{formatCurrency(d.open)}</div>
        </div>
        <div className="card-tight">
          <div className="h-section">Диапазон дня</div>
          <div className="num">
            {formatCurrency(d.low)} — {formatCurrency(d.high)}
          </div>
        </div>
        <div className="card-tight">
          <div className="h-section">Объём, ₽</div>
          <div className="num-lg">{formatCurrency(d.value_today)}</div>
        </div>
      </div>

      {/* Price chart */}
      <div className="card">
        <div className="flex items-center justify-between mb-3">
          <div className="h-section">Динамика цены</div>
          <div className="flex gap-1">
            {WINDOWS.map((w) => (
              <button
                key={w.days}
                onClick={() => setDays(w.days)}
                className={`text-xs px-2 py-1 rounded-sm ${
                  days === w.days
                    ? 'bg-neutral-900 text-white'
                    : 'text-neutral-700 hover:bg-neutral-100'
                }`}
              >
                {w.label}
              </button>
            ))}
          </div>
        </div>
        <div className="h-64">
          {chart.length > 1 ? (
            <ResponsiveContainer>
              <LineChart data={chart} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#f5f5f5" />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 11, fill: '#737373' }}
                  tickFormatter={(d) => {
                    try {
                      return format(parseISO(d), 'dd.MM');
                    } catch {
                      return d;
                    }
                  }}
                  minTickGap={40}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: '#737373' }}
                  domain={['auto', 'auto']}
                  width={70}
                />
                <Tooltip
                  contentStyle={{
                    background: '#fff',
                    border: '1px solid #e5e5e5',
                    fontSize: 12,
                  }}
                  formatter={(v: number) => formatCurrency(v, 'RUB')}
                />
                <Line type="monotone" dataKey="price" stroke="#0a0a0a" strokeWidth={1.5} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="text-sm text-neutral-500 h-full flex items-center justify-center">
              Нет данных за выбранный период.
            </div>
          )}
        </div>
      </div>

      {/* Add transaction + alert */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <div className="h-section">Добавить позицию в портфель</div>
            <button
              className="btn btn-ghost text-xs"
              onClick={() => setTxOpen((s) => !s)}
            >
              {txOpen ? 'Скрыть' : '+'}
            </button>
          </div>
          {txOpen && (
            <form onSubmit={submitTx} className="space-y-3">
              <div>
                <label className="label">Портфель</label>
                <select
                  className="input"
                  value={portfolioId ?? ''}
                  onChange={(e) => setPortfolioId(Number(e.target.value) || null)}
                  required
                >
                  <option value="">— выберите —</option>
                  {portfoliosQ.data?.map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="label">Количество</label>
                  <input
                    className="input"
                    type="number"
                    step="any"
                    min="0"
                    value={qty}
                    onChange={(e) => setQty(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="label">Цена, ₽</label>
                  <input
                    className="input"
                    type="number"
                    step="any"
                    min="0"
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                    required
                    placeholder={d.price ? d.price.toString() : ''}
                  />
                </div>
              </div>
              <button className="btn btn-primary" disabled={txMut.isPending}>
                {txMut.isPending ? 'Сохранение…' : 'Добавить'}
              </button>
              {txMut.isError && (
                <div className="text-xs text-down">Не удалось сохранить.</div>
              )}
            </form>
          )}
        </div>

        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <div className="h-section">Создать алерт</div>
            <button
              className="btn btn-ghost text-xs"
              onClick={() => setAlertOpen((s) => !s)}
            >
              {alertOpen ? 'Скрыть' : '+'}
            </button>
          </div>
          {alertOpen && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                alertMut.mutate();
              }}
              className="space-y-3"
            >
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="label">Условие</label>
                  <select
                    className="input"
                    value={alertCond}
                    onChange={(e) => setAlertCond(e.target.value as 'ABOVE' | 'BELOW')}
                  >
                    <option value="ABOVE">Выше</option>
                    <option value="BELOW">Ниже</option>
                  </select>
                </div>
                <div>
                  <label className="label">Порог, ₽</label>
                  <input
                    className="input"
                    type="number"
                    step="any"
                    min="0"
                    value={alertPrice}
                    onChange={(e) => setAlertPrice(e.target.value)}
                    required
                  />
                </div>
              </div>
              <button className="btn btn-primary" disabled={alertMut.isPending}>
                {alertMut.isPending ? 'Создание…' : 'Создать алерт'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
