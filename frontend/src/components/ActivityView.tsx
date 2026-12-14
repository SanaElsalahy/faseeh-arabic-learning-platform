import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { skillName, taskName, useI18n, type MessageKey } from '../i18n';
import { requiresArabicAnswer, validateArabicAnswer } from '../lib/arabicInput';
import type { Activity, Correction, Lesson, SubmissionResponse } from '../types/api';
import { AnswerBox } from './AnswerBox';
import { useAuth } from './AuthContext';
import { Icon } from './Icon';
import { AudioPlayer, Recorder } from './Media';

// Source names are proper names and licences: shown as they are in both languages.
export const SOURCE_LABELS: Record<string, string> = {
  tatoeba: 'Tatoeba (CC BY 2.0 FR)', barec: 'BAREC, CAMeL Lab (CC BY-SA 4.0)', nahwai: 'Nahw.ai speech (CC BY 4.0)',
  tydiqa: 'TyDi QA / Arabic Wikipedia', kaikki: 'Wiktionary via Kaikki (CC BY-SA)', faseeh_team: 'Faseeh team (draft)',
  fleurs: 'FLEURS, Google Research (CC BY 4.0)',
};

// ------------------------------------------------------------------ helpers

const ARABIC_RUN = /([؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]+(?:[\s ]+[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]+)*)/;

/**
 * Server text (English) that quotes Arabic words: every Arabic run is isolated (<bdi>, right-to-left,
 * Arabic typeface) so punctuation and word order around it stay correct in both interface languages.
 */
export function BidiText({ children }: { children: string }) {
  const parts = children.split(ARABIC_RUN);
  return <>{parts.map((part, index) => index % 2 === 1
    ? <bdi key={index} lang="ar" dir="rtl" className="inline-ar">{part}</bdi>
    : part)}</>;
}

/** Writing and speaking tasks with no single right answer (assessed with a rubric). */
export function isOpenResponse(activity: Activity): boolean {
  return activity.choices.length === 0
    && (activity.task === 'free_writing' || activity.task === 'scenario' || activity.rubric.length > 0);
}

/** Prompts where the learner gives advice or feedback to someone. */
export function isFeedbackTask(activity: Activity): boolean {
  return activity.details?.response_kind === 'feedback';
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string' && item.trim() !== '') : [];
}

