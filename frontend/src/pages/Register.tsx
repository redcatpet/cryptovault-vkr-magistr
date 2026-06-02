import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { login, register } from '@/api/auth';
import { useAuthStore } from '@/store/auth';

export default function Register() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const setAccessToken = useAuthStore((s) => s.setAccessToken);
  const setHasRefreshCookie = useAuthStore((s) => s.setHasRefreshCookie);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await register(email, password, fullName);
    } catch (err: any) {
      // If the email is already registered, gracefully fall through to login
      // so a user retrying after a transient error doesn't hit a dead end.
      const status = err?.response?.status;
      if (status !== 409) {
        const detail =
          err?.response?.data?.detail ?? err?.message ?? 'Не удалось зарегистрироваться';
        setError(
          `Регистрация: ${status ?? 'network'} — ${
            typeof detail === 'string' ? detail : JSON.stringify(detail)
          }`,
        );
        setLoading(false);
        return;
      }
    }
    try {
      const result = await login(email, password);
      if (result.kind === '2fa_required') {
        // Unlikely race with another client enabling 2FA — redirect to /login.
        navigate('/login', { replace: true });
        return;
      }
      setAccessToken(result.access_token);
      setHasRefreshCookie(true);
      navigate('/dashboard', { replace: true });
    } catch (err: any) {
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail ?? err?.message ?? 'Ошибка входа';
      setError(
        `Вход: ${status ?? 'network'} — ${
          typeof detail === 'string' ? detail : JSON.stringify(detail)
        }`,
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <div className="w-full max-w-md card">
        <h1 className="text-2xl font-semibold text-center mb-2">Регистрация</h1>
        <p className="text-sm text-slate-500 text-center mb-6">
          Создайте аккаунт, чтобы управлять портфелем финансовый активов
        </p>
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label className="label">Email</label>
            <input
              className="input"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="label">Имя (необязательно)</label>
            <input
              className="input"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
          <div>
            <label className="label">Пароль (минимум 8 символов)</label>
            <input
              className="input"
              type="password"
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          {error && <div className="text-sm text-down break-words">{error}</div>}
          <button disabled={loading} className="btn btn-primary w-full">
            {loading ? 'Создаём...' : 'Создать аккаунт'}
          </button>
        </form>
        <div className="mt-4 text-sm text-center text-slate-500">
          Уже есть аккаунт?{' '}
          <Link to="/login" className="text-brand-700 hover:text-brand-700">
            Войти
          </Link>
        </div>
      </div>
    </div>
  );
}
