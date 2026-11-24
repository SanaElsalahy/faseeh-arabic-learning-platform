import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { ActivityBody, AnswerForm, ContentBadges, DeveloperDetails, ResultCard } from '../components/ActivityView';
import { ActivityHistory } from '../components/ActivityHistory';
import { CefrJourney } from '../components/CefrJourney';
import { useDevMode } from '../components/DevMode';
import { EmptyState, ErrorState, LoadingState, ProcessingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { SkillProgressCard } from '../components/SkillProgressCard';
import { api, apiBaseUrl, setApiBaseUrl } from '../services/api';
import { PlacementReportView } from './PlacementPage';
import { ALL_SKILLS, LEVELS, PRIMARY_SKILLS, type LearnerProfile, type LearnerProgress, type LearningRequestResponse, type PlacementReport, type PrimarySkill, type ProficiencyLevel, type Recommendation, type Skill, type SubmissionResponse, type SystemStatus } from '../types/api';

function useLearner(learnerId: string, refreshKey: number) {
  const [profile, setProfile] = useState<LearnerProfile | null>(null);
  const [progress, setProgress] = useState<LearnerProgress | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { const [p, g] = await Promise.all([api.profile(learnerId), api.progress(learnerId)]); setProfile(p); setProgress(g); }
    catch (err) { setError(err instanceof Error ? err.message : 'Please try again.'); }
    finally { setLoading(false); }
  }, [learnerId]);
  useEffect(() => { void load(); }, [load, refreshKey]);
  return { profile, progress, loading, error, load };
}

// ------------------------------------------------------------------ progress

export function ProgressPage({ learnerId, refreshKey }: { learnerId: string; refreshKey: number }) {
  const { profile, progress, loading, error, load } = useLearner(learnerId, refreshKey);
  const [placement, setPlacement] = useState<PlacementReport | null>(null);
  useEffect(() => { api.placementLatest(learnerId).then(r => setPlacement(r.report)).catch(() => setPlacement(null)); }, [learnerId, refreshKey]);
  if (loading) return <LoadingState />;
  if (error || !profile || !progress) return <ErrorState message={error || 'No progress yet.'} onRetry={() => void load()} />;
  const hasActivity = progress.activities_completed > 0 || progress.recent_history.length > 0;
  return <>
    <PageHeading eyebrow="PROGRESS & MASTERY" title="Your progress" description="Everything here comes from your own approved attempts. Nothing is simulated." />
    <CefrJourney level={profile.level} mastery={profile.mastery} skillLevels={progress.skill_levels} source={progress.level_source} />
    <div className="section-heading"><div><p className="eyebrow">FOUR SKILLS</p><h2>Level and mastery per skill</h2></div></div>
    <div className="skill-grid">{PRIMARY_SKILLS.map(skill => <SkillProgressCard key={skill} skill={skill} mastery={profile.mastery[skill]} level={progress.skill_levels[skill]} accuracy={progress.accuracy_by_skill[skill]} activitiesCompleted={progress.activities_completed_by_skill[skill] ?? 0} />)}</div>
    <div className="section-heading"><div><p className="eyebrow">SUPPORT SKILLS</p><h2>Vocabulary and grammar</h2></div></div>
    <div className="skill-grid skill-grid--two">{(['vocabulary', 'grammar'] as Skill[]).map(skill => <SkillProgressCard key={skill} skill={skill} mastery={profile.mastery[skill]} level={progress.skill_levels[skill]} accuracy={progress.accuracy_by_skill[skill]} activitiesCompleted={progress.activities_completed_by_skill[skill] ?? 0} />)}</div>
    <div className="dashboard-lower-grid">
      <section className="surface-card history-card"><div className="card-heading"><div><p className="eyebrow">RECENT ATTEMPTS</p><h2>Your learning moments</h2></div><span className="card-heading__icon"><Icon name="clock" size={18} /></span></div>{hasActivity ? <ActivityHistory items={progress.recent_history.slice(-10)} /> : <EmptyState title="A fresh page" detail="Completed activities will show here after your first practice." icon="book" />}{progress.pending_review > 0 && <p className="inline-note">{progress.pending_review} answer(s) are waiting for review and do not count towards mastery yet.</p>}</section>
      <section className="surface-card summary-card"><div className="card-heading"><div><p className="eyebrow">FOCUS</p><h2>What to work on</h2></div><span className="card-heading__icon"><Icon name="spark" size={18} /></span></div>
        <div className="summary-line"><span>Words known</span><strong>{progress.vocabulary_summary.known} / {progress.vocabulary_summary.tracked}</strong></div>
        <div className="summary-line"><span>Words due for review</span><strong>{progress.due_vocabulary_reviews.length}</strong></div>
        <div className="summary-line"><span>Grammar topics to revisit</span><strong>{progress.grammar_weaknesses.length}</strong></div>
        {progress.due_vocabulary_reviews.length > 0 && <div className="dashboard-focus"><span>Ready for review</span><div className="word-chip-list">{progress.due_vocabulary_reviews.slice(0, 8).map(w => <span className="word-chip" lang="ar" dir="rtl" key={w}>{w}</span>)}</div></div>}
        {progress.grammar_weaknesses.length > 0 && <div className="dashboard-focus"><span>Grammar</span><div className="word-chip-list">{progress.grammar_weaknesses.map(t => <span className="weakness-chip" key={t}>{t.replace(/_/g, ' ')}</span>)}</div></div>}
        {progress.recurring_weaknesses.length > 0 && <div className="dashboard-focus"><span>Recurring errors</span><div className="word-chip-list">{progress.recurring_weaknesses.map(w => <span className="weakness-chip" key={w}>{w.replace(':', ' · ')}</span>)}</div></div>}
      </section>
    </div>
    {placement && <PlacementReportView report={placement} />}
  </>;
}

