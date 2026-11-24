import { useEffect, useState } from 'react';
import { ActivityBody, AnswerForm, ContentBadges, LessonView, ResultCard } from '../components/ActivityView';
import { ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { api } from '../services/api';
import { LEVELS, type Activity, type GrammarTopic, type Lesson, type ProficiencyLevel, type SubmissionResponse, type VocabularySearchHit } from '../types/api';

function useProficiency(learnerId: string, skill: 'vocabulary' | 'grammar') {
  const [level, setLevel] = useState<ProficiencyLevel | null>(null);
  useEffect(() => { api.progress(learnerId).then(p => setLevel(p.skill_levels[skill])).catch(() => setLevel(null)); }, [learnerId, skill]);
  return level;
}

export function VocabularyPage({ learnerId, onProgressUpdated }: { learnerId: string; onProgressUpdated: () => void }) {
  const myLevel = useProficiency(learnerId, 'vocabulary');
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<VocabularySearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [level, setLevel] = useState<ProficiencyLevel | 'auto'>('auto');
  const [task, setTask] = useState('any');
  const [activity, setActivity] = useState<Activity | null>(null);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [result, setResult] = useState<SubmissionResponse | null>(null);
  const [mastery, setMastery] = useState<{ known: string[]; learning: string[]; due_for_review: string[]; tracked: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function loadMastery() { try { setMastery(await api.learnerVocabulary(learnerId)); } catch { /* optional */ } }
  useEffect(() => { void loadMastery(); }, [learnerId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function search() {
    if (!query.trim()) return;
    setSearching(true); setError('');
    try { setHits((await api.vocabularySearch(query.trim())).results); }
    catch (err) { setError(err instanceof Error ? err.message : 'Search failed.'); }
    finally { setSearching(false); }
  }

  async function practise() {
    setBusy(true); setError(''); setResult(null); setLesson(null);
    try {
      const response = await api.createActivity(learnerId, { skill: 'vocabulary', level: level === 'auto' ? undefined : level, task: task === 'any' ? undefined : task });
      setActivity(response.activity);
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not get a word.'); }
    finally { setBusy(false); }
  }

  async function submit(input: { answer?: string }) {
    if (!activity) return;
    setBusy(true);
    try { setResult(await api.submit(learnerId, { activity_id: activity.activity_id, answer: input.answer })); await loadMastery(); onProgressUpdated(); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not submit.'); }
    finally { setBusy(false); }
  }

  return <>
    <PageHeading eyebrow="SUPPORT SKILL" title={<>Vocabulary <span className="heading-arabic" lang="ar" dir="rtl">المفردات</span></>} description="Words from Wiktionary (via Kaikki) verified against parallel sentences, levelled by corpus evidence. Practice uses spaced repetition: words you miss come back sooner." />
    <section className="practice-layout">
      <div className="practice-main">
        <div className="surface-card">
          <div className="card-heading"><div><p className="eyebrow">LOOK UP</p><h2>Search a word</h2></div></div>
          <form className="search-row" onSubmit={e => { e.preventDefault(); void search(); }}><input dir="auto" value={query} onChange={e => setQuery(e.target.value)} placeholder="كتاب, school, مدرسة…" aria-label="Search vocabulary" /><button className="button button--outline" type="submit" disabled={searching}>{searching ? 'Searching…' : 'Search'}</button></form>
          {hits.length > 0 && <ul className="vocab-results">{hits.map(h => <li key={h.id}><span className="vocab-results__word" lang="ar" dir="rtl">{h.lemma}</span><span>{h.english}</span><small>{h.part_of_speech} · {h.level}</small>{h.example && <em lang="ar" dir="rtl">{h.example.arabic}</em>}</li>)}</ul>}
          {query && !searching && hits.length === 0 && <p className="inline-note">No approved entry matches yet. Try the unvowelled form.</p>}
        </div>
        <div className="practice-toolbar">
          <div className="practice-controls">
            <label>Level <select value={level} onChange={e => setLevel(e.target.value as ProficiencyLevel | 'auto')}><option value="auto">My level{myLevel ? ` (${myLevel})` : ''}</option>{LEVELS.map(l => <option key={l} value={l}>{l}</option>)}</select></label>
            <label>Practice <select value={task} onChange={e => setTask(e.target.value)}><option value="any">Any</option><option value="recognise">Recognise (choose meaning)</option><option value="ar_to_en">Arabic → English</option><option value="en_to_ar">English → Arabic</option></select></label>
          </div>
          <button className="button button--primary" onClick={() => void practise()} disabled={busy}><Icon name="words" size={17} /> {activity ? 'Next word' : 'Practise words'}</button>
        </div>
        {error && <ErrorState message={error} />}
        {activity && <article className="activity-card"><ContentBadges activity={activity} /><ActivityBody activity={activity} />
          {!lesson && !result && <button className="text-link" onClick={() => api.lesson(activity.activity_id).then(r => setLesson(r.lesson)).catch(() => undefined)}>Show study card (reveals the answer)</button>}
          {lesson && <LessonView lesson={lesson} />}
          <AnswerForm key={activity.activity_id} activity={activity} busy={busy} done={Boolean(result)} onSubmit={submit} />
        </article>}
        {result && <ResultCard response={result} activity={activity} onNext={() => void practise()} />}
      </div>
      <aside className="practice-aside"><div className="aside-card"><p className="eyebrow">YOUR WORDS</p>{mastery ? <><div className="summary-stat"><span className="summary-stat__number">{mastery.known.length}</span><span>known (3+ correct in a row)</span></div><div className="summary-line"><span>Learning</span><strong>{mastery.learning.length}</strong></div><div className="summary-line"><span>Due for review</span><strong>{mastery.due_for_review.length}</strong></div>{mastery.due_for_review.length > 0 && <div className="word-chip-list">{mastery.due_for_review.slice(0, 8).map(w => <span className="word-chip" lang="ar" dir="rtl" key={w}>{w}</span>)}</div>}</> : <p>Practise a word to start tracking.</p>}</div></aside>
    </section>
  </>;
}

export function GrammarPage({ learnerId, onProgressUpdated }: { learnerId: string; onProgressUpdated: () => void }) {
  const myLevel = useProficiency(learnerId, 'grammar');
  const [topics, setTopics] = useState<GrammarTopic[]>([]);
  const [level, setLevel] = useState<ProficiencyLevel | 'auto'>('auto');
  const [activity, setActivity] = useState<Activity | null>(null);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [result, setResult] = useState<SubmissionResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => { api.grammarTopics().then(r => setTopics(r.topics)).catch(err => setError(err instanceof Error ? err.message : 'Topics unavailable')).finally(() => setLoading(false)); }, []);

  async function exercise(forLevel?: ProficiencyLevel) {
    setBusy(true); setError(''); setResult(null); setLesson(null);
    try {
      const response = await api.createActivity(learnerId, { skill: 'grammar', level: forLevel ?? (level === 'auto' ? undefined : level) });
      setActivity(response.activity);
      const lessonResponse = await api.lesson(response.activity.activity_id);
      setLesson(lessonResponse.lesson);
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not get an exercise.'); }
    finally { setBusy(false); }
  }

  async function submit(input: { answer?: string }) {
    if (!activity) return;
    setBusy(true);
    try { setResult(await api.submit(learnerId, { activity_id: activity.activity_id, answer: input.answer })); onProgressUpdated(); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not submit.'); }
    finally { setBusy(false); }
  }

  const details = activity?.details ?? {};
  return <>
    <PageHeading eyebrow="SUPPORT SKILL" title={<>Grammar <span className="heading-arabic" lang="ar" dir="rtl">القواعد</span></>} description={`${topics.length || 'Several'} Modern Standard Arabic topics, from the definite article to exceptions. Each lesson explains the rule in English, shows Arabic examples with translations and common mistakes, then lets you practise. Topics you find difficult come back for review.`} />
    <section className="practice-layout">
      <div className="practice-main">
        <div className="practice-toolbar">
          <label>Level <select value={level} onChange={e => setLevel(e.target.value as ProficiencyLevel | 'auto')}><option value="auto">My level{myLevel ? ` (${myLevel})` : ''}</option>{LEVELS.map(l => <option key={l} value={l}>{l}</option>)}</select></label>
          <button className="button button--primary" onClick={() => void exercise()} disabled={busy}><Icon name="rules" size={17} /> {activity ? 'Next exercise' : 'Start an exercise'}</button>
        </div>
        {error && <ErrorState message={error} />}
        {loading && <LoadingState label="Loading topics…" />}
        {activity && <article className="activity-card">
          <ContentBadges activity={activity} />
          {lesson && <details className="rubric lesson-toggle" open={!result}><summary>Lesson: {typeof details.title === 'string' ? details.title : 'rules and examples'}</summary><LessonView lesson={lesson} /></details>}
          <p className="eyebrow practice-heading">PRACTICE{typeof details.exercise_number === 'number' ? ` · EXERCISE ${String(details.exercise_number)} OF ${String(details.exercise_count)}` : ''}</p>
          <ActivityBody activity={{ ...activity, content: '' }} />
          <AnswerForm key={activity.activity_id} activity={activity} busy={busy} done={Boolean(result)} onSubmit={submit} />
        </article>}
        {result && <ResultCard response={result} activity={activity} onNext={() => void exercise()} />}
      </div>
      <aside className="practice-aside"><div className="aside-card"><p className="eyebrow">TOPICS BY LEVEL</p><ul className="topic-list">{topics.map(t => <li key={t.id}><button className="text-link" onClick={() => void exercise(t.level)} disabled={busy}><span className="activity-level">{t.level}</span> {t.title}</button></li>)}</ul></div></aside>
    </section>
  </>;
}
