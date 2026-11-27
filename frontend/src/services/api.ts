import { createNdjsonReader } from '../lib/ndjson';
import type {
  Activity, ActivityType, GrammarTopic, LearnerProfile, LearnerProgress, LearningRequestResponse, Lesson,
  PlacementReport, PlacementView, ProficiencyLevel, Recommendation, Skill, SubmissionResponse, SystemStatus,
  TtsRequest, VocabularySearchHit,
} from '../types/api';

/**
 * The API address comes only from the build (VITE_API_BASE_URL). The default, `/api`, is the same
 * origin as the app: the Vite dev server proxies it to the backend (vite.config.ts). Same-origin is
 * what Stage 2 needs for HttpOnly session cookies, so learners can no longer change it in Settings.
 */
const BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '');

export function apiBaseUrl(): string {
  return BASE;
}

export function audioUrl(reference: string | null): string | null {
  if (!reference) return null;
  return reference.startsWith('http') ? reference : `${BASE}${reference}`;
}

/**
 * Error from the API. `code` is stable and translated by the UI:
 * - `network`: the server could not be reached
 * - a backend code such as `arabic_only_disallowed`, `auth_not_available`, `dev_api_not_available`
 * - `http_<status>` when the backend sent no code
 */
export class ApiError extends Error {
  constructor(message: string, readonly code: string, readonly status: number, readonly detail?: unknown) {
    super(message);
    this.name = 'ApiError';
  }
}

