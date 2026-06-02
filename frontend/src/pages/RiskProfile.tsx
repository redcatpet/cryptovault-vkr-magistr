import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getMyProfile,
  getQuestions,
  submitProfile,
  type ProfileType,
} from '@/api/riskProfile';

const PROFILE_LABEL: Record<ProfileType, { title: string; tone: string; copy: string }> = {
  CONSERVATIVE: {
    title: 'Консервативный',
    tone: 'text-up bg-up/10 border-up/30',
    copy:
      'Приоритет — сохранение покупательной способности. Платформа будет ' +
      'предлагать структуру с упором на менее волатильные российские бумаги.',
  },
  MODERATE: {
    title: 'Сбалансированный',
    tone: 'text-brand-700 bg-brand-500/10 border-brand-500/30',
    copy:
      'Готовность к умеренной волатильности ради роста. Структура: смесь ' +
      'более устойчивых акций и бумаг со средним уровнем риска.',
  },
  AGGRESSIVE: {
    title: 'Агрессивный',
    tone: 'text-down bg-down/10 border-down/30',
    copy:
      'Высокая толерантность к просадкам и опыт работы с волатильными ' +
      'активами. Структура может включать большую долю высоковолатильных акций.',
  },
};

export default function RiskProfilePage() {
  const qc = useQueryClient();

  const questionsQ = useQuery({
    queryKey: ['risk-profile', 'questions'],
    queryFn: getQuestions,
    staleTime: Infinity, // questions are static
  });

  const profileQ = useQuery({
    queryKey: ['risk-profile', 'me'],
    queryFn: getMyProfile,
  });

  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [showResult, setShowResult] = useState(false);
  const [isRetaking, setIsRetaking] = useState(false);

  // If we already have a profile, pre-populate the answer state.
  useEffect(() => {
    if (profileQ.data) setAnswers(profileQ.data.answers);
  }, [profileQ.data]);

  const submitMut = useMutation({
    mutationFn: (a: Record<string, number>) => submitProfile(a),
    onSuccess: (data) => {
      qc.setQueryData(['risk-profile', 'me'], data.profile);
      setIsRetaking(false);
      setShowResult(true);
    },
  });

  const questions = questionsQ.data?.questions ?? [];
  const isComplete =
    questions.length > 0 &&
    questions.every((q) => typeof answers[q.id] === 'number');

  const showSubmittedResult = Boolean(submitMut.data && showResult && !isRetaking);
  const showExisting = Boolean(
    profileQ.data && !showSubmittedResult && !isRetaking,
  );
  const showForm = isRetaking || (!showExisting && !showSubmittedResult);

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold">Ваш риск-профиль</h1>
        <p className="text-slate-500 text-sm">
          Тест из {questions.length || '7'} вопросов, адаптированный из методики
          тестирования неквалифицированных инвесторов Банка России (Положение
          № 706-П, ст. 3.1 ФЗ № 39-ФЗ). Ваш ответ нигде не публикуется и
          используется только для подбора целевой структуры портфеля.
        </p>
      </div>

      {showExisting && profileQ.data && (
        <ResultCard
          profile_type={profileQ.data.profile_type}
          score={profileQ.data.score}
          max_score={38}
          completed_at={profileQ.data.completed_at}
          onRetake={() => {
            submitMut.reset();
            setShowResult(false);
            setIsRetaking(true);
          }}
        />
      )}

      {showSubmittedResult && submitMut.data && (
        <ResultCard
          profile_type={submitMut.data.profile.profile_type}
          score={submitMut.data.score}
          max_score={submitMut.data.max_score}
          completed_at={submitMut.data.profile.completed_at}
          onRetake={() => {
            setShowResult(false);
            setIsRetaking(true);
            submitMut.reset();
          }}
        />
      )}

      {showForm && (
        <div className="space-y-4">
          {questions.map((q, idx) => (
            <div key={q.id} className="card space-y-3">
              <div className="flex items-baseline gap-2">
                <span className="text-brand-700 font-mono text-sm">{idx + 1}.</span>
                <h3 className="font-semibold">{q.text}</h3>
              </div>
              <div className="space-y-2">
                {q.options.map((o, oi) => {
                  const checked = answers[q.id] === oi;
                  return (
                    <label
                      key={oi}
                      className={`flex items-center gap-3 px-3 py-2 rounded-md cursor-pointer border transition ${
                        checked
                          ? 'border-brand-500/60 bg-brand-500/10'
                          : 'border-slate-200/40 hover:bg-slate-100/40'
                      }`}
                    >
                      <input
                        type="radio"
                        className="accent-brand-500"
                        name={q.id}
                        checked={checked}
                        onChange={() =>
                          setAnswers((s) => ({ ...s, [q.id]: oi }))
                        }
                      />
                      <span className="text-sm">{o.text}</span>
                    </label>
                  );
                })}
              </div>
            </div>
          ))}

          <div className="flex items-center justify-between gap-4 sticky bottom-2">
            <div className="text-sm text-slate-500">
              Отвечено: {Object.keys(answers).length} / {questions.length}
            </div>
            <button
              className="btn btn-primary"
              disabled={!isComplete || submitMut.isPending}
              onClick={() => submitMut.mutate(answers)}
            >
              {submitMut.isPending ? 'Расчёт…' : 'Рассчитать профиль'}
            </button>
          </div>

          {submitMut.error && (
            <div className="text-sm text-down break-words">
              {(submitMut.error as any)?.response?.data?.detail ??
                'Не удалось рассчитать профиль'}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ResultCard({
  profile_type,
  score,
  max_score,
  completed_at,
  onRetake,
}: {
  profile_type: ProfileType;
  score: number;
  max_score: number;
  completed_at: string;
  onRetake: () => void;
}) {
  const meta = PROFILE_LABEL[profile_type];
  return (
    <div className={`card space-y-3 border ${meta.tone}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-xs uppercase tracking-wider text-slate-500">
            Ваш профиль
          </div>
          <h2 className="text-2xl font-bold">{meta.title}</h2>
        </div>
        <div className="text-right">
          <div className="text-xs uppercase tracking-wider text-slate-500">
            Балл
          </div>
          <div className="text-2xl font-mono">
            {score}
            <span className="text-slate-500 text-sm"> / {max_score}</span>
          </div>
        </div>
      </div>
      <p className="text-sm">{meta.copy}</p>
      <div className="text-xs text-slate-500">
        Пройден: {new Date(completed_at).toLocaleString('ru-RU')}
      </div>
      <div className="flex gap-2 pt-2">
        <Link to="/portfolios" className="btn btn-primary">
          Перейти к рекомендациям →
        </Link>
        <button className="btn btn-ghost" onClick={onRetake}>
          Пройти заново
        </button>
      </div>
    </div>
  );
}
