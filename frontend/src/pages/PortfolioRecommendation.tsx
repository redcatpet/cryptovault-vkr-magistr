import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';

import { getRecommendation } from '@/api/recommendation';
import { formatCurrency, formatNumber } from '@/lib/format';
import type { RiskGroup } from '@/types';

const GROUP_LABEL: Record<RiskGroup, string> = {
  low: 'низкий',
  mid: 'средний',
  high: 'высокий',
};

const GROUP_BASIS_LABEL: Record<RiskGroup, string> = {
  low: 'низкая риск-группа',
  mid: 'средняя риск-группа',
  high: 'высокая риск-группа',
};

const GROUP_BADGE: Record<RiskGroup, string> = {
  low: 'badge badge-up',
  mid: 'badge badge-neutral',
  high: 'badge badge-down',
};

function pct(x: number): string {
  return (x * 100).toFixed(1) + '%';
}

function pp(x: number): string {
  const sign = x > 0.0005 ? '+' : x < -0.0005 ? '−' : '';
  return `${sign}${(Math.abs(x) * 100).toFixed(1)}%`;
}

export default function PortfolioRecommendationPage() {
  const { portfolioId: raw } = useParams();
  const portfolioId = Number(raw);

  const recQ = useQuery({
    queryKey: ['portfolio', portfolioId, 'recommendation'],
    queryFn: () => getRecommendation(portfolioId),
    enabled: Number.isFinite(portfolioId),
  });

  if (recQ.isLoading) {
    return <div className="text-neutral-500">Расчёт рекомендаций…</div>;
  }

  if (recQ.error) {
    const err: any = recQ.error;
    const status = err?.response?.status;
    const detail = err?.response?.data?.detail;

    if (status === 400 && typeof detail === 'string' && detail.includes('риск-профил')) {
      return (
        <div className="card max-w-2xl">
          <h2 className="font-semibold text-lg mb-2 text-neutral-900">
            Сначала пройдите тест риск-профиля
          </h2>
          <p className="text-sm text-neutral-500 mb-4">
            Рекомендации по структуре портфеля рассчитываются на основе
            вашего профиля риска и волатильности активов.
          </p>
          <Link to="/risk-profile" className="btn btn-primary">
            Пройти тест →
          </Link>
        </div>
      );
    }

    if (status === 503) {
      return (
        <div className="card max-w-2xl">
          <h2 className="font-semibold text-lg mb-2 text-neutral-900">
            Анализируемая выборка ещё не рассчитана
          </h2>
          <p className="text-sm text-neutral-500">
            Фоновый воркер обновляет волатильность и риск-группы по
            тикерам Индекса МосБиржи. Попробуйте через несколько минут.
          </p>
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
  const profileLabel =
    rec.profile_type === 'CONSERVATIVE'
      ? 'Консервативный'
      : rec.profile_type === 'MODERATE'
      ? 'Сбалансированный'
      : 'Агрессивный';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="h-page">Рекомендации по структуре портфеля</h1>
          <p className="text-neutral-500 text-sm mt-1">
            Профиль:{' '}
            <span className="text-neutral-900 font-medium">{profileLabel}</span> ·
            Стоимость классифицированной части:{' '}
            <span className="num">{formatCurrency(rec.portfolio_value)}</span>
          </p>
        </div>
        <Link to={`/portfolios/${portfolioId}`} className="btn btn-ghost">
          ← К портфелю
        </Link>
      </div>

      {/* Universe distribution stats */}
      <div className="card">
        <div className="h-section mb-2">Анализируемая выборка (Индекс МосБиржи)</div>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-4 text-sm">
          <div>
            <div className="text-xs text-neutral-500 uppercase tracking-widest">
              Допустимая волатильность портфеля
            </div>
            <div className="num-lg">{pct(rec.sigma_p_max)}</div>
          </div>
          <div>
            <div className="text-xs text-neutral-500 uppercase tracking-widest">
              Граница низкого/среднего риска
            </div>
            <div className="num-lg">{pct(rec.universe_q33)}</div>
          </div>
          <div>
            <div className="text-xs text-neutral-500 uppercase tracking-widest">
              Граница среднего/высокого риска
            </div>
            <div className="num-lg">{pct(rec.universe_q67)}</div>
          </div>
          <div>
            <div className="text-xs text-neutral-500 uppercase tracking-widest">
              Максимальная волатильность
            </div>
            <div className="num-lg">{pct(rec.universe_sigma_max)}</div>
          </div>
        </div>
      </div>

      {rec.all_holdings_exceed_admissible && (
        <div className="card border-l-2 border-l-down">
          <h3 className="font-semibold text-neutral-900 mb-1">
            Все активы превышают допустимый уровень риска
          </h3>
          <p className="text-sm text-neutral-700">
            Текущий набор позиций не позволяет сформировать структуру,
            полностью соответствующую вашему риск-профилю. Веса ниже
            рассчитаны как «наименее рискованное распределение» среди
            доступных активов. Чтобы привести портфель к профилю, снизьте
            долю высоковолатильных активов или добавьте менее рискованные.
          </p>
        </div>
      )}

      {/* Per-holding target table */}
      <div className="card">
        <div className="h-section mb-3">Целевые веса по позициям портфеля</div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th className="text-left">Тикер</th>
                <th className="text-left">Группа</th>
                <th className="text-right">Годовая волатильность</th>
                <th className="text-right">Штук</th>
                <th className="text-right">Целевая доля</th>
                <th className="text-right">Текущая доля</th>
                <th className="text-right">Отклонение</th>
              </tr>
            </thead>
            <tbody>
              {rec.holdings.map((h) => {
                const color =
                  h.delta_weight > 0.02
                    ? 'text-up'
                    : h.delta_weight < -0.02
                    ? 'text-down'
                    : 'text-neutral-500';
                return (
                  <tr key={h.ticker} className="table-row">
                    <td className="py-2">
                      <Link to={`/securities/${h.ticker}`} className="hover:underline">
                        <span className="ticker">{h.ticker}</span>{' '}
                        <span className="text-neutral-500">{h.name}</span>
                      </Link>
                    </td>
                    <td>
                      <span className={GROUP_BADGE[h.risk_group]}>
                        {GROUP_LABEL[h.risk_group]}
                      </span>
                    </td>
                    <td className="text-right num">{pct(h.volatility_annualised)}</td>
                    <td className="text-right num">{formatNumber(h.quantity, 0)}</td>
                    <td className="text-right num font-medium">{pct(h.target_weight)}</td>
                    <td className="text-right num">{pct(h.current_weight)}</td>
                    <td className={`text-right num ${color}`}>{pp(h.delta_weight)}</td>
                  </tr>
                );
              })}
              {rec.holdings.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-neutral-500 text-sm">
                    Нет активов для расчёта. Добавьте позиции в портфель и
                    дождитесь обновления риск-групп.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Action items */}
      <div className="card">
        <div className="h-section mb-3">Рекомендованные действия</div>
        {rec.actions.length === 0 ? (
          rec.portfolio_value > 0 ? (
            <div className="border border-up/30 bg-up/5 rounded-sm p-3">
              <div className="font-medium text-neutral-900">
                Портфель соответствует рекомендациям
              </div>
              <div className="text-sm text-neutral-600 mt-1">
                Текущие доли активов близки к расчётной целевой структуре для вашего риск-профиля.
                Ребалансировка сейчас не требуется.
              </div>
            </div>
          ) : (
            <div className="text-sm text-neutral-500">
              Портфель пуст. Когда вы добавите позиции, здесь появятся рекомендации.
            </div>
          )
        ) : (
          <div className="space-y-2">
            {rec.actions.map((a, idx) => {
              const basis = rec.holdings.find((h) => h.ticker === a.ticker);
              return (
                <div
                  key={idx}
                  className="border border-neutral-200 rounded-sm p-3 flex items-start gap-3"
                >
                  <span
                    className={
                      a.action === 'sell'
                        ? 'badge badge-down'
                        : 'badge badge-up'
                    }
                  >
                    {a.action === 'sell' ? 'Продать' : 'Купить'}
                  </span>
                  <div className="flex-1">
                    <div className="font-medium text-neutral-900">
                      <span className="ticker">{a.ticker}</span>{' '}
                      <span className="text-neutral-500">{a.name}</span>
                    </div>
                    <div className="text-sm text-neutral-700 mt-0.5">
                      {formatNumber(a.shares, 0)} шт. по{' '}
                      <span className="num font-medium">
                        {formatCurrency(a.current_price)}
                      </span>{' '}
                      ≈{' '}
                      <span className="num font-medium">
                        {formatCurrency(a.amount_currency)}
                      </span>{' '}
                      ({a.amount_pct.toFixed(1)}%)
                    </div>
                    {basis && (
                      <div className="text-xs text-neutral-600 mt-1.5 leading-relaxed">
                        Основание расчёта:{' '}
                        {GROUP_BASIS_LABEL[basis.risk_group as RiskGroup]},
                        годовая волатильность {pct(basis.volatility_annualised)} относительно Индекса МосБиржи.
                        Текущая доля — {pct(basis.current_weight)}, целевая — {pct(basis.target_weight)}.
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Unclassified */}
      {rec.unclassified_tickers.length > 0 && (
        <div className="card border-l-2 border-l-neutral-400">
          <h3 className="font-semibold text-neutral-900 mb-2">
            Активы вне анализируемой выборки
          </h3>
          <p className="text-sm text-neutral-700">
            Эти тикеры не входят в текущую базу расчёта Индекса МосБиржи и пока
            не имеют присвоенной риск-группы:{' '}
            <span className="ticker">
              {rec.unclassified_tickers.join(', ')}
            </span>
            . Их суммарная стоимость{' '}
            <span className="num">{formatCurrency(rec.unclassified_value)}</span>{' '}
            — учтена отдельно и не входит в проценты в таблице выше.
          </p>
        </div>
      )}
    </div>
  );
}