function wordCount(text: string): number {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

// ------------------------------------------------------------------ badges

export function ContentBadges({ activity }: { activity: Activity }) {
  const { t, lang } = useI18n();
  const synthetic = (activity.source ?? '').includes('synthetic');
  return <div className="activity-card__meta">
    <span className="activity-tag">{skillName(activity.skill, lang)}</span>
    <span className="activity-level">{activity.level}</span>
    {activity.task && <span className="activity-type">{taskName(activity.task, lang)}</span>}
    {synthetic ? <span className="badge badge--demo">{t('badge.demo')}</span>
      : activity.review_status === 'team_draft' ? <span className="badge badge--draft" title={t('badge.draftTitle')}>{t('badge.draft')}</span>
        : <span className="badge badge--approved" title={activity.attribution ?? ''}>{t('badge.approved')}</span>}
    {activity.source && !synthetic && <span className="badge badge--source" dir="ltr">{SOURCE_LABELS[activity.source] ?? activity.source}</span>}
  </div>;
}

// ------------------------------------------------------------------ answer form

interface AnswerFormProps {
  activity: Activity;
  busy: boolean;
  done: boolean;
  onSubmit: (input: { answer?: string; transcript?: string; blob?: Blob }) => void;
  /** An earlier answer to show again (placement: going back to a question). */
  initialAnswer?: string | null;
}

const ARABIC_REASON: Record<string, MessageKey> = {
  empty: 'error.arabic_only_empty', no_arabic: 'error.arabic_only_no_arabic', disallowed: 'error.arabic_only_disallowed',
};

/**
 * The learner's answer. Callers should also pass `key={activity.activity_id}` so React gives
 * every activity a fresh form; the effect below is a second guard, so a choice or text from one
 * activity can never appear in the next one.
 */
export function AnswerForm({ activity, busy, done, onSubmit, initialAnswer }: AnswerFormProps) {
  const { t } = useI18n();
  const [answer, setAnswer] = useState(initialAnswer ?? '');
  const [problem, setProblem] = useState('');
  useEffect(() => { setAnswer(initialAnswer ?? ''); setProblem(''); }, [activity.activity_id, initialAnswer]);

  const isSpeaking = activity.skill === 'speaking';
  const open = isOpenResponse(activity);
  const feedback = isFeedbackTask(activity);
  const arabicOnly = requiresArabicAnswer(activity);
  // The toolbar is for composing longer Arabic texts; short answers are compared with a key.
  // (Dictation and translation carry a rubric too, but they are compared with a target text.)
  const formatting = arabicOnly && activity.skill === 'writing' && open
    && activity.task !== 'dictation' && activity.task !== 'translate_to_arabic';
  const minWords = typeof activity.details?.min_words === 'number' ? activity.details.min_words as number : null;
  const words = wordCount(answer);
  // Characters that cannot be submitted (the box lists them); other problems are explained on submit.
  const blocked = arabicOnly && answer.trim() !== '' && validateArabicAnswer(answer).reason === 'disallowed';

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!answer.trim()) return;
    if (arabicOnly) {
      const check = validateArabicAnswer(answer);
      if (!check.ok && check.reason) { setProblem(t(ARABIC_REASON[check.reason])); return; }
    }
    setProblem('');
    // The original text is sent; the server removes formatting markers before grading.
    onSubmit(isSpeaking ? { transcript: answer.trim() } : { answer: answer.trim() });
  }

  const label = isSpeaking ? t('answer.typeWhatYouSaid') : feedback ? t('answer.yourFeedback') : open ? t('answer.yourText') : t('answer.yourAnswer');
  const placeholder = isSpeaking ? t('answer.placeholder.spoken') : feedback ? t('answer.placeholder.feedback')
    : arabicOnly ? t('answer.placeholder.arabic') : t('answer.placeholder.any');
  const buttonLabel = busy ? (open || feedback ? t('answer.submitting') : t('answer.checking'))
    : feedback ? t('answer.submitFeedback') : open ? t('answer.submit') : t('answer.check');
  const hintId = `hint-${activity.activity_id}`;

  return <form className="answer-form" onSubmit={submit} noValidate>
    {activity.choices.length > 0
      ? <fieldset className="answer-choices"><legend>{t('answer.yourAnswer')}</legend>
        {activity.choices.map((choice, index) => <label className={`choice-option ${answer === choice ? 'choice-option--selected' : ''}`} key={`${choice}-${index}`}>
          <input type="radio" name={`activity-answer-${activity.activity_id}`} value={choice} checked={answer === choice} disabled={busy || done} onChange={() => setAnswer(choice)} /><span dir="auto">{choice}</span>
        </label>)}
      </fieldset>
      : isSpeaking
        ? <div className="recorder-row recorder-row--solo"><Recorder disabled={busy || done} busy={busy} onRecorded={blob => onSubmit({ blob })} /><p className="answer-input-hint">{t('answer.recordHint')}</p></div>
        : <>
        {arabicOnly && <p className="answer-input-hint" id={hintId}>{t('answer.arabicOnlyHint')}</p>}
        <AnswerBox id={`answer-${activity.activity_id}`} value={answer} onChange={value => { setAnswer(value); setProblem(''); }} label={label}
          placeholder={placeholder} arabicOnly={arabicOnly} formatting={formatting} rows={open ? 7 : 3} disabled={busy || done}
          describedBy={arabicOnly ? hintId : undefined} />
        {open && !isSpeaking && <p className={`word-count ${minWords && words >= minWords ? 'word-count--reached' : ''}`} aria-live="polite">
          {t('answer.wordCount', { n: words })}{minWords ? ` · ${t('answer.minWords', { n: minWords })}` : ''}</p>}
      </>}
    {problem && <p className="form-error" role="alert">{problem}</p>}
    {!isSpeaking && <button className="button button--primary answer-submit" type="submit" disabled={!answer.trim() || busy || done || blocked}>
      {buttonLabel} <Icon name="arrow" size={17} />
    </button>}
  </form>;
}

