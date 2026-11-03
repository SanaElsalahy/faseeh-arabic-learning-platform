import type {
  Activity,
  ActivityType,
  LearnerProfile,
  LearnerProgress,
  ProficiencyLevel,
  Skill,
  SubmissionResponse,
} from '../types/api';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
    });
  } catch {
    throw new Error(`Could not reach the learning server at ${API_BASE_URL}. Check that FastAPI is running.`);
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json() as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Keep the useful status message if the server did not return JSON.
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

const learnerPath = (learnerId: string, suffix: string) =>
  `/learners/${encodeURIComponent(learnerId)}${suffix}`;

export const api = {
  health: () => request<{ status: string }>('/health'),
  profile: (learnerId: string) => request<LearnerProfile>(learnerPath(learnerId, '/profile')),
  progress: (learnerId: string) => request<LearnerProgress>(learnerPath(learnerId, '/progress')),
  nextTask: (learnerId: string, skill?: Skill) => {
    const query = skill ? `?skill=${encodeURIComponent(skill)}` : '';
    return request<{ learner_id: string; activity: Activity }>(learnerPath(learnerId, `/next-task${query}`));
  },
  createActivity: (learnerId: string, input: {
    skill: Skill;
    level?: ProficiencyLevel;
    activity_type?: ActivityType;
  }) => request<{ learner_id: string; activity: Activity }>(learnerPath(learnerId, '/activities'), {
    method: 'POST',
    body: JSON.stringify(input),
  }),
  submit: (learnerId: string, input: {
    activity_id: string;
    answer?: string;
    transcript?: string;
    audio_reference?: string;
  }) => request<SubmissionResponse>(learnerPath(learnerId, '/submit'), {
    method: 'POST',
    body: JSON.stringify(input),
  }),
};
