import { useState, type FormEvent } from 'react';
import type { Activity, Correction, Lesson, SubmissionResponse } from '../types/api';
import { Icon } from './Icon';
import { AudioPlayer, Recorder, TtsButton } from './Media';

export const SOURCE_LABELS: Record<string, string> = {
  tatoeba: 'Tatoeba (CC BY 2.0 FR)', barec: 'BAREC, CAMeL Lab (CC BY-SA 4.0)', nahwai: 'Nahw.ai speech (CC BY 4.0)',
  tydiqa: 'TyDi QA / Arabic Wikipedia', kaikki: 'Wiktionary via Kaikki (CC BY-SA)', faseeh_team: 'Faseeh team (draft)',
};

export function ContentBadges({ activity }: { activity: Activity }) {
  const synthetic = (activity.source ?? '').includes('synthetic');
  return <div className="activity-card__meta">
    <span className="activity-tag">{activity.skill}</span>
    <span className="activity-level">{activity.level}</span>
    {activity.task && <span className="activity-type">{activity.task.replace(/_/g, ' ')}</span>}
    {synthetic ? <span className="badge badge--demo">demonstration item</span>
      : activity.review_status === 'team_draft' ? <span className="badge badge--draft" title="Written by the Faseeh team; not yet reviewed by a qualified teacher">team draft</span>
        : <span className="badge badge--approved" title={activity.attribution ?? ''}>approved dataset content</span>}
    {activity.source && !synthetic && <span className="badge badge--source">{SOURCE_LABELS[activity.source] ?? activity.source}</span>}
  </div>;
}

interface AnswerFormProps {
  activity: Activity;
  busy: boolean;
  done: boolean;
  onSubmit: (input: { answer?: string; transcript?: string; blob?: Blob }) => void;
}

export function AnswerForm({ activity, busy, done, onSubmit }: AnswerFormProps) {
  const [answer, setAnswer] = useState('');
  const isSpeaking = activity.skill === 'speaking';
  const isFree = activity.task === 'free_writing' || activity.task === 'scenario';
  const expectsArabic = activity.skill !== 'reading' && activity.task !== 'ar_to_en' && activity.task !== 'recognise';

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!answer.trim()) return;
    onSubmit(isSpeaking ? { transcript: answer.trim() } : { answer: answer.trim() });
  }

  return <form className="answer-form" onSubmit={submit}>
    {activity.choices.length > 0
      ? <fieldset className="answer-choices"><legend>Your answer</legend>
        {activity.choices.map((choice, index) => <label className={`choice-option ${answer === choice ? 'choice-option--selected' : ''}`} key={`${choice}-${index}`}>
          <input type="radio" name="activity-answer" value={choice} checked={answer === choice} disabled={busy || done} onChange={() => setAnswer(choice)} /><span dir="auto">{choice}</span>
        </label>)}
      </fieldset>
      : <>
        {isSpeaking && <div className="recorder-row"><Recorder disabled={busy || done} onRecorded={blob => onSubmit({ blob })} /><span className="recorder-row__or">or</span></div>}
        <label className="answer-input-label">{isSpeaking ? 'Type what you said (transcript)' : isFree ? 'Write your text in Arabic' : 'Your answer'}
          <textarea value={answer} disabled={busy || done} onChange={event => setAnswer(event.target.value)}
            placeholder={isSpeaking ? 'اكتب ما قلته…' : expectsArabic ? 'اكتب إجابتك بالعربية…' : 'Type your answer…'} dir={expectsArabic ? 'rtl' : 'auto'} rows={isFree ? 7 : 3} />
        </label>
      </>}
    <button className="button button--primary answer-submit" type="submit" disabled={!answer.trim() || busy || done}>
      {busy ? 'Checking…' : 'Check my answer'} <Icon name="arrow" size={17} />
    </button>
  </form>;
}

