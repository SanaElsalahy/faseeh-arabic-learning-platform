import { useCallback, useEffect, useState } from 'react';
import { ActivityBody, AnswerForm, ContentBadges, LessonView, ResultCard } from '../components/ActivityView';
import { ErrorState, LoadingState, ProcessingState } from '../components/FeedbackStates';
import { Icon, type IconName } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { errorMessage, skillName, taskName, useI18n, type MessageKey } from '../i18n';
import { api } from '../services/api';
import { LEVELS, type Activity, type Lesson, type PrimarySkill, type ProficiencyLevel, type SubmissionResponse } from '../types/api';

export const SKILL_META: Record<PrimarySkill, { arabic: string; description: MessageKey; icon: IconName; tasks: string[] }> = {
  reading: { arabic: 'القراءة', description: 'skillPage.reading.description', icon: 'book', tasks: ['word_meaning', 'read_sentence', 'comprehension'] },
  writing: { arabic: 'الكتابة', description: 'skillPage.writing.description', icon: 'pen', tasks: ['translate_to_arabic', 'dictation', 'free_writing'] },
  listening: { arabic: 'الاستماع', description: 'skillPage.listening.description', icon: 'ear', tasks: ['listen_and_choose'] },
  speaking: { arabic: 'المحادثة', description: 'skillPage.speaking.description', icon: 'mic', tasks: ['read_aloud', 'repeat_after_audio', 'scenario'] },
};

interface Props { learnerId: string; skill: PrimarySkill; onProgressUpdated: () => void }

/**
 * One skill: choose level and task, get an exercise, answer, see feedback. The sidebar already
 * switches skills and the Progress page shows levels and history, so neither is repeated here.
 */
export function LearningPage({ learnerId, skill, onProgressUpdated }: Props) {
  const { t, lang } = useI18n();
  const meta = SKILL_META[skill];
  const [myLevel, setMyLevel] = useState<ProficiencyLevel | null>(null);
  const [level, setLevel] = useState<ProficiencyLevel | 'auto'>('auto');
  const [task, setTask] = useState<string>('any');
  const [activity, setActivity] = useState<Activity | null>(null);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [lessonBusy, setLessonBusy] = useState(false);
  const [result, setResult] = useState<SubmissionResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const refreshLevel = useCallback(async () => {
    try { setMyLevel((await api.progress(learnerId)).skill_levels[skill]); } catch { /* the level label is optional */ }
  }, [learnerId, skill]);
  useEffect(() => { void refreshLevel(); }, [refreshLevel]);
  useEffect(() => { setActivity(null); setResult(null); setLesson(null); setError(''); setTask('any'); setLevel('auto'); }, [skill]);

  async function getActivity() {
    setLoading(true); setError(''); setActivity(null); setResult(null); setLesson(null);
    try {
      const response = level === 'auto' && task === 'any'
        ? await api.nextTask(learnerId, skill)
        : await api.createActivity(learnerId, { skill, level: level === 'auto' ? undefined : level, task: task === 'any' ? undefined : task });
      setActivity(response.activity);
    } catch (err) { setError(errorMessage(err, 'error.noExercise', lang)); }
    finally { setLoading(false); }
  }

  async function showLesson() {
    if (!activity) return;
    setLessonBusy(true);
    try { setLesson((await api.lesson(activity.activity_id)).lesson); }
    catch (err) { setError(errorMessage(err, 'error.noLesson', lang)); }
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
      await refreshLevel();
      onProgressUpdated();
    } catch (err) { setError(errorMessage(err, 'error.submit', lang)); }
    finally { setSubmitting(false); }
  }

  const title = skillName(skill, lang);
  return <>
    <PageHeading eyebrow={t('skillPage.eyebrow')}
      title={<>{title}{lang === 'en' && <span className="heading-arabic" lang="ar" dir="rtl">{meta.arabic}</span>}</>}
      description={t(meta.description)} />

    <section className="practice-main practice-main--single">
      <div className="practice-toolbar">
        <div className="practice-controls">
          <label>{t('common.level')} <select value={level} onChange={e => setLevel(e.target.value as ProficiencyLevel | 'auto')}><option value="auto">{myLevel ? t('common.myLevelIs', { level: myLevel }) : t('common.myLevel')}</option>{LEVELS.map(l => <option key={l} value={l}>{l}</option>)}</select></label>
          <label>{t('common.task')} <select value={task} onChange={e => setTask(e.target.value)}><option value="any">{t('common.anyTask')}</option>{meta.tasks.map(id => <option key={id} value={id}>{taskName(id, lang)}</option>)}</select></label>
        </div>
        <button className="button button--primary" onClick={() => void getActivity()} disabled={loading || submitting}><Icon name="spark" size={17} />{loading ? t('skillPage.finding') : activity ? t('skillPage.another') : t('skillPage.start')}</button>
      </div>
      {error && <ErrorState message={error} />}
      {loading && <LoadingState label={t('skillPage.finding')} />}
      {!activity && !loading && !error && <div className="practice-placeholder">
        <div className="practice-placeholder__decor"><span dir="rtl" lang="ar">{meta.arabic}</span><i/><b/></div>
        <h3>{t('skillPage.emptyTitle')}</h3>
        <p>{t('skillPage.emptyBody')}</p>
        <button className="button button--outline" onClick={() => void getActivity()}>{t('skillPage.start')} <Icon name="arrow" size={17} /></button>
      </div>}
      {activity && <article className="activity-card">
        <ContentBadges activity={activity} />
        <ActivityBody activity={activity} />
        {(skill === 'reading' || skill === 'writing') && !lesson && <button className="text-link" onClick={() => void showLesson()} disabled={lessonBusy}>{lessonBusy ? t('skillPage.preparingLesson') : t('skillPage.showLesson')}</button>}
        {lesson && <LessonView lesson={lesson} />}
        <AnswerForm key={activity.activity_id} activity={activity} busy={submitting} done={Boolean(result)} onSubmit={submit} />
        {submitting && <ProcessingState label={skill === 'speaking' ? t('common.processing') : t('answer.checking')} />}
      </article>}
      {result && <ResultCard response={result} activity={activity} onNext={() => void getActivity()} />}
    </section>
  </>;
}