/** Fired when the server says the session is missing or has ended, so the app can return to sign-in. */
export const SESSION_ENDED_EVENT = 'faseeh:session-ended';
const SESSION_CODES = new Set(['session_expired', 'not_authenticated']);
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  const method = (init?.method ?? 'GET').toUpperCase();
  try {
    const isForm = init?.body instanceof FormData;
    response = await fetch(`${BASE}${path}`, {
      // The session is an HttpOnly cookie the browser sends to our own origin; JavaScript never sees it.
      credentials: 'same-origin',
      ...init,
      headers: {
        ...(init?.body && !isForm ? { 'Content-Type': 'application/json' } : {}),
        // Required by the backend on every state-changing request (CSRF protection).
        ...(SAFE_METHODS.has(method) ? {} : { 'X-Faseeh-Request': '1' }),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError('network', 'network', 0);
  }
  if (!response.ok) {
    let body: { detail?: unknown } = {};
    try { body = await response.json() as { detail?: unknown }; } catch { /* keep the status message */ }
    throw apiErrorFrom(response.status, body.detail, path);
  }
  return response.json() as Promise<T>;
}

/** ApiError from an HTTP status and FastAPI's `detail` (string, validation list or {code, message}). */
function apiErrorFrom(status: number, detail: unknown, path: string): ApiError {
  let message = `Request failed (${status})`;
  let code = `http_${status}`;
  if (typeof detail === 'string') message = detail;
  else if (Array.isArray(detail)) message = detail.map(d => (d as { msg?: string }).msg ?? '').join('; ');
  else if (detail && typeof detail === 'object') {
    const d = detail as { code?: string; message?: string };
    if (d.code) code = d.code;
    if (d.message) message = d.message;
  }
  if (status === 401 && SESSION_CODES.has(code) && !path.startsWith('/auth/')) {
    window.dispatchEvent(new CustomEvent(SESSION_ENDED_EVENT, { detail: code }));
  }
  return new ApiError(message, code, status, detail);
}

/** Progress of a recorded answer, as the server reports it. */
export type RecordingStage = 'uploading' | 'recognising' | 'checking';
export interface RecordingCallbacks {
  /** The upload arrived (`recognising`) or the transcript is known (`checking`). */
  onStage?: (stage: RecordingStage) => void;
  /** What the learner said, as soon as speech recognition finishes (before grading). */
  onTranscript?: (text: string) => void;
}

/** Longest a learner waits for a recorded answer before being asked to try again. */
export const RECORDING_TIMEOUT_MS = Number(import.meta.env.VITE_RECORDING_TIMEOUT_MS) || 90_000;

/**
 * Upload a recording to a `?stream=true` route and follow its NDJSON events
 * (`received` → `transcript` → `result` | `error`). Throws ApiError with code `timeout` when the
 * server takes longer than RECORDING_TIMEOUT_MS, and `network` when it cannot be reached.
 */
async function postRecording<T>(path: string, form: FormData, callbacks: RecordingCallbacks = {}): Promise<T> {
  const controller = new AbortController();
  let timedOut = false;
  const timer = window.setTimeout(() => { timedOut = true; controller.abort(); }, RECORDING_TIMEOUT_MS);
  const fail = (err: unknown): never => {
    if (err instanceof ApiError) throw err;
    throw timedOut ? new ApiError('timeout', 'timeout', 0) : new ApiError('network', 'network', 0);
  };
  try {
    callbacks.onStage?.('uploading');
    let response: Response;
    try {
      response = await fetch(`${BASE}${path}${path.includes('?') ? '&' : '?'}stream=true`, {
        method: 'POST', body: form, credentials: 'same-origin', signal: controller.signal,
        headers: { 'X-Faseeh-Request': '1' },
      });
    } catch (err) { return fail(err); }
    if (!response.ok) {
      // Refused before processing started (sign-in, ownership, upload size): a plain JSON error.
      let body: { detail?: unknown } = {};
      try { body = await response.json() as { detail?: unknown }; } catch { /* keep the status message */ }
      throw apiErrorFrom(response.status, body.detail, path);
    }
    if (!response.body || !(response.headers.get('content-type') ?? '').includes('ndjson')) {
      // A server without streaming support answers with the plain JSON body.
      return await response.json() as T;
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const lines = createNdjsonReader<{ event: string; text?: string; data?: unknown; status?: number; detail?: unknown }>();
    for (;;) {
      let chunk: ReadableStreamReadResult<Uint8Array>;
      try { chunk = await reader.read(); } catch (err) { return fail(err); }
      for (const event of lines.push(decoder.decode(chunk.value ?? new Uint8Array(), { stream: !chunk.done }))) {
        if (event.event === 'received') callbacks.onStage?.('recognising');
        else if (event.event === 'transcript') { callbacks.onTranscript?.(event.text ?? ''); callbacks.onStage?.('checking'); }
        else if (event.event === 'result') return event.data as T;
        else if (event.event === 'error') throw apiErrorFrom(event.status ?? 500, event.detail, path);
      }
      if (chunk.done) throw new ApiError('The connection closed before a result arrived.', 'network', 0);
    }
  } finally {
    window.clearTimeout(timer);
  }
}

/** Safari records MP4/AAC, other browsers WebM or Ogg Opus: name the upload after what it really is. */
function recordingFilename(blob: Blob): string {
  const type = blob.type.toLowerCase();
  return type.includes('mp4') ? 'recording.m4a' : type.includes('ogg') ? 'recording.ogg' : 'recording.webm';
}

/** One id per recording, so a repeated upload of the same answer is never graded twice. */
function newSubmissionId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

const learnerPath = (learnerId: string, suffix: string) => `/learners/${encodeURIComponent(learnerId)}${suffix}`;
const json = (body: unknown, method = 'POST'): RequestInit => ({ method, body: JSON.stringify(body) });

// ------------------------------------------------------------------ authentication (Stage 2 contract)

export type Role = 'learner' | 'developer';
/** Safe account fields from the server. Never contains passwords, hashes or tokens. */
export interface SessionUser { id?: number; username: string; display_name?: string; learner_id: string; role: Role; session?: Role }
export interface SessionInfo { authenticated: boolean; auth_available: boolean; user: SessionUser | null }

export const authApi = {
  /** Stage 2 backends answer `auth_available: true`. Older backends answer `false` (Stage 1) or 404. */
  session: async (): Promise<SessionInfo> => {
    try { return await request<SessionInfo>('/auth/session'); }
    catch (err) {
      if (err instanceof ApiError && err.status === 404) return { authenticated: false, auth_available: false, user: null };
      throw err;
    }
  },
  login: (username: string, password: string) => request<SessionInfo>('/auth/login', json({ username, password })),
  signup: (username: string, password: string) => request<SessionInfo>('/auth/signup', json({ username, password })),
  developerLogin: (username: string, developerKey: string) =>
    request<SessionInfo>('/auth/developer/login', json({ username, developer_key: developerKey })),
  logout: () => request<{ ok: boolean }>('/auth/logout', { method: 'POST' }),
};

// ------------------------------------------------------------------ developer data (Stage 2 contract)

export type DevSection = 'learners' | 'users' | 'progress' | 'mastery' | 'activities' | 'attempts' | 'placements'
  | 'recommendations' | 'sessions' | 'runs' | 'agents' | 'routing' | 'critic' | 'logs' | 'errors' | 'audit';
export interface DevPage { items: Record<string, unknown>[]; total: number; next_cursor?: string | null }

export const devApi = {
  section: (section: DevSection, params: Record<string, string>) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '')).toString();
    return request<DevPage>(`/dev/${section}${query ? `?${query}` : ''}`);
  },
  runEvents: (runId: string) => request<{ run_id: string; events: Record<string, unknown>[] }>(`/dev/runs/${encodeURIComponent(runId)}/events`),
  learnerOverview: (learnerId: string) => request<Record<string, unknown>>(`/dev/learners/${encodeURIComponent(learnerId)}/overview`),
  // Account configuration (audited on the server). There are no endpoints that change learner progress.
  linkLearner: (userId: number, learnerId: string) =>
    request<{ ok: boolean }>(`/dev/users/${userId}/link-learner`, json({ learner_id: learnerId, confirm: true })),
  resetPassword: (userId: number, newPassword: string) =>
    request<{ ok: boolean }>(`/dev/users/${userId}/password-reset`, json({ new_password: newPassword })),
  revokeSessions: (userId: number) => request<{ ok: boolean; revoked: number }>(`/dev/users/${userId}/revoke-sessions`, { method: 'POST' }),
};

