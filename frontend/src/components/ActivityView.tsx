import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import type { Activity, Correction, Lesson, SubmissionResponse } from '../types/api';
import { useDevMode } from './DevMode';
import { Icon } from './Icon';
import { AudioPlayer, Recorder, TtsButton } from './Media';

export const SOURCE_LABELS: Record<string, string> = {
  tatoeba: 'Tatoeba (CC BY 2.0 FR)', barec: 'BAREC, CAMeL Lab (CC BY-SA 4.0)', nahwai: 'Nahw.ai speech (CC BY 4.0)',
  tydiqa: 'TyDi QA / Arabic Wikipedia', kaikki: 'Wiktionary via Kaikki (CC BY-SA)', faseeh_team: 'Faseeh team (draft)',
  fleurs: 'FLEURS, Google Research (CC BY 4.0)',
};

// ------------------------------------------------------------------ helpers

const ARABIC_RUN = /([؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]+(?:[\s ]+[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]+)*)/;

/**
 * English text that quotes Arabic words: every Arabic run is isolated (<bdi>, right-to-left,
 * Arabic typeface) so punctuation and word order around it stay correct.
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

function expectsArabicAnswer(activity: Activity): boolean {
  return activity.skill !== 'reading' && activity.task !== 'ar_to_en' && activity.task !== 'recognise';
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string' && item.trim() !== '') : [];
}

function wordCount(text: string): number {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

// ------------------------------------------------------------------ badges

export function ContentBadges({ activity }: { activity: Activity }) {
  const synthetic = (activity.source ?? '').includes('synthetic');
  return <div className="activity-card__meta">
    <span className="activity-tag">{activity.skill}</span>
    <span className="activity-level">{activity.level}</span>
    {activity.task && <span className="activity-type">{activity.task.replace(/_/g, ' ')}</span>}
    {synthetic ? <span className="badge badge--demo">demonstration item</span>
      : activity.review_status === 'team_draft' ? <span className="badge badge--draft" title="Written by the Faseeh team; not yet reviewed by a qualified teacher">team draft</span>
        : <span className="badge badge--approved" title={activity.attribution ?? ''}>approved content</span>}
    {activity.source && !synthetic && <span className="badge badge--source">{SOURCE_LABELS[activity.source] ?? activity.source}</span>}
  </div>;
}

// ------------------------------------------------------------------ answer form

interface AnswerFormProps {
  activity: Activity;
  busy: boolean;
  done: boolean;
  onSubmit: (input: { answer?: string; transcript?: string; blob?: Blob }) => void;
}

/**
 * The learner's answer. Callers should also pass `key={activity.activity_id}` so React gives
 * every activity a fresh form; the effect below is a second guard, so a choice or text from one
 * activity can never appear in the next one.
 */
