import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { ActivityBody, AnswerForm, ContentBadges, ResultCard } from '../components/ActivityView';
import { ActivityHistory } from '../components/ActivityHistory';
import { useAuth } from '../components/AuthContext';
import { CefrJourney } from '../components/CefrJourney';
import { EmptyState, ErrorState, LoadingState, ProcessingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { LanguageToggle } from '../components/LanguageToggle';
import { storedRate } from '../components/Media';
import { PageHeading } from '../components/PageHeading';
import { SkillProgressCard } from '../components/SkillProgressCard';
import { errorMessage, priorityName, recommendationReason, skillName, useI18n } from '../i18n';
import { api } from '../services/api';
import { PlacementReportView } from './PlacementPage';
import { ALL_SKILLS, LEVELS, type LearnerProfile, type LearnerProgress, type LearningRequestResponse, type PlacementReport, type ProficiencyLevel, type Recommendation, type Skill, type SubmissionResponse } from '../types/api';

// ------------------------------------------------------------------ progress

/** Everything about the learner's progress in one place (formerly Progress, Profile and Next steps). */
export function ProgressPage({ learnerId, refreshKey, onPractice, onPlacement }: { learnerId: string; refreshKey: number; onPractice: (skill: Skill) => void; onPlacement: () => void }) {
  const { t, lang } = useI18n();
  const [profile, setProfile] = useState<LearnerProfile | null>(null);
  const [progress, setProgress] = useState<LearnerProgress | null>(null);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [placement, setPlacement] = useState<PlacementReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const [p, g, r] = await Promise.all([api.profile(learnerId), api.progress(learnerId), api.recommendations(learnerId)]);
      setProfile(p); setProgress(g); setRecommendations(r.recommendations);
    } catch (err) { setError(errorMessage(err, 'error.loadProgress', lang)); }
    finally { setLoading(false); }
    api.placementLatest(learnerId).then(r => setPlacement(r.report)).catch(() => setPlacement(null));
  }, [learnerId, lang]);
  useEffect(() => { void load(); }, [load, refreshKey]);

  if (loading) return <LoadingState />;
  if (error || !profile || !progress) return <ErrorState message={error || t('error.loadProgress')} onRetry={() => void load()} />;
  const hasActivity = progress.activities_completed > 0 || progress.recent_history.length > 0;
  const grammarTopics = Object.entries(profile.grammar);
  return <>
    <PageHeading eyebrow={t('progress.eyebrow')} title={t('progress.title')} description={t('progress.description')} />
    <CefrJourney level={profile.level} mastery={profile.mastery} source={progress.level_source} />
    <div className="skill-grid skill-grid--three">{ALL_SKILLS.map(skill => <SkillProgressCard key={skill} skill={skill} mastery={profile.mastery[skill]} level={progress.skill_levels[skill]} accuracy={progress.accuracy_by_skill[skill]} activitiesCompleted={progress.activities_completed_by_skill[skill] ?? 0} />)}</div>

    <div className="dashboard-lower-grid">
      <section className="surface-card summary-card"><div className="card-heading"><div><p className="eyebrow">{t('progress.nextEyebrow')}</p><h2>{t('progress.nextTitle')}</h2></div><span className="card-heading__icon"><Icon name="compass" size={18} /></span></div>
        {recommendations.length === 0 ? <p className="summary-note">{t('progress.nextEmpty')}</p>
          : <ul className="recommendation-cards">{recommendations.map((r, i) => <li className={`recommendation-card recommendation-card--${r.priority}`} key={i}>
            <span className="eyebrow">{priorityName(r.priority, lang)}</span>
            <h3>{skillName(r.skill, lang)}{r.topic ? <> · <span dir="auto">{r.topic.replace(/_/g, ' ')}</span></> : ''}{r.level ? ` · ${r.level}` : ''}</h3>
            <p dir="auto">{recommendationReason(r, lang)}</p>
            <button className="button button--outline button--small" onClick={() => onPractice(r.skill)}>{t('progress.practise', { skill: skillName(r.skill, lang) })} <Icon name="arrow" size={15} /></button>
          </li>)}</ul>}
      </section>
      <section className="surface-card summary-card"><div className="card-heading"><div><p className="eyebrow">{t('progress.focusEyebrow')}</p><h2>{t('progress.focusTitle')}</h2></div><span className="card-heading__icon"><Icon name="spark" size={18} /></span></div>
        <div className="summary-line"><span>{t('progress.wordsKnown')}</span><strong>{progress.vocabulary_summary.known} / {progress.vocabulary_summary.tracked}</strong></div>
        <div className="summary-line"><span>{t('progress.wordsDue')}</span><strong>{progress.due_vocabulary_reviews.length}</strong></div>
        <div className="summary-line"><span>{t('progress.grammarToRevisit')}</span><strong>{progress.grammar_weaknesses.length}</strong></div>
        {progress.pending_review > 0 && <div className="summary-line"><span>{t('progress.awaitingReview')}</span><strong>{progress.pending_review}</strong></div>}
        {progress.due_vocabulary_reviews.length > 0 && <div className="dashboard-focus"><span>{t('progress.readyForReview')}</span><div className="word-chip-list">{progress.due_vocabulary_reviews.slice(0, 8).map(w => <span className="word-chip" lang="ar" dir="rtl" key={w}>{w}</span>)}</div></div>}
        {progress.recurring_weaknesses.length > 0 && <div className="dashboard-focus"><span>{t('progress.recurring')}</span><div className="word-chip-list">{progress.recurring_weaknesses.map(w => <span className="weakness-chip" dir="ltr" key={w}>{w.replace(':', ' · ')}</span>)}</div></div>}
        {grammarTopics.length > 0 && <div className="dashboard-focus"><span>{t('progress.grammarTopics')}</span><ul className="topic-list">{grammarTopics.map(([topic, g]) => <li key={topic}><bdi dir="ltr">{topic.replace(/_/g, ' ')}</bdi> · {t('progress.topicLine', { correct: g.correct, attempts: g.attempts, mastery: Math.round(g.mastery * 100) })}</li>)}</ul></div>}
      </section>
    </div>

    <section className="surface-card history-card"><div className="card-heading"><div><p className="eyebrow">{t('progress.historyEyebrow')}</p><h2>{t('progress.historyTitle')}</h2></div><span className="card-heading__icon"><Icon name="clock" size={18} /></span></div>
      {hasActivity ? <ActivityHistory items={progress.recent_history.slice(-10)} /> : <EmptyState title={t('history.emptyTitle')} detail={t('history.emptyDetail')} icon="book" />}
      {progress.pending_review > 0 && <p className="inline-note">{t('progress.pendingNote')}</p>}
    </section>

    {placement ? <PlacementReportView report={placement} onRetake={onPlacement} />
      : <div className="level-change-note" role="status"><Icon name="flag" size={18} /><span>{t('home.placementPrompt')}</span><button className="button button--light button--small" onClick={onPlacement}>{t('home.placementStart')}</button></div>}
  </>;
}

