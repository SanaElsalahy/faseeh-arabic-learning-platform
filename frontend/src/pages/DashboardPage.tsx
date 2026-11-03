import { useCallback, useEffect, useState } from 'react';
import { ActivityHistory } from '../components/ActivityHistory';
import { CefrJourney } from '../components/CefrJourney';
import { EmptyState, ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { SkillProgressCard } from '../components/SkillProgressCard';
import { api } from '../services/api';
import type { LearnerProfile, LearnerProgress, Skill } from '../types/api';

const skills: Skill[] = ['reading', 'listening', 'speaking', 'writing'];

export function DashboardPage({ learnerId, refreshKey, onPractice }: { learnerId: string; refreshKey: number; onPractice: () => void }) {
  const [profile, setProfile] = useState<LearnerProfile | null>(null);
  const [progress, setProgress] = useState<LearnerProgress | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const [nextProfile, nextProgress] = await Promise.all([api.profile(learnerId), api.progress(learnerId)]);
      setProfile(nextProfile); setProgress(nextProgress);
    } catch (err) { setError(err instanceof Error ? err.message : 'Please try again.'); }
    finally { setLoading(false); }
  }, [learnerId]);
  useEffect(() => { void load(); }, [load, refreshKey]);

  if (loading) return <LoadingState />;
  if (error) return <><PageHeading eyebrow="YOUR OVERVIEW" title="Welcome to Faseeh" description="A calm place to build your Arabic, one step at a time." /><ErrorState message={error} onRetry={() => void load()} /></>;
  if (!profile || !progress) return <EmptyState title="Your learning space is ready" detail="Your learner profile will appear here once the server has a profile to share." />;

  const hasActivity = progress.activities_completed > 0 || progress.recent_history.length > 0;
  return <>
    <PageHeading eyebrow="YOUR OVERVIEW" title="Welcome to Faseeh" description="أهلاً بك في فصيح · Every new word is a step closer to feeling at home in Arabic."
      action={<button className="button button--primary" onClick={onPractice}><Icon name="spark" size={18} /> Start a practice session</button>} />
    <section className="welcome-panel">
      <div className="welcome-panel__copy"><span className="welcome-panel__kicker">YOUR ARABIC JOURNEY</span><h2>Learning takes root<br />one <em>word at a time.</em></h2><p>Your progress is personal. Pick up where you left off, or let us choose a skill to practice.</p><button className="button button--light" onClick={onPractice}>Continue learning <Icon name="arrow" size={17} /></button></div>
      <div className="welcome-panel__art" aria-hidden="true"><div className="art-orbit art-orbit--one"/><div className="art-orbit art-orbit--two"/><div className="art-sun"/><span className="art-arabic" dir="rtl">العربية</span><span className="art-star art-star--one">✳</span><span className="art-star art-star--two">✳</span><span className="art-dot"/></div>
      <div className="welcome-panel__level"><span>YOUR LEVEL</span><strong>{profile.level}</strong><small>{profile.level.startsWith('A') ? 'Beginner' : profile.level.startsWith('B') ? 'Intermediate' : 'Advanced'}</small></div>
    </section>

    <CefrJourney level={profile.level} mastery={profile.mastery} compact />

    <div className="section-heading"><div><p className="eyebrow">YOUR SKILLS</p><h2>Growing in every direction</h2></div><button className="text-link" onClick={onPractice}>Practice a skill <Icon name="arrow" size={16} /></button></div>
    <div className="skill-grid">{skills.map(skill => <SkillProgressCard key={skill} skill={skill} mastery={profile.mastery[skill]} activitiesCompleted={progress.activities_completed_by_skill[skill] ?? 0} />)}</div>

    <div className="dashboard-lower-grid">
      <section className="surface-card history-card"><div className="card-heading"><div><p className="eyebrow">RECENT ACTIVITY</p><h2>Your learning moments</h2></div><span className="card-heading__icon"><Icon name="clock" size={18} /></span></div>{hasActivity ? <ActivityHistory items={progress.recent_history.slice(-4)} /> : <EmptyState title="A fresh page" detail="Your completed activities will show here after your first practice." icon="book" />}</section>
      <section className="surface-card summary-card"><div className="card-heading"><div><p className="eyebrow">A LITTLE CHECK-IN</p><h2>Where you are today</h2></div><span className="card-heading__icon"><Icon name="spark" size={18} /></span></div><div className="summary-stat"><span className="summary-stat__number">{progress.activities_completed}</span><span>activities completed</span></div><div className="summary-divider"/><div className="summary-line"><span><span className="summary-bullet summary-bullet--sage"/>Vocabulary to review</span><strong>{progress.due_vocabulary_reviews.length}</strong></div><div className="summary-line"><span><span className="summary-bullet summary-bullet--terra"/>Recurring focus areas</span><strong>{progress.recurring_weaknesses.length}</strong></div>{progress.due_vocabulary_reviews.length > 0 && <div className="dashboard-focus"><span>Ready for review</span><div className="word-chip-list">{progress.due_vocabulary_reviews.slice(0, 5).map(word => <span className="word-chip" lang="ar" dir="rtl" key={word}>{word}</span>)}</div></div>}{progress.recurring_weaknesses.length > 0 && <div className="dashboard-focus"><span>Worth another look</span><div className="word-chip-list">{progress.recurring_weaknesses.slice(0, 3).map(item => <span className="weakness-chip" key={item}>{item.replace(':', ' · ')}</span>)}</div></div>}{!hasActivity && <p className="summary-note">Your learning history will fill in as you practice.</p>}</section>
    </div>
  </>;
}
