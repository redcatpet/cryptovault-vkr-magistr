import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { listSecurities } from '@/api/market';
import { formatCurrency, formatPercent, pnlColor } from '@/lib/format';

/**
 * Horizontal scrolling ticker tape, à la Bloomberg / TradingView.
 *
 * - Pulls the top 30 TQBR shares once a minute.
 * - Renders the list twice in a row, then translates the row -50% with a CSS
 *   keyframe — that gives a seamless infinite loop without a JS clock.
 * - Pauses on hover (group-hover:pause not built-in, so we add the animation
 *   in a custom class and toggle `paused` from React).
 */
export default function TickerTape() {
  const { data: secs = [] } = useQuery({
    queryKey: ['market', 'securities', 'tape'],
    queryFn: () => listSecurities({ limit: 30 }),
    staleTime: 60_000,
    refetchInterval: 60_000,
  });

  if (secs.length === 0) {
    return (
      <div className="border-b border-neutral-200 bg-neutral-50 px-6 h-8 flex items-center text-2xs uppercase tracking-widest text-neutral-400 font-mono">
        MOEX TQBR — загрузка…
      </div>
    );
  }

  // Duplicate the list so the translate loop is seamless.
  const items = [...secs, ...secs];

  return (
    <div className="ticker-tape group border-b border-neutral-200 bg-neutral-50 overflow-hidden">
      <div className="ticker-tape__track">
        {items.map((s, i) => {
          const changePct =
            s.price != null && s.prev_price && s.prev_price > 0
              ? ((s.price - s.prev_price) / s.prev_price) * 100
              : null;
          return (
            <Link
              key={`${s.ticker}-${i}`}
              to={`/securities/${s.ticker}`}
              className="inline-flex items-center gap-2 px-4 py-1.5 text-xs whitespace-nowrap hover:bg-white"
            >
              <span className="ticker text-neutral-900">{s.ticker}</span>
              <span className="num text-neutral-700">
                {formatCurrency(s.price, 'RUB')}
              </span>
              {changePct !== null && (
                <span className={`num text-[11px] ${pnlColor(changePct)}`}>
                  {formatPercent(changePct, 2)}
                </span>
              )}
              <span className="text-neutral-300">·</span>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
