import { useEffect, useState } from 'react';
import { ActivityBody, AnswerForm, ContentBadges, LessonView, ResultCard } from '../components/ActivityView';
import { ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { errorMessage, skillName, taskName, useI18n } from '../i18n';
import { api } from '../services/api';
import { LEVELS, type Activity, type GrammarTopic, type Lesson, type ProficiencyLevel, type SubmissionResponse, type VocabularySearchHit } from '../types/api';

function useProficiency(learnerId: string, skill: 'vocabulary' | 'grammar') {
  const [level, setLevel] = useState<ProficiencyLevel | null>(null);
  useEffect(() => { api.progress(learnerId).then(p => setLevel(p.skill_levels[skill])).catch(() => setLevel(null)); }, [learnerId, skill]);
  return level;
}

function Title({ skill, arabic }: { skill: 'vocabulary' | 'grammar'; arabic: string }) {
  const { lang } = useI18n();
  return <>{skillName(skill, lang)}{lang === 'en' && <span className="heading-arabic" lang="ar" dir="rtl">{arabic}</span>}</>;
}

export function VocabularyPage({ learnerId, onProgressUpdated, embedded = false }: { learnerId: string; onProgressUpdated: () => void; embedded?: boolean }) {
  const { t, lang } = useI18n();
  const myLevel = useProficiency(learnerId, 'vocabulary');
  const [query, setQuery] = useState('');
  const [searched, setSearched] = useState('');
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
    try { setHits((await api.vocabularySearch(query.trim())).results); setSearched(query.trim()); }
    catch (err) { setError(errorMessage(err, 'error.search', lang)); }
    finally { setSearching(false); }
  }

  async function practise() {
    setBusy(true); setError(''); setResult(null); setLesson(null);
    try {
      const response = await api.createActivity(learnerId, { skill: 'vocabulary', level: level === 'auto' ? undefined : level, task: task === 'any' ? undefined : task });
      setActivity(response.activity);
    } catch (err) { setError(errorMessage(err, 'error.noExercise', lang)); }
    finally { setBusy(false); }
  }

  async function submit(input: { answer?: string }) {
    if (!activity) return;
    setBusy(true); setError('');
    try { setResult(await api.submit(learnerId, { activity_id: activity.activity_id, answer: input.answer })); await loadMastery(); onProgressUpdated(); }
    catch (err) { setError(errorMessage(err, 'error.submit', lang)); }
    finally { setBusy(false); }
  }

  return <>
    {!embedded && <PageHeading eyebrow={t('support.eyebrow')} title={<Title skill="vocabulary" arabic="المفردات" />} description={t('vocab.description')} />}
    <section className="practice-layout">
      <div className="practice-main">
        <div className="surface-card">
          <div className="card-heading"><div><p className="eyebrow">{t('vocab.searchEyebrow')}</p><h2>{t('vocab.searchTitle')}</h2></div></div>
          <form className="search-row" onSubmit={e => { e.preventDefault(); void search(); }}><input dir="auto" value={query} onChange={e => setQuery(e.target.value)} placeholder={t('vocab.searchPlaceholder')} aria-label={t('vocab.searchTitle')} /><button className="button button--outline" type="submit" disabled={searching}><Icon name="search" size={15} /> {searching ? t('vocab.searching') : t('vocab.search')}</button></form>
          {hits.length > 0 && <ul className="vocab-results">{hits.map(h => <li key={h.id}><span className="vocab-results__word" lang="ar" dir="rtl">{h.lemma}</span><span dir="ltr">{h.english}</span><small dir="ltr">{h.part_of_speech} · {h.level}</small>{h.example && <em lang="ar" dir="rtl">{h.example.arabic}</em>}</li>)}</ul>}
          {searched && !searching && hits.length === 0 && <p className="inline-note">{t('vocab.noResults')}</p>}
        </div>
        <div className="practice-toolbar">
          <div className="practice-controls">
            <label>{t('common.level')} <select value={level} onChange={e => setLevel(e.target.value as ProficiencyLevel | 'auto')}><option value="auto">{myLevel ? t('common.myLevelIs', { level: myLevel }) : t('common.myLevel')}</option>{LEVELS.map(l => <option key={l} value={l}>{l}</option>)}</select></label>
            <label>{t('vocab.practiceType')} <select value={task} onChange={e => setTask(e.target.value)}><option value="any">{t('common.anyTask')}</option>{['recognise', 'ar_to_en', 'en_to_ar'].map(id => <option key={id} value={id}>{taskName(id, lang)}</option>)}</select></label>
          </div>
          <button className="button button--primary" onClick={() => void practise()} disabled={busy}><Icon name="words" size={17} /> {activity ? t('vocab.nextWord') : t('vocab.practise')}</button>
        </div>
        {error && <ErrorState message={error} />}
        {activity && <article className="activity-card"><ContentBadges activity={activity} /><ActivityBody activity={activity} />
          {!lesson && !result && <button className="text-link" onClick={() => api.lesson(activity.activity_id).then(r => setLesson(r.lesson)).catch(() => undefined)}>{t('vocab.studyCard')}</button>}
          {lesson && <LessonView lesson={lesson} />}
          <AnswerForm key={activity.activity_id} activity={activity} busy={busy} done={Boolean(result)} onSubmit={submit} />
        </article>}
        {result && <ResultCard response={result} activity={activity} onNext={() => void practise()} />}
      </div>
      <aside className="practice-aside"><div className="aside-card"><p className="eyebrow">{t('vocab.yourWords')}</p>{mastery ? <><div className="summary-stat"><span className="summary-stat__number">{mastery.known.length}</span><span>{t('vocab.known')}</span></div><div className="summary-line"><span>{t('vocab.learning')}</span><strong>{mastery.learning.length}</strong></div><div className="summary-line"><span>{t('vocab.due')}</span><strong>{mastery.due_for_review.length}</strong></div>{mastery.due_for_review.length > 0 && <div className="word-chip-list">{mastery.due_for_review.slice(0, 8).map(w => <span className="word-chip" lang="ar" dir="rtl" key={w}>{w}</span>)}</div>}</> : <p>{t('vocab.notTracked')}</p>}</div></aside>
    </section>
  </>;
}

