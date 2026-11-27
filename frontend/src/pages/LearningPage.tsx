import { useCallback, useEffect, useState } from 'react';
import { ActivityBody, AnswerForm, ContentBadges, LessonView, ResultCard } from '../components/ActivityView';
import { ErrorState, LoadingState, ProcessingState, RecordingProgress } from '../components/FeedbackStates';
import { Icon, type IconName } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { errorMessage, skillName, taskName, useI18n, type MessageKey } from '../i18n';
import { api, type RecordingStage } from '../services/api';
import { GrammarPage, VocabularyPage } from './SupportPages';
import { LEVELS, type Activity, type Lesson, type PrimarySkill, type ProficiencyLevel, type SubmissionResponse } from '../types/api';

export const SKILL_META: Record<PrimarySkill, { arabic: string; description: MessageKey; icon: IconName; tasks: string[] }> = {
  reading: { arabic: 'القراءة', description: 'skillPage.reading.description', icon: 'book', tasks: ['word_meaning', 'read_sentence', 'comprehension'] },
  writing: { arabic: 'الكتابة', description: 'skillPage.writing.description', icon: 'pen', tasks: ['write_word', 'translate_to_arabic', 'dictation', 'free_writing'] },
  listening: { arabic: 'الاستماع', description: 'skillPage.listening.description', icon: 'ear', tasks: ['listen_and_choose'] },
  speaking: { arabic: 'المحادثة', description: 'skillPage.speaking.description', icon: 'mic', tasks: ['read_aloud', 'repeat_after_audio', 'scenario'] },
};

export type SkillTab = 'practice' | 'vocabulary' | 'grammar';
// Vocabulary is practised with Reading and grammar with Writing (no separate sidebar entries).
const TABS: Partial<Record<PrimarySkill, SkillTab[]>> = { reading: ['practice', 'vocabulary'], writing: ['practice', 'grammar'] };

interface Props { learnerId: string; skill: PrimarySkill; initialTab?: SkillTab; onProgressUpdated: () => void }

/**
 * One skill: choose level and task, get an exercise, answer, see feedback. The sidebar already
 * switches skills and the Progress page shows levels and history, so neither is repeated here.
 */
export function LearningPage({ learnerId, skill, initialTab = 'practice', onProgressUpdated }: Props) {
  const { t, lang } = useI18n();
  const meta = SKILL_META[skill];
  const tabs = TABS[skill] ?? [];
  const [tab, setTab] = useState<SkillTab>(tabs.includes(initialTab) ? initialTab : 'practice');
  const [myLevel, setMyLevel] = useState<ProficiencyLevel | null>(null);
  const [level, setLevel] = useState<ProficiencyLevel | 'auto'>('auto');
  const [task, setTask] = useState<string>('any');
  const [activity, setActivity] = useState<Activity | null>(null);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [lessonBusy, setLessonBusy] = useState(false);
  const [result, setResult] = useState<SubmissionResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  // Recorded answers: the processing stage and what was heard (shown before grading finishes).
  const [stage, setStage] = useState<RecordingStage | null>(null);
  const [heard, setHeard] = useState<string | null>(null);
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
    setSubmitting(true); setError(''); setHeard(null);
    if (input.blob) setStage('uploading');
    try {
      const response = input.blob
        ? await api.submitAudio(learnerId, activity.activity_id, input.blob, { onStage: setStage, onTranscript: setHeard })
        : await api.submit(learnerId, { activity_id: activity.activity_id, answer: input.answer, transcript: input.transcript });
      setResult(response);
      setStage(null);
      // The result is on screen; refresh the level label afterwards without holding the learner up.
      void refreshLevel();
      onProgressUpdated();
    } catch (err) { setError(errorMessage(err, 'error.submit', lang)); setHeard(null); }
    finally { setSubmitting(false); setStage(null); }
  }

  const title = skillName(skill, lang);
  return <>
    <PageHeading eyebrow={t('skillPage.eyebrow')}
      title={<>{title}{lang === 'en' && <span className="heading-arabic" lang="ar" dir="rtl">{meta.arabic}</span>}</>}
      description={t(meta.description)} />

    {tabs.length > 0 && <div className="skill-tabs" role="tablist" aria-label={title}>
      {tabs.map(id => <button key={id} type="button" role="tab" aria-selected={tab === id} className={`skill-tab ${tab === id ? 'skill-tab--active' : ''}`} onClick={() => setTab(id)}>
        <Icon name={id === 'practice' ? meta.icon : id === 'vocabulary' ? 'words' : 'rules'} size={16} />{t(`skillPage.tab.${id}` as MessageKey)}
      </button>)}
    </div>}
    {tab === 'vocabulary' && <VocabularyPage learnerId={learnerId} onProgressUpdated={onProgressUpdated} embedded />}
    {tab === 'grammar' && <GrammarPage learnerId={learnerId} onProgressUpdated={onProgressUpdated} embedded />}

    {tab === 'practice' && <section className="practice-main practice-main--single">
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
        {submitting && (stage
          ? <RecordingProgress stage={stage} heard={heard} />
          : <ProcessingState label={skill === 'speaking' ? t('common.processing') : t('answer.checking')} />)}
      </article>}
      {result && <ResultCard response={result} activity={activity} onNext={() => void getActivity()} />}
    </section>}
  </>;
}