// ------------------------------------------------------------------ activity body

/** Optional help under open-ended prompts: topics and points, never a model answer. */
export function IdeasHelp({ ideas }: { ideas: string[] }) {
  const { t } = useI18n();
  if (ideas.length === 0) return null;
  return <details className="ideas-help">
    <summary><Icon name="spark" size={15} /> {t('activity.ideas')}</summary>
    <ul dir="auto">{ideas.map(idea => <li key={idea}><BidiText>{idea}</BidiText></li>)}</ul>
    <p className="ideas-help__note">{t('activity.ideasNote')}</p>
  </details>;
}

export function ActivityBody({ activity }: { activity: Activity }) {
  const { t } = useI18n();
  const details = activity.details ?? {};
  const ideas = stringList(details.ideas);
  const englishContent = activity.task === 'translate_to_arabic' || activity.task === 'en_to_ar' || activity.task === 'write_word';
  const example = typeof details.example === 'string' && details.example ? details.example : null;
  return <>
    <h3 dir="auto"><BidiText>{activity.prompt}</BidiText></h3>
    <p className="activity-instructions" dir="auto"><BidiText>{activity.instructions.split(' Level focus:')[0]}</BidiText></p>
    {typeof details.scenario === 'string' && <p className="scenario-note" dir="auto"><Icon name="chat" size={16} /> {details.scenario}</p>}
    {Array.isArray(details.expected_elements) && details.expected_elements.length > 0 && <p className="activity-hint">{t('activity.include')} <span dir="auto">{(details.expected_elements as string[]).join(' · ')}</span></p>}
    <IdeasHelp ideas={ideas} />
    {activity.audio_reference && <AudioPlayer reference={activity.audio_reference} label={activity.audio_kind === 'human_recording' ? t('media.humanRecording') : t('media.recording')} />}
    {activity.skill === 'speaking' && activity.content && <p className="eyebrow practice-heading">{t('activity.readThis')}</p>}
    {activity.content && <div className="arabic-content" lang={englishContent ? 'en' : 'ar'} dir={englishContent ? 'ltr' : 'rtl'}>{activity.content}</div>}
    {example && <div className="example-say"><p className="eyebrow">{t('activity.exampleTitle')}</p><p className="example-say__text" lang="ar" dir="rtl">{example}</p><small>{t('activity.exampleNote')}</small></div>}
    {activity.rubric.length > 0 && <details className="rubric"><summary>{t('activity.howAssessed')}</summary><ul dir="auto">{activity.rubric.map(item => <li key={item}>{item}</li>)}</ul></details>}
    {activity.skill === 'speaking' && <p className="capability-note capability-note--soft"><Icon name="mic" size={16} /> {t('activity.speakingNote')}</p>}
  </>;
}

// ------------------------------------------------------------------ lessons

const LESSON_HIDDEN = new Set(['record_id', 'generated_by', 'notice', 'review_status', 'reveals_answer', 'answer_withheld',
  'source_translation_withheld', 'level', 'level_note', 'level_focus', 'task', 'source', 'topic', 'instructions', 'arabic_text',
  'cefr_justification', 'exercise_count', 'llm_error', 'warnings', 'title']);

function LessonSection({ title, children }: { title: string; children: ReactNode }) {
  return <section className="lesson-section"><h4>{title}</h4><div dir="auto">{children}</div></section>;
}

function ExampleList({ examples }: { examples: unknown }) {
  const items = (Array.isArray(examples) ? examples : [])
    .map(item => typeof item === 'string' ? { arabic: item, english: '' } : item as { arabic?: string; english?: string })
    .filter(item => item && typeof item.arabic === 'string' && item.arabic);
  if (items.length === 0) return null;
  return <ol className="example-list">{items.map((example, index) => <li key={index}>
    <p className="example-list__arabic" lang="ar" dir="rtl">{example.arabic}</p>
    {example.english && <p className="example-list__english" dir="ltr"><BidiText>{example.english}</BidiText></p>}
  </li>)}</ol>;
}

