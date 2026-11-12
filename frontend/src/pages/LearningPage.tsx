import { useCallback, useEffect, useState } from 'react';
import { ActivityBody, AnswerForm, ContentBadges, LessonView, ResultCard } from '../components/ActivityView';
import { ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon, type IconName } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { api } from '../services/api';
import { LEVELS, type Activity, type LearnerProgress, type Lesson, type PrimarySkill, type ProficiencyLevel, type SubmissionResponse } from '../types/api';

export const SKILL_META: Record<PrimarySkill, { label: string; arabic: string; description: string; icon: IconName; tasks: { id: string; label: string }[] }> = {
  reading: { label: 'Reading', arabic: 'القراءة', description: 'Words, sentences and passages with comprehension questions', icon: 'book',
    tasks: [{ id: 'word_meaning', label: 'Word meaning' }, { id: 'read_sentence', label: 'Sentences' }, { id: 'comprehension', label: 'Passages' }] },
  writing: { label: 'Writing', arabic: 'الكتابة', description: 'Translation, dictation and guided free writing with corrections', icon: 'pen',
    tasks: [{ id: 'translate_to_arabic', label: 'Translate' }, { id: 'dictation', label: 'Dictation' }, { id: 'free_writing', label: 'Free writing' }] },
  listening: { label: 'Listening', arabic: 'الاستماع', description: 'Human recordings and read-aloud sentences with questions', icon: 'ear',
    tasks: [{ id: 'listen_and_choose', label: 'Listen & choose' }] },
  speaking: { label: 'Speaking', arabic: 'المحادثة', description: 'Read aloud, repeat and respond to scenarios with your microphone', icon: 'mic',
    tasks: [{ id: 'read_aloud', label: 'Read aloud' }, { id: 'repeat_after_audio', label: 'Repeat' }, { id: 'scenario', label: 'Scenario' }] },
};

interface Props { learnerId: string; skill: PrimarySkill; onProgressUpdated: () => void; onChangeSkill: (skill: PrimarySkill) => void }

