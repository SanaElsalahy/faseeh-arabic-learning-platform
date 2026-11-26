import { skillName, useI18n } from '../i18n';
import type { ProficiencyLevel, Skill } from '../types/api';
import { Icon, type IconName } from './Icon';

export const SKILL_ICONS: Record<Skill, IconName> = {
  reading: 'book', listening: 'ear', speaking: 'mic', writing: 'pen', vocabulary: 'words', grammar: 'rules',
};

interface Props { skill: Skill; mastery: number; level?: ProficiencyLevel; accuracy?: number | null; activitiesCompleted?: number }

export function SkillProgressCard({ skill, mastery, level, accuracy, activitiesCompleted }: Props) {
  const { t, lang } = useI18n();
  const percent = Math.round(Math.max(0, Math.min(1, mastery)) * 100);
  const name = skillName(skill, lang);
  const caption = [t('skillCard.mastery'),
    activitiesCompleted !== undefined ? t('skillCard.completed', { n: activitiesCompleted }) : null,
    typeof accuracy === 'number' ? t('skillCard.accuracy', { n: Math.round(accuracy * 100) }) : null].filter(Boolean).join(' · ');
  return (
    <article className="skill-card">
      <div className="skill-card__top">
        <span className={`skill-icon skill-icon--${skill}`}><Icon name={SKILL_ICONS[skill]} /></span>
        <span className="skill-card__name">{name}</span>
        {level && <span className="activity-level">{level}</span>}
        <span className="skill-card__percent">{percent}%</span>
      </div>
      <div className="progress-track" role="progressbar" aria-label={t('skillCard.masteryAria', { skill: name })} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
        <span className={`progress-fill progress-fill--${skill}`} style={{ width: `${percent}%` }} />
      </div>
      <p className="skill-card__caption">{caption}</p>
    </article>
  );
}