// ------------------------------------------------------------------ recommendations

export function RecommendationsPage({ learnerId, refreshKey, onPractice }: { learnerId: string; refreshKey: number; onPractice: (skill: Skill) => void }) {
  const [items, setItems] = useState<Recommendation[] | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { api.recommendations(learnerId).then(r => setItems(r.recommendations)).catch(err => setError(err instanceof Error ? err.message : 'Unavailable')); }, [learnerId, refreshKey]);
  return <>
    <PageHeading eyebrow="RECOMMENDATIONS" title="What to practise next" description="Ordered by priority: due spaced reviews first, then weak topics, then your least practised skills, then a stretch item." />
    {error && <ErrorState message={error} />}
    {!items && !error && <LoadingState />}
    {items && items.length === 0 && <EmptyState title="Nothing due yet" detail="Practise any skill and recommendations will appear." />}
    {items && <ul className="recommendation-cards">{items.map((r, i) => <li className={`recommendation-card recommendation-card--${r.priority}`} key={i}><span className="eyebrow">{r.priority}</span><h3>{r.skill}{r.topic ? ` · ${r.topic.replace(/_/g, ' ')}` : ''}{r.level ? ` · ${r.level}` : ''}</h3><p>{r.reason}</p><button className="button button--outline button--small" onClick={() => onPractice(r.skill)}>Practise {r.skill} <Icon name="arrow" size={15} /></button></li>)}</ul>}
  </>;
}

// ------------------------------------------------------------------ agent guide

/**
 * Learners: "tell us what you want to practise". Developers (developer mode, or the developer
 * console) additionally see the parsed intent and every Supervisor step with timings.
 */
