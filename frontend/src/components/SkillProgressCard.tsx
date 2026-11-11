import { Icon, type IconName } from './Icon';
import type { Skill } from '../types/api';

const labels: Record<Skill, string> = {
  reading: 'Reading', listening: 'Listening', speaking: 'Speaking', writing: 'Writing',
};
const icons: Record<Skill, IconName> = {
  reading: 'book', listening: 'clock', speaking: 'spark', writing: 'leaf',
};

interface Props { skill: Skill; mastery: number; activitiesCompleted?: number; compact?: boolean }

export function SkillProgressCard({ skill, mastery, activitiesCompleted, compact = false }: Props) {
  const percent = Math.round(Math.max(0, Math.min(1, mastery)) * 100);
  return (
    <article className={`skill-card ${compact ? 'skill-card--compact' : ''}`}>
      <div className="skill-card__top">
        <span className={`skill-icon skill-icon--${skill}`}><Icon name={icons[skill]} /></span>
        <span className="skill-card__name">{labels[skill]}</span>
        <span className="skill-card__percent">{percent}%</span>
      </div>
      <div className="progress-track" role="progressbar" aria-label={`${labels[skill]} mastery`} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
        <span className={`progress-fill progress-fill--${skill}`} style={{ width: `${percent}%` }} />
      </div>
      <p className="skill-card__caption">BKT mastery estimate{activitiesCompleted !== undefined ? ` · ${activitiesCompleted} approved activities` : ""}</p>
    </article>
  );
}
