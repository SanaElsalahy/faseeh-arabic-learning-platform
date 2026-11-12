import { LEVELS, type MasteryBySkill, type ProficiencyLevel, type Skill } from '../types/api';

const skillNames: Record<Skill, string> = {
  reading: 'Reading', listening: 'Listening', speaking: 'Speaking', writing: 'Writing', vocabulary: 'Vocabulary', grammar: 'Grammar',
};

export function averageMastery(mastery: MasteryBySkill): number {
  const values = Object.values(mastery);
  if (!values.length) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

export function CefrJourney({ level, mastery, skillLevels, source, compact = false }: {
  level: ProficiencyLevel;
  mastery: MasteryBySkill;
  skillLevels?: Record<Skill, ProficiencyLevel>;
  source?: string;
  compact?: boolean;
}) {
  const currentIndex = LEVELS.indexOf(level);
  const nextLevel = LEVELS[currentIndex + 1];
  const average = averageMastery(mastery);
  const skillSummary = (Object.keys(skillNames) as Skill[])
    .map(skill => `${skillNames[skill]} ${skillLevels?.[skill] ?? ''} ${Math.round(mastery[skill] * 100)}%`)
    .join(', ');

  return (
    <section className={`cefr-card ${compact ? 'cefr-card--compact' : ''}`} aria-label={`CEFR journey, current estimated level ${level}`}>
      <div className="cefr-card__heading">
        <div><p className="eyebrow">YOUR CEFR JOURNEY</p><h2>One step at a time</h2></div>
        <div className="cefr-card__average"><strong>{Math.round(average * 100)}%</strong><span>average mastery across six skills</span></div>
      </div>
      <ol className="cefr-rail">
        {LEVELS.map((item, index) => {
          const state = index < currentIndex ? 'earlier' : index === currentIndex ? 'current' : index === currentIndex + 1 ? 'target' : 'future';
          return <li className={`cefr-rail__step cefr-rail__step--${state}`} key={item} aria-current={state === 'current' ? 'step' : undefined}>
            <span className="cefr-rail__node">{item}</span>
            <span className="cefr-rail__label">{state === 'current' ? 'Current estimate' : state === 'target' ? 'Next target' : state === 'earlier' ? 'Earlier band' : 'Future'}</span>
          </li>;
        })}
      </ol>
      <div className="cefr-card__note">
        <span>Overall estimate: <strong>{level}</strong>{source ? ` (${source.replace('_', ' ')})` : ''}{nextLevel ? <> · Next band: <strong>{nextLevel}</strong></> : ' · Highest band'}</span>
        <p>Each skill has its own level ({skillSummary}). The overall band is the average of the skill mastery estimates; it is an estimate, not a certification.</p>
      </div>
    </section>
  );
}