/** Grammar lesson: rule, explanation, Arabic examples with translations, common mistakes, practice. */
export function GrammarLessonView({ lesson, practiceHint = true }: { lesson: Lesson; practiceHint?: boolean }) {
  const { t } = useI18n();
  const rules = stringList(lesson.rules);
  const mistakes = [...stringList(lesson.common_mistakes), ...stringList(lesson.llm_common_mistakes)];
  const exceptions = stringList(lesson.exceptions);
  const summary = typeof lesson.summary === 'string' && lesson.summary ? lesson.summary
    : String(lesson.explanation_en ?? '').split(/(?<=\.)\s/)[0];
  const examples = [...(Array.isArray(lesson.examples) ? lesson.examples : []), ...(Array.isArray(lesson.llm_examples) ? lesson.llm_examples : [])];
  const exerciseCount = typeof lesson.exercise_count === 'number' ? lesson.exercise_count : null;
  const hasMore = typeof lesson.explanation_en === 'string' || rules.length > 0 || mistakes.length > 0 || exceptions.length > 0
    || (typeof lesson.llm_tip === 'string' && lesson.llm_tip !== '') || (typeof lesson.explanation_ar === 'string' && lesson.explanation_ar !== '');
  return <div className="lesson-card lesson-card--grammar lesson-card--simple">
    <div className="lesson-card__head"><Icon name="book" size={18} /><strong dir="auto">{typeof lesson.title === 'string' ? lesson.title : t('lesson.grammarLesson')}</strong>{typeof lesson.level === 'string' && <small>{t('common.level')} {lesson.level}</small>}</div>
    <p className="lesson-rule lesson-rule--big"><BidiText>{summary}</BidiText></p>
    {examples.length > 0 && <ExampleList examples={examples.slice(0, 3)} />}
    {hasMore && <details className="lesson-more"><summary>{t('lesson.explanation')}</summary>
    <LessonSection title={t('lesson.explanation')}>
      {typeof lesson.explanation_en === 'string' && <p><BidiText>{lesson.explanation_en}</BidiText></p>}
      {typeof lesson.llm_summary === 'string' && lesson.llm_summary && <p><BidiText>{lesson.llm_summary}</BidiText></p>}
      {rules.length > 0 && <><p className="lesson-subhead">{t('lesson.keyPoints')}</p><ul>{rules.map(rule => <li key={rule}><BidiText>{rule}</BidiText></li>)}</ul></>}
    </LessonSection>
    {examples.length > 3 && <LessonSection title={t('lesson.examples')}><ExampleList examples={examples.slice(3)} /></LessonSection>}
    {(mistakes.length > 0 || exceptions.length > 0) && <LessonSection title={t('lesson.mistakes')}>
      {mistakes.length > 0 && <ul className="mistake-list">{mistakes.map(item => <li key={item}><BidiText>{item}</BidiText></li>)}</ul>}
      {exceptions.length > 0 && <><p className="lesson-subhead">{t('lesson.exceptions')}</p><ul>{exceptions.map(item => <li key={item}><BidiText>{item}</BidiText></li>)}</ul></>}
    </LessonSection>}
    {typeof lesson.llm_tip === 'string' && lesson.llm_tip && <LessonSection title={t('lesson.tip')}><p><BidiText>{lesson.llm_tip}</BidiText></p></LessonSection>}
    {practiceHint && exerciseCount ? <p className="lesson-subhead">{t('lesson.exerciseCount', { n: exerciseCount })}</p> : null}
    {typeof lesson.explanation_ar === 'string' && lesson.explanation_ar && <LessonSection title={t('lesson.readInArabic')}><p className="lesson-arabic-text" lang="ar" dir="rtl">{lesson.explanation_ar}</p></LessonSection>}
    </details>}
    <p className="lesson-card__source">{lesson.generated_by === 'content' || lesson.generated_by === 'offline-template' || !lesson.generated_by ? t('lesson.sourceNotes') : t('lesson.sourceTutor')}</p>
  </div>;
}

