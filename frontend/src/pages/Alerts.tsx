import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { format } from 'date-fns';
import {
  acknowledgeAlert,
  deleteAlert,
  listAlerts,
  pendingAlerts,
  updateAlert,
} from '@/api/alerts';
import { formatCurrency } from '@/lib/format';
import type { AlertStatus } from '@/types';

const statusColor: Record<AlertStatus, string> = {
  ACTIVE: 'bg-brand-600/20 text-brand-200',
  TRIGGERED: 'bg-up/20 text-up',
  DISMISSED: 'bg-slate-600/30 text-slate-300',
  DISABLED: 'bg-slate-600/30 text-slate-300',
};

export default function Alerts() {
  const qc = useQueryClient();
  const { data: alerts = [] } = useQuery({ queryKey: ['alerts'], queryFn: listAlerts });
  const { data: pending = [] } = useQuery({
    queryKey: ['alerts', 'pending'],
    queryFn: pendingAlerts,
    refetchInterval: 30_000,
  });

  const delMut = useMutation({
    mutationFn: (id: number) => deleteAlert(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['alerts'] }),
  });
  const reactivate = useMutation({
    mutationFn: (id: number) => updateAlert(id, { status: 'ACTIVE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['alerts'] }),
  });
  const ack = useMutation({
    mutationFn: (id: number) => acknowledgeAlert(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['alerts'] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Алерты</h1>
        <p className="text-slate-400 text-sm">
          Уведомления при достижении целевой цены. Проверка каждые 30 секунд.
        </p>
      </div>

      {pending.length > 0 && (
        <div className="card border-up/40 bg-up/10">
          <h2 className="font-semibold mb-2 text-up">🔔 Сработавшие уведомления</h2>
          <div className="divide-y divide-up/20">
            {pending.map((a) => (
              <div key={a.id} className="py-2 flex items-center justify-between">
                <div>
                  <Link to={`/coins/${a.coin_id}`} className="font-medium hover:text-brand-300">
                    {a.name} ({a.symbol})
                  </Link>{' '}
                  — цена{' '}
                  {a.condition === 'ABOVE' ? 'поднялась выше' : 'упала ниже'}{' '}
                  <span className="font-mono">{formatCurrency(a.threshold_price, a.threshold_currency?.toUpperCase())}</span>
                  {a.triggered_price !== null && (
                    <span className="text-xs text-slate-400 ml-2">
                      (зафиксировано {formatCurrency(a.triggered_price, a.threshold_currency?.toUpperCase())}){' '}
                      {a.triggered_at &&
                        format(new Date(a.triggered_at), 'dd.MM.yyyy HH:mm')}
                    </span>
                  )}
                </div>
                <button
                  onClick={() => ack.mutate(a.id)}
                  className="btn btn-ghost text-xs"
                >
                  Прочитано
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        {alerts.length === 0 ? (
          <div className="text-sm text-slate-400">
            У вас пока нет алертов. Создайте алерт со страницы монеты.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-slate-400 text-xs uppercase">
                <tr>
                  <th className="py-2">Монета</th>
                  <th>Условие</th>
                  <th className="text-right">Порог</th>
                  <th>Статус</th>
                  <th>Сработал</th>
                  <th className="text-right"></th>
                </tr>
              </thead>
              <tbody>
                {alerts.map((a) => (
                  <tr key={a.id} className="table-row">
                    <td className="py-2">
                      <Link to={`/coins/${a.coin_id}`} className="hover:text-brand-300 font-medium">
                        {a.name}{' '}
                        <span className="text-xs text-slate-400 uppercase">{a.symbol}</span>
                      </Link>
                    </td>
                    <td>{a.condition === 'ABOVE' ? 'Выше' : 'Ниже'}</td>
                    <td className="text-right">{formatCurrency(a.threshold_price, a.threshold_currency?.toUpperCase())}</td>
                    <td>
                      <span className={`px-2 py-0.5 rounded-full text-xs ${statusColor[a.status]}`}>
                        {a.status}
                      </span>
                    </td>
                    <td>
                      {a.triggered_at
                        ? format(new Date(a.triggered_at), 'dd.MM.yyyy HH:mm')
                        : '—'}
                      {a.triggered_price !== null && (
                        <span className="text-xs text-slate-400 ml-2">
                          {formatCurrency(a.triggered_price, a.threshold_currency?.toUpperCase())}
                        </span>
                      )}
                    </td>
                    <td className="text-right space-x-2">
                      {a.status === 'TRIGGERED' && (
                        <button
                          className="btn btn-ghost text-xs"
                          onClick={() => reactivate.mutate(a.id)}
                        >
                          Активировать заново
                        </button>
                      )}
                      <button
                        className="text-slate-500 hover:text-down"
                        onClick={() => {
                          if (confirm('Удалить алерт?')) delMut.mutate(a.id);
                        }}
                      >
                        🗑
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