// ------------------------------------------------------------------ learning guide

const GUIDE_EXAMPLES: Record<'en' | 'ar', string[]> = {
  en: ['A B1 reading passage', 'Dictation, please', 'I want to practise speaking', 'Grammar at A2'],
  ar: ['أريد نصاً للقراءة بمستوى B1', 'تمرين إملاء من فضلك', 'أريد أن أتدرب على المحادثة', 'قواعد بمستوى A2'],
};

/** "Tell us what you want to practise": the Supervisor parses the request and picks an exercise. */
export function AgentPage({ learnerId, onProgressUpdated }: { learnerId: string; onProgressUpdated: () => void }) {
  const { t, lang } = useI18n();
  const { user } = useAuth();
  const showInternals = Boolean(user?.isDeveloper);
  const [message, setMessage] = useState('');
  const [response, setResponse] = useState<LearningRequestResponse | null>(null);
  const [result, setResult] = useState<SubmissionResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function send(event?: FormEvent, text = message) {
    event?.preventDefault();
    if (!text.trim()) return;
    setBusy(true); setError(''); setResult(null);
    try { setResponse(await api.learningRequest(learnerId, text)); }
    catch (err) { setError(errorMessage(err, 'error.noExercise', lang)); }
    finally { setBusy(false); }
  }
  async function submit(input: { answer?: string; transcript?: string; blob?: Blob }) {
    if (!response?.activity) return;
    setBusy(true); setError('');
    try {
      setResult(input.blob ? await api.submitAudio(learnerId, response.activity.activity_id, input.blob) : await api.submit(learnerId, { activity_id: response.activity.activity_id, answer: input.answer, transcript: input.transcript }));
      onProgressUpdated();
    } catch (err) { setError(errorMessage(err, 'error.submit', lang)); }
    finally { setBusy(false); }
  }
  return <>
    <PageHeading eyebrow={t('guide.eyebrow')} title={t('guide.title')} description={t('guide.description')} />
    <form className="search-row" onSubmit={send}><input dir="auto" value={message} onChange={e => setMessage(e.target.value)} aria-label={t('guide.inputLabel')} placeholder={t('guide.placeholder')} /><button className="button button--primary" type="submit" disabled={busy || !message.trim()}><Icon name="chat" size={16} /> {t('guide.send')}</button></form>
    <div className="example-chips" aria-label={t('guide.examples')}>{GUIDE_EXAMPLES[lang].map(example => <button key={example} type="button" className="example-chip" dir="auto" onClick={() => { setMessage(example); void send(undefined, example); }} disabled={busy}>{example}</button>)}</div>
    {error && <ErrorState message={error} />}
    {busy && !response && <LoadingState label={t('skillPage.finding')} />}
    {response && <section className="practice-main practice-main--single">
      <div className="surface-card"><p dir="auto">{response.message}</p>
        {showInternals && <div dir="ltr" lang="en"><p className="inline-note">Intent: skill {response.intent.skill ?? '—'}, level {response.intent.level ?? 'learner level'}, task {response.intent.task ?? 'any'} · method {response.intent.method} · confidence {Math.round(response.intent.confidence * 100)}%</p>
        {response.trace.length > 0 && <ol className="trace-list">{response.trace.map((s, i) => <li key={i}><code>{s.node}</code><small>{s.ms} ms</small>{Object.entries(s).filter(([k]) => !['node', 'ms'].includes(k)).map(([k, v]) => <span className="trace__kv" key={k}>{k}={String(v)}</span>)}</li>)}</ol>}</div>}</div>
      {response.activity && <article className="activity-card"><ContentBadges activity={response.activity} /><ActivityBody activity={response.activity} /><AnswerForm key={response.activity.activity_id} activity={response.activity} busy={busy} done={Boolean(result)} onSubmit={submit} />{busy && <ProcessingState />}</article>}
      {result && <ResultCard response={result} activity={response.activity} />}
    </section>}
  </>;
}

