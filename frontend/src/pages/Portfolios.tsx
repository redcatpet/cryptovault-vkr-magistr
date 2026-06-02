import { FormEvent, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  createPortfolio,
  deletePortfolio,
  getSummary,
  listPortfolios,
} from '@/api/portfolio';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';

export default function Portfolios() {
  const qc = useQueryClient();
  const { data: portfolios = [] } = useQuery({
    queryKey: ['portfolios'],
    queryFn: listPortfolios,
  });
  const summaries = useQuery({
    queryKey: ['portfolios', 'summaries', portfolios.map((p) => p.id).join(',')],
    queryFn: () => Promise.all(portfolios.map((p) => getSummary(p.id))),
    enabled: portfolios.length > 0,
  });

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');

  const createMut = useMutation({
    mutationFn: () => createPortfolio({ name, description: description || undefined }),
    onSuccess: () => {
      setName('');
      setDescription('');
      qc.invalidateQueries({ queryKey: ['portfolios'] });
    },
  });
  const delMut = useMutation({
    mutationFn: (id: number) => deletePortfolio(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['portfolios'] }),
  });

  const onCreate = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    createMut.mutate();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Портфели</h1>
        <p className="text-slate-500 text-sm">
          Управляйте своими портфелями финансовый активов
        </p>
      </div>

      <form onSubmit={onCreate} className="card grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
        <div>
          <label className="label">Название</label>
          <input
            className="input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Основной"
            required
          />
        </div>
        <div className="md:col-span-2">
          <label className="label">Описание (необязательно)</label>
          <input
            className="input"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Долгосрочный портфель"
          />
        </div>
        <button className="btn btn-primary" disabled={createMut.isPending}>
          {createMut.isPending ? 'Создание...' : 'Создать портфель'}
        </button>
      </form>

      {portfolios.length === 0 && (
        <div className="card text-center text-slate-500">
          Вы пока не создали ни одного портфеля.
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {portfolios.map((p, idx) => {
          const s = summaries.data?.[idx];
          return (
            <div key={p.id} className="card">
              <div className="flex items-start justify-between">
                <div>
                  <div className="font-semibold text-lg">{p.name}</div>
                  <div className="text-xs text-slate-500">{p.description ?? '—'}</div>
                </div>
                <button
                  className="text-slate-500 hover:text-down text-sm"
                  onClick={() => {
                    if (confirm('Удалить портфель?')) delMut.mutate(p.id);
                  }}
                >
                  🗑
                </button>
              </div>
              <div className="mt-4 space-y-1 text-sm">
                <div className="flex justify-between">
                  <span className="text-slate-500">Стоимость</span>
                  <span className="font-medium">
                    {s ? formatCurrency(s.market_value) : '—'}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Вложено</span>
                  <span>{s ? formatCurrency(s.total_cost) : '—'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Прибыль/убыток</span>
                  <span className={pnlColor(s?.unrealized_pnl)}>
                    {s ? formatCurrency(s.unrealized_pnl) : '—'}{' '}
                    {s && s.total_cost > 0 && (
                      <span className="text-xs">
                        ({formatPercent(s.unrealized_pnl_percent)})
                      </span>
                    )}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Активов</span>
                  <span>{s ? s.holdings.length : 0}</span>
                </div>
              </div>
              <Link
                to={`/portfolios/${p.id}`}
                className="btn btn-ghost w-full mt-4"
              >
                Открыть →
              </Link>
            </div>
          );
        })}
      </div>
    </div>
  );
}