export function ActivityBody({ activity }: { activity: Activity }) {
  const details = activity.details ?? {};
  return <>
    <h3>{activity.prompt}</h3>
    <p className="activity-instructions">{activity.instructions}</p>
    {typeof details.scenario === 'string' && <p className="scenario-note"><Icon name="chat" size={16} /> {details.scenario}</p>}
    {Array.isArray(details.expected_elements) && details.expected_elements.length > 0 && <p className="activity-hint">Include: {(details.expected_elements as string[]).join(' · ')}</p>}
    {activity.audio_reference && <AudioPlayer reference={activity.audio_reference} label={activity.audio_kind === 'human_recording' ? 'Human recording (replay as often as you like)' : 'Recording'} />}
    {activity.tts_text && <div className="tts-item"><span>This item is read by your browser's Arabic voice.</span><TtsButton text={activity.tts_text} label="Play the sentence" /></div>}
    {activity.content && <div className="arabic-content" lang={activity.task === 'translate_to_arabic' || activity.task === 'en_to_ar' ? 'en' : 'ar'} dir={activity.task === 'translate_to_arabic' || activity.task === 'en_to_ar' ? 'ltr' : 'rtl'}>{activity.content}</div>}
    {activity.content && activity.skill !== 'listening' && /[؀-ۿ]/.test(activity.content) && activity.task !== 'read_aloud' && <TtsButton text={activity.content} label="Hear the text" />}
    {activity.rubric.length > 0 && <details className="rubric"><summary>How this is assessed</summary><ul>{activity.rubric.map(item => <li key={item}>{item}</li>)}</ul></details>}
    {activity.skill === 'speaking' && <p className="capability-note capability-note--soft"><Icon name="mic" size={16} /> Your words are recognised with Whisper and compared with the target. Pronunciation itself is not scored.</p>}
    {typeof details.min_words === 'number' && <p className="activity-hint">Aim for at least {details.min_words} words.</p>}
  </>;
}

export function LessonView({ lesson }: { lesson: Lesson }) {
  const entries = Object.entries(lesson).filter(([key, value]) => value !== null && value !== '' && !(Array.isArray(value) && value.length === 0) && !['record_id', 'generated_by', 'notice', 'review_status', 'reveals_answer', 'answer_withheld', 'source_translation_withheld'].includes(key));
  return <div className="lesson-card">
    <div className="lesson-card__head"><Icon name="book" size={18} /><strong>Lesson</strong><small>{lesson.generated_by === 'offline-template' || lesson.generated_by === 'content' ? 'from approved content' : `AI-generated (${String(lesson.generated_by ?? '')})`}</small></div>
    {lesson.reveals_answer && <p className="inline-note">This study card shows the word and its meaning.</p>}
    {entries.map(([key, value]) => <div className="lesson-row" key={key}><span>{key.replace(/_/g, ' ')}</span><div dir="auto">{renderValue(value)}</div></div>)}
    {Array.isArray(lesson.warnings) && lesson.warnings.length > 0 && <p className="inline-note">{(lesson.warnings as string[]).join(' ')}</p>}
  </div>;
}

function renderValue(value: unknown): React.ReactNode {
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return String(value);
  if (Array.isArray(value)) return <ul>{value.map((item, index) => <li key={index} dir="auto">{renderValue(item)}</li>)}</ul>;
  if (value && typeof value === 'object') return <ul>{Object.entries(value as Record<string, unknown>).map(([k, v]) => <li key={k}><em>{k}</em>: {renderValue(v)}</li>)}</ul>;
  return null;
}

export function ResultCard({ response, onNext }: { response: SubmissionResponse; onNext?: () => void }) {
  const [showTrace, setShowTrace] = useState(false);
  const result = response.result;
  const tone = response.fallback ? 'review' : result?.correct ? 'correct' : 'incorrect';
  const reveal = response.reveal ?? {};
  const corrections = (reveal.corrections ?? []) as Correction[];
  return <section className={`result-card result-card--${tone}`} aria-live="polite">
    <div className="result-card__title">
      <span className="result-card__symbol"><Icon name={tone === 'review' ? 'clock' : tone === 'correct' ? 'check' : 'leaf'} /></span>
      <div><p className="eyebrow">{tone === 'review' ? 'SAVED FOR REVIEW' : tone === 'correct' ? 'WELL DONE' : 'A CHANCE TO GROW'}</p>
        <h3>{tone === 'review' ? 'A teacher or the AI reviewer needs to look at this' : tone === 'correct' ? 'That’s right' : 'Keep going'}</h3></div>
      <span className={`critic-pill critic-pill--${response.critic.decision}`} title={response.critic.reasons.join(' ')}>Critic: {response.critic.decision.replace('_', ' ')}</span>
    </div>
    {response.transcript && <div className="result-detail"><span>WE HEARD</span><p lang="ar" dir="rtl">{response.transcript}</p></div>}
    <p>{response.presented_feedback}</p>
    {result && result.rubric_scores && Object.keys(result.rubric_scores).length > 0 && <div className="rubric-scores">{Object.entries(result.rubric_scores).map(([criterion, score]) => <div className="rubric-score" key={criterion}><span>{criterion}</span><div className="progress-track"><span className="progress-fill progress-fill--writing" style={{ width: `${Math.round(score * 100)}%` }} /></div><strong>{Math.round(score * 100)}%</strong></div>)}</div>}
    {corrections.length > 0 && <div className="result-detail"><span>CORRECTIONS</span><ul className="corrections">{corrections.map((c, i) => <li key={i}><span lang="ar" dir="rtl" className="correction__original">{c.original}</span> → <span lang="ar" dir="rtl" className="correction__fixed">{c.corrected}</span>{c.explanation && <small>{c.explanation}</small>}</li>)}</ul></div>}
    {typeof reveal.reference_answer === 'string' && !result?.correct && <div className="result-detail"><span>REFERENCE ANSWER</span><p dir="auto">{reveal.reference_answer}</p></div>}
    {typeof reveal.target_text === 'string' && <div className="result-detail"><span>TARGET TEXT</span><p lang="ar" dir="rtl">{reveal.target_text}</p></div>}
    {typeof reveal.transcript === 'string' && <div className="result-detail"><span>TRANSCRIPT OF THE RECORDING</span><p lang="ar" dir="rtl">{reveal.transcript}</p></div>}
    {typeof reveal.english_translation === 'string' && <div className="result-detail"><span>TRANSLATION</span><p>{reveal.english_translation}</p></div>}
    {typeof reveal.explanation === 'string' && <div className="result-detail"><span>WHY</span><p>{reveal.explanation}</p></div>}
    {typeof reveal.meaning === 'string' && <div className="result-detail"><span>MEANING</span><p>{reveal.meaning}</p></div>}
    {result && result.metrics && typeof result.metrics.wer === 'number' && <div className="result-detail"><span>WORD ACCURACY</span><p>{Math.round((1 - (result.metrics.wer as number)) * 100)}% of the target words were recognised{Array.isArray(result.metrics.missing_words) && (result.metrics.missing_words as string[]).length > 0 && <> · not recognised: <span lang="ar" dir="rtl">{(result.metrics.missing_words as string[]).join('، ')}</span></>}</p></div>}
    {result && typeof result.metrics?.word_clarity === 'number' && <div className="result-detail"><span>WORD CLARITY (HINT)</span><p>Recogniser confidence {Math.round((result.metrics.word_clarity as number) * 100)}%{Array.isArray(result.metrics.unclear_words) && (result.metrics.unclear_words as string[]).length > 0 ? <> · unsure about: <span lang="ar" dir="rtl">{(result.metrics.unclear_words as string[]).join('، ')}</span></> : ' · every word was recognised confidently'}. This shows how clearly the words came through, not a pronunciation grade.</p></div>}
    {result && result.not_measured.length > 0 && <p className="inline-note">Not measured: {result.not_measured.join('; ')}</p>}
    <div className="result-card__actions">
      {onNext && <button className="button button--primary" onClick={onNext}><Icon name="arrow" size={17} /> Next exercise</button>}
      <button className="text-link" onClick={() => setShowTrace(v => !v)}>{showTrace ? 'Hide' : 'Show'} how the agents decided</button>
    </div>
    {showTrace && <div className="trace">
      <p><strong>Mastery updated:</strong> {response.state_updated ? 'yes' : 'no'} · <strong>Reviewed by:</strong> {response.critic.reviewed_by} · <strong>Revisions:</strong> {response.revisions}</p>
      <ol>{response.trace.map((step, i) => <li key={i}><code>{step.node}</code> <small>{step.ms} ms</small> {Object.entries(step).filter(([k]) => !['node', 'ms'].includes(k)).map(([k, v]) => <span key={k} className="trace__kv">{k}={String(v)}</span>)}</li>)}</ol>
      {result && <p className="trace__evidence">{result.evidence}</p>}
      <ul className="critic-checks">{response.critic.checks.map(c => <li key={c.name} className={c.passed ? 'ok' : 'fail'}>{c.passed ? '✓' : '✗'} {c.name}{c.detail && ` — ${c.detail}`}</li>)}</ul>
    </div>}
  </section>;
}