export function LearningPage({ learnerId, skill, onProgressUpdated, onChangeSkill }: Props) {
  const meta = SKILL_META[skill];
  const [progress, setProgress] = useState<LearnerProgress | null>(null);
  const [level, setLevel] = useState<ProficiencyLevel | 'auto'>('auto');
  const [task, setTask] = useState<string>('any');
  const [activity, setActivity] = useState<Activity | null>(null);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [lessonBusy, setLessonBusy] = useState(false);
  const [result, setResult] = useState<SubmissionResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    try { setProgress(await api.progress(learnerId)); } catch { /* shown by dashboard */ }
  }, [learnerId]);
  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => { setActivity(null); setResult(null); setLesson(null); setError(''); setTask('any'); }, [skill]);

  async function getActivity() {
    setLoading(true); setError(''); setActivity(null); setResult(null); setLesson(null);
    try {
      const response = level === 'auto' && task === 'any'
        ? await api.nextTask(learnerId, skill)
        : await api.createActivity(learnerId, { skill, level: level === 'auto' ? undefined : level, task: task === 'any' ? undefined : task });
      setActivity(response.activity);
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not get an activity.'); }
    finally { setLoading(false); }
  }

  async function showLesson() {
    if (!activity) return;
    setLessonBusy(true);
    try { setLesson((await api.lesson(activity.activity_id)).lesson); }
    catch (err) { setError(err instanceof Error ? err.message : 'No lesson available.'); }
    finally { setLessonBusy(false); }
  }

  async function submit(input: { answer?: string; transcript?: string; blob?: Blob }) {
    if (!activity || submitting) return;
    setSubmitting(true); setError('');
    try {
      const response = input.blob
        ? await api.submitAudio(learnerId, activity.activity_id, input.blob)
        : await api.submit(learnerId, { activity_id: activity.activity_id, answer: input.answer, transcript: input.transcript });
      setResult(response);
      await refresh();
      onProgressUpdated();
    } catch (err) { setError(err instanceof Error ? err.message : 'Your answer could not be submitted.'); }
    finally { setSubmitting(false); }
  }

  const skillLevel = progress?.skill_levels?.[skill];
  const completed = progress?.activities_completed_by_skill?.[skill] ?? 0;

  return <>
    <PageHeading eyebrow="PRACTICE" title={<>{meta.label} <span className="heading-arabic" lang="ar" dir="rtl">{meta.arabic}</span></>} description={meta.description} />
    <nav className="skill-tabs" aria-label="Skills">{(Object.keys(SKILL_META) as PrimarySkill[]).map(id => <button key={id} className={`skill-tab ${id === skill ? 'skill-tab--active' : ''}`} onClick={() => onChangeSkill(id)} aria-pressed={id === skill}><Icon name={SKILL_META[id].icon} size={17} /> {SKILL_META[id].label}</button>)}</nav>

    <section className="learning-summary" aria-label="Skill snapshot">
      <div className="learning-summary__level"><span className="eyebrow">YOUR {meta.label.toUpperCase()} LEVEL</span><strong>{skillLevel ?? '—'}</strong><small>{progress?.level_source === 'placement' ? 'from your placement test' : progress?.level_source === 'self_selected' ? 'chosen by you' : 'estimated from practice'}</small></div>
      <div className="learning-summary__stat"><strong>{completed}</strong><span>approved {meta.label.toLowerCase()} activities</span></div>
      <div className="learning-summary__stat"><strong>{progress ? Math.round(progress.mastery[skill] * 100) : '—'}%</strong><span>mastery estimate</span></div>
      <div className="learning-summary__stat"><strong>{progress?.pending_review ?? '—'}</strong><span>answers awaiting review</span></div>
    </section>

    <section className="practice-layout">
      <div className="practice-main">
        <div className="practice-toolbar">
          <div className="practice-controls">
            <label>Level <select value={level} onChange={e => setLevel(e.target.value as ProficiencyLevel | 'auto')}><option value="auto">My level{skillLevel ? ` (${skillLevel})` : ''}</option>{LEVELS.map(l => <option key={l} value={l}>{l}</option>)}</select></label>
            <label>Task <select value={task} onChange={e => setTask(e.target.value)}><option value="any">Any</option>{meta.tasks.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}</select></label>
          </div>
          <button className="button button--primary" onClick={() => void getActivity()} disabled={loading || submitting}><Icon name="spark" size={17} />{loading ? 'Finding…' : activity ? 'Another exercise' : 'Get an exercise'}</button>
        </div>
        {error && <ErrorState message={error} />}
        {loading && <LoadingState label="Asking the Supervisor for an activity…" />}
        {!activity && !loading && !error && <div className="practice-placeholder"><div className="practice-placeholder__decor"><span dir="rtl">{meta.arabic}</span><i/><b/></div><h3>Ready when you are</h3><p>The Supervisor picks the next {meta.label.toLowerCase()} activity at your level, balancing task types and your due reviews.</p><button className="button button--outline" onClick={() => void getActivity()}>Find my next exercise <Icon name="arrow" size={17} /></button></div>}
        {activity && <article className="activity-card">
          <ContentBadges activity={activity} />
          <ActivityBody activity={activity} />
          {(skill === 'reading' || skill === 'writing') && !lesson && <button className="text-link" onClick={() => void showLesson()} disabled={lessonBusy}>{lessonBusy ? 'Preparing…' : 'Show lesson material'}</button>}
          {lesson && <LessonView lesson={lesson} />}
          <AnswerForm activity={activity} busy={submitting} done={Boolean(result)} onSubmit={submit} />
          {submitting && <LoadingState label={skill === 'speaking' ? 'Recognising your speech and assessing…' : 'Assessing… the Critic reviews every result'} />}
        </article>}
        {result && <ResultCard response={result} onNext={() => void getActivity()} />}
      </div>
      <aside className="practice-aside">
        <div className="aside-card aside-card--tip"><span className="aside-card__icon"><Icon name={meta.icon} size={19} /></span><p className="eyebrow">HOW {meta.label.toUpperCase()} WORKS</p><ul className="prototype-list">
          {skill === 'reading' && <><li><span className="availability-dot availability-dot--on"/>Approved texts: Tatoeba sentences, TyDi QA passages, Wiktionary words, team passages</li><li><span className="availability-dot availability-dot--on"/>Answer keys are checked deterministically</li><li><span className="availability-dot availability-dot--partial"/>Open answers go to review</li></>}
          {skill === 'writing' && <><li><span className="availability-dot availability-dot--on"/>Dictation and translation keys</li><li><span className="availability-dot availability-dot--partial"/>Free writing is scored by Gemini with the rubric, then checked by the Critic</li><li><span className="availability-dot availability-dot--off"/>Without an API key, free writing is saved for review</li></>}
          {skill === 'listening' && <><li><span className="availability-dot availability-dot--on"/>Human recordings (Nahw.ai, CC BY 4.0) for A1–B2</li><li><span className="availability-dot availability-dot--partial"/>B2–C2 sentences use your browser's Arabic voice</li><li><span className="availability-dot availability-dot--on"/>Transcript shown only after you answer</li></>}
          {skill === 'speaking' && <><li><span className="availability-dot availability-dot--on"/>Whisper (local) recognises your Arabic</li><li><span className="availability-dot availability-dot--on"/>Word accuracy against the target text</li><li><span className="availability-dot availability-dot--off"/>Pronunciation itself is not scored</li></>}
        </ul></div>
        <div className="aside-card"><p className="eyebrow">A GENTLE REMINDER</p><h3>There is no perfect pace.</h3><p>A few focused minutes beat waiting for a perfect session.</p></div>
      </aside>
    </section>
  </>;
}
