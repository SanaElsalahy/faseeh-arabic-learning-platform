import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { EmptyState, ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { api } from '../services/api';
import type { Activity, LearnerProfile, LearnerProgress, Skill, SubmissionResponse } from '../types/api';
import { averageMastery } from '../components/CefrJourney';

const skillOptions: { id: Skill; label: string; description: string; icon: 'book' | 'clock' | 'spark' | 'leaf' }[] = [
  { id: 'reading', label: 'Reading', description: 'Understand words and stories', icon: 'book' },
  { id: 'listening', label: 'Listening', description: 'Tune in to spoken Arabic', icon: 'clock' },
  { id: 'speaking', label: 'Speaking', description: 'Practice saying it your way', icon: 'spark' },
  { id: 'writing', label: 'Writing', description: 'Build words and sentences', icon: 'leaf' },
];

export function LearningPage({ learnerId, onProgressUpdated }: { learnerId: string; onProgressUpdated: () => void }) {
  const [skill, setSkill] = useState<Skill>('reading');
  const [activity, setActivity] = useState<Activity | null>(null);
  const [profile, setProfile] = useState<LearnerProfile | null>(null);
  const [progress, setProgress] = useState<LearnerProgress | null>(null);
  const [summaryError, setSummaryError] = useState('');
  const [levelChange, setLevelChange] = useState('');
  const [loadingActivity, setLoadingActivity] = useState(false);
  const [loadingSummary, setLoadingSummary] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const submissionLock = useRef(false);
  const [error, setError] = useState('');
  const [answer, setAnswer] = useState('');
  const [result, setResult] = useState<SubmissionResponse | null>(null);

  const refreshSummary = useCallback(async (previousLevel?: LearnerProfile['level']) => {
    setSummaryError('');
    try {
      const [nextProfile, nextProgress] = await Promise.all([api.profile(learnerId), api.progress(learnerId)]);
      setProfile(nextProfile);
      setProgress(nextProgress);
      if (previousLevel && previousLevel !== nextProfile.level) {
        setLevelChange(`Your backend-estimated CEFR band changed from ${previousLevel} to ${nextProfile.level}.`);
      }
      return nextProfile;
    } catch (err) {
      setSummaryError(err instanceof Error ? err.message : 'Progress could not be refreshed.');
      return null;
    }
  }, [learnerId]);

  useEffect(() => {
    let active = true;
    setLoadingSummary(true);
    void Promise.all([api.profile(learnerId), api.progress(learnerId)])
      .then(([nextProfile, nextProgress]) => {
        if (!active) return;
        setProfile(nextProfile);
        setProgress(nextProgress);
        setSummaryError('');
      })
      .catch(err => {
        if (active) setSummaryError(err instanceof Error ? err.message : 'Progress could not be loaded.');
      })
      .finally(() => { if (active) setLoadingSummary(false); });
    return () => { active = false; };
  }, [learnerId]);

  async function getActivity() {
    if (loadingActivity || submitting) return;
    setLoadingActivity(true); setError(''); setLevelChange(''); setActivity(null); setAnswer(''); setResult(null);
    try {
      const response = await api.nextTask(learnerId, skill);
      setActivity(response.activity);
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not get an activity.'); }
    finally { setLoadingActivity(false); }
  }

  function chooseSkill(next: Skill) {
    if (submitting) return;
    setSkill(next); setActivity(null); setAnswer(''); setResult(null); setError(''); setLevelChange('');
  }

  async function submitAnswer(event: FormEvent) {
    event.preventDefault();
    if (submissionLock.current || !activity || !answer.trim()) return;
    submissionLock.current = true;
    setSubmitting(true); setError('');
    try {
      const previousLevel = profile?.level;
      const response = await api.submit(learnerId, activity.skill === 'speaking'
        ? { activity_id: activity.activity_id, transcript: answer.trim() }
        : { activity_id: activity.activity_id, answer: answer.trim() });
      setResult(response);
      const refreshed = await refreshSummary(previousLevel);
      onProgressUpdated();
      if (refreshed && previousLevel === refreshed.level) setLevelChange('');
    } catch (err) { setError(err instanceof Error ? err.message : 'Your answer could not be submitted.'); }
    finally { submissionLock.current = false; setSubmitting(false); }
  }

  const audioUnavailable = activity?.skill === 'listening';
  const average = profile ? Math.round(averageMastery(profile.mastery) * 100) : null;
  const skillCompleted = progress?.activities_completed_by_skill[skill] ?? 0;

  return <>
    <PageHeading eyebrow="PRACTICE SPACE" title="A little practice, every day" description="Choose a skill or follow the next activity suggested from your shared learner state." />
    <section className="learning-summary" aria-label="Current learning snapshot">
      <div className="learning-summary__level"><span className="eyebrow">CURRENT CEFR ESTIMATE</span><strong>{profile?.level ?? (loadingSummary ? '…' : '—')}</strong><small>Shared estimate across skills</small></div>
      <div className="learning-summary__stat"><strong>{average === null ? '—' : `${average}%`}</strong><span>Average of four skill mastery estimates</span></div>
      <div className="learning-summary__stat"><strong>{progress?.activities_completed ?? '—'}</strong><span>Approved activities completed</span></div>
      <div className="learning-summary__stat"><strong>{skillCompleted}</strong><span>{skillOptions.find(item => item.id === skill)?.label} completed</span></div>
    </section>
    {summaryError && <p className="inline-note" role="status">Progress details are temporarily unavailable: {summaryError}</p>}
    {levelChange && <div className="level-change-note" role="status"><Icon name="spark" size={18} /><span>{levelChange} This is an estimate band, not a recorded curriculum milestone.</span></div>}
    <section className="skill-picker" aria-label="Choose a skill">
      {skillOptions.map(option => <button key={option.id} onClick={() => chooseSkill(option.id)} disabled={submitting} className={`skill-picker__item ${skill === option.id ? 'skill-picker__item--selected' : ''}`} aria-pressed={skill === option.id}>
        <span className={`skill-icon skill-icon--${option.id}`}><Icon name={option.icon} /></span><span className="skill-picker__text"><strong>{option.label}</strong><small>{option.description}</small></span>{skill === option.id && <Icon name="check" size={17} />}
      </button>)}
    </section>

    <section className="practice-layout">
      <div className="practice-main">
        <div className="practice-toolbar"><div><p className="eyebrow">YOUR NEXT STEP</p><h2>{skillOptions.find(item => item.id === skill)?.label} practice</h2></div><button className="button button--primary" onClick={() => void getActivity()} disabled={loadingActivity || submitting}><Icon name="spark" size={17} />{loadingActivity ? 'Finding an activity…' : 'Get next exercise'}</button></div>
        {error && <ErrorState message={error} />}
        {loadingActivity && <LoadingState label="Finding an activity that fits…" />}
        {!activity && !loadingActivity && !error && <div className="practice-placeholder"><div className="practice-placeholder__decor"><span dir="rtl">تعلّم</span><i/><b/></div><h3>Ready when you are</h3><p>Ask the learning guide for your next {skill} activity. Your progress stays with your demo learner profile.</p><button className="button button--outline" onClick={() => void getActivity()} disabled={submitting}>Find my next exercise <Icon name="arrow" size={17} /></button></div>}
        {activity && <article className="activity-card">
          <div className="activity-card__meta"><span className="activity-tag">{activity.skill}</span><span className="activity-level">{activity.level}</span><span className="activity-type">{activity.activity_type}</span><span className="activity-card__id">{skillCompleted + 1} in this skill</span></div>
          <h3>{activity.prompt}</h3><p className="activity-instructions">{activity.instructions}</p>
          {audioUnavailable ? <div className="capability-note" role="status"><Icon name="clock" /><div><strong>Listening is not available yet</strong><p>This skill needs a playable recording. The prototype has no audio playback component or connected audio source, so it cannot be completed here. Try Reading or Writing for now.</p></div></div> : <>
            {activity.skill === 'speaking' && <div className="capability-note capability-note--soft"><Icon name="spark" /><div><strong>Text-only transcript demonstration</strong><p>You can submit a typed transcript for answer-key comparison. This does not record speech or assess pronunciation.</p></div></div>}
            <div className="arabic-content" lang="ar" dir="rtl">{activity.content}</div>
            <form className="answer-form" onSubmit={submitAnswer}>
              {activity.choices.length > 0 ? <fieldset className="answer-choices"><legend>Your answer</legend>{activity.choices.map((choice, index) => <label className={`choice-option ${answer === choice ? 'choice-option--selected' : ''}`} key={`${choice}-${index}`}><input type="radio" name="activity-answer" value={choice} checked={answer === choice} disabled={submitting} onChange={() => { setAnswer(choice); setResult(null); }} /><span>{choice}</span></label>)}</fieldset> : <label className="answer-input-label">{activity.skill === 'speaking' ? 'Type the transcript you would say' : 'Your answer'}<textarea value={answer} disabled={submitting} onChange={event => { setAnswer(event.target.value); setResult(null); }} placeholder={activity.skill === 'speaking' ? 'Type your Arabic transcript…' : 'Write your answer in Arabic…'} dir="auto" rows={3} /></label>}
              <button className="button button--primary answer-submit" type="submit" disabled={!answer.trim() || submitting || Boolean(result)}>{submitting ? 'Checking your answer…' : 'Check my answer'} <Icon name="arrow" size={17} /></button>
            </form>
          </>}
        </article>}
        {result && <section className={`result-card ${result.fallback ? 'result-card--review' : result.result?.correct ? 'result-card--correct' : 'result-card--incorrect'}`} aria-live="polite">
          <div className="result-card__title"><span className="result-card__symbol"><Icon name={result.fallback ? 'clock' : result.result?.correct ? 'check' : 'leaf'} /></span><div><p className="eyebrow">{result.fallback ? 'SAVED FOR REVIEW' : result.result?.correct ? 'WELL DONE' : 'A CHANCE TO GROW'}</p><h3>{result.fallback ? 'A little more review is needed' : result.result?.correct ? 'That’s right' : 'Keep going'}</h3></div></div>
          <p>{result.presented_feedback}</p>
          {!result.fallback && result.result?.explanation && <div className="result-detail"><span>WHY</span><p>{result.result.explanation}</p></div>}
          {!result.fallback && result.result?.correction && <div className="result-detail"><span>EXPECTED ANSWER</span><p lang="ar" dir="auto">{result.result.correction}</p></div>}
          <button className="button button--primary next-exercise-button" onClick={() => void getActivity()} disabled={submitting || loadingActivity}><Icon name="arrow" size={17} /> Next exercise</button>
        </section>}
      </div>
      <aside className="practice-aside"><div className="aside-card aside-card--tip"><span className="aside-card__icon"><Icon name="spark" size={19} /></span><p className="eyebrow">A GENTLE REMINDER</p><h3>There is no perfect pace.</h3><p>A few focused minutes can be more useful than waiting for a perfect study session.</p></div><div className="aside-card"><p className="eyebrow">IN THIS PROTOTYPE</p><ul className="prototype-list"><li><span className="availability-dot availability-dot--on"/>Reading and writing answer checks</li><li><span className="availability-dot availability-dot--partial"/>Speaking transcript comparison only</li><li><span className="availability-dot availability-dot--off"/>Listening audio is not connected</li></ul></div><EmptyState title="Your learning stays yours" detail="Your progress is attached to this demo learner ID." icon="leaf" /></aside>
    </section>
  </>;
}
