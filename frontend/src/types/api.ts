export type Skill = 'reading' | 'listening' | 'speaking' | 'writing';
export type ProficiencyLevel = 'A1' | 'A2' | 'B1' | 'B2' | 'C1' | 'C2';
export type ActivityType = 'word' | 'sentence' | 'passage';
export type CriticDecision = 'approved' | 'rejected' | 'requires_review';

export type MasteryBySkill = Record<Skill, number>;

export interface LearnerProfile {
  learner_id: string;
  level: ProficiencyLevel;
  mastery: MasteryBySkill;
  vocabulary: Record<string, {
    correct_streak: number;
    review_interval_days: number;
    last_seen?: string;
    next_review?: string;
  }>;
  recurring_weaknesses: string[];
}

export interface ActivityHistoryItem {
  activity_id: string;
  skill: Skill;
  answer?: string | null;
  approved: boolean;
  correct?: boolean | null;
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
}

/** Learner-facing activity schema. The backend deliberately omits answer keys. */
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
  vocabulary: string[];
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
}

export interface CriticReport {
  decision: CriticDecision;
  reasons: string[];
}

export interface SubmissionResponse {
  learner_id: string;
  result: AgentResult | null;
  critic: CriticReport;
  presented_feedback: string;
  mastery: MasteryBySkill;
  state_updated: boolean;
  fallback: boolean;
  message: string;
}