export function LessonView({ lesson }: { lesson: Lesson }) {
  const { t } = useI18n();
  if (Array.isArray(lesson.rules) && typeof lesson.explanation_en === 'string') return <GrammarLessonView lesson={lesson} />;
  const vocabulary = (Array.isArray(lesson.vocabulary) ? lesson.vocabulary : []) as { arabic?: string; english?: string; note?: string | null }[];
  const questions = (Array.isArray(lesson.questions) ? lesson.questions : []) as { question?: string; focus?: string }[];
  const known = new Set(['explanation', 'structure_notes', 'vocabulary', 'contextual_examples', 'questions', 'encouragement', 'diacritized_arabic',
    'word', 'lemma', 'romanization', 'part_of_speech', 'meaning', 'glosses', 'example']);
  const rest = Object.entries(lesson).filter(([key, value]) => !known.has(key) && !LESSON_HIDDEN.has(key) && value !== null && value !== ''
    && !(Array.isArray(value) && value.length === 0));
  return <div className="lesson-card">
    <div className="lesson-card__head"><Icon name="book" size={18} /><strong>{lesson.reveals_answer ? t('lesson.studyCard') : t('lesson.notes')}</strong></div>
    {typeof lesson.word === 'string' && <LessonSection title={t('lesson.word')}><p className="example-list__arabic" lang="ar" dir="rtl">{String(lesson.lemma ?? lesson.word)}</p>
      <p dir="ltr">{[lesson.meaning, lesson.part_of_speech, lesson.romanization].filter(v => typeof v === 'string' && v).join(' · ')}</p>
      {lesson.example !== null && typeof lesson.example === 'object' ? <ExampleList examples={[lesson.example]} /> : null}</LessonSection>}
    {typeof lesson.diacritized_arabic === 'string' && lesson.diacritized_arabic && <LessonSection title={t('lesson.vowelled')}><p className="example-list__arabic" lang="ar" dir="rtl">{lesson.diacritized_arabic}</p></LessonSection>}
    {typeof lesson.explanation === 'string' && <LessonSection title={t('lesson.explanation')}><p><BidiText>{lesson.explanation}</BidiText></p></LessonSection>}
    {typeof lesson.structure_notes === 'string' && lesson.structure_notes && <LessonSection title={t('lesson.structure')}><p><BidiText>{lesson.structure_notes}</BidiText></p></LessonSection>}
    {vocabulary.length > 0 && <LessonSection title={t('lesson.keyWords')}><ul className="vocab-notes">{vocabulary.map((item, index) => <li key={index}><span lang="ar" dir="rtl" className="inline-ar">{item.arabic}</span> — {item.english}{item.note ? <small> · <BidiText>{item.note}</BidiText></small> : null}</li>)}</ul></LessonSection>}
    {Array.isArray(lesson.contextual_examples) && lesson.contextual_examples.length > 0 && <LessonSection title={t('lesson.moreExamples')}><ExampleList examples={lesson.contextual_examples} /></LessonSection>}
    {questions.length > 0 && <LessonSection title={t('lesson.questions')}><ul>{questions.filter(q => q.focus !== 'source_question').map((q, index) => <li key={index}><BidiText>{String(q.question ?? '')}</BidiText></li>)}</ul></LessonSection>}
    {rest.map(([key, value]) => <div className="lesson-row" key={key}><span>{key.replace(/_/g, ' ')}</span><div dir="auto">{renderValue(value)}</div></div>)}
    {Array.isArray(lesson.warnings) && lesson.warnings.length > 0 && <p className="inline-note" dir="auto">{(lesson.warnings as string[]).join(' ')}</p>}
  </div>;
}

function renderValue(value: unknown): ReactNode {
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return String(value);
  if (Array.isArray(value)) return <ul>{value.map((item, index) => <li key={index} dir="auto">{renderValue(item)}</li>)}</ul>;
  if (value && typeof value === 'object') return <ul>{Object.entries(value as Record<string, unknown>).map(([k, v]) => <li key={k}><em>{k}</em>: {renderValue(v)}</li>)}</ul>;
  return null;
}

// ------------------------------------------------------------------ result

