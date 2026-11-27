import { useEffect, useState } from 'react';
import { ActivityBody, AnswerForm, ContentBadges } from '../components/ActivityView';
import { ErrorState, LoadingState, ProcessingState, RecordingProgress } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { errorMessage, skillName, useI18n } from '../i18n';
import { api, type RecordingStage } from '../services/api';
import { SKILL_ICONS } from '../components/SkillProgressCard';
import { PRIMARY_SKILLS, type PlacementReport, type PlacementView } from '../types/api';

// In-progress placement session id per learner, so a reload resumes the test (not a credential).
const STORAGE = 'faseeh.placementSession';

export function PlacementReportView({ report, onRetake }: { report: PlacementReport; onRetake?: () => void }) {
  const { t, lang } = useI18n();
  return <section className="surface-card placement-report">
    <div className="card-heading"><div><p className="eyebrow">{report.status === 'partial' ? t('placement.partialResult') : t('placement.result')}</p><h2>{report.overall_level ? t('placement.overall', { level: report.overall_level }) : t('placement.noOverall')}</h2></div>
      {onRetake ? <button className="text-link" onClick={onRetake}>{t('home.retakePlacement')} <Icon name="arrow" size={15} /></button> : <span className="card-heading__icon"><Icon name="flag" size={18} /></span>}</div>
    <div className="placement-grid placement-grid--simple">{PRIMARY_SKILLS.map(skill => { const e = report.estimates[skill]; return <div className={`placement-skill ${e.level ? '' : 'placement-skill--none'}`} key={skill}>
      <span className={`skill-icon skill-icon--${skill}`}><Icon name={SKILL_ICONS[skill]} size={18} /></span>
      <span className="placement-skill__name">{skillName(skill, lang)}</span>
      {e.level ? <strong>{e.level}</strong> : <small className="placement-skill__none">{t('placement.notAssessed')}</small>}
    </div>; })}</div>
    {(report.strengths.length > 0 || report.weaknesses.length > 0) && <p className="placement-summary">{report.strengths.length > 0 && <><strong>{t('placement.strengths')}</strong> {report.strengths.map(s => skillName(s, lang)).join(lang === 'ar' ? '، ' : ', ')}</>}{report.strengths.length > 0 && report.weaknesses.length > 0 && ' · '}{report.weaknesses.length > 0 && <><strong>{t('placement.toImprove')}</strong> {report.weaknesses.map(s => skillName(s, lang)).join(lang === 'ar' ? '، ' : ', ')}</>}</p>}
    <details className="rubric"><summary>{t('placement.howCalculated')}</summary>
      <ul className="placement-method">{PRIMARY_SKILLS.map(skill => { const e = report.estimates[skill]; return <li key={skill}><strong>{skillName(skill, lang)}:</strong> {e.level ? t('placement.estimateLine', { confidence: Math.round(e.confidence * 100), correct: e.correct, items: e.items }) : <span dir="auto">{e.note}</span>}</li>; })}</ul>
      <p className="placement-explanation" dir="auto">{report.overall_method}</p>
    </details>
    <p className="inline-note">{t('placement.disclaimer')}</p>
  </section>;
}

