import { levelSourceName, useI18n } from '../i18n';
import { LEVELS, type MasteryBySkill, type ProficiencyLevel, type Skill } from '../types/api';

export function averageMastery(mastery: MasteryBySkill): number {
  const values = Object.values(mastery);
  if (!values.length) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

/** Overall CEFR band on a six-step rail. Per-skill levels are shown by the skill cards next to it. */
export function CefrJourney({ level, mastery, source }: {
  level: ProficiencyLevel;
  mastery: MasteryBySkill;
  skillLevels?: Record<Skill, ProficiencyLevel>;
  source?: string;
}) {
  const { t, lang } = useI18n();
  const currentIndex = LEVELS.indexOf(level);
  const nextLevel = LEVELS[currentIndex + 1];
  const average = averageMastery(mastery);

  return (
    <section className="cefr-card" aria-label={t('cefr.aria', { level })}>
      <div className="cefr-card__heading">
        <div><p className="eyebrow">{t('cefr.eyebrow')}</p><h2>{t('cefr.title', { level })}</h2></div>
        <div className="cefr-card__average"><strong>{Math.round(average * 100)}%</strong><span>{t('cefr.average')}</span></div>
      </div>
      <ol className="cefr-rail">
        {LEVELS.map((item, index) => {
          const state = index < currentIndex ? 'earlier' : index === currentIndex ? 'current' : index === currentIndex + 1 ? 'target' : 'future';
          return <li className={`cefr-rail__step cefr-rail__step--${state}`} key={item} aria-current={state === 'current' ? 'step' : undefined}>
            <span className="cefr-rail__node">{item}</span>
            <span className="cefr-rail__label">{state === 'current' ? t('cefr.current') : state === 'target' ? t('cefr.next') : ''}</span>
          </li>;
        })}
      </ol>
      <div className="cefr-card__note">
        <span>{source ? `${levelSourceName(source, lang)} · ` : ''}{nextLevel ? t('cefr.nextBand', { level: nextLevel }) : t('cefr.highest')}</span>
        <p>{t('cefr.note')}</p>
      </div>
    </section>
  );
}
