import { FormEvent, useState } from 'react';
import { Link } from 'react-router-dom';
import { devOutboxLast, forgotPassword } from '@/api/auth';

export default function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [sent, setSent] = useState(false);
  const [devLink, setDevLink] = useState<string | null>(null);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      await forgotPassword(email);
      setSent(true);
      // In dev mode, we can fetch the last outbox entry so the user doesn't
      // need to copy the link from the backend console.
      try {
        const last = await devOutboxLast(email);
        if (last?.link) setDevLink(last.link);
      } catch {
        /* dev outbox isn't available in prod — ignore */
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <div className="w-full max-w-md card">
        <h1 className="text-2xl font-semibold text-center mb-2">Сброс пароля</h1>
        <p className="text-sm text-slate-400 text-center mb-6">
          Введите ваш email — мы пришлём ссылку для сброса пароля.
        </p>

        {!sent && (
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
            <button disabled={loading} className="btn btn-primary w-full">
              {loading ? 'Отправка...' : 'Отправить ссылку'}
            </button>
          </form>
        )}

        {sent && (
          <div className="space-y-3 text-sm">
            <div className="text-up">
              Если этот email зарегистрирован, ссылка уже отправлена. Проверьте почту
              (срок действия — 1 час).
            </div>
            {devLink && (
              <div className="card bg-surface-200/60 border-brand-500/40">
                <div className="text-xs text-slate-400 uppercase tracking-wider mb-2">
                  Dev-режим — письмо в outbox
                </div>
                <a
                  href={devLink}
                  className="text-brand-300 break-all hover:text-brand-200 underline"
                >
                  {devLink}
                </a>
              </div>
            )}
          </div>
        )}

        <div className="mt-6 text-center text-sm">
          <Link to="/login" className="text-slate-400 hover:text-slate-200">
            ← Назад ко входу
          </Link>
        </div>
      </div>
    </div>
  );
}
