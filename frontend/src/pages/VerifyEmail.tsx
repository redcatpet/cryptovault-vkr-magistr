import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuthStore } from '@/store/auth';
import { resendVerification, verifyEmail } from '@/api/auth';

type Status = 'pending' | 'success' | 'error';

export default function VerifyEmail() {
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const [status, setStatus] = useState<Status>('pending');
  const [message, setMessage] = useState<string>('Проверяем ссылку...');
  const [resendEmail, setResendEmail] = useState('');
  const [resendSent, setResendSent] = useState(false);
  const authed = useAuthStore((s) => s.isAuthenticated());
  const called = useRef(false);

  useEffect(() => {
    if (!token) {
      setStatus('error');
      setMessage('В ссылке нет токена верификации.');
      return;
    }
    if (called.current) return;
    called.current = true;
    (async () => {
      try {
        const user = await verifyEmail(token);
        setStatus('success');
        setMessage(`Email ${user.email} подтверждён. Можете пользоваться платформой.`);
      } catch (err: any) {
        setStatus('error');
        const detail = err?.response?.data?.detail ?? err?.message ?? 'Неверный токен';
        setMessage(typeof detail === 'string' ? detail : JSON.stringify(detail));
      }
    })();
  }, [token]);

  const onResend = async () => {
    if (!resendEmail) return;
    try {
      await resendVerification(resendEmail);
      setResendSent(true);
    } catch {
      setResendSent(true); // silent-success UX: never hint at whether email exists
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <div className="w-full max-w-md card text-center">
        <div className="text-4xl mb-3">
          {status === 'success' ? '✅' : status === 'error' ? '⚠️' : '⏳'}
        </div>
        <h1 className="text-xl font-semibold mb-2">Подтверждение email</h1>
        <p
          className={
            status === 'success' ? 'text-up' : status === 'error' ? 'text-down' : 'text-slate-300'
          }
        >
          {message}
        </p>

        {status === 'error' && (
          <div className="mt-6 border-t border-surface-300/40 pt-4 text-left">
            <p className="text-sm text-slate-400 mb-3">
              Попробуйте запросить новое письмо:
            </p>
            {!resendSent ? (
              <div className="space-y-2">
                <input
                  className="input"
                  type="email"
                  placeholder="your@email.com"
                  value={resendEmail}
                  onChange={(e) => setResendEmail(e.target.value)}
                />
                <button onClick={onResend} className="btn btn-primary w-full">
                  Отправить заново
                </button>
              </div>
            ) : (
              <div className="text-sm text-up">
                Если такой email зарегистрирован, письмо уже отправлено.
              </div>
            )}
          </div>
        )}

        <div className="mt-6">
          <Link
            to={authed ? '/dashboard' : '/login'}
            className="text-brand-300 hover:text-brand-200"
          >
            {authed ? 'В Dashboard →' : 'Войти →'}
          </Link>
        </div>
      </div>
    </div>
  );
}
