import { useCallback, useEffect, useState } from 'react';
import { ActivityHistory } from '../components/ActivityHistory';
import { CefrJourney } from '../components/CefrJourney';
import { EmptyState, ErrorState, LoadingState } from '../components/FeedbackStates';
import { PageHeading } from '../components/PageHeading';
import { SkillProgressCard } from '../components/SkillProgressCard';
import { api } from '../services/api';
import type { LearnerProgress, Skill } from '../types/api';

const skills: Skill[] = ['reading', 'listening', 'speaking', 'writing'];

export function ProgressPage({ learnerId, refreshKey }: { learnerId: string; refreshKey: number }) {
  const [progress, setProgress] = useState<LearnerProgress | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setProgress(await api.progress(learnerId)); }
    catch (err) { setError(err instanceof Error ? err.message : 'Please try again.'); }
    finally { setLoading(false); }
  }, [learnerId]);
  useEffect(() => { void load(); }, [load, refreshKey]);

  if (loading) return <LoadingState label="Gathering your progress…" />;
  if (error) return <><PageHeading eyebrow="YOUR JOURNEY" title="Your progress" description="See what you have practiced and where you might go next." /><ErrorState message={error} onRetry={() => void load()} /></>;
  if (!progress) return <EmptyState title="Progress will appear here" detail="Your learning history will show after the first activity." />;

  return <>
    <PageHeading eyebrow="YOUR JOURNEY" title="Your progress" description="A gentle picture of what you have practiced so far." />
    <CefrJourney level={progress.level} mastery={progress.mastery} />
    <div className="progress-overview"><div className="progress-overview__number">{progress.activities_completed}</div><div><strong>Activities completed</strong><p>Each one is a small step forward.</p></div><div className="progress-overview__level"><span>ESTIMATED LEVEL</span><strong>{progress.level}</strong></div></div>
    <div className="section-heading"><div><p className="eyebrow">SKILL BY SKILL</p><h2>Your mastery estimates</h2></div></div>
    <div className="skill-grid skill-grid--four">{skills.map(skill => <SkillProgressCard key={skill} skill={skill} mastery={progress.mastery[skill]} activitiesCompleted={progress.activities_completed_by_skill[skill] ?? 0} compact />)}</div>
    <div className="progress-detail-grid">
      <section className="surface-card"><div className="card-heading"><div><p className="eyebrow">LEARNING HISTORY</p><h2>Recent practice</h2></div></div><ActivityHistory items={progress.recent_history} /></section>
      <div className="progress-side-stack"><section className="surface-card"><div className="card-heading"><div><p className="eyebrow">SPACED REVIEW</p><h2>Vocabulary to revisit</h2></div></div>{progress.due_vocabulary_reviews.length ? <div className="word-chip-list">{progress.due_vocabulary_reviews.map(word => <span className="word-chip" lang="ar" dir="rtl" key={word}>{word}</span>)}</div> : <EmptyState title="Nothing due right now" detail="When a word is ready for review, it will appear here." icon="clock" />}</section>
        <section className="surface-card"><div className="card-heading"><div><p className="eyebrow">RECURRING FOCUS</p><h2>Areas to revisit</h2></div></div>{progress.recurring_weaknesses.length ? <ul className="weakness-list">{progress.recurring_weaknesses.map(item => <li key={item}>{item.replace(':', ' · ')}</li>)}</ul> : <EmptyState title="No recurring focus yet" detail="Practice a few activities and any repeated challenge will appear here." icon="leaf" />}</section></div>
    </div>
  </>;
}
