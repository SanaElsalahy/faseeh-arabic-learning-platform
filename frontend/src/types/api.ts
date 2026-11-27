export type Skill = 'reading' | 'listening' | 'speaking' | 'writing' | 'vocabulary' | 'grammar';
export type PrimarySkill = 'reading' | 'writing' | 'listening' | 'speaking';
export type ProficiencyLevel = 'A1' | 'A2' | 'B1' | 'B2' | 'C1' | 'C2';
export type ActivityType = 'word' | 'sentence' | 'passage';
export type CriticDecision = 'approved' | 'rejected' | 'requires_review';

export const PRIMARY_SKILLS: PrimarySkill[] = ['reading', 'writing', 'listening', 'speaking'];
export const ALL_SKILLS: Skill[] = ['reading', 'writing', 'listening', 'speaking', 'vocabulary', 'grammar'];
export const LEVELS: ProficiencyLevel[] = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'];

export type MasteryBySkill = Record<Skill, number>;

export interface VocabularyItem {
  correct_streak: number;
  review_interval_days: number;
  exposures?: number;
  status?: string;
  last_seen?: string;
  next_review?: string;
}

export interface LearnerProfile {
  learner_id: string;
  level: ProficiencyLevel;
  mastery: MasteryBySkill;
  vocabulary: Record<string, VocabularyItem>;
  recurring_weaknesses: string[];
  level_source: 'estimated' | 'self_selected' | 'placement';
  grammar: Record<string, { attempts: number; correct: number; mastery: number; last_seen?: string }>;
}

export interface ActivityHistoryItem {
  activity_id: string;
  skill: Skill;
  answer?: string | null;
  approved: boolean;
  correct?: boolean | null;
  critic?: string;
  score?: number | null;
  timestamp: string;
}

export interface LearnerProgress {
  learner_id: string;
  level: ProficiencyLevel;
  mastery: MasteryBySkill;
  activities_completed: number;
  activities_completed_by_skill: Record<Skill, number>;
  recent_history: ActivityHistoryItem[];
  due_vocabulary_reviews: string[];
  recurring_weaknesses: string[];
  skill_levels: Record<Skill, ProficiencyLevel>;
  accuracy_by_skill: Record<Skill, number | null>;
  grammar_weaknesses: string[];
  pending_review: number;
  vocabulary_summary: { tracked: number; known: number; due: string[] };
  level_source: 'estimated' | 'self_selected' | 'placement';
}

/** Learner-facing activity. The backend never includes answer keys, transcripts or translations here. */
export interface Activity {
  activity_id: string;
  skill: Skill;
  level: ProficiencyLevel;
  activity_type: ActivityType;
  prompt: string;
  instructions: string;
  content: string;
  choices: string[];
  audio_reference: string | null;
  assessment_criteria: string[];
  task: string | null;
  source: string | null;
  rubric: string[];
  audio_kind: 'human_recording' | 'tts' | null;
  tts_text: string | null;
  review_status: 'approved' | 'team_draft';
  level_basis: string | null;
  level_note: string | null;
  license: string | null;
  attribution: string | null;
  details: Record<string, unknown>;
}

export interface AgentResult {
  activity_id: string;
  skill: Skill;
  level: ProficiencyLevel;
  correct: boolean | null;
  confidence: number;
  feedback: string;
  correction?: string | null;
  explanation?: string | null;
  error_tags: string[];
  vocabulary_difficulties: string[];
  evidence: string;
  needs_external_review: boolean;
  score: number | null;
  rubric_scores: Record<string, number>;
  metrics: Record<string, unknown>;
  tutor_feedback: string | null;
  generated_by: string;
  measured: string[];
  not_measured: string[];
  reveal: Record<string, unknown>;
  weakness_tags: string[];
}

export interface CriticCheck { name: string; passed: boolean; detail: string }

export interface CriticReport {
  decision: CriticDecision;
  reasons: string[];
  checks: CriticCheck[];
  revision_requested: boolean;
  revision_instructions: string | null;
  reviewed_by: string;
}

