import { useParams } from 'react-router-dom';
import { keepPreviousData, useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { format } from 'date-fns';
import DOMPurify from 'dompurify';
import { getCoin, getHistory } from '@/api/market';
import { me } from '@/api/auth';
import { createAlert } from '@/api/alerts';
import { listPortfolios, createTransaction } from '@/api/portfolio';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';
import type { AlertCondition, CoinDetail as CoinDetailType, TransactionType } from '@/types';

const RANGES = [
  { days: 1, label: '24ч' },
  { days: 7, label: '7д' },
  { days: 30, label: '30д' },
  { days: 90, label: '90д' },
  { days: 365, label: '1г' },
];

// Cache freshness thresholds: longer periods change less often per minute,
// so we can trust cached data for longer before a background refetch.
function staleForDays(days: number): number {
  if (days <= 1) return 60_000;         // 1 minute
  if (days <= 7) return 5 * 60_000;     // 5 minutes
  if (days <= 30) return 10 * 60_000;   // 10 minutes
  return 30 * 60_000;                   // 30 minutes for 90d / 1y
}

export default function CoinDetail() {
  const { coinId = '' } = useParams();
  const [days, setDays] = useState(30);
  const qc = useQueryClient();

  const { data: user } = useQuery({ queryKey: ['me'], queryFn: me });
  const vs = (user?.display_currency ?? 'USD').toLowerCase();

  const coinQ = useQuery({
    queryKey: ['coin', coinId, vs],
    queryFn: () => getCoin(coinId, vs),
    staleTime: 60_000,
    placeholderData: keepPreviousData,
  });

  const historyQ = useQuery({
    queryKey: ['coin', coinId, 'history', days, vs],
    queryFn: () => getHistory(coinId, days, vs),
    // Switching ranges keeps the previous chart on screen until the new one
    // is ready — no empty/blinking state.
    placeholderData: keepPreviousData,
    staleTime: staleForDays(days),
  });

  // Prefetch the OTHER time ranges in the background so switching between
  // them is instant after the first view of this coin.
  useEffect(() => {
    if (!coinId) return;
    const others = RANGES.map((r) => r.days).filter((d) => d !== days);
    const timer = setTimeout(() => {
      others.forEach((d) => {
        qc.prefetchQuery({
          queryKey: ['coin', coinId, 'history', d, vs],
          queryFn: () => getHistory(coinId, d, vs),
          staleTime: staleForDays(d),
        });
      });
    }, 400);
    return () => clearTimeout(timer);
  }, [coinId, vs]);  // intentionally NOT re-prefetching on `days` change

  const coin = coinQ.data;
  const chartData = (historyQ.data?.points ?? []).map((p) => ({
    ts: p.timestamp,
    price: p.price,
  }));
  const isRefetching = historyQ.isFetching && !!historyQ.data;

  return (
    <div className="space-y-6">
      {coin && (
        <div className="flex flex-wrap items-center gap-4">
          {coin.image && <img src={coin.image} alt="" className="w-12 h-12 rounded-full" />}
          <div>
            <h1 className="text-2xl font-semibold">
              {coin.name} <span className="text-slate-400 uppercase text-lg">{coin.symbol}</span>
            </h1>
            <div className="text-sm text-slate-400">#{coin.market_cap_rank ?? '—'}</div>
          </div>
          <div className="ml-auto text-right">
            <div className="text-3xl font-semibold">{formatCurrency(coin.current_price)}</div>
            <div className={`text-sm ${pnlColor(coin.price_change_percentage_24h)}`}>
              24h {formatPercent(coin.price_change_percentage_24h)}
            </div>
          </div>
        </div>
      )}

      <div className="card">
        <div className="flex gap-2 mb-3 flex-wrap items-center">
          {RANGES.map((r) => (
            <button
              key={r.days}
              onClick={() => setDays(r.days)}
              className={`btn ${days === r.days ? 'btn-primary' : 'btn-ghost'}`}
            >
              {r.label}
            </button>
          ))}
          {isRefetching && (
            <span className="ml-2 text-xs text-slate-400 inline-flex items-center gap-1.5">
              <span
                className="w-2 h-2 rounded-full bg-brand-400 animate-pulse"
                aria-hidden
              />
              обновление
            </span>
          )}
        </div>
        <div className="h-80 relative">
          {!historyQ.data && historyQ.isFetching && (
            <div className="absolute inset-0 flex items-center justify-center text-slate-500 text-sm">
              Загрузка графика...
            </div>
          )}
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#3a81f3" stopOpacity={0.55} />
                  <stop offset="100%" stopColor="#3a81f3" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1d284e" />
              <XAxis
                dataKey="ts"
                tickFormatter={(t) =>
                  format(new Date(t), days > 30 ? 'dd.MM.yy' : 'dd.MM HH:mm')
                }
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
                labelFormatter={(t) => format(new Date(Number(t)), 'dd MMM yyyy HH:mm')}
                formatter={(v: number) => [formatCurrency(v), 'Цена']}
              />
              <Area type="monotone" dataKey="price" stroke="#3a81f3" fill="url(#priceFill)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {coin && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="card">
            <div className="text-xs text-slate-400 uppercase">Капитализация</div>
            <div className="text-lg">{formatCurrency(coin.market_cap)}</div>
          </div>
          <div className="card">
            <div className="text-xs text-slate-400 uppercase">24h Объём</div>
            <div className="text-lg">{formatCurrency(coin.total_volume)}</div>
          </div>
          <div className="card">
            <div className="text-xs text-slate-400 uppercase">Максимум за 24ч</div>
            <div className="text-lg">{formatCurrency(coin.high_24h)}</div>
          </div>
          <div className="card">
            <div className="text-xs text-slate-400 uppercase">Минимум за 24ч</div>
            <div className="text-lg">{formatCurrency(coin.low_24h)}</div>
          </div>
          <div className="card">
            <div className="text-xs text-slate-400 uppercase">ATH / ATL</div>
            <div className="text-lg">
              {formatCurrency(coin.ath)} / {formatCurrency(coin.atl)}
            </div>
          </div>
          <div className="card">
            <div className="text-xs text-slate-400 uppercase">Циркуляция</div>
            <div className="text-lg">
              {coin.circulating_supply
                ? `${Intl.NumberFormat('en-US').format(coin.circulating_supply)} ${coin.symbol.toUpperCase()}`
                : '—'}
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {coin && <AlertForm coin={coin} currency={vs} />}
        {coin && <TransactionForm coin={coin} currency={vs} />}
      </div>

      {coin?.description && (
        <div className="card">
          <h3 className="font-semibold mb-2">О монете</h3>
          <div
            className="text-sm text-slate-300 prose-invert max-w-none"
            dangerouslySetInnerHTML={{
              __html: DOMPurify.sanitize(coin.description, {
                ALLOWED_TAGS: ['p', 'br', 'a', 'strong', 'em', 'ul', 'ol', 'li', 'b', 'i'],
                ALLOWED_ATTR: ['href', 'target', 'rel'],
              }),
            }}
          />
        </div>
      )}
    </div>
  );
}

// ------------------------- Alert form -------------------------
function AlertForm({ coin, currency }: { coin: CoinDetailType; currency: string }) {
  const qc = useQueryClient();
  const [condition, setCondition] = useState<AlertCondition>('ABOVE');
  const [price, setPrice] = useState<number>(coin.current_price ?? 0);
  const [done, setDone] = useState(false);

  // When the coin (or display currency) changes, reset the prefill to match.
  useEffect(() => {
    setPrice(coin.current_price ?? 0);
  }, [coin.id, currency, coin.current_price]);

  const ccyLabel = currency.toUpperCase();

  const mut = useMutation({
    mutationFn: () =>
      createAlert({
        coin_id: coin.id,
        symbol: coin.symbol.toUpperCase(),
        name: coin.name,
        condition,
        threshold_price: price,
        threshold_currency: currency,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['alerts'] });
      setDone(true);
      setTimeout(() => setDone(false), 2000);
    },
  });

  return (
    <div className="card">
      <h3 className="font-semibold mb-3">🔔 Создать ценовой алерт</h3>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="label">Условие</label>
          <select
            className="input"
            value={condition}
            onChange={(e) => setCondition(e.target.value as AlertCondition)}
          >
            <option value="ABOVE">Цена выше</option>
            <option value="BELOW">Цена ниже</option>
          </select>
        </div>
        <div>
          <label className="label">Порог ({ccyLabel})</label>
          <input
            type="number"
            step="any"
            className="input"
            value={price}
            onChange={(e) => setPrice(Number(e.target.value))}
          />
        </div>
      </div>
      <button
        className="btn btn-primary w-full mt-3"
        disabled={!price || mut.isPending}
        onClick={() => mut.mutate()}
      >
        {mut.isPending ? 'Создаём...' : done ? '✅ Алерт создан' : 'Создать алерт'}
      </button>
      {mut.error && (
        <div className="text-xs text-down mt-2">
          {(mut.error as any)?.response?.data?.detail ?? 'Ошибка'}
        </div>
      )}
    </div>
  );
}