export function GrammarPage({ learnerId, onProgressUpdated, embedded = false }: { learnerId: string; onProgressUpdated: () => void; embedded?: boolean }) {
  const { t, lang } = useI18n();
  const myLevel = useProficiency(learnerId, 'grammar');
  const [topics, setTopics] = useState<GrammarTopic[]>([]);
  const [level, setLevel] = useState<ProficiencyLevel | 'auto'>('auto');
  const [activity, setActivity] = useState<Activity | null>(null);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [result, setResult] = useState<SubmissionResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => { api.grammarTopics().then(r => setTopics(r.topics)).catch(err => setError(errorMessage(err, 'error.topics', lang))).finally(() => setLoading(false)); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function exercise(forLevel?: ProficiencyLevel) {
    setBusy(true); setError(''); setResult(null); setLesson(null);
    try {
      const response = await api.createActivity(learnerId, { skill: 'grammar', level: forLevel ?? (level === 'auto' ? undefined : level) });
      setActivity(response.activity);
      const lessonResponse = await api.lesson(response.activity.activity_id);
      setLesson(lessonResponse.lesson);
    } catch (err) { setError(errorMessage(err, 'error.noExercise', lang)); }
    finally { setBusy(false); }
  }

  async function submit(input: { answer?: string }) {
    if (!activity) return;
    setBusy(true); setError('');
    try { setResult(await api.submit(learnerId, { activity_id: activity.activity_id, answer: input.answer })); onProgressUpdated(); }
    catch (err) { setError(errorMessage(err, 'error.submit', lang)); }
    finally { setBusy(false); }
  }

  const details = activity?.details ?? {};
  return <>
    {!embedded && <PageHeading eyebrow={t('support.eyebrow')} title={<Title skill="grammar" arabic="القواعد" />} description={t('grammar.description')} />}
    <section className="practice-layout">
      <div className="practice-main">
        <div className="practice-toolbar">
          <label>{t('common.level')} <select value={level} onChange={e => setLevel(e.target.value as ProficiencyLevel | 'auto')}><option value="auto">{myLevel ? t('common.myLevelIs', { level: myLevel }) : t('common.myLevel')}</option>{LEVELS.map(l => <option key={l} value={l}>{l}</option>)}</select></label>
          <button className="button button--primary" onClick={() => void exercise()} disabled={busy}><Icon name="rules" size={17} /> {activity ? t('common.nextExercise') : t('grammar.start')}</button>
        </div>
        {error && <ErrorState message={error} />}
        {loading && <LoadingState label={t('grammar.loadingTopics')} />}
        {activity && <article className="activity-card">
          <ContentBadges activity={activity} />
          {lesson && <details className="rubric lesson-toggle" open={!result}><summary>{t('grammar.lesson')} <span dir="auto">{typeof details.title === 'string' ? details.title : ''}</span></summary><LessonView lesson={lesson} /></details>}
          <p className="eyebrow practice-heading">{typeof details.exercise_number === 'number' ? t('grammar.exerciseOf', { n: String(details.exercise_number), total: String(details.exercise_count) }) : t('grammar.practice')}</p>
          <ActivityBody activity={{ ...activity, content: '' }} />
          <AnswerForm key={activity.activity_id} activity={activity} busy={busy} done={Boolean(result)} onSubmit={submit} />
        </article>}
        {result && <ResultCard response={result} activity={activity} onNext={() => void exercise()} />}
      </div>
      <aside className="practice-aside"><div className="aside-card"><p className="eyebrow">{t('grammar.topics')}</p><ul className="topic-list">{topics.map(topic => <li key={topic.id}><button className="text-link" onClick={() => void exercise(topic.level)} disabled={busy}><span className="activity-level">{topic.level}</span> <span dir="auto">{topic.title}</span></button></li>)}</ul></div></aside>
    </section>
  </>;
}
