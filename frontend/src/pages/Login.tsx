import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { login, loginStep2 } from '@/api/auth';
import { useAuthStore } from '@/store/auth';

type Stage = 'credentials' | '2fa';

export default function Login() {
  const [stage, setStage] = useState<Stage>('credentials');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [challengeId, setChallengeId] = useState<string | null>(null);
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const setAccessToken = useAuthStore((s) => s.setAccessToken);
  const setHasRefreshCookie = useAuthStore((s) => s.setHasRefreshCookie);

  const handleCredentials = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const result = await login(email, password);
      if (result.kind === '2fa_required') {
        setChallengeId(result.challenge_id);
        setStage('2fa');
      } else {
        setAccessToken(result.access_token);
        setHasRefreshCookie(true);
        navigate('/dashboard', { replace: true });
      }
    } catch (err: any) {
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail ?? err?.message ?? 'Ошибка входа';
      setError(`${status ?? 'network'} — ${typeof detail === 'string' ? detail : JSON.stringify(detail)}`);
    } finally {
      setLoading(false);
    }
  };

  const handle2FA = async (e: FormEvent) => {
    e.preventDefault();
    if (!challengeId) return;
    setLoading(true);
    setError(null);
    try {
      const tokens = await loginStep2(challengeId, code.trim());
      setAccessToken(tokens.access_token);
      setHasRefreshCookie(true);
      navigate('/dashboard', { replace: true });
    } catch (err: any) {
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail ?? err?.message ?? 'Неверный код';
      setError(`${status ?? 'network'} — ${detail}`);
      if (status === 400 && typeof detail === 'string' && detail.toLowerCase().includes('expired')) {
        setTimeout(() => {
          setStage('credentials');
          setChallengeId(null);
          setCode('');
        }, 1500);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-neutral-50">
      <div className="w-full max-w-md card">
        <div className="mb-6">
          <div className="font-mono font-bold tracking-tight text-neutral-900 text-base">
            RISKVAULT
          </div>
          <div className="text-2xs uppercase tracking-widest text-neutral-500 mt-0.5">
            Asset Management
          </div>
          <div className="mt-5 h-px bg-neutral-200" />
          <h1 className="mt-5 text-base font-semibold uppercase tracking-widest text-neutral-900">
            {stage === 'credentials' ? 'Авторизация' : 'Двухфакторная аутентификация'}
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            {stage === 'credentials'
              ? 'Платформа управления финансовый активами'
              : 'Введите 6-значный код или резервный код'}
          </p>
        </div>

        {stage === 'credentials' && (
          <form onSubmit={handleCredentials} className="space-y-4">
            <div>
              <label className="label">Email</label>
              <input
                className="input"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
              />
            </div>
            <div>
              <label className="label">Пароль</label>
              <input
                className="input"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
              />
            </div>
            {error && <div className="text-sm text-down break-words">{error}</div>}
            <button disabled={loading} className="btn btn-primary w-full">
              {loading ? 'Вход...' : 'Войти'}
            </button>
            <div className="flex justify-between text-sm text-slate-500 pt-2">
              <Link to="/forgot-password" className="text-brand-700 hover:text-brand-700">
                Забыли пароль?
              </Link>
              <Link to="/register" className="text-brand-700 hover:text-brand-700">
                Регистрация
              </Link>
            </div>
          </form>
        )}

        {stage === '2fa' && (
          <form onSubmit={handle2FA} className="space-y-4">
            <div>
              <label className="label">Код</label>
              <input
                className="input text-center text-xl font-mono tracking-widest"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\s/g, '').toUpperCase())}
                placeholder="123456"
                autoFocus
                maxLength={19}
                inputMode="text"
                autoComplete="one-time-code"
                pattern="[0-9]{6}|[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}"
              />
              <p className="text-xs text-slate-500 mt-1">
                Или используйте резервный код вида <code>ABCD-EF12-3456-7890</code>.
              </p>
            </div>
            {error && <div className="text-sm text-down break-words">{error}</div>}
            <button disabled={loading || code.length < 4} className="btn btn-primary w-full">
              {loading ? 'Проверка...' : 'Подтвердить'}
            </button>
            <button
              type="button"
              onClick={() => {
                setStage('credentials');
                setChallengeId(null);
                setCode('');
                setError(null);
              }}
              className="btn btn-ghost w-full"
            >
              Назад
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