/** Why an open answer could not be assessed, in the learner's terms. */
function notAssessedReason(response: SubmissionResponse, t: (key: MessageKey, vars?: Record<string, string | number>) => string): string | null {
  const result = response.result;
  if (!result) return null;
  const metrics = result.metrics ?? {};
  if (result.error_tags.includes('no_answer') || result.error_tags.includes('no_speech')) return t('result.reason.noAnswer');
  if (result.error_tags.includes('not_arabic')) return t('result.reason.notArabic');
  if (result.error_tags.includes('too_short')) {
    const needed = typeof metrics.min_words === 'number' ? metrics.min_words : null;
    return needed ? t('result.reason.tooShortN', { n: needed }) : t('result.reason.tooShort');
  }
  return null;
}

function RubricFeedback({ response }: { response: SubmissionResponse }) {
  const { t } = useI18n();
  const result = response.result;
  const reveal = response.reveal ?? {};
  const strengths = stringList(reveal.strengths);
  const comments = (reveal.criterion_comments && typeof reveal.criterion_comments === 'object' ? reveal.criterion_comments : {}) as Record<string, string>;
  if (!result) return null;
  return <>
    {typeof result.score === 'number' && <div className="overall-score"><span>{t('result.overall')}</span><div className="progress-track"><span className="progress-fill progress-fill--writing" style={{ width: `${Math.round(result.score * 100)}%` }} /></div><strong>{Math.round(result.score * 100)}%</strong></div>}
    {strengths.length > 0 && <div className="result-detail"><span>{t('result.strengths')}</span><ul className="strength-list" dir="auto">{strengths.map(item => <li key={item}><BidiText>{item}</BidiText></li>)}</ul></div>}
    {Object.keys(result.rubric_scores).length > 0 && <div className="result-detail"><span>{t('result.byCriterion')}</span><div className="rubric-scores">{Object.entries(result.rubric_scores).map(([criterion, score]) => <div className="rubric-score" key={criterion}>
      <span dir="auto">{criterion.split(':')[0]}</span><div className="progress-track"><span className="progress-fill progress-fill--writing" style={{ width: `${Math.round(score * 100)}%` }} /></div><strong>{Math.round(score * 100)}%</strong>
      {comments[criterion] && <small className="rubric-score__comment" dir="auto"><BidiText>{comments[criterion]}</BidiText></small>}
    </div>)}</div></div>}
  </>;
}

