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
  ACTIVE:    'badge badge-dark',
  TRIGGERED: 'badge badge-up',
  DISMISSED: 'badge badge-neutral',
  DISABLED:  'badge badge-neutral',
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
        <h1 className="h-page">Алерты</h1>
        <p className="text-neutral-500 text-sm mt-1">
          Уведомления при достижении целевой цены. Проверка каждые 30 секунд. Цены в ₽.
        </p>
      </div>

      {pending.length > 0 && (
        <div className="card border-l-2 border-l-up">
          <h2 className="font-semibold mb-2 text-neutral-900">Сработавшие уведомления</h2>
          <div className="divide-y divide-neutral-200">
            {pending.map((a) => (
              <div key={a.id} className="py-2 flex items-center justify-between gap-3">
                <div>
                  <Link to={`/securities/${a.ticker}`} className="ticker hover:underline">
                    {a.ticker}
                  </Link>{' '}
                  <span className="text-neutral-700">{a.name}</span>{' '}
                  — цена{' '}
                  {a.condition === 'ABOVE' ? 'поднялась выше' : 'упала ниже'}{' '}
                  <span className="num">{formatCurrency(a.threshold_price, 'RUB')}</span>
                  {a.triggered_price !== null && (
                    <span className="text-xs text-neutral-500 ml-2">
                      (зафиксировано <span className="num">{formatCurrency(a.triggered_price, 'RUB')}</span>){' '}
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
          <div className="text-sm text-neutral-500">
            У вас пока нет алертов. Создайте алерт со страницы актива.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr>
                  <th className="text-left">Актив</th>
                  <th className="text-left">Условие</th>
                  <th className="text-right">Порог, ₽</th>
                  <th className="text-left">Статус</th>
                  <th className="text-left">Сработал</th>
                  <th className="text-right"></th>
                </tr>
              </thead>
              <tbody>
                {alerts.map((a) => (
                  <tr key={a.id} className="table-row">
                    <td className="py-2">
                      <Link to={`/securities/${a.ticker}`} className="hover:underline">
                        <span className="ticker">{a.ticker}</span>{' '}
                        <span className="text-neutral-500">{a.name}</span>
                      </Link>
                    </td>
                    <td>{a.condition === 'ABOVE' ? 'Выше' : 'Ниже'}</td>
                    <td className="text-right num">{formatCurrency(a.threshold_price, 'RUB')}</td>
                    <td>
                      <span className={statusColor[a.status]}>{a.status}</span>
                    </td>
                    <td>
                      {a.triggered_at
                        ? format(new Date(a.triggered_at), 'dd.MM.yyyy HH:mm')
                        : '—'}
                      {a.triggered_price !== null && (
                        <span className="text-xs text-neutral-500 ml-2 num">
                          {formatCurrency(a.triggered_price, 'RUB')}
                        </span>
                      )}
                    </td>
                    <td className="text-right space-x-2">
                      {a.status === 'TRIGGERED' && (
                        <button
                          className="btn btn-ghost text-xs"
                          onClick={() => reactivate.mutate(a.id)}
                        >
                          Активировать
                        </button>
                      )}
                      <button
                        className="text-neutral-500 hover:text-down"
                        onClick={() => {
                          if (confirm('Удалить алерт?')) delMut.mutate(a.id);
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