export function PlacementPage({ learnerId, onFinished }: { learnerId: string; onFinished: () => void }) {
  const { t, lang } = useI18n();
  const [view, setView] = useState<PlacementView | null>(null);
  const [latest, setLatest] = useState<PlacementReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState<RecordingStage | null>(null);
  const [heard, setHeard] = useState<string | null>(null);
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
      } catch (err) { if (active) setError(errorMessage(err, 'error.placementLoad', lang)); }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [learnerId]); // eslint-disable-line react-hooks/exhaustive-deps

  async function start() {
    setBusy(true); setError('');
    try {
      const next = await api.placementStart(learnerId);
      setView(next);
      try { window.localStorage.setItem(`${STORAGE}.${learnerId}`, next.session_id); } catch { /* ignore */ }
    } catch (err) { setError(errorMessage(err, 'error.placementStart', lang)); }
    finally { setBusy(false); }
  }

  function applyView(next: PlacementView) {
    setView(next);
    if (next.status !== 'in_progress') {
      try { window.localStorage.removeItem(`${STORAGE}.${learnerId}`); } catch { /* ignore */ }
    }
  }

  async function openItem(itemId: string | null) {
    if (!view) return;
    setBusy(true); setError('');
    try { setView(await api.placementStatus(view.session_id, itemId ?? undefined)); }
    catch (err) { setError(errorMessage(err, 'error.generic', lang)); }
    finally { setBusy(false); }
  }

  async function answer(input: { answer?: string; transcript?: string; blob?: Blob; skip?: boolean }) {
    if (!view?.activity) return;
    setBusy(true); setError(''); setHeard(null);
    if (input.blob) setStage('uploading');
    try {
      const next = input.blob
        ? await api.placementAnswerAudio(view.session_id, view.activity.activity_id, input.blob, { onStage: setStage, onTranscript: setHeard })
        : await api.placementAnswer(view.session_id, { activity_id: view.activity.activity_id, answer: input.answer, transcript: input.transcript, skip: input.skip });
      applyView(next);
    } catch (err) { setError(errorMessage(err, 'error.submit', lang)); }
    finally { setBusy(false); setStage(null); setHeard(null); }
  }

  async function finishEarly() {
    if (!view) return;
    setBusy(true);
    try { applyView(await api.placementFinish(view.session_id)); }
    catch (err) { setError(errorMessage(err, 'error.generic', lang)); }
    finally { setBusy(false); }
  }

  if (loading) return <LoadingState />;

  const counts: Record<string, number> = { reading: 6, writing: 5, listening: 6, speaking: 5 };
  const totalQuestions = Object.values(counts).reduce((sum, n) => sum + n, 0);
  const items = view?.items ?? [];
  const revisiting = view?.revisiting ?? null;
  const current = items.find(item => item.status === 'current');
  const previous = current ? [...items].reverse().find(item => item.number < current.number) : items[items.length - 1];
  return <>
    <PageHeading eyebrow={t('placement.eyebrow')} title={t('placement.title')} description={t('placement.description')} />
    {error && <ErrorState message={error} />}
    {!view && <section className="surface-card placement-intro">
      <div className="placement-facts">
        <span className="placement-fact placement-fact--time"><Icon name="clock" size={17} /><strong>{t('placement.duration')}</strong></span>
        <span className="placement-fact"><Icon name="flag" size={16} />{t('placement.questionCount', { n: totalQuestions })}</span>
      </div>
      <div className="placement-steps">{PRIMARY_SKILLS.map((skill, i) => <div className="placement-step" key={skill}><span>{i + 1}</span><strong>{skillName(skill, lang)}</strong><small>{t('placement.items', { n: counts[skill] })}</small></div>)}</div>
      <h3 className="placement-how__title">{t('placement.howTitle')}</h3>
      <ul className="placement-how">
        <li className="placement-how__item placement-how__item--wide">
          <span className="placement-how__icon"><Icon name="compass" size={18} /></span>
          <div><strong>{t('placement.adaptiveTitle')}</strong><p>{t('placement.adaptiveBody')}</p>
            <div className="adaptive-rule">
              <span className="adaptive-rule__chip adaptive-rule__chip--up"><Icon name="check" size={14} /> {t('placement.adaptiveRight')}</span>
              <span className="adaptive-rule__chip adaptive-rule__chip--down"><span aria-hidden="true">✕</span> {t('placement.adaptiveWrong')}</span>
            </div></div>
        </li>
        <li className="placement-how__item">
          <span className="placement-how__icon"><Icon name="book" size={18} /></span>
          <div><strong>{t('placement.checkedTitle')}</strong><p>{t('placement.checkedBody')}</p></div>
        </li>
        <li className="placement-how__item">
          <span className="placement-how__icon"><Icon name="spark" size={18} /></span>
          <div><strong>{t('placement.scoredTitle')}</strong><p>{t('placement.scoredBody')}</p></div>
        </li>
        <li className="placement-how__item placement-how__item--wide">
          <span className="placement-how__icon"><Icon name="leaf" size={18} /></span>
          <div><strong>{t('placement.relaxTitle')}</strong><p>{t('placement.relaxBody')}</p></div>
        </li>
      </ul>
      <div className="result-card__actions"><button className="button button--primary" onClick={() => void start()} disabled={busy}><Icon name="flag" size={17} /> {latest ? t('home.retakePlacement') : t('onboarding.placementStart')}</button></div>
      {latest && <PlacementReportView report={latest} />}
    </section>}
    {view && view.status === 'in_progress' && view.activity && <section className="practice-main practice-main--single">
      <div className="placement-progress">
        <div className="progress-track"><span className="progress-fill progress-fill--reading" style={{ width: `${Math.round(100 * view.progress.answered / view.progress.planned)}%` }} /></div>
        <small>{t('placement.progress', { answered: view.progress.answered, planned: view.progress.planned })}{view.current_skill ? ` · ${skillName(view.current_skill, lang)} ${view.progress.by_skill[view.current_skill].current_level}` : ''}</small>
      </div>
      {items.length > 1 && <nav className="placement-nav" aria-label={t('placement.questions')}>
        <span className="placement-nav__label">{t('placement.questions')}</span>
        <ol>{items.map(item => { const open = item.activity_id === view.activity?.activity_id; return <li key={item.activity_id}>
          <button type="button" className={`placement-dot placement-dot--${item.status} ${open ? 'placement-dot--open' : ''}`} disabled={busy || open}
            onClick={() => void openItem(item.status === 'current' ? null : item.activity_id)}
            aria-current={open ? 'step' : undefined}
            title={`${item.number} · ${skillName(item.skill, lang)} · ${item.status === 'skipped' ? t('placement.statusSkipped') : item.status === 'current' ? t('placement.statusCurrent') : t('placement.statusAnswered')}`}>{item.number}</button>
        </li>; })}</ol>
        {revisiting ? <button type="button" className="text-link" onClick={() => void openItem(null)} disabled={busy}>{t('placement.backToCurrent')} <Icon name="arrow" size={15} /></button>
          : previous && <button type="button" className="text-link" onClick={() => void openItem(previous.activity_id)} disabled={busy}><Icon name="back" size={15} /> {t('placement.previous')}</button>}
      </nav>}
      {revisiting && <p className="inline-note">{revisiting.skipped ? t('placement.revisitingSkipped') : t('placement.revisiting')}</p>}
      <article className="activity-card">
        <ContentBadges activity={view.activity} />
        <ActivityBody activity={view.activity} />
        {/* key: each question gets a fresh form, so the previous answer is never carried over */}
        <AnswerForm key={view.activity.activity_id} activity={view.activity} busy={busy} done={false} onSubmit={answer} initialAnswer={revisiting?.answer} />
        {busy && (stage ? <RecordingProgress stage={stage} heard={heard} /> : <ProcessingState label={t('placement.saving')} />)}
        <div className="result-card__actions">{!revisiting && <button className="text-link" onClick={() => void answer({ skip: true })} disabled={busy}>{t('placement.skip')}</button>}<button className="text-link" onClick={() => void finishEarly()} disabled={busy}>{t('placement.finishEarly')}</button></div>
        <p className="inline-note">{t('placement.resultsAtEnd')}</p>
      </article>
    </section>}
    {view && view.report && <><PlacementReportView report={view.report} /><div className="result-card__actions"><button className="button button--primary" onClick={onFinished}>{t('placement.toHome')} <Icon name="arrow" size={17} /></button><button className="button button--outline" onClick={() => void start()}>{t('placement.again')}</button></div></>}
  </>;
}