export function ResultCard({ response, activity, onNext }: { response: SubmissionResponse; activity?: Activity | null; onNext?: () => void }) {
  const { t, dir } = useI18n();
  const { user } = useAuth();
  const result = response.result;
  const reveal = response.reveal ?? {};
  const corrections = (reveal.corrections ?? []) as Correction[];
  const rubricScored = Boolean(result && Object.keys(result.rubric_scores ?? {}).length > 0);
  const openTask = rubricScored || (activity ? isOpenResponse(activity) : false);
  const feedbackTask = activity ? isFeedbackTask(activity) : false;
  const reason = notAssessedReason(response, t);
  const tone = response.fallback ? 'review'
    : reason ? 'retry'
      : openTask ? 'feedback'
        : result?.correct ? 'correct' : 'incorrect';
  const heading: Record<typeof tone, { eyebrow: MessageKey; title: MessageKey; icon: 'clock' | 'pen' | 'spark' | 'check' | 'leaf' }> = {
    review: { eyebrow: 'result.saved', title: feedbackTask ? 'result.savedFeedbackTitle' : 'result.savedTitle', icon: 'clock' },
    retry: { eyebrow: 'result.notReady', title: 'result.notReadyTitle', icon: 'pen' },
    feedback: { eyebrow: 'result.feedback', title: activity?.skill === 'speaking' ? 'result.feedbackSpeaking' : 'result.feedbackWriting', icon: 'spark' },
    correct: { eyebrow: 'result.correct', title: 'result.correctTitle', icon: 'check' },
    incorrect: { eyebrow: 'result.incorrect', title: 'result.incorrectTitle', icon: 'leaf' },
  };
  const h = heading[tone];
  const message = tone === 'review' ? t('result.reviewMessage') : tone === 'retry' ? reason : response.presented_feedback;
  const notMeasured = activity?.skill === 'speaking' && tone !== 'review';
  const pron = reveal.pronunciation && typeof reveal.pronunciation === 'object'
    ? reveal.pronunciation as { score: number; findings: string[] } : null;

  return <section className={`result-card result-card--${tone === 'feedback' ? 'correct' : tone === 'retry' ? 'incorrect' : tone}`} aria-live="polite">
    <div className="result-card__title">
      <span className="result-card__symbol"><Icon name={h.icon} /></span>
      <div><p className="eyebrow">{t(h.eyebrow)}</p><h3>{t(h.title)}</h3></div>
    </div>
    {response.transcript && <div className="result-detail"><span>{t('result.weHeard')}</span><p lang="ar" dir="rtl">{response.transcript}</p></div>}
    {message && <p dir="auto"><BidiText>{message}</BidiText></p>}
    {tone === 'feedback' && <RubricFeedback response={response} />}
    {corrections.length > 0 && <div className="result-detail"><span>{t('result.corrections')}</span><ul className="corrections">{corrections.map((c, i) => <li key={i}><span lang="ar" dir="rtl" className="correction__original">{c.original}</span> {dir === 'rtl' ? '←' : '→'} <span lang="ar" dir="rtl" className="correction__fixed">{c.corrected}</span>{c.explanation && <small dir="auto"><BidiText>{c.explanation}</BidiText></small>}</li>)}</ul></div>}
    {typeof reveal.reference_answer === 'string' && !result?.correct && <div className="result-detail"><span>{t('result.correctAnswer')}</span><p dir="auto">{reveal.reference_answer}</p></div>}
    {typeof reveal.target_text === 'string' && <div className="result-detail"><span>{t('result.targetText')}</span><p lang="ar" dir="rtl">{reveal.target_text}</p></div>}
    {typeof reveal.transcript === 'string' && <div className="result-detail"><span>{t('result.recordingSays')}</span><p lang="ar" dir="rtl">{reveal.transcript}</p></div>}
    {typeof reveal.english_translation === 'string' && <div className="result-detail"><span>{t('result.translation')}</span><p dir="ltr" lang="en">{reveal.english_translation}</p></div>}
    {typeof reveal.explanation === 'string' && !(message ?? '').includes(reveal.explanation) && <div className="result-detail"><span>{t('result.why')}</span><p dir="auto"><BidiText>{reveal.explanation}</BidiText></p></div>}
    {typeof reveal.meaning === 'string' && <div className="result-detail"><span>{t('result.meaning')}</span><p dir="auto">{reveal.meaning}</p></div>}
    {result && result.metrics && typeof result.metrics.wer === 'number' && <div className="result-detail"><span>{t('result.wordsRecognised')}</span><p>{t('result.wordsRecognisedValue', { n: Math.max(0, Math.round((1 - (result.metrics.wer as number)) * 100)) })}{Array.isArray(result.metrics.missing_words) && (result.metrics.missing_words as string[]).length > 0 && <> · {t('result.tryAgainWords')} <span lang="ar" dir="rtl">{(result.metrics.missing_words as string[]).join('، ')}</span></>}</p></div>}
    {pron && <div className="result-detail pronunciation-detail"><span>{t('result.pronunciation')}</span>
      <div className="overall-score"><div className="progress-track"><span className="progress-fill progress-fill--speaking" style={{ width: `${Math.round(pron.score * 100)}%` }} /></div><strong>{Math.round(pron.score * 100)}%</strong></div>
      <p>{t('result.pronunciationScore', { n: Math.round(pron.score * 100) })}</p>
      {pron.findings.length > 0 ? <ul className="pronunciation-findings">{pron.findings.map(f => <li key={f} dir="auto"><BidiText>{f}</BidiText></li>)}</ul> : <p>{t('result.pronunciationGood')}</p>}
    </div>}
    {result && Array.isArray(result.metrics?.unclear_words) && (result.metrics.unclear_words as string[]).length > 0 && <div className="result-detail"><span>{t('result.sayClearly')}</span><p><span lang="ar" dir="rtl">{(result.metrics.unclear_words as string[]).join('، ')}</span></p></div>}
    {typeof reveal.example_response === 'string' && tone === 'feedback' && <details className="rubric"><summary>{t('result.exampleAnswer')}</summary><p lang="ar" dir="rtl">{reveal.example_response}</p></details>}
    {notMeasured && <p className="inline-note">{t('result.pronunciationNote')}</p>}
    <div className="result-card__actions">
      {onNext && <button className="button button--primary" onClick={onNext}><Icon name="arrow" size={17} /> {t('common.nextExercise')}</button>}
    </div>
    {user?.isDeveloper && <DeveloperDetails response={response} />}
  </section>;
}

