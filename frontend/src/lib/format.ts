// Module-level default currency — synced with the authenticated user's
// `display_currency` at app boot (see `setDisplayCurrency` + Layout.tsx).
let _defaultCurrency = 'USD';

export function setDisplayCurrency(currency: string | null | undefined): void {
  if (currency && typeof currency === 'string') {
    _defaultCurrency = currency.toUpperCase();
  }
}

export function getDisplayCurrency(): string {
  return _defaultCurrency;
}

export function formatCurrency(
  value: number | null | undefined,
  currency?: string,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  const ccy = (currency ?? _defaultCurrency).toUpperCase();
  const absVal = Math.abs(value);
  const maximumFractionDigits = absVal >= 1000 ? 2 : absVal >= 1 ? 4 : 8;
  // RUB typically shows with 0-2 digits, even for values under $1 of worth.
  const locale = ccy === 'RUB' ? 'ru-RU' : 'en-US';
  try {
    return new Intl.NumberFormat(locale, {
      style: 'currency',
      currency: ccy,
      minimumFractionDigits: 2,
      maximumFractionDigits,
    }).format(value);
  } catch {
    return `${value.toFixed(maximumFractionDigits)} ${ccy}`;
  }
}

export function formatNumber(value: number | null | undefined, digits = 4): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return new Intl.NumberFormat('en-US', {
    maximumFractionDigits: digits,
  }).format(value);
}

export function formatPercent(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  const sign = value > 0 ? '+' : '';
  return `${sign}${value.toFixed(digits)}%`;
}

export function pnlColor(value: number | null | undefined): string {
  if (value === null || value === undefined) return 'text-slate-400';
  if (value > 0) return 'text-up';
  if (value < 0) return 'text-down';
  return 'text-slate-400';
}
