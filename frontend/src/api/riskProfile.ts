import { api } from './client';

export interface QuestionOption {
  text: string;
}

export interface Question {
  id: string;
  text: string;
  options: QuestionOption[];
}

export interface QuestionsResponse {
  questions: Question[];
}

export type ProfileType = 'CONSERVATIVE' | 'MODERATE' | 'AGGRESSIVE';

export interface RiskProfile {
  id: number;
  user_id: number;
  profile_type: ProfileType;
  score: number;
  answers: Record<string, number>;
  completed_at: string;
}

export interface SubmitResponse {
  profile: RiskProfile;
  score: number;
  max_score: number;
}

export async function getQuestions(): Promise<QuestionsResponse> {
  const { data } = await api.get<QuestionsResponse>('/risk-profile/questions');
  return data;
}

export async function getMyProfile(): Promise<RiskProfile | null> {
  try {
    const { data } = await api.get<RiskProfile>('/risk-profile');
    return data;
  } catch (e: any) {
    if (e?.response?.status === 404) return null;
    throw e;
  }
}

export async function submitProfile(answers: Record<string, number>): Promise<SubmitResponse> {
  const { data } = await api.post<SubmitResponse>('/risk-profile', { answers });
  return data;
}
