import { useCallback, useEffect, useState } from 'react';
import { ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { SKILL_ICONS } from '../components/SkillProgressCard';
import { errorMessage, levelSourceName, recommendationReason, skillName, useI18n } from '../i18n';
import { api } from '../services/api';
import { ALL_SKILLS, PRIMARY_SKILLS, type LearnerProfile, type LearnerProgress, type PrimarySkill, type Recommendation, type Skill } from '../types/api';

const SKILL_ARABIC: Record<Skill, string> = { reading: 'القراءة', writing: 'الكتابة', listening: 'الاستماع', speaking: 'المحادثة', vocabulary: 'المفردات', grammar: 'القواعد' };

interface Props {
  learnerId: string;
  name: string;
  refreshKey: number;
  onPractice: (skill: PrimarySkill | Skill) => void;
  onPlacement: () => void;
  onProgress: () => void;
}

/**
 * Home: where to practise next. Detailed levels, mastery and history live on the Progress page
 * and are not repeated here.
 */
export function DashboardPage({ learnerId, name, refreshKey, onPractice, onPlacement, onProgress }: Props) {
  const { t, lang } = useI18n();
  const [profile, setProfile] = useState<LearnerProfile | null>(null);
  const [progress, setProgress] = useState<LearnerProgress | null>(null);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const [p, g, r] = await Promise.all([api.profile(learnerId), api.progress(learnerId), api.recommendations(learnerId)]);
      setProfile(p); setProgress(g); setRecommendations(r.recommendations);
    } catch (err) { setError(errorMessage(err, 'error.loadProgress', lang)); }
    finally { setLoading(false); }
  }, [learnerId, lang]);
  useEffect(() => { void load(); }, [load, refreshKey]);

  if (loading) return <LoadingState />;
  if (error || !profile || !progress) return <><PageHeading eyebrow={t('home.eyebrow')} title={t('home.title', { name })} /><ErrorState message={error || t('error.loadProgress')} onRetry={() => void load()} /></>;

  const hasActivity = progress.activities_completed > 0 || progress.recent_history.length > 0;
  const noPlacement = progress.level_source !== 'placement';
  const next = recommendations[0];
  return <>
    <PageHeading eyebrow={t('home.eyebrow')} title={t('home.title', { name })} />
    {noPlacement && !hasActivity && <div className="level-change-note" role="status"><Icon name="flag" size={18} /><span>{t('home.placementPrompt')}</span><button className="button button--light button--small" onClick={onPlacement}>{t('home.placementStart')}</button></div>}

    <section className="welcome-panel">
      <div className="welcome-panel__copy">
        <span className="welcome-panel__kicker">{hasActivity ? t('home.continueKicker') : t('home.startKicker')}</span>
        <h2>{next ? t('home.nextTitle', { skill: skillName(next.skill, lang) }) : t('home.startTitle')}</h2>
        <p dir="auto">{next ? recommendationReason(next, lang) : t('home.startBody')}</p>
        <button className="button button--light" onClick={() => onPractice(next?.skill ?? 'reading')}>{hasActivity ? t('home.continue') : t('home.start')} <Icon name="arrow" size={17} /></button>
      </div>
      <div className="welcome-panel__art" aria-hidden="true"><div className="art-orbit art-orbit--one"/><div className="art-orbit art-orbit--two"/><div className="art-sun"/><span className="art-arabic" dir="rtl">العربية</span><span className="art-star art-star--one">✳</span><span className="art-star art-star--two">✳</span><span className="art-dot"/></div>
      <div className="welcome-panel__level"><span>{t('home.level')}</span><strong>{profile.level}</strong><small>{levelSourceName(progress.level_source, lang)}</small></div>
    </section>

    <div className="section-heading"><div><p className="eyebrow">{t('home.practiseEyebrow')}</p><h2>{t('home.practiseTitle')}</h2></div><button className="text-link" onClick={onPlacement}>{progress.level_source === 'placement' ? t('home.retakePlacement') : t('home.takePlacement')} <Icon name="arrow" size={16} /></button></div>
    <div className="skill-launch-grid">{ALL_SKILLS.map(skill => <button className={`skill-launch skill-launch--${skill}`} key={skill} onClick={() => onPractice(skill)}>
      <span className={`skill-icon skill-icon--${skill}`}><Icon name={SKILL_ICONS[skill]} /></span>
      <span className="skill-launch__text"><strong>{skillName(skill, lang)}{lang === 'en' && <span lang="ar" dir="rtl"> {SKILL_ARABIC[skill]}</span>}</strong><small>{t('home.skillLine', { level: progress.skill_levels[skill], n: progress.activities_completed_by_skill[skill] ?? 0 })}{!PRIMARY_SKILLS.includes(skill as PrimarySkill) ? ` · ${t('home.support')}` : ''}</small></span>
      <Icon name="arrow" size={18} />
    </button>)}</div>

    {recommendations.length > 1 && <section className="surface-card summary-card home-next">
      <div className="card-heading"><div><p className="eyebrow">{t('home.nextEyebrow')}</p><h2>{t('home.nextHeading')}</h2></div><button className="text-link" onClick={onProgress}>{t('home.seeProgress')} <Icon name="arrow" size={15} /></button></div>
      <ul className="recommendation-list">{recommendations.slice(1, 4).map((r, i) => <li key={i}><button className="text-link" onClick={() => onPractice(r.skill)}><strong>{skillName(r.skill, lang)}</strong> — <span dir="auto">{recommendationReason(r, lang)}</span></button></li>)}</ul>
      {(progress.due_vocabulary_reviews.length > 0 || progress.pending_review > 0) && <><div className="summary-divider"/>
        {progress.due_vocabulary_reviews.length > 0 && <div className="summary-line"><span><span className="summary-bullet summary-bullet--sage"/>{t('home.wordsDue')}</span><strong>{progress.due_vocabulary_reviews.length}</strong></div>}
        {progress.pending_review > 0 && <div className="summary-line"><span><span className="summary-bullet summary-bullet--terra"/>{t('home.awaitingReview')}</span><strong>{progress.pending_review}</strong></div>}</>}
    </section>}
  </>;
}
