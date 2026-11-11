import type { MasteryBySkill, ProficiencyLevel, Skill } from '../types/api';

const levels: ProficiencyLevel[] = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'];
const skillNames: Record<Skill, string> = {
  reading: 'Reading', listening: 'Listening', speaking: 'Speaking', writing: 'Writing',
};

export function averageMastery(mastery: MasteryBySkill): number {
  const values = Object.values(mastery);
  if (!values.length) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

export function CefrJourney({ level, mastery, compact = false }: {
  level: ProficiencyLevel;
  mastery: MasteryBySkill;
  compact?: boolean;
}) {
  const currentIndex = levels.indexOf(level);
  const nextLevel = levels[currentIndex + 1];
  const average = averageMastery(mastery);
  const skillSummary = (Object.keys(skillNames) as Skill[])
    .map(skill => `${skillNames[skill]} ${Math.round(mastery[skill] * 100)}%`)
    .join(', ');

  return (
    <section className={`cefr-card ${compact ? 'cefr-card--compact' : ''}`} aria-label={`CEFR journey, current estimated level ${level}`}>
      <div className="cefr-card__heading">
        <div><p className="eyebrow">YOUR CEFR JOURNEY</p><h2>One step at a time</h2></div>
        <div className="cefr-card__average"><strong>{Math.round(average * 100)}%</strong><span>average skill mastery</span></div>
      </div>
      <ol className="cefr-rail">
        {levels.map((item, index) => {
          const state = index < currentIndex ? 'earlier' : index === currentIndex ? 'current' : index === currentIndex + 1 ? 'target' : 'future';
          const accessibleLabel = state === 'current' ? `${item}, current estimated level`
            : state === 'target' ? `${item}, next estimated band`
              : state === 'earlier' ? `${item}, earlier estimate band; completion not recorded` : `${item}, future band`;
          return <li className={`cefr-rail__step cefr-rail__step--${state}`} key={item} aria-label={accessibleLabel} aria-current={state === 'current' ? 'step' : undefined}>
            <span className="cefr-rail__node">{item}</span>
            <span className="cefr-rail__label">{state === 'current' ? 'Current estimate' : state === 'target' ? 'Next target' : state === 'earlier' ? 'Earlier band' : 'Future'}</span>
          </li>;
        })}
      </ol>
      <div className="cefr-card__note">
        <span>Current estimate: <strong>{level}</strong>{nextLevel ? <> · Next estimate band: <strong>{nextLevel}</strong></> : ' · Highest listed band'}</span>
        <p>The level is assigned by the backend from average skill mastery ({skillSummary}). Earlier bands are not recorded as completed, and no formal CEFR promotion requirements or transition history are stored.</p>
      </div>
    </section>
  );
}
