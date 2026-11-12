import type {
  Activity, ActivityType, GrammarTopic, LearnerProfile, LearnerProgress, LearningRequestResponse, Lesson,
  PlacementReport, PlacementView, ProficiencyLevel, Recommendation, Skill, SubmissionResponse, SystemStatus,
  TtsRequest, VocabularySearchHit,
} from '../types/api';

const DEFAULT_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const STORAGE_KEY = 'faseeh.apiBase';

/** The API base URL is configurable from Settings (stored in this browser only). */
export function apiBaseUrl(): string {
  try { return (window.localStorage.getItem(STORAGE_KEY) || DEFAULT_BASE).replace(/\/$/, ''); }
  catch { return DEFAULT_BASE; }
}

export function setApiBaseUrl(url: string | null): void {
  try {
    if (url && url.trim()) window.localStorage.setItem(STORAGE_KEY, url.trim());
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch { /* storage can be unavailable */ }
}

export function audioUrl(reference: string | null): string | null {
  if (!reference) return null;
  return reference.startsWith('http') ? reference : `${apiBaseUrl()}${reference}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    const isForm = init?.body instanceof FormData;
    response = await fetch(`${apiBaseUrl()}${path}`, {
      ...init,
      headers: { ...(init?.body && !isForm ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
    });
  } catch {
    throw new Error(`Could not reach the learning server at ${apiBaseUrl()}. Check that the backend is running (uvicorn app.main:app).`);
  }
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json() as { detail?: string | { msg: string }[] };
      if (typeof body.detail === 'string') detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map(d => d.msg).join('; ');
    } catch { /* keep the status message */ }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

const learnerPath = (learnerId: string, suffix: string) => `/learners/${encodeURIComponent(learnerId)}${suffix}`;
const json = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) });

export const api = {
  health: () => request<{ status: string }>('/health'),
  systemStatus: () => request<SystemStatus>('/system/status'),
  profile: (learnerId: string) => request<LearnerProfile>(learnerPath(learnerId, '/profile')),
  progress: (learnerId: string) => request<LearnerProgress>(learnerPath(learnerId, '/progress')),
  setLevel: (learnerId: string, level: ProficiencyLevel) =>
    request<{ level: ProficiencyLevel; level_source: string }>(learnerPath(learnerId, '/level'), { method: 'PUT', body: JSON.stringify({ level }) }),
  recommendations: (learnerId: string) =>
    request<{ recommendations: Recommendation[] }>(learnerPath(learnerId, '/recommendations')),
  learnerVocabulary: (learnerId: string) =>
    request<{ items: Record<string, unknown>; known: string[]; learning: string[]; due_for_review: string[]; tracked: number }>(learnerPath(learnerId, '/vocabulary')),
  nextTask: (learnerId: string, skill?: Skill) => {
    const query = skill ? `?skill=${encodeURIComponent(skill)}` : '';
    return request<{ learner_id: string; activity: Activity; trace: unknown[]; recommendations: Recommendation[] }>(learnerPath(learnerId, `/next-task${query}`));
  },
  createActivity: (learnerId: string, input: { skill: Skill; level?: ProficiencyLevel; activity_type?: ActivityType; task?: string }) =>
    request<{ learner_id: string; activity: Activity }>(learnerPath(learnerId, '/activities'), json(input)),
  learningRequest: (learnerId: string, message: string) =>
    request<LearningRequestResponse>(learnerPath(learnerId, '/request'), json({ message })),
  submit: (learnerId: string, input: { activity_id: string; answer?: string; transcript?: string; audio_reference?: string; submission_id?: string }) =>
    request<SubmissionResponse>(learnerPath(learnerId, '/submit'), json(input)),
  submitAudio: (learnerId: string, activityId: string, blob: Blob, filename = 'recording.webm') => {
    const form = new FormData();
    form.append('activity_id', activityId);
    form.append('file', blob, filename);
    return request<SubmissionResponse>(learnerPath(learnerId, '/submit-audio'), { method: 'POST', body: form });
  },
  lesson: (activityId: string, useLlm = false) =>
    request<{ activity_id: string; lesson: Lesson | null }>(`/activities/${encodeURIComponent(activityId)}/lesson?use_llm=${useLlm}`),
  tts: (text: string, rate = 0.9) => request<TtsRequest>(`/speech/tts?text=${encodeURIComponent(text)}&rate=${rate}`),
  transcribe: (blob: Blob, filename = 'recording.webm') => {
    const form = new FormData();
    form.append('file', blob, filename);
    return request<{ text: string; provider: string; model: string }>('/speech/transcribe', { method: 'POST', body: form });
  },
  vocabularySearch: (q: string) => request<{ results: VocabularySearchHit[] }>(`/vocabulary/search?q=${encodeURIComponent(q)}`),
  grammarTopics: (level?: ProficiencyLevel) => request<{ topics: GrammarTopic[] }>(`/grammar/topics${level ? `?level=${level}` : ''}`),
  placementStart: (learnerId: string) => request<PlacementView>(learnerPath(learnerId, '/placement/start'), { method: 'POST' }),
  placementLatest: (learnerId: string) => request<{ report: PlacementReport | null }>(learnerPath(learnerId, '/placement/latest')),
  placementStatus: (sessionId: string) => request<PlacementView>(`/placement/${sessionId}`),
  placementAnswer: (sessionId: string, input: { activity_id: string; answer?: string; transcript?: string; skip?: boolean }) =>
    request<PlacementView>(`/placement/${sessionId}/answer`, json(input)),
  placementAnswerAudio: (sessionId: string, activityId: string, blob: Blob) => {
    const form = new FormData();
    form.append('activity_id', activityId);
    form.append('file', blob, 'recording.webm');
    return request<PlacementView>(`/placement/${sessionId}/answer-audio`, { method: 'POST', body: form });
  },
  placementFinish: (sessionId: string) => request<PlacementView>(`/placement/${sessionId}/finish`, { method: 'POST' }),
};