// ------------------------------------------------------------------ learning

export const api = {
  health: () => request<{ status: string }>('/health'),
  systemStatus: () => request<SystemStatus>('/system/status'),
  profile: (learnerId: string) => request<LearnerProfile>(learnerPath(learnerId, '/profile')),
  progress: (learnerId: string) => request<LearnerProgress>(learnerPath(learnerId, '/progress')),
  setLevel: (learnerId: string, level: ProficiencyLevel) =>
    request<{ level: ProficiencyLevel; level_source: string }>(learnerPath(learnerId, '/level'), json({ level }, 'PUT')),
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
  submitAudio: (learnerId: string, activityId: string, blob: Blob, callbacks?: RecordingCallbacks) => {
    const form = new FormData();
    form.append('activity_id', activityId);
    form.append('submission_id', newSubmissionId());
    form.append('file', blob, recordingFilename(blob));
    return postRecording<SubmissionResponse>(learnerPath(learnerId, '/submit-audio'), form, callbacks);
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
  placementStatus: (sessionId: string, itemId?: string) => request<PlacementView>(`/placement/${sessionId}${itemId ? `?item=${encodeURIComponent(itemId)}` : ''}`),
  placementAnswer: (sessionId: string, input: { activity_id: string; answer?: string; transcript?: string; skip?: boolean }) =>
    request<PlacementView>(`/placement/${sessionId}/answer`, json(input)),
  placementAnswerAudio: (sessionId: string, activityId: string, blob: Blob, callbacks?: RecordingCallbacks) => {
    const form = new FormData();
    form.append('activity_id', activityId);
    form.append('file', blob, recordingFilename(blob));
    return postRecording<PlacementView>(`/placement/${sessionId}/answer-audio`, form, callbacks);
  },
  placementFinish: (sessionId: string) => request<PlacementView>(`/placement/${sessionId}/finish`, { method: 'POST' }),
};
