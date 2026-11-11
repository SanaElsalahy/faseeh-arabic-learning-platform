import { useCallback, useEffect, useState } from 'react';
import { EmptyState, ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { SkillProgressCard } from '../components/SkillProgressCard';
import { api } from '../services/api';
import type { LearnerProfile, Skill } from '../types/api';

const skills: Skill[] = ['reading', 'listening', 'speaking', 'writing'];

export function ProfilePage({ learnerId }: { learnerId: string }) {
  const [profile, setProfile] = useState<LearnerProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setProfile(await api.profile(learnerId)); }
    catch (err) { setError(err instanceof Error ? err.message : 'Please try again.'); }
    finally { setLoading(false); }
  }, [learnerId]);
  useEffect(() => { void load(); }, [load]);

  if (loading) return <LoadingState label="Opening your learner profile…" />;
  if (error) return <><PageHeading eyebrow="YOUR PROFILE" title="Your learner profile" description="A snapshot of your current Arabic learning state." /><ErrorState message={error} onRetry={() => void load()} /></>;
  if (!profile) return <EmptyState title="Your profile is ready" detail="Profile details will appear when the learner service responds." />;

  const vocabulary = Object.entries(profile.vocabulary);
  return <>
    <PageHeading eyebrow="YOUR PROFILE" title="Your learner profile" description="Your profile is a snapshot of the progress shared with your learning guide." />
    <section className="profile-hero surface-card"><div className="profile-avatar">{profile.learner_id.slice(0, 1).toUpperCase()}</div><div className="profile-hero__main"><p className="eyebrow">DEMO LEARNER</p><h2>{profile.learner_id}</h2><p>This prototype uses a demo learner ID. There is no sign-in or password.</p></div><div className="level-pill"><span>CEFR ESTIMATE</span><strong>{profile.level}</strong><small>{profile.level.startsWith('A') ? 'Beginner' : profile.level.startsWith('B') ? 'Intermediate' : 'Advanced'}</small></div></section>
    <div className="section-heading"><div><p className="eyebrow">SHARED LEARNER STATE</p><h2>Mastery across your skills</h2></div></div><div className="skill-grid skill-grid--four">{skills.map(skill => <SkillProgressCard key={skill} skill={skill} mastery={profile.mastery[skill]} compact />)}</div>
    <section className="surface-card vocabulary-card"><div className="card-heading"><div><p className="eyebrow">YOUR WORDS</p><h2>Vocabulary memory</h2><p className="card-heading__description">Words that the shared learner state is tracking for spaced review.</p></div><span className="card-heading__icon"><Icon name="leaf" size={18} /></span></div>
      {vocabulary.length ? <div className="vocabulary-table"><div className="vocabulary-table__head"><span>WORD</span><span>REVIEW INTERVAL</span><span>REMEMBERED IN A ROW</span></div>{vocabulary.map(([word, info]) => <div className="vocabulary-table__row" key={word}><strong lang="ar" dir="rtl">{word}</strong><span>Every {info.review_interval_days} day{info.review_interval_days === 1 ? '' : 's'}</span><span>{info.correct_streak}</span></div>)}</div> : <EmptyState title="No words in memory yet" detail="Vocabulary will be tracked after approved practice activities." icon="book" />}
    </section>
    <section className="surface-card weakness-card"><div className="card-heading"><div><p className="eyebrow">PERSONAL FOCUS</p><h2>Recurring weaknesses</h2></div></div>{profile.recurring_weaknesses.length ? <div className="word-chip-list">{profile.recurring_weaknesses.map(item => <span className="weakness-chip" key={item}>{item.replace(':', ' · ')}</span>)}</div> : <EmptyState title="No repeated patterns yet" detail="The system will surface a focus area after the same mistake appears more than once." icon="spark" />}</section>
  </>;
}