/** Technical view of one submission (English). Rendered only for a server-confirmed developer session. */
export function DeveloperDetails({ response }: { response: SubmissionResponse }) {
  const result = response.result;
  const asr = response.asr ?? {};
  const totalMs = response.trace.reduce((sum, step) => sum + (typeof step.ms === 'number' ? step.ms : 0), 0);
  return <details className="dev-panel" dir="ltr" lang="en">
    <summary><Icon name="gear" size={15} /> Developer details · {Math.round(totalMs)} ms · Critic {response.critic.decision.replace('_', ' ')}</summary>
    <dl className="dev-panel__grid">
      <dt>Critic decision</dt><dd>{response.critic.decision} · reviewed by {response.critic.reviewed_by} · revisions {response.revisions}</dd>
      <dt>Critic reasons</dt><dd>{response.critic.reasons.join(' ') || '—'}</dd>
      <dt>Mastery updated</dt><dd>{response.state_updated ? 'yes' : 'no'}{response.fallback ? ' (held for review)' : ''}</dd>
      {result && <><dt>Assessment</dt><dd>correct={String(result.correct)} · score={String(result.score)} · confidence={result.confidence} · by {result.generated_by}</dd>
        <dt>Evidence</dt><dd>{result.evidence}</dd>
        {result.measured.length > 0 && <><dt>Measured</dt><dd>{result.measured.join('; ')}</dd></>}
        {result.not_measured.length > 0 && <><dt>Not measured</dt><dd>{result.not_measured.join('; ')}</dd></>}
        {result.error_tags.length > 0 && <><dt>Error tags</dt><dd>{result.error_tags.join(', ')}</dd></>}</>}
      {Object.keys(asr).length > 0 && <><dt>Transcription</dt><dd>{String(asr.provider ?? '?')} {String(asr.model ?? '')} · {String(asr.processing_seconds ?? '?')} s for {String(asr.duration_seconds ?? '?')} s of audio · format {String(asr.audio_format ?? '?')}{typeof asr.language_probability === 'number' ? ` · language p=${asr.language_probability}` : ''}</dd></>}
      <dt>Mastery</dt><dd>{Object.entries(response.mastery).map(([skill, value]) => `${skill} ${Math.round((value as number) * 100)}%`).join(' · ')}</dd>
    </dl>
    <p className="dev-panel__label">Supervisor graph steps</p>
    <ol className="trace-list">{response.trace.map((step, i) => <li key={i}><code>{step.node}</code> <small>{step.ms} ms</small> {Object.entries(step).filter(([k]) => !['node', 'ms'].includes(k)).map(([k, v]) => <span key={k} className="trace__kv">{k}={typeof v === 'object' ? JSON.stringify(v) : String(v)}</span>)}</li>)}</ol>
    <p className="dev-panel__label">Critic checks</p>
    <ul className="critic-checks">{response.critic.checks.map(c => <li key={c.name} className={c.passed ? 'ok' : 'fail'}>{c.passed ? '✓' : '✗'} {c.name}{c.detail && ` — ${c.detail}`}</li>)}</ul>
    {result && Object.keys(result.metrics ?? {}).length > 0 && <><p className="dev-panel__label">Metrics</p><pre className="dev-panel__json">{JSON.stringify(result.metrics, null, 2)}</pre></>}
  </details>;
}
