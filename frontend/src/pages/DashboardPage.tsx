import { useCallback, useEffect, useState } from 'react';
import { ErrorState, LoadingState } from '../components/FeedbackStates';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { SKILL_ICONS } from '../components/SkillProgressCard';
import { errorMessage, levelSourceName, recommendationReason, skillName, useI18n } from '../i18n';
import { api } from '../services/api';
import { LEVELS, PRIMARY_SKILLS, type LearnerProfile, type LearnerProgress, type PrimarySkill, type ProficiencyLevel, type Recommendation, type Skill } from '../types/api';

export const SKILL_ARABIC: Record<Skill, string> = { reading: 'القراءة', writing: 'الكتابة', listening: 'الاستماع', speaking: 'المحادثة', vocabulary: 'المفردات', grammar: 'القواعد' };

interface Props {
  learnerId: string;
  name: string;
  refreshKey: number;
  onPractice: (skill: PrimarySkill | Skill) => void;
  onPlacement: () => void;
  onProgress: () => void;
}

/** The learner's band on the six-step path A1 → C2: one arc per band, the current one marked. */
export function LevelRing({ level, caption }: { level: ProficiencyLevel; caption: string }) {
  const { t } = useI18n();
  const index = LEVELS.indexOf(level);
  const radius = 62, stroke = 9, size = 160, centre = size / 2;
  const circumference = 2 * Math.PI * radius;
  const gap = 7;
  const arc = circumference / LEVELS.length - gap;
  return <figure className="level-ring" aria-label={t('home.ringAria', { level })}>
    <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} aria-hidden="true">
      {LEVELS.map((band, i) => <circle key={band} cx={centre} cy={centre} r={radius} fill="none" strokeWidth={stroke}
        strokeLinecap="round" className={i < index ? 'level-ring__arc level-ring__arc--done' : i === index ? 'level-ring__arc level-ring__arc--now' : 'level-ring__arc'}
        strokeDasharray={`${arc} ${circumference - arc}`}
        strokeDashoffset={-(i * (arc + gap)) + circumference / 4} />)}
    </svg>
    <figcaption className="level-ring__centre">
      <strong>{level}</strong>
      <small>{caption}</small>
    </figcaption>
    <ol className="level-ring__bands" aria-hidden="true">{LEVELS.map((band, i) => <li key={band} className={i === index ? 'is-now' : i < index ? 'is-done' : ''}>{band}</li>)}</ol>
  </figure>;
}

/**
 * Home: where to practise next and the four skills. Vocabulary and grammar live inside Reading
 * and Writing; detailed levels and history are on the Progress page.
 */
export function DashboardPage({ learnerId, name, refreshKey, onPractice, onPlacement }: Props) {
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
  const next = recommendations.find(r => PRIMARY_SKILLS.includes(r.skill as PrimarySkill)) ?? recommendations[0];
  return <>
    <PageHeading eyebrow={t('home.eyebrow')} title={t('home.title', { name })} />

    <section className="welcome-panel welcome-panel--ring">
      <div className="welcome-panel__copy">
        <span className="welcome-panel__kicker">{hasActivity ? t('home.continueKicker') : t('home.startKicker')}</span>
        <h2>{next ? t('home.nextTitle', { skill: skillName(next.skill, lang) }) : t('home.startTitle')}</h2>
        <p dir="auto">{next ? recommendationReason(next, lang) : t('home.startBody')}</p>
        <div className="welcome-panel__actions">
          <button className="button button--light" onClick={() => onPractice(next?.skill ?? 'reading')}>{hasActivity ? t('home.continue') : t('home.start')} <Icon name="arrow" size={17} /></button>
          {noPlacement && <button className="text-link" onClick={onPlacement}>{t('home.takePlacement')} <Icon name="arrow" size={15} /></button>}
        </div>
      </div>
      <LevelRing level={profile.level} caption={levelSourceName(progress.level_source, lang)} />
    </section>

    <div className="section-heading"><div><p className="eyebrow">{t('home.practiseEyebrow')}</p><h2>{t('home.practiseTitle')}</h2></div>{!noPlacement && <button className="text-link" onClick={onPlacement}>{t('home.retakePlacement')} <Icon name="arrow" size={16} /></button>}</div>
    <div className="skill-launch-grid skill-launch-grid--four">{PRIMARY_SKILLS.map(skill => <button className={`skill-launch skill-launch--${skill}`} key={skill} onClick={() => onPractice(skill)}>
      <span className={`skill-icon skill-icon--${skill}`}><Icon name={SKILL_ICONS[skill]} /></span>
      <span className="skill-launch__text"><strong><span className="skill-launch__name">{skillName(skill, lang)}</span>{lang === 'en' && <span className="skill-launch__ar" lang="ar" dir="rtl">{SKILL_ARABIC[skill]}</span>}</strong><small>{t('home.skillLine', { level: progress.skill_levels[skill], n: progress.activities_completed_by_skill[skill] ?? 0 })}</small></span>
      <Icon name="arrow" size={18} />
    </button>)}</div>
  </>;
}