// ------------------------------------------------------------------ onboarding

/** First visit: take the placement test (recommended) or choose a starting level. */
export function OnboardingPage({ learnerId, onPlacement, onDone }: { learnerId: string; onPlacement: () => void; onDone: () => void }) {
  const { t, lang } = useI18n();
  const [level, setLevel] = useState<ProficiencyLevel>('A1');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function chooseLevel() {
    setBusy(true); setError('');
    try { await api.setLevel(learnerId, level); onDone(); }
    catch (err) { setError(errorMessage(err, 'error.saveLevel', lang)); }
    finally { setBusy(false); }
  }
  return <>
    <PageHeading eyebrow={t('onboarding.eyebrow')} title={t('onboarding.title')} description={t('onboarding.description')} />
    <section className="onboarding-grid onboarding-grid--two">
      <div className="surface-card onboarding-choice"><p className="eyebrow">{t('onboarding.recommended')}</p><h2>{t('onboarding.placementTitle')}</h2><p>{t('onboarding.placementBody')}</p><button className="button button--primary" onClick={onPlacement}><Icon name="flag" size={17} /> {t('onboarding.placementStart')}</button></div>
      <div className="surface-card onboarding-choice"><p className="eyebrow">{t('onboarding.or')}</p><h2>{t('onboarding.levelTitle')}</h2><p>{t('onboarding.levelBody')}</p>
        <div className="level-picker" role="group" aria-label={t('common.level')}>{LEVELS.map(l => <button key={l} className={`level-chip ${level === l ? 'level-chip--active' : ''}`} onClick={() => setLevel(l)} aria-pressed={level === l}>{l}</button>)}</div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="button button--outline" onClick={() => void chooseLevel()} disabled={busy}>{t('onboarding.levelStart', { level })} <Icon name="arrow" size={16} /></button></div>
    </section>
  </>;
}

// ------------------------------------------------------------------ settings

export function SettingsPage() {
  const { t, lang } = useI18n();
  const { user, signOut } = useAuth();
  const [rate, setRate] = useState(storedRate);
  return <>
    <PageHeading eyebrow={t('settings.eyebrow')} title={t('settings.title')} />
    <section className="onboarding-grid">
      <div className="surface-card"><p className="eyebrow">{t('settings.languageEyebrow')}</p><h2>{t('settings.languageTitle')}</h2><p>{t('settings.languageBody', { current: lang === 'ar' ? 'العربية' : 'English' })}</p><LanguageToggle /></div>
      <div className="surface-card"><p className="eyebrow">{t('settings.speechEyebrow')}</p><h2>{t('settings.speechTitle')}</h2>
        <input type="range" min={0.5} max={1.5} step={0.1} value={rate} onChange={e => { setRate(Number(e.target.value)); try { window.localStorage.setItem('faseeh.ttsRate', e.target.value); } catch { /* ignore */ } }} aria-label={t('settings.speechTitle')} />
        <p>{t('settings.speechValue', { n: rate.toFixed(1) })}</p></div>
      {user && <div className="surface-card"><p className="eyebrow">{t('settings.accountEyebrow')}</p><h2 dir="auto">{user.name}</h2>
        <p>{user.kind === 'prototype' ? t('settings.prototypeBody') : t('settings.accountBody')}</p>
        <button className="button button--outline" onClick={() => void signOut()}><Icon name="logout" size={16} /> {t('account.signOut')}</button></div>}
    </section>
  </>;
}
