import { useState, FormEvent, useEffect } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { changePassword, devOutboxLast, me, resendVerification, updateMe } from '@/api/auth';
import TwoFactorSection from '@/components/TwoFactorSection';

const CURRENCIES = ['RUB'];

export default function Settings() {
  const qc = useQueryClient();
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: me });
  const [fullName, setFullName] = useState('');
  const [currency, setCurrency] = useState('RUB');
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    if (user) {
      setFullName(user.full_name ?? '');
      setCurrency('RUB');
    }
  }, [user]);

  const saveProfile = useMutation({
    mutationFn: () => updateMe({ full_name: fullName, display_currency: currency }),
    onSuccess: async (updated) => {
      // Update the `me` cache immediately so Layout picks up the new currency.
      qc.setQueryData(['me'], updated);
      // Invalidate every price-bearing query (market lists, security details/
              // history, portfolio summaries, watchlist, analytics) so prices
      // re-render in the newly chosen currency. `refetchType: 'active'`
      // re-runs currently-mounted queries; inactive ones are marked stale
      // and will refetch next mount.
      await qc.invalidateQueries({ refetchType: 'active' });
      setStatus('Профиль сохранён — цены отображаются в рублях');
      setTimeout(() => setStatus(null), 3000);
    },
  });

  const pwMut = useMutation({
    mutationFn: () => changePassword(current, next),
    onSuccess: () => {
      setCurrent('');
      setNext('');
      setStatus('Пароль изменён');
      setTimeout(() => setStatus(null), 2000);
    },
  });

  const submitProfile = (e: FormEvent) => {
    e.preventDefault();
    saveProfile.mutate();
  };
  const submitPw = (e: FormEvent) => {
    e.preventDefault();
    pwMut.mutate();
  };

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-semibold">Настройки</h1>
        <p className="text-slate-500 text-sm">Ваш профиль и безопасность</p>
      </div>
      {status && <div className="card bg-up/10 border-up/30 text-up">{status}</div>}

      {user && !user.email_verified && (
        <EmailVerificationBanner
          email={user.email}
          onStatus={(msg) => {
            setStatus(msg);
            setTimeout(() => setStatus(null), 3000);
          }}
        />
      )}

      <TwoFactorSection />

      <form onSubmit={submitProfile} className="card space-y-3">
        <h2 className="font-semibold">Профиль</h2>
        <div>
          <label className="label">Email</label>
          <div className="flex items-center gap-2">
            <input className="input opacity-60" value={user?.email ?? ''} disabled />
            {user?.email_verified && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-up/20 text-up whitespace-nowrap">
                ✓ подтверждён
              </span>
            )}
          </div>
        </div>
        <div>
          <label className="label">Имя</label>
          <input
            className="input"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
          />
        </div>
        <div>
          <label className="label">Валюта отображения</label>
          <select
            className="input"
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
          >
            {CURRENCIES.map((c) => (
              <option key={c} value={c}>
                {c} — российский рубль
              </option>
            ))}
          </select>
          <p className="text-xs text-neutral-500 mt-1">
            Данные MOEX TQBR рассчитываются и отображаются в рублях.
          </p>
        </div>
        <button className="btn btn-primary" disabled={saveProfile.isPending}>
          {saveProfile.isPending ? 'Сохранение...' : 'Сохранить'}
        </button>
      </form>

      <form onSubmit={submitPw} className="card space-y-3">
        <h2 className="font-semibold">Смена пароля</h2>
        <div>
          <label className="label">Текущий пароль</label>
          <input
            type="password"
            className="input"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            required
          />
        </div>
        <div>
          <label className="label">Новый пароль (минимум 8 символов)</label>
          <input
            type="password"
            minLength={8}
            className="input"
            value={next}
            onChange={(e) => setNext(e.target.value)}
            required
          />
        </div>
        <button className="btn btn-primary" disabled={pwMut.isPending}>
          {pwMut.isPending ? 'Обновление...' : 'Сменить пароль'}
        </button>
        {pwMut.error && (
          <div className="text-xs text-down">
            {(pwMut.error as any)?.response?.data?.detail ?? 'Ошибка'}
          </div>
        )}
      </form>
    </div>
  );
}


// -------------------------------- Email verification banner --------------------------------

interface BannerProps {
  email: string;
  onStatus: (msg: string) => void;
}

function EmailVerificationBanner({ email, onStatus }: BannerProps) {
  // In dev mode, the backend stores the verification email in `dev_outbox`.
  // We poll it once so the user can click the link without opening the SMTP
  // server console. If the endpoint is 404 (prod), we silently fall back to
  // "check your inbox".
  const { data: mail, refetch } = useQuery({
    queryKey: ['dev', 'outbox', 'last', email, 'verify'],
    queryFn: async () => {
      try {
        const last = await devOutboxLast(email);
        if (last?.link && last.link.includes('verify-email')) return last;
      } catch {}
      return null;
    },
    staleTime: 10_000,
  });

  const resend = async () => {
    await resendVerification(email);
    onStatus('Письмо отправлено повторно');
    setTimeout(() => refetch(), 500);
  };

  return (
    <div className="card border-l-2 border-l-down space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold text-neutral-900">Подтвердите email</h2>
          <p className="text-sm text-neutral-600 mt-1">
            Ссылка отправлена на <strong className="text-neutral-900">{email}</strong>.
            Если не нашли письмо — можем отправить его заново.
          </p>
        </div>
        <button className="btn btn-ghost whitespace-nowrap" onClick={resend}>
          Отправить повторно
        </button>
      </div>

      {mail?.link && (
        <div className="text-xs rounded-md bg-slate-100/60 border border-slate-200/60 p-3">
          <div className="text-slate-500 uppercase tracking-wider mb-1">
            Dev-режим — ссылка из outbox (в prod'е придёт на почту)
          </div>
          <a
            href={mail.link}
            className="text-brand-700 break-all hover:text-brand-700 underline"
          >
            {mail.link}
          </a>
        </div>
      )}
    </div>
  );
}
