import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  confirm2FASetup,
  disable2FA,
  get2FAStatus,
  me,
  regenerateRecoveryCodes,
  resendVerification,
  start2FASetup,
} from '@/api/auth';

/** Block shown inside the Settings page, handling the full 2FA lifecycle:
 *  - enable: init → show QR + secret → user scans → confirm with TOTP → get recovery codes
 *  - disable: password + TOTP → off
 *  - regenerate recovery codes: password + TOTP → fresh batch
 */
export default function TwoFactorSection() {
  const qc = useQueryClient();
  const { data: status, refetch: refetchStatus } = useQuery({
    queryKey: ['2fa', 'status'],
    queryFn: get2FAStatus,
  });
  const { data: user } = useQuery({ queryKey: ['me'], queryFn: me });

  const [mode, setMode] = useState<'idle' | 'enrolling' | 'disable' | 'regen'>('idle');
  const [setupData, setSetupData] = useState<{ secret: string; qr: string } | null>(null);
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reset = () => {
    setMode('idle');
    setCode('');
    setPassword('');
    setSetupData(null);
    setError(null);
  };

  const startMut = useMutation({
    mutationFn: start2FASetup,
    onSuccess: (data) => {
      setSetupData({ secret: data.secret, qr: data.qr_code });
      setMode('enrolling');
      setError(null);
    },
  });

  const confirmMut = useMutation({
    mutationFn: (c: string) => confirm2FASetup(c),
    onSuccess: async (data) => {
      setRecoveryCodes(data.recovery_codes);
      setSetupData(null);
      setCode('');
      await qc.invalidateQueries({ queryKey: ['2fa', 'status'] });
      await qc.invalidateQueries({ queryKey: ['me'] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail ?? 'Неверный код'),
  });

  const disableMut = useMutation({
    mutationFn: ({ p, c }: { p: string; c: string }) => disable2FA(p, c),
    onSuccess: async () => {
      reset();
      setRecoveryCodes(null);
      await qc.invalidateQueries({ queryKey: ['2fa', 'status'] });
      await qc.invalidateQueries({ queryKey: ['me'] });
    },
    onError: (e: any) => setError(e?.response?.data?.detail ?? 'Ошибка'),
  });

  const regenMut = useMutation({
    mutationFn: ({ p, c }: { p: string; c: string }) => regenerateRecoveryCodes(p, c),
    onSuccess: (data) => {
      setRecoveryCodes(data.recovery_codes);
      setMode('idle');
      setPassword('');
      setCode('');
      refetchStatus();
    },
    onError: (e: any) => setError(e?.response?.data?.detail ?? 'Ошибка'),
  });

  const isOn = !!status?.enabled;

  return (
    <div className="card space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="font-semibold flex items-center gap-2">
            🔐 Двухфакторная аутентификация
            {isOn ? (
              <span className="text-xs px-2 py-0.5 rounded-full bg-up/20 text-up">включена</span>
            ) : (
              <span className="text-xs px-2 py-0.5 rounded-full bg-slate-600/30 text-slate-700">
                выключена
              </span>
            )}
          </h2>
          <p className="text-sm text-slate-500 mt-1">
            Защитите аккаунт с помощью одноразовых 6-значных кодов из приложения-аутентификатора
            (Google Authenticator, Яндекс.Ключ, 1Password, Authy).
          </p>
          {isOn && (
            <p className="text-xs text-slate-500 mt-2">
              Осталось резервных кодов: <span className="font-mono">{status?.recovery_codes_remaining}</span> из 10
            </p>
          )}
        </div>
        {!isOn && mode === 'idle' && (
          <button
            className="btn btn-primary whitespace-nowrap"
            disabled={startMut.isPending}
            onClick={() => startMut.mutate()}
          >
            {startMut.isPending ? '...' : 'Включить'}
          </button>
        )}
        {isOn && mode === 'idle' && (
          <div className="flex flex-col gap-2">
            <button className="btn btn-ghost text-xs" onClick={() => setMode('regen')}>
              Перегенерировать резервные коды
            </button>
            <button className="btn btn-danger text-xs" onClick={() => setMode('disable')}>
              Отключить 2FA
            </button>
          </div>
        )}
      </div>

      {user && !user.email_verified && !isOn && (
        <div className="text-xs rounded-sm border-l-2 border-l-down bg-neutral-50 border border-neutral-200 text-neutral-700 p-3 flex items-center justify-between">
          <span>Перед включением 2FA рекомендуется подтвердить email.</span>
          <button
            className="underline hover:text-neutral-900"
            onClick={() => resendVerification(user.email)}
          >
            Отправить письмо повторно
          </button>
        </div>
      )}

      {/* ------------------------- Enrolling ------------------------- */}
      {mode === 'enrolling' && setupData && (
        <div className="space-y-3 border-t border-slate-200/40 pt-4">
          <p className="text-sm">
            1. Отсканируйте QR-код в приложении-аутентификаторе или введите секрет вручную.
          </p>
          <div className="flex flex-col md:flex-row gap-4 items-center">
            <img src={setupData.qr} alt="QR" className="w-44 h-44 rounded-md bg-white p-2" />
            <div className="flex-1 w-full">
              <div className="text-xs text-slate-500 mb-1">Секрет (ручной ввод)</div>
              <div className="font-mono text-sm bg-slate-100/60 rounded-lg px-3 py-2 break-all select-all">
                {setupData.secret}
              </div>
            </div>
          </div>
          <p className="text-sm mt-3">
            2. Введите 6-значный код из приложения, чтобы подтвердить.
          </p>
          <div className="flex gap-2">
            <input
              className="input text-center font-mono text-lg tracking-widest max-w-[200px]"
              placeholder="123456"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
              maxLength={6}
            />
            <button
              className="btn btn-primary"
              disabled={code.length !== 6 || confirmMut.isPending}
              onClick={() => confirmMut.mutate(code)}
            >
              {confirmMut.isPending ? 'Проверка...' : 'Подтвердить'}
            </button>
            <button className="btn btn-ghost" onClick={reset}>
              Отмена
            </button>
          </div>
          {error && <div className="text-xs text-down">{error}</div>}
        </div>
      )}

      {/* ------------------------- Recovery codes ------------------------- */}
      {recoveryCodes && (
        <div className="space-y-3 border-t border-slate-200/40 pt-4">
          <div className="rounded-sm border-l-2 border-l-down bg-neutral-50 border border-neutral-200 p-3 text-sm text-neutral-700">
            Сохраните эти резервные коды в надёжном месте. Каждый код можно использовать только
            один раз, вместо кода из приложения — например, если потеряете телефон.
            <strong className="block mt-1 text-neutral-900">Это единственный раз, когда они показываются.</strong>
          </div>
          <div className="grid grid-cols-2 gap-2 font-mono text-sm">
            {recoveryCodes.map((c) => (
              <div key={c} className="bg-slate-100/60 rounded-lg px-3 py-2 select-all">
                {c}
              </div>
            ))}
          </div>
          <div className="flex gap-2">
            <button
              className="btn btn-ghost text-xs"
              onClick={() => {
                const text = recoveryCodes.join('\n');
                navigator.clipboard?.writeText(text);
              }}
            >
              📋 Скопировать все
            </button>
            <button
              className="btn btn-primary"
              onClick={() => {
                setRecoveryCodes(null);
                reset();
              }}
            >
              Я сохранил(а)
            </button>
          </div>
        </div>
      )}

      {/* ------------------------- Disable ------------------------- */}
      {mode === 'disable' && (
        <div className="space-y-3 border-t border-slate-200/40 pt-4">
          <p className="text-sm text-slate-700">
            Введите текущий пароль и код из приложения (или резервный код), чтобы отключить 2FA.
          </p>
          <input
            className="input"
            type="password"
            placeholder="Текущий пароль"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <input
            className="input font-mono"
            placeholder="6-значный код или резервный"
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          {error && <div className="text-xs text-down">{error}</div>}
          <div className="flex gap-2">
            <button
              className="btn btn-danger"
              disabled={!password || !code || disableMut.isPending}
              onClick={() => disableMut.mutate({ p: password, c: code.trim() })}
            >
              {disableMut.isPending ? 'Отключение...' : 'Отключить 2FA'}
            </button>
            <button className="btn btn-ghost" onClick={reset}>
              Отмена
            </button>
          </div>
        </div>
      )}

      {/* ------------------------- Regenerate ------------------------- */}
      {mode === 'regen' && (
        <div className="space-y-3 border-t border-slate-200/40 pt-4">
          <p className="text-sm text-slate-700">
            Введите пароль и текущий код TOTP, чтобы получить новые резервные коды.
            Старые коды будут немедленно аннулированы.
          </p>
          <input
            className="input"
            type="password"
            placeholder="Текущий пароль"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <input
            className="input font-mono"
            placeholder="6-значный код"
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
            maxLength={6}
          />
          {error && <div className="text-xs text-down">{error}</div>}
          <div className="flex gap-2">
            <button
              className="btn btn-primary"
              disabled={!password || code.length !== 6 || regenMut.isPending}
              onClick={() => regenMut.mutate({ p: password, c: code })}
            >
              {regenMut.isPending ? 'Генерация...' : 'Выпустить новые коды'}
            </button>
            <button className="btn btn-ghost" onClick={reset}>
              Отмена
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