export function AnswerForm({ activity, busy, done, onSubmit }: AnswerFormProps) {
  const [answer, setAnswer] = useState('');
  useEffect(() => { setAnswer(''); }, [activity.activity_id]);

  const isSpeaking = activity.skill === 'speaking';
  const open = isOpenResponse(activity);
  const feedback = isFeedbackTask(activity);
  const expectsArabic = expectsArabicAnswer(activity);
  const minWords = typeof activity.details?.min_words === 'number' ? activity.details.min_words as number : null;
  const words = wordCount(answer);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!answer.trim()) return;
    onSubmit(isSpeaking ? { transcript: answer.trim() } : { answer: answer.trim() });
  }

  const label = isSpeaking ? 'Or type what you said'
    : feedback ? 'Your feedback'
      : open ? 'Your text'
        : 'Your answer';
  const placeholder = isSpeaking ? 'Type what you said in Arabic...'
    : feedback ? 'Write your feedback here...'
      : expectsArabic ? 'Write your answer in Arabic...'
        : 'Type your answer here...';
  const buttonLabel = busy ? (open || feedback ? 'Submitting…' : 'Checking…')
    : feedback ? 'Submit Feedback'
      : open ? 'Submit my answer'
        : 'Check my answer';

  return <form className="answer-form" onSubmit={submit}>
    {activity.choices.length > 0
      ? <fieldset className="answer-choices"><legend>Your answer</legend>
        {activity.choices.map((choice, index) => <label className={`choice-option ${answer === choice ? 'choice-option--selected' : ''}`} key={`${choice}-${index}`}>
          <input type="radio" name={`activity-answer-${activity.activity_id}`} value={choice} checked={answer === choice} disabled={busy || done} onChange={() => setAnswer(choice)} /><span dir="auto">{choice}</span>
        </label>)}
      </fieldset>
      : <>
        {isSpeaking && <div className="recorder-row"><Recorder disabled={busy || done} busy={busy} onRecorded={blob => onSubmit({ blob })} /><span className="recorder-row__or">or</span></div>}
        <label className="answer-input-label">{label}
          {expectsArabic && <span className="answer-input-hint">Write your answer in Arabic.</span>}
          <textarea value={answer} disabled={busy || done} onChange={event => setAnswer(event.target.value)}
            placeholder={placeholder} dir="auto" lang={expectsArabic ? 'ar' : undefined}
            className={expectsArabic ? 'answer-textarea answer-textarea--arabic' : 'answer-textarea'}
            rows={open ? 7 : 3} autoComplete="off" spellCheck={false} />
        </label>
        {open && !isSpeaking && <p className={`word-count ${minWords && words >= minWords ? 'word-count--reached' : ''}`} aria-live="polite">{words} {words === 1 ? 'word' : 'words'}{minWords ? ` · aim for at least ${minWords}` : ''}</p>}
      </>}
    <button className="button button--primary answer-submit" type="submit" disabled={!answer.trim() || busy || done}>
      {buttonLabel} <Icon name="arrow" size={17} />
    </button>
  </form>;
}

// ------------------------------------------------------------------ activity body

/** Optional help under open-ended prompts: topics and points, never a model answer. */
export function IdeasHelp({ ideas }: { ideas: string[] }) {
  if (ideas.length === 0) return null;
  return <details className="ideas-help">
    <summary><Icon name="spark" size={15} /> Need some ideas?</summary>
    <ul>{ideas.map(idea => <li key={idea}><BidiText>{idea}</BidiText></li>)}</ul>
    <p className="ideas-help__note">These are only suggestions. Use your own ideas and your own words.</p>
  </details>;
}