export function AgentPage({ learnerId, onProgressUpdated, developer = false }: { learnerId: string; onProgressUpdated: () => void; developer?: boolean }) {
  const { devMode } = useDevMode();
  const showInternals = developer || devMode;
  const [message, setMessage] = useState(developer ? 'I want to practise B1 grammar' : '');
  const [response, setResponse] = useState<LearningRequestResponse | null>(null);
  const [result, setResult] = useState<SubmissionResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function send(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(''); setResult(null);
    try { setResponse(await api.learningRequest(learnerId, message)); }
    catch (err) { setError(err instanceof Error ? err.message : 'We could not find an exercise for that request.'); }
    finally { setBusy(false); }
  }
  async function submit(input: { answer?: string; transcript?: string; blob?: Blob }) {
    if (!response?.activity) return;
    setBusy(true);
    try {
      setResult(input.blob ? await api.submitAudio(learnerId, response.activity.activity_id, input.blob) : await api.submit(learnerId, { activity_id: response.activity.activity_id, answer: input.answer, transcript: input.transcript }));
      onProgressUpdated();
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not submit.'); }
    finally { setBusy(false); }
  }
  return <>
    {developer
      ? <PageHeading eyebrow="DEVELOPER" title="Agent console" description="Send a request to the Supervisor and inspect the parsed intent, each graph step with its timing, the agent's assessment, the Critic checks and the mastery update." />
      : <PageHeading eyebrow="LEARNING GUIDE" title="What would you like to practise?" description="Type what you want to practise in English or Arabic, for example “reading at B1” or “a listening exercise”, and Faseeh will find a suitable exercise for you." />}
    <form className="search-row" onSubmit={send}><input dir="auto" value={message} onChange={e => setMessage(e.target.value)} aria-label="Your request" placeholder="For example: I want to practise B1 grammar" /><button className="button button--primary" type="submit" disabled={busy || !message.trim()}><Icon name="chat" size={16} /> {developer ? 'Send to the Supervisor' : 'Find an exercise'}</button></form>
    {error && <ErrorState message={error} />}
    {response && <section className="practice-layout"><div className="practice-main">
      <div className="surface-card"><p>{response.message}</p>
        {showInternals && <><p className="inline-note">Intent: skill {response.intent.skill ?? '—'}, level {response.intent.level ?? 'your level'}, task {response.intent.task ?? 'any'} · method {response.intent.method} · confidence {Math.round(response.intent.confidence * 100)}%</p>
        {response.trace.length > 0 && <ol className="trace-list">{response.trace.map((s, i) => <li key={i}><code>{s.node}</code><small>{s.ms} ms</small>{Object.entries(s).filter(([k]) => !['node', 'ms'].includes(k)).map(([k, v]) => <span className="trace__kv" key={k}>{k}={String(v)}</span>)}</li>)}</ol>}</>}</div>
      {response.activity && <article className="activity-card"><ContentBadges activity={response.activity} /><ActivityBody activity={response.activity} /><AnswerForm key={response.activity.activity_id} activity={response.activity} busy={busy} done={Boolean(result)} onSubmit={submit} />{busy && <ProcessingState />}</article>}
      {result && <ResultCard response={result} activity={response.activity} />}
      {result && developer && !devMode && <DeveloperDetails response={result} />}
    </div><aside className="practice-aside"><div className="aside-card"><p className="eyebrow">TRY</p><ul className="prototype-list"><li>“reading comprehension passage B2”</li><li>“أريد تمرين استماع”</li><li>“dictation please”</li><li>“let me record myself speaking”</li></ul></div></aside></section>}
  </>;
}

// ------------------------------------------------------------------ developer console

/** Developer-only page: agent console plus the server's configuration and service status. */
export function DeveloperPage({ learnerId, onProgressUpdated }: { learnerId: string; onProgressUpdated: () => void }) {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { api.systemStatus().then(setStatus).catch(err => setError(err instanceof Error ? err.message : 'Status unavailable')); }, []);
  return <>
    <AgentPage learnerId={learnerId} onProgressUpdated={onProgressUpdated} developer />
    <section className="surface-card dev-status"><div className="card-heading"><div><p className="eyebrow">SYSTEM STATUS</p><h2>Configuration and services</h2></div><span className="card-heading__icon"><Icon name="gear" size={18} /></span></div>
      {error && <ErrorState message={error} />}
      {status && <div className="dev-status__grid">{(['config', 'speech', 'nlp', 'database', 'content', 'agents'] as const).map(key => key in status
        ? <details key={key} open={key === 'config' || key === 'speech'}><summary>{key}</summary><pre className="dev-panel__json">{JSON.stringify((status as unknown as Record<string, unknown>)[key], null, 2)}</pre></details> : null)}</div>}
    </section>
  </>;
}

