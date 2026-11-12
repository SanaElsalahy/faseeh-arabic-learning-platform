import { useCallback, useEffect, useState } from 'react';
import { ActivityHistory } from '../components/ActivityHistory';
import { CefrJourney } from '../components/CefrJourney';
import { EmptyState, ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon, type IconName } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { SkillProgressCard } from '../components/SkillProgressCard';
import { api } from '../services/api';
import { PRIMARY_SKILLS, type LearnerProfile, type LearnerProgress, type PrimarySkill, type Recommendation, type Skill } from '../types/api';

const SKILL_ICONS: Record<PrimarySkill, IconName> = { reading: 'book', writing: 'pen', listening: 'ear', speaking: 'mic' };
const SKILL_ARABIC: Record<PrimarySkill, string> = { reading: 'القراءة', writing: 'الكتابة', listening: 'الاستماع', speaking: 'المحادثة' };

interface Props { learnerId: string; refreshKey: number; onPractice: (skill: PrimarySkill | Skill) => void; onPlacement: () => void }

export function DashboardPage({ learnerId, refreshKey, onPractice, onPlacement }: Props) {
  const [profile, setProfile] = useState<LearnerProfile | null>(null);
  const [progress, setProgress] = useState<LearnerProgress | null>(null);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const [p, g, r] = await Promise.all([api.profile(learnerId), api.progress(learnerId), api.recommendations(learnerId)]);
      setProfile(p); setProgress(g); setRecommendations(r.recommendations);
    } catch (err) { setError(err instanceof Error ? err.message : 'Please try again.'); }
    finally { setLoading(false); }
  }, [learnerId]);
  useEffect(() => { void load(); }, [load, refreshKey]);

  if (loading) return <LoadingState />;
  if (error) return <><PageHeading eyebrow="YOUR OVERVIEW" title="Welcome to Faseeh" description="A calm place to build your Arabic, one step at a time." /><ErrorState message={error} onRetry={() => void load()} /></>;
  if (!profile || !progress) return <EmptyState title="Your learning space is ready" detail="Your learner profile will appear here once the server has a profile to share." />;

  const hasActivity = progress.activities_completed > 0 || progress.recent_history.length > 0;
  const noPlacement = progress.level_source === 'estimated' && !hasActivity;
  return <>
    <PageHeading eyebrow="YOUR OVERVIEW" title="Welcome to Faseeh" description="أهلاً بك في فصيح · Every new word is a step closer to feeling at home in Arabic."
      action={<button className="button button--primary" onClick={() => onPractice('reading')}><Icon name="spark" size={18} /> Start practising</button>} />
    {noPlacement && <div className="level-change-note" role="status"><Icon name="flag" size={18} /><span>You have not taken the placement test yet. It gives you a separate starting level for each skill.</span><button className="button button--light button--small" onClick={onPlacement}>Take it now</button></div>}
    <section className="welcome-panel">
      <div className="welcome-panel__copy"><span className="welcome-panel__kicker">YOUR ARABIC JOURNEY</span><h2>Learning takes root<br />one <em>word at a time.</em></h2><p>Four skills, one shared learner state. Pick a skill below or let the Supervisor choose what to practise next.</p><button className="button button--light" onClick={() => onPractice(recommendations[0]?.skill ?? 'reading')}>Continue learning <Icon name="arrow" size={17} /></button></div>
      <div className="welcome-panel__art" aria-hidden="true"><div className="art-orbit art-orbit--one"/><div className="art-orbit art-orbit--two"/><div className="art-sun"/><span className="art-arabic" dir="rtl">العربية</span><span className="art-star art-star--one">✳</span><span className="art-star art-star--two">✳</span><span className="art-dot"/></div>
      <div className="welcome-panel__level"><span>YOUR LEVEL</span><strong>{profile.level}</strong><small>{progress.level_source === 'placement' ? 'from placement test' : progress.level_source === 'self_selected' ? 'chosen by you' : 'estimated'}</small></div>
    </section>

    <div className="section-heading"><div><p className="eyebrow">FOUR SKILLS</p><h2>Choose where to practise</h2></div><button className="text-link" onClick={onPlacement}>{progress.level_source === 'placement' ? 'Retake the placement test' : 'Take the placement test'} <Icon name="arrow" size={16} /></button></div>
    <div className="skill-launch-grid">{PRIMARY_SKILLS.map(skill => <button className={`skill-launch skill-launch--${skill}`} key={skill} onClick={() => onPractice(skill)}>
      <span className={`skill-icon skill-icon--${skill}`}><Icon name={SKILL_ICONS[skill]} /></span>
      <span className="skill-launch__text"><strong>{skill.charAt(0).toUpperCase() + skill.slice(1)} <span lang="ar" dir="rtl">{SKILL_ARABIC[skill]}</span></strong><small>Level {progress.skill_levels[skill]} · {progress.activities_completed_by_skill[skill] ?? 0} done · {Math.round(profile.mastery[skill] * 100)}% mastery</small></span>
      <Icon name="arrow" size={18} />
    </button>)}</div>

    <CefrJourney level={profile.level} mastery={profile.mastery} skillLevels={progress.skill_levels} source={progress.level_source} compact />

    <div className="section-heading"><div><p className="eyebrow">SUPPORT SKILLS</p><h2>Vocabulary and grammar feed the four skills</h2></div></div>
    <div className="skill-grid skill-grid--two">{(['vocabulary', 'grammar'] as Skill[]).map(skill => <button className="skill-card-button" key={skill} onClick={() => onPractice(skill)}><SkillProgressCard skill={skill} mastery={profile.mastery[skill]} level={progress.skill_levels[skill]} activitiesCompleted={progress.activities_completed_by_skill[skill] ?? 0} /></button>)}</div>

    <div className="dashboard-lower-grid">
      <section className="surface-card history-card"><div className="card-heading"><div><p className="eyebrow">RECENT ACTIVITY</p><h2>Your learning moments</h2></div><span className="card-heading__icon"><Icon name="clock" size={18} /></span></div>{hasActivity ? <ActivityHistory items={progress.recent_history.slice(-5)} /> : <EmptyState title="A fresh page" detail="Your completed activities will show here after your first practice." icon="book" />}</section>
      <section className="surface-card summary-card"><div className="card-heading"><div><p className="eyebrow">NEXT STEPS</p><h2>Suggested by your progress</h2></div><span className="card-heading__icon"><Icon name="compass" size={18} /></span></div>
        {recommendations.length === 0 ? <p className="summary-note">Recommendations appear after your first attempts.</p> : <ul className="recommendation-list">{recommendations.slice(0, 4).map((r, i) => <li key={i}><button className="text-link" onClick={() => onPractice(r.skill)}><strong>{r.skill}</strong> — {r.reason}</button></li>)}</ul>}
        <div className="summary-divider"/>
        <div className="summary-line"><span><span className="summary-bullet summary-bullet--sage"/>Vocabulary to review</span><strong>{progress.due_vocabulary_reviews.length}</strong></div>
        <div className="summary-line"><span><span className="summary-bullet summary-bullet--terra"/>Answers awaiting review</span><strong>{progress.pending_review}</strong></div>
      </section>
    </div>
  </>;
}