export interface TraceStep { node: string; ms: number; [key: string]: unknown }

export interface Recommendation {
  skill: Skill;
  priority: 'review' | 'weakness' | 'practice' | 'stretch';
  reason: string;
  task?: string | null;
  topic?: string;
  level?: ProficiencyLevel;
  item?: string;
}

export interface Correction { original: string; corrected: string; explanation?: string }

export interface SubmissionResponse {
  learner_id: string;
  result: AgentResult | null;
  critic: CriticReport;
  presented_feedback: string;
  mastery: MasteryBySkill;
  state_updated: boolean;
  fallback: boolean;
  message: string;
  trace: TraceStep[];
  revisions: number;
  recommendations: Recommendation[];
  duplicate: boolean;
  progress: Record<string, unknown>;
  reveal: Record<string, unknown> & { corrections?: Correction[]; strengths?: string[] };
  transcript: string | null;
  asr: Record<string, unknown>;
}

export interface LearningRequestResponse {
  learner_id: string;
  intent: { skill: Skill | null; level: ProficiencyLevel | null; task: string | null; confidence: number; method: string; note: string };
  activity: Activity | null;
  trace: TraceStep[];
  recommendations?: Recommendation[];
  message: string;
}

export interface SkillEstimate {
  skill: string;
  level: ProficiencyLevel | null;
  confidence: number;
  items: number;
  correct: number;
  held_for_review: number;
  note: string;
  levels_visited: ProficiencyLevel[];
}

export interface PlacementReport {
  session_id: string;
  learner_id: string;
  completed_at: string;
  status: 'complete' | 'partial';
  overall_level: ProficiencyLevel | null;
  overall_method: string;
  skill_levels: Record<PrimarySkill, ProficiencyLevel | null>;
  estimates: Record<PrimarySkill, SkillEstimate>;
  strengths: string[];
  weaknesses: string[];
  recommended_start: Record<PrimarySkill, ProficiencyLevel>;
  recommendations: Recommendation[];
  explanation: string;
  disclaimer: string;
}

export interface PlacementView {
  session_id: string;
  learner_id: string;
  status: 'in_progress' | 'complete' | 'partial';
  current_skill: PrimarySkill | null;
  progress: {
    answered: number;
    planned: number;
    by_skill: Record<PrimarySkill, { answered: number; planned: number; done: boolean; current_level: ProficiencyLevel }>;
  };
  activity: Activity | null;
  report: PlacementReport | null;
  /** Every question served so far, in order (no results: those come with the report). */
  items?: { number: number; activity_id: string; skill: PrimarySkill; status: 'answered' | 'skipped' | 'current' }[];
  /** Present when an earlier question is open again to change its answer. */
  revisiting?: { activity_id: string; answer: string | null; skipped: boolean };
}

export interface TtsRequest {
  text: string; language: string; rate: number; provider: string; mode: string;
  audio_url: string | null; fallback_notice: string; voice_hints: string[];
}

export interface VocabularySearchHit {
  id: string; word: string; lemma: string; english: string; glosses: string[]; part_of_speech: string;
  level: ProficiencyLevel; example: { arabic: string; english?: string } | null;
}

export interface GrammarTopic { id: string; topic: string; title: string; level: ProficiencyLevel; exercises: number; review_status: string }

export interface SystemStatus {
  config: Record<string, string | boolean | number>;
  agents: Record<string, string>;
  content: { total_records: number; per_skill: Record<string, number>; coverage: Record<string, Record<string, number>>; coverage_gaps: string[] };
  database: Record<string, unknown>;
  speech: { stt: { provider: string; available: boolean; detail: string }; tts: { provider: string; available: boolean; detail: string } };
  nlp: { backend: string; morphology_db: string | null };
}

export type Lesson = Record<string, unknown> & { generated_by?: string; warnings?: string[]; reveals_answer?: boolean };