// ----------------------- Transaction form -----------------------
function TransactionForm({ coin, currency }: { coin: CoinDetailType; currency: string }) {
  const qc = useQueryClient();
  const { data: portfolios = [] } = useQuery({ queryKey: ['portfolios'], queryFn: listPortfolios });
  const [portfolioId, setPortfolioId] = useState<number | ''>('');
  const [txType, setTxType] = useState<TransactionType>('BUY');
  const [qty, setQty] = useState<number>(0);
  const [price, setPrice] = useState<number>(coin.current_price ?? 0);
  const [done, setDone] = useState(false);

  useEffect(() => {
    setPrice(coin.current_price ?? 0);
  }, [coin.id, currency, coin.current_price]);

  const ccyLabel = currency.toUpperCase();

  const mut = useMutation({
    mutationFn: () =>
      createTransaction(Number(portfolioId), {
        coin_id: coin.id,
        symbol: coin.symbol.toUpperCase(),
        name: coin.name,
        tx_type: txType,
        quantity: qty,
        price: price,
        executed_at: new Date().toISOString(),
      }),
    onSuccess: () => {
      qc.invalidateQueries();
      setDone(true);
      setQty(0);
      setTimeout(() => setDone(false), 2000);
    },
  });

  return (
    <div className="card">
      <h3 className="font-semibold mb-3">➕ Записать транзакцию</h3>
      {portfolios.length === 0 ? (
        <div className="text-sm text-slate-400">
          Сначала создайте портфель в разделе «Портфели».
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2">
              <label className="label">Портфель</label>
              <select
                className="input"
                value={portfolioId}
                onChange={(e) => setPortfolioId(Number(e.target.value))}
              >
                <option value="">Выберите портфель</option>
                {portfolios.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="label">Тип</label>
              <select
                className="input"
                value={txType}
                onChange={(e) => setTxType(e.target.value as TransactionType)}
              >
                <option value="BUY">Покупка</option>
                <option value="SELL">Продажа</option>
                <option value="TRANSFER_IN">Зачисление</option>
                <option value="TRANSFER_OUT">Вывод</option>
              </select>
            </div>
            <div>
              <label className="label">Количество</label>
              <input
                type="number"
                step="any"
                className="input"
                value={qty}
                onChange={(e) => setQty(Number(e.target.value))}
              />
            </div>
            <div className="col-span-2">
              <label className="label">Цена за 1 монету ({ccyLabel})</label>
              <input
                type="number"
                step="any"
                className="input"
                value={price}
                onChange={(e) => setPrice(Number(e.target.value))}
              />
            </div>
          </div>
          <button
            className="btn btn-primary w-full mt-3"
            disabled={!portfolioId || qty <= 0 || mut.isPending}
            onClick={() => mut.mutate()}
          >
            {mut.isPending ? 'Сохранение...' : done ? '✅ Записано' : 'Записать'}
          </button>
          {mut.error && (
            <div className="text-xs text-down mt-2">
              {(mut.error as any)?.response?.data?.detail ?? 'Ошибка'}
            </div>
          )}
        </>
      )}
    </div>
  );
}
