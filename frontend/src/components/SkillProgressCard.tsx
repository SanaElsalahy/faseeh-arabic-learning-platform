import { Icon, type IconName } from './Icon';
import type { ProficiencyLevel, Skill } from '../types/api';

export const SKILL_LABELS: Record<Skill, string> = {
  reading: 'Reading', listening: 'Listening', speaking: 'Speaking', writing: 'Writing', vocabulary: 'Vocabulary', grammar: 'Grammar',
};
const icons: Record<Skill, IconName> = {
  reading: 'book', listening: 'ear', speaking: 'mic', writing: 'pen', vocabulary: 'words', grammar: 'rules',
};

interface Props { skill: Skill; mastery: number; level?: ProficiencyLevel; accuracy?: number | null; activitiesCompleted?: number; compact?: boolean }

export function SkillProgressCard({ skill, mastery, level, accuracy, activitiesCompleted, compact = false }: Props) {
  const percent = Math.round(Math.max(0, Math.min(1, mastery)) * 100);
  return (
    <article className={`skill-card ${compact ? 'skill-card--compact' : ''}`}>
      <div className="skill-card__top">
        <span className={`skill-icon skill-icon--${skill}`}><Icon name={icons[skill]} /></span>
        <span className="skill-card__name">{SKILL_LABELS[skill]}</span>
        {level && <span className="activity-level">{level}</span>}
        <span className="skill-card__percent">{percent}%</span>
      </div>
      <div className="progress-track" role="progressbar" aria-label={`${SKILL_LABELS[skill]} mastery`} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
        <span className={`progress-fill progress-fill--${skill}`} style={{ width: `${percent}%` }} />
      </div>
      <p className="skill-card__caption">Mastery estimate{activitiesCompleted !== undefined ? ` · ${activitiesCompleted} approved` : ''}{typeof accuracy === 'number' ? ` · ${Math.round(accuracy * 100)}% accuracy` : ''}</p>
    </article>
  );
}