// ------------------------------------------------------------------ onboarding / level selection

export function OnboardingPage({ learnerId, onLearnerChange, onPlacement, onDone }: { learnerId: string; onLearnerChange: (id: string) => void; onPlacement: () => void; onDone: () => void }) {
  const [draft, setDraft] = useState(learnerId);
  const [level, setLevel] = useState<ProficiencyLevel>('A1');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function chooseLevel() {
    setBusy(true); setError('');
    try { onLearnerChange(draft.trim() || learnerId); await api.setLevel(draft.trim() || learnerId, level); onDone(); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not save your level.'); }
    finally { setBusy(false); }
  }
  return <>
    <PageHeading eyebrow="WELCOME · أهلاً بك" title="Let’s set up your learning" description="Faseeh teaches Modern Standard Arabic through four skills, with vocabulary and grammar support. Tell us who you are and how you would like to start." />
    <section className="onboarding-grid">
      <div className="surface-card"><p className="eyebrow">STEP 1</p><h2>Your learner name</h2><p>Progress is stored under this name on the server (no password in this prototype).</p><input className="text-input" value={draft} onChange={e => setDraft(e.target.value)} aria-label="Learner name" /></div>
      <div className="surface-card onboarding-choice"><p className="eyebrow">STEP 2 · RECOMMENDED</p><h2>Take the placement test</h2><p>About 15 minutes across reading, writing, listening and speaking. You get a separate estimate for each skill, and your practice starts at those levels.</p><button className="button button--primary" onClick={() => { onLearnerChange(draft.trim() || learnerId); onPlacement(); }}><Icon name="flag" size={17} /> Start the placement test</button></div>
      <div className="surface-card onboarding-choice"><p className="eyebrow">STEP 2 · ALTERNATIVE</p><h2>Choose a level yourself</h2><p>Pick a CEFR band to start from; practice results will adjust it.</p><div className="level-picker">{LEVELS.map(l => <button key={l} className={`level-chip ${level === l ? 'level-chip--active' : ''}`} onClick={() => setLevel(l)} aria-pressed={level === l}>{l}</button>)}</div>{error && <p className="form-error">{error}</p>}<button className="button button--outline" onClick={() => void chooseLevel()} disabled={busy}>Start at {level} <Icon name="arrow" size={16} /></button></div>
    </section>
  </>;
}

// ------------------------------------------------------------------ settings

export function SettingsPage({ learnerId, onLearnerChange }: { learnerId: string; onLearnerChange: (id: string) => void }) {
  const { devMode, setDevMode } = useDevMode();
  const [base, setBase] = useState(apiBaseUrl());
  const [draft, setDraft] = useState(learnerId);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [error, setError] = useState('');
  const [rate, setRate] = useState(() => { try { return Number(window.localStorage.getItem('faseeh.ttsRate') || 0.9); } catch { return 0.9; } });
  const check = useCallback(async () => { setError(''); try { setStatus(await api.systemStatus()); } catch (err) { setStatus(null); setError(err instanceof Error ? err.message : 'Offline'); } }, []);
  useEffect(() => { void check(); }, [check]);
  return <>
    <PageHeading eyebrow="SETTINGS" title="Settings" description="Local preferences for this browser and the server connection." />
    <section className="onboarding-grid">
      <div className="surface-card"><p className="eyebrow">SERVER</p><h2>API address</h2><input className="text-input" value={base} onChange={e => setBase(e.target.value)} aria-label="API base URL" /><div className="result-card__actions"><button className="button button--outline" onClick={() => { setApiBaseUrl(base); void check(); }}>Save & test</button><button className="text-link" onClick={() => { setApiBaseUrl(null); setBase(apiBaseUrl()); void check(); }}>Reset to default</button></div>{error && <p className="form-error">{error}</p>}{status && !devMode && <p className="inline-note"><span className="availability-dot availability-dot--on"/> Connected to the learning server.</p>}{status && devMode && <ul className="prototype-list"><li><span className="availability-dot availability-dot--on"/>Backend online · {status.content.total_records} approved content records</li><li><span className={`availability-dot ${String(status.config.gemini_api_key) === 'configured' ? 'availability-dot--on' : 'availability-dot--off'}`}/>AI tutor (Gemini): {String(status.config.gemini_api_key)} · model {String(status.config.default_model)}</li><li><span className={`availability-dot ${status.speech.stt.available ? 'availability-dot--on' : 'availability-dot--off'}`}/>Speech recognition: {status.speech.stt.detail}</li><li><span className="availability-dot availability-dot--on"/>Text-to-speech: {status.speech.tts.detail}</li><li><span className="availability-dot availability-dot--on"/>Arabic NLP: {status.nlp.backend}</li><li><span className="availability-dot availability-dot--on"/>Database: {String(status.database.backend)}</li></ul>}</div>
      <div className="surface-card"><p className="eyebrow">LEARNER</p><h2>Learner name</h2><input className="text-input" value={draft} onChange={e => setDraft(e.target.value)} aria-label="Learner name" /><button className="button button--outline" onClick={() => onLearnerChange(draft.trim() || learnerId)}>Switch learner</button></div>
      <div className="surface-card"><p className="eyebrow">SPEECH</p><h2>Text-to-speech speed</h2><input type="range" min={0.5} max={1.5} step={0.1} value={rate} onChange={e => { setRate(Number(e.target.value)); try { window.localStorage.setItem('faseeh.ttsRate', e.target.value); } catch { /* ignore */ } }} aria-label="TTS rate" /><p>{rate.toFixed(1)}× · uses your browser's Arabic voice when installed.</p></div>
      <div className="surface-card"><p className="eyebrow">FOR DEVELOPERS</p><h2>Developer mode</h2><p>Shows technical details for testing: agent steps and timings, speech-recognition details, assessment decisions, Critic checks and mastery updates, plus the developer console. Learners do not need this.</p>
        <label className="toggle-row"><input type="checkbox" checked={devMode} onChange={e => setDevMode(e.target.checked)} /> Show developer tools</label></div>
    </section>
  </>;
}

// ------------------------------------------------------------------ profile

export function ProfilePage({ learnerId, refreshKey }: { learnerId: string; refreshKey: number }) {
  const { profile, progress, loading, error, load } = useLearner(learnerId, refreshKey);
  if (loading) return <LoadingState />;
  if (error || !profile || !progress) return <ErrorState message={error || 'No profile.'} onRetry={() => void load()} />;
  return <>
    <PageHeading eyebrow="PROFILE" title={`Learner ${profile.learner_id}`} description={`Overall estimate ${profile.level} (${profile.level_source.replace('_', ' ')}).`} />
    <div className="skill-grid">{ALL_SKILLS.map(skill => <SkillProgressCard key={skill} skill={skill} mastery={profile.mastery[skill]} level={progress.skill_levels[skill]} compact />)}</div>
    <section className="surface-card"><p className="eyebrow">GRAMMAR TOPICS PRACTISED</p>{Object.keys(profile.grammar).length === 0 ? <p>None yet.</p> : <ul className="topic-list">{Object.entries(profile.grammar).map(([topic, g]) => <li key={topic}>{topic.replace(/_/g, ' ')} · {g.correct}/{g.attempts} correct · mastery {Math.round(g.mastery * 100)}%</li>)}</ul>}</section>
  </>;
}

export type { PrimarySkill };
