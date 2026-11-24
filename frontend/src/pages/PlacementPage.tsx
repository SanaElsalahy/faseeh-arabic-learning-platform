import { useEffect, useState } from 'react';
import { ActivityBody, AnswerForm, ContentBadges } from '../components/ActivityView';
import { ErrorState, LoadingState, ProcessingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { api } from '../services/api';
import { PRIMARY_SKILLS, type PlacementReport, type PlacementView } from '../types/api';

const STORAGE = 'faseeh.placementSession';

export function PlacementReportView({ report }: { report: PlacementReport }) {
  return <section className="surface-card placement-report">
    <div className="card-heading"><div><p className="eyebrow">{report.status === 'partial' ? 'PARTIAL RESULT' : 'YOUR RESULT'}</p><h2>Overall starting level: {report.overall_level ?? 'not estimated'}</h2></div><span className="card-heading__icon"><Icon name="flag" size={18} /></span></div>
    <div className="placement-grid">{PRIMARY_SKILLS.map(skill => { const e = report.estimates[skill]; return <div className={`placement-skill ${e.level ? '' : 'placement-skill--none'}`} key={skill}><span className="eyebrow">{skill}</span><strong>{e.level ?? '—'}</strong><small>{e.level ? `${Math.round(e.confidence * 100)}% confidence · ${e.correct}/${e.items} correct` : e.note}</small></div>; })}</div>
    {(report.strengths.length > 0 || report.weaknesses.length > 0) && <p><strong>Strengths:</strong> {report.strengths.join(', ') || '—'} · <strong>To improve:</strong> {report.weaknesses.join(', ') || '—'}</p>}
    <p className="placement-explanation">{report.explanation}</p>
    {report.recommendations.length > 0 && <div className="dashboard-focus"><span>Recommended next</span><ul className="recommendation-list">{report.recommendations.map((r, i) => <li key={i}><strong>{r.skill}</strong> — {r.reason}</li>)}</ul></div>}
    <p className="inline-note">{report.disclaimer}</p>
  </section>;
}

export function PlacementPage({ learnerId, onFinished }: { learnerId: string; onFinished: () => void }) {
  const [view, setView] = useState<PlacementView | null>(null);
  const [latest, setLatest] = useState<PlacementReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    (async () => {
      try {
        const stored = window.localStorage.getItem(`${STORAGE}.${learnerId}`);
        if (stored) {
          try { const resumed = await api.placementStatus(stored); if (active && resumed.status === 'in_progress') { setView(resumed); return; } }
          catch { window.localStorage.removeItem(`${STORAGE}.${learnerId}`); }
        }
        const { report } = await api.placementLatest(learnerId);
        if (active) setLatest(report);
      } catch (err) { if (active) setError(err instanceof Error ? err.message : 'Could not load the placement test.'); }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [learnerId]);

  async function start() {
    setBusy(true); setError('');
    try {
      const next = await api.placementStart(learnerId);
      setView(next);
      try { window.localStorage.setItem(`${STORAGE}.${learnerId}`, next.session_id); } catch { /* ignore */ }
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not start.'); }
    finally { setBusy(false); }
  }

  function applyView(next: PlacementView) {
    setView(next);
    if (next.status !== 'in_progress') {
      try { window.localStorage.removeItem(`${STORAGE}.${learnerId}`); } catch { /* ignore */ }
      onFinished();
    }
  }

  async function answer(input: { answer?: string; transcript?: string; blob?: Blob; skip?: boolean }) {
    if (!view?.activity) return;
    setBusy(true); setError('');
    try {
      const next = input.blob
        ? await api.placementAnswerAudio(view.session_id, view.activity.activity_id, input.blob)
        : await api.placementAnswer(view.session_id, { activity_id: view.activity.activity_id, answer: input.answer, transcript: input.transcript, skip: input.skip });
      applyView(next);
    } catch (err) { setError(err instanceof Error ? err.message : 'Your answer could not be saved.'); }
    finally { setBusy(false); }
  }

  async function finishEarly() {
    if (!view) return;
    setBusy(true);
    try { applyView(await api.placementFinish(view.session_id)); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not finish.'); }
    finally { setBusy(false); }
  }

  if (loading) return <LoadingState label="Loading your placement…" />;

  return <>
    <PageHeading eyebrow="PLACEMENT TEST" title="Find your starting point" description="A short adaptive test across reading, writing, listening and speaking. Items get harder after a correct answer and easier after a mistake. The result is an estimate, not a certificate — you can repeat it later to measure progress." />
    {error && <ErrorState message={error} />}
    {!view && <section className="surface-card placement-intro">
      <div className="placement-steps">{PRIMARY_SKILLS.map((skill, i) => <div className="placement-step" key={skill}><span>{i + 1}</span><strong>{skill}</strong><small>{{ reading: '6 items', writing: '2 prompts', listening: '5 items', speaking: '4 items' }[skill]}</small></div>)}</div>
      <p>About 15 minutes. Writing prompts and the speaking scenario are scored with the rubric by the AI tutor when it is configured; otherwise they are saved for a teacher and do not count towards the estimate.</p>
      <div className="result-card__actions"><button className="button button--primary" onClick={() => void start()} disabled={busy}><Icon name="flag" size={17} /> {latest ? 'Retake the placement test' : 'Start the placement test'}</button></div>
      {latest && <PlacementReportView report={latest} />}
    </section>}
    {view && view.status === 'in_progress' && view.activity && <section className="practice-layout">
      <div className="practice-main">
        <div className="placement-progress"><div className="progress-track"><span className="progress-fill progress-fill--reading" style={{ width: `${Math.round(100 * view.progress.answered / view.progress.planned)}%` }} /></div><small>{view.progress.answered} of {view.progress.planned} items · now: {view.current_skill} at {view.current_skill ? view.progress.by_skill[view.current_skill].current_level : ''}</small></div>
        {view.last && <p className="inline-note">Previous item ({view.last.skill} {view.last.level}): {view.last.held_for_review ? 'saved for review' : view.last.correct ? 'correct' : 'not correct'}.</p>}
        <article className="activity-card">
          <ContentBadges activity={view.activity} />
          <ActivityBody activity={view.activity} />
          {/* key: each question gets a fresh form, so the previous answer is never carried over */}
          <AnswerForm key={view.activity.activity_id} activity={view.activity} busy={busy} done={false} onSubmit={answer} />
          {busy && <ProcessingState label="Saving your answer…" />}
          <div className="result-card__actions"><button className="text-link" onClick={() => void answer({ skip: true })} disabled={busy}>Skip this item (counts as incorrect)</button><button className="text-link" onClick={() => void finishEarly()} disabled={busy}>Finish early</button></div>
        </article>
      </div>
      <aside className="practice-aside"><div className="aside-card"><p className="eyebrow">SECTIONS</p><ul className="prototype-list">{PRIMARY_SKILLS.map(s => { const p = view.progress.by_skill[s]; return <li key={s}><span className={`availability-dot ${p.done ? 'availability-dot--on' : s === view.current_skill ? 'availability-dot--partial' : 'availability-dot--off'}`}/>{s}: {p.answered}/{p.planned}</li>; })}</ul></div></aside>
    </section>}
    {view && view.report && <><PlacementReportView report={view.report} /><div className="result-card__actions"><button className="button button--primary" onClick={onFinished}>Go to my dashboard <Icon name="arrow" size={17} /></button><button className="button button--outline" onClick={() => void start()}>Take it again</button></div></>}
  </>;
}