export function ActivityBody({ activity }: { activity: Activity }) {
  const details = activity.details ?? {};
  const ideas = stringList(details.ideas);
  const englishContent = activity.task === 'translate_to_arabic' || activity.task === 'en_to_ar';
  return <>
    <h3><BidiText>{activity.prompt}</BidiText></h3>
    <p className="activity-instructions"><BidiText>{activity.instructions.split(' Level focus:')[0]}</BidiText></p>
    {typeof details.scenario === 'string' && <p className="scenario-note"><Icon name="chat" size={16} /> {details.scenario}</p>}
    {Array.isArray(details.expected_elements) && details.expected_elements.length > 0 && <p className="activity-hint">Include: {(details.expected_elements as string[]).join(' · ')}</p>}
    <IdeasHelp ideas={ideas} />
    {activity.audio_reference && <AudioPlayer reference={activity.audio_reference} label={activity.audio_kind === 'human_recording' ? 'Recording by a native speaker (replay as often as you like)' : 'Recording'} />}
    {activity.tts_text && <div className="tts-item"><span>This sentence is read by your browser's Arabic voice.</span><TtsButton text={activity.tts_text} label="Play the sentence" /></div>}
    {activity.content && <div className="arabic-content" lang={englishContent ? 'en' : 'ar'} dir={englishContent ? 'ltr' : 'rtl'}>{activity.content}</div>}
    {activity.content && activity.skill !== 'listening' && /[؀-ۿ]/.test(activity.content) && activity.task !== 'read_aloud' && <TtsButton text={activity.content} label="Hear the text" />}
    {activity.rubric.length > 0 && <details className="rubric"><summary>How this is assessed</summary><ul>{activity.rubric.map(item => <li key={item}>{item}</li>)}</ul></details>}
    {activity.skill === 'speaking' && <p className="capability-note capability-note--soft"><Icon name="mic" size={16} /> Speak clearly at a natural pace. We check which words came through; pronunciation itself is not graded yet.</p>}
  </>;
}

// ------------------------------------------------------------------ lessons

const LESSON_HIDDEN = new Set(['record_id', 'generated_by', 'notice', 'review_status', 'reveals_answer', 'answer_withheld',
  'source_translation_withheld', 'level', 'level_note', 'level_focus', 'task', 'source', 'topic', 'instructions', 'arabic_text',
  'cefr_justification', 'exercise_count', 'llm_error', 'warnings', 'title']);

function LessonSection({ title, children }: { title: string; children: ReactNode }) {
  return <section className="lesson-section"><h4>{title}</h4>{children}</section>;
}

function ExampleList({ examples }: { examples: unknown }) {
  const items = (Array.isArray(examples) ? examples : [])
    .map(item => typeof item === 'string' ? { arabic: item, english: '' } : item as { arabic?: string; english?: string })
    .filter(item => item && typeof item.arabic === 'string' && item.arabic);
  if (items.length === 0) return null;
  return <ol className="example-list">{items.map((example, index) => <li key={index}>
    <p className="example-list__arabic" lang="ar" dir="rtl">{example.arabic}</p>
    {example.english && <p className="example-list__english"><BidiText>{example.english}</BidiText></p>}
  </li>)}</ol>;
}

/** Grammar lesson: rule, explanation, Arabic examples with translations, common mistakes, practice. */
export function GrammarLessonView({ lesson, practiceHint = true }: { lesson: Lesson; practiceHint?: boolean }) {
  const rules = stringList(lesson.rules);
  const mistakes = [...stringList(lesson.common_mistakes), ...stringList(lesson.llm_common_mistakes)];
  const exceptions = stringList(lesson.exceptions);
  const summary = typeof lesson.summary === 'string' && lesson.summary ? lesson.summary
    : String(lesson.explanation_en ?? '').split(/(?<=\.)\s/)[0];
  const examples = [...(Array.isArray(lesson.examples) ? lesson.examples : []), ...(Array.isArray(lesson.llm_examples) ? lesson.llm_examples : [])];
  const exerciseCount = typeof lesson.exercise_count === 'number' ? lesson.exercise_count : null;
  return <div className="lesson-card lesson-card--grammar">
    <div className="lesson-card__head"><Icon name="book" size={18} /><strong>{typeof lesson.title === 'string' ? lesson.title : 'Grammar lesson'}</strong>{typeof lesson.level === 'string' && <small>Level {lesson.level}</small>}</div>
    <LessonSection title="Grammar rule"><p className="lesson-rule"><BidiText>{summary}</BidiText></p></LessonSection>
    <LessonSection title="Explanation">
      {typeof lesson.explanation_en === 'string' && <p><BidiText>{lesson.explanation_en}</BidiText></p>}
      {typeof lesson.llm_summary === 'string' && lesson.llm_summary && <p><BidiText>{lesson.llm_summary}</BidiText></p>}
      {rules.length > 0 && <><p className="lesson-subhead">Key points</p><ul>{rules.map(rule => <li key={rule}><BidiText>{rule}</BidiText></li>)}</ul></>}
    </LessonSection>
    {examples.length > 0 && <LessonSection title="Arabic examples"><p className="lesson-subhead">Each example is followed by its English translation.</p><ExampleList examples={examples} /></LessonSection>}
    {(mistakes.length > 0 || exceptions.length > 0) && <LessonSection title="Common mistakes">
      {mistakes.length > 0 && <ul className="mistake-list">{mistakes.map(item => <li key={item}><BidiText>{item}</BidiText></li>)}</ul>}
      {exceptions.length > 0 && <><p className="lesson-subhead">Exceptions to remember</p><ul>{exceptions.map(item => <li key={item}><BidiText>{item}</BidiText></li>)}</ul></>}
    </LessonSection>}
    {typeof lesson.llm_tip === 'string' && lesson.llm_tip && <LessonSection title="Study tip"><p><BidiText>{lesson.llm_tip}</BidiText></p></LessonSection>}
    {practiceHint && <LessonSection title="Practice"><p>Answer the exercise below to check your understanding{exerciseCount ? `. This topic has ${exerciseCount} exercises; choose "Next exercise" to keep practising.` : '.'}</p></LessonSection>}
    {typeof lesson.explanation_ar === 'string' && lesson.explanation_ar && <details className="lesson-arabic"><summary>Read this explanation in Arabic</summary><p lang="ar" dir="rtl">{lesson.explanation_ar}</p></details>}
    <p className="lesson-card__source">{lesson.generated_by === 'content' || lesson.generated_by === 'offline-template' || !lesson.generated_by ? 'From the Faseeh grammar notes' : 'Includes notes from the AI tutor, checked so they never give away answers'}</p>
  </div>;
}

export function LessonView({ lesson }: { lesson: Lesson }) {
  if (Array.isArray(lesson.rules) && typeof lesson.explanation_en === 'string') return <GrammarLessonView lesson={lesson} />;
  const vocabulary = (Array.isArray(lesson.vocabulary) ? lesson.vocabulary : []) as { arabic?: string; english?: string; note?: string | null }[];
  const questions = (Array.isArray(lesson.questions) ? lesson.questions : []) as { question?: string; focus?: string }[];
  const known = new Set(['explanation', 'structure_notes', 'vocabulary', 'contextual_examples', 'questions', 'encouragement', 'diacritized_arabic',
    'word', 'lemma', 'romanization', 'part_of_speech', 'meaning', 'glosses', 'example']);
  const rest = Object.entries(lesson).filter(([key, value]) => !known.has(key) && !LESSON_HIDDEN.has(key) && value !== null && value !== ''
    && !(Array.isArray(value) && value.length === 0));
  return <div className="lesson-card">
    <div className="lesson-card__head"><Icon name="book" size={18} /><strong>{lesson.reveals_answer ? 'Study card' : 'Lesson notes'}</strong></div>
    {lesson.reveals_answer && <p className="inline-note">This study card shows the word and its meaning.</p>}
    {typeof lesson.word === 'string' && <LessonSection title="Word"><p className="example-list__arabic" lang="ar" dir="rtl">{String(lesson.lemma ?? lesson.word)}</p>
      <p>{[lesson.meaning, lesson.part_of_speech, lesson.romanization].filter(v => typeof v === 'string' && v).join(' · ')}</p>
      {lesson.example !== null && typeof lesson.example === 'object' ? <ExampleList examples={[lesson.example]} /> : null}</LessonSection>}
    {typeof lesson.diacritized_arabic === 'string' && lesson.diacritized_arabic && <LessonSection title="With vowel marks"><p className="example-list__arabic" lang="ar" dir="rtl">{lesson.diacritized_arabic}</p></LessonSection>}
    {typeof lesson.explanation === 'string' && <LessonSection title="Explanation"><p><BidiText>{lesson.explanation}</BidiText></p></LessonSection>}
    {typeof lesson.structure_notes === 'string' && lesson.structure_notes && <LessonSection title="Sentence structure"><p><BidiText>{lesson.structure_notes}</BidiText></p></LessonSection>}
    {vocabulary.length > 0 && <LessonSection title="Key words"><ul className="vocab-notes">{vocabulary.map((item, index) => <li key={index}><span lang="ar" dir="rtl" className="inline-ar">{item.arabic}</span> — {item.english}{item.note ? <small> · <BidiText>{item.note}</BidiText></small> : null}</li>)}</ul></LessonSection>}
    {Array.isArray(lesson.contextual_examples) && lesson.contextual_examples.length > 0 && <LessonSection title="More examples"><ExampleList examples={lesson.contextual_examples} /></LessonSection>}
    {questions.length > 0 && <LessonSection title="Questions to think about"><ul>{questions.filter(q => q.focus !== 'source_question').map((q, index) => <li key={index}><BidiText>{String(q.question ?? '')}</BidiText></li>)}</ul></LessonSection>}
    {typeof lesson.encouragement === 'string' && lesson.encouragement && <p className="lesson-encouragement">{lesson.encouragement}</p>}
    {rest.map(([key, value]) => <div className="lesson-row" key={key}><span>{key.replace(/_/g, ' ')}</span><div dir="auto">{renderValue(value)}</div></div>)}
    {Array.isArray(lesson.warnings) && lesson.warnings.length > 0 && <p className="inline-note">{(lesson.warnings as string[]).join(' ')}</p>}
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
function notAssessedReason(response: SubmissionResponse): string | null {
  const result = response.result;
  if (!result) return null;
  const metrics = result.metrics ?? {};
  if (result.error_tags.includes('no_answer') || result.error_tags.includes('no_speech')) return 'We could not find an answer. Please write or record your response and try again.';
  if (result.error_tags.includes('not_arabic')) return 'Your answer needs to be written in Arabic letters. Switch your keyboard to Arabic and try again.';
  if (result.error_tags.includes('too_short')) {
    const words = typeof metrics.words === 'number' ? metrics.words : null;
    const needed = typeof metrics.min_words === 'number' ? metrics.min_words : null;
    return `Your answer is a little too short to assess${words !== null ? ` (${words} ${words === 1 ? 'word' : 'words'})` : ''}. ${needed ? `Write at least ${needed} words and try again.` : 'Add a few more sentences and try again.'}`;
  }
  return null;
}

function RubricFeedback({ response }: { response: SubmissionResponse }) {
  const result = response.result;
  const reveal = response.reveal ?? {};
  const strengths = stringList(reveal.strengths);
  const comments = (reveal.criterion_comments && typeof reveal.criterion_comments === 'object' ? reveal.criterion_comments : {}) as Record<string, string>;
  if (!result) return null;
  return <>
    {typeof result.score === 'number' && <div className="overall-score"><span>Overall</span><div className="progress-track"><span className="progress-fill progress-fill--writing" style={{ width: `${Math.round(result.score * 100)}%` }} /></div><strong>{Math.round(result.score * 100)}%</strong></div>}
    {strengths.length > 0 && <div className="result-detail"><span>WHAT WORKED WELL</span><ul className="strength-list">{strengths.map(item => <li key={item}><BidiText>{item}</BidiText></li>)}</ul></div>}
    {Object.keys(result.rubric_scores).length > 0 && <div className="result-detail"><span>BY CRITERION</span><div className="rubric-scores">{Object.entries(result.rubric_scores).map(([criterion, score]) => <div className="rubric-score" key={criterion}>
      <span>{criterion.split(':')[0]}</span><div className="progress-track"><span className="progress-fill progress-fill--writing" style={{ width: `${Math.round(score * 100)}%` }} /></div><strong>{Math.round(score * 100)}%</strong>
      {comments[criterion] && <small className="rubric-score__comment"><BidiText>{comments[criterion]}</BidiText></small>}
    </div>)}</div></div>}
  </>;
}

export function ResultCard({ response, activity, onNext }: { response: SubmissionResponse; activity?: Activity | null; onNext?: () => void }) {
  const { devMode } = useDevMode();
  const result = response.result;
  const reveal = response.reveal ?? {};
  const corrections = (reveal.corrections ?? []) as Correction[];
  const rubricScored = Boolean(result && Object.keys(result.rubric_scores ?? {}).length > 0);
  const openTask = rubricScored || (activity ? isOpenResponse(activity) : false);
  const feedbackTask = activity ? isFeedbackTask(activity) : false;
  const reason = notAssessedReason(response);
  const tone = response.fallback ? 'review'
    : reason ? 'retry'
      : openTask ? 'feedback'
        : result?.correct ? 'correct' : 'incorrect';
  const skillNoun = activity?.skill === 'speaking' ? 'speaking' : 'writing';
  const heading = {
    review: { eyebrow: 'SAVED', title: feedbackTask ? 'Thank you, your feedback has been saved' : 'Thank you, your answer has been saved', icon: 'clock' as const },
    retry: { eyebrow: 'NOT READY YET', title: 'Let’s add a little more', icon: 'pen' as const },
    feedback: { eyebrow: 'YOUR FEEDBACK', title: feedbackTask ? 'Thank you for your feedback. Here is how it reads' : `Feedback on your ${skillNoun}`, icon: 'spark' as const },
    correct: { eyebrow: 'WELL DONE', title: 'That’s right', icon: 'check' as const },
    incorrect: { eyebrow: 'A CHANCE TO GROW', title: 'Keep going', icon: 'leaf' as const },
  }[tone];
  const message = tone === 'review'
    ? 'A teacher will review it soon. It will count towards your progress once it has been reviewed.'
    : tone === 'retry' ? reason : response.presented_feedback;
  const notMeasured = activity?.skill === 'speaking' && tone !== 'review';

  return <section className={`result-card result-card--${tone === 'feedback' ? 'correct' : tone === 'retry' ? 'incorrect' : tone}`} aria-live="polite">
    <div className="result-card__title">
      <span className="result-card__symbol"><Icon name={heading.icon} /></span>
      <div><p className="eyebrow">{heading.eyebrow}</p><h3>{heading.title}</h3></div>
    </div>
    {response.transcript && <div className="result-detail"><span>WE HEARD</span><p lang="ar" dir="rtl">{response.transcript}</p></div>}
    {message && <p><BidiText>{message}</BidiText></p>}
    {tone === 'feedback' && <RubricFeedback response={response} />}
    {corrections.length > 0 && <div className="result-detail"><span>SUGGESTED CORRECTIONS</span><ul className="corrections">{corrections.map((c, i) => <li key={i}><span lang="ar" dir="rtl" className="correction__original">{c.original}</span> → <span lang="ar" dir="rtl" className="correction__fixed">{c.corrected}</span>{c.explanation && <small><BidiText>{c.explanation}</BidiText></small>}</li>)}</ul></div>}
    {typeof reveal.reference_answer === 'string' && !result?.correct && <div className="result-detail"><span>CORRECT ANSWER</span><p dir="auto">{reveal.reference_answer}</p></div>}
    {typeof reveal.target_text === 'string' && <div className="result-detail"><span>TARGET TEXT</span><p lang="ar" dir="rtl">{reveal.target_text}</p></div>}
    {typeof reveal.transcript === 'string' && <div className="result-detail"><span>WHAT THE RECORDING SAYS</span><p lang="ar" dir="rtl">{reveal.transcript}</p></div>}
    {typeof reveal.english_translation === 'string' && <div className="result-detail"><span>TRANSLATION</span><p>{reveal.english_translation}</p></div>}
    {typeof reveal.explanation === 'string' && <div className="result-detail"><span>WHY</span><p><BidiText>{reveal.explanation}</BidiText></p></div>}
    {typeof reveal.meaning === 'string' && <div className="result-detail"><span>MEANING</span><p>{reveal.meaning}</p></div>}
    {result && result.metrics && typeof result.metrics.wer === 'number' && <div className="result-detail"><span>WORDS RECOGNISED</span><p>{Math.max(0, Math.round((1 - (result.metrics.wer as number)) * 100))}% of the target words came through clearly{Array.isArray(result.metrics.missing_words) && (result.metrics.missing_words as string[]).length > 0 && <> · try these again: <span lang="ar" dir="rtl">{(result.metrics.missing_words as string[]).join('، ')}</span></>}</p></div>}
    {result && Array.isArray(result.metrics?.unclear_words) && (result.metrics.unclear_words as string[]).length > 0 && <div className="result-detail"><span>SAY THESE MORE CLEARLY</span><p><span lang="ar" dir="rtl">{(result.metrics.unclear_words as string[]).join('، ')}</span></p></div>}
    {typeof reveal.example_response === 'string' && tone === 'feedback' && <details className="rubric"><summary>See an example answer</summary><p lang="ar" dir="rtl">{reveal.example_response}</p></details>}
    {notMeasured && <p className="inline-note">Pronunciation itself is not graded yet.</p>}
    <div className="result-card__actions">
      {onNext && <button className="button button--primary" onClick={onNext}><Icon name="arrow" size={17} /> Next exercise</button>}
    </div>
    {devMode && <DeveloperDetails response={response} />}
  </section>;
}

/** Technical view of one submission. Rendered only in developer mode. */
export function DeveloperDetails({ response }: { response: SubmissionResponse }) {
  const result = response.result;
  const asr = response.asr ?? {};
  const totalMs = response.trace.reduce((sum, step) => sum + (typeof step.ms === 'number' ? step.ms : 0), 0);
  return <details className="dev-panel">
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
