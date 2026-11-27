import { useEffect, useState } from 'react';
import { useI18n } from '../i18n';
import type { RecordingStage } from '../services/api';
import { Icon } from './Icon';

export function LoadingState({ label }: { label?: string }) {
  const { t } = useI18n();
  return <div className="state-card state-card--loading" role="status"><span className="spinner" aria-hidden="true" />{label ?? t('common.loading')}</div>;
}

/** Shown while an answer or recording is being processed: a spinner and the elapsed time. */
export function ProcessingState({ label }: { label?: string }) {
  const { t } = useI18n();
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds(value => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return <div className="state-card state-card--loading" role="status" aria-live="polite"><span className="spinner" aria-hidden="true" />
    <span>{label ?? t('common.processing')}{seconds >= 2 && <small className="state-card__elapsed"> {t('common.seconds', { n: seconds })}</small>}</span></div>;
}

/**
 * Progress of a recorded answer: the current stage (sending → recognising → checking) with the
 * elapsed time, and what was heard as soon as speech recognition finishes, before grading ends.
 */
export function RecordingProgress({ stage, heard }: { stage: RecordingStage; heard: string | null }) {
  const { t } = useI18n();
  return <div className="recording-progress">
    <ProcessingState label={t(`recording.${stage}`)} />
    {heard !== null && <div className="heard-card" role="status" aria-live="polite">
      <span className="heard-card__label">{t('recording.heard')}</span>
      {heard.trim() ? <p className="heard-card__text" lang="ar" dir="rtl">{heard}</p>
        : <p className="heard-card__empty">{t('recording.heardNothing')}</p>}
    </div>}
  </div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const { t } = useI18n();
  return <div className="state-card state-card--error" role="alert"><div><strong>{t('error.title')}</strong><p dir="auto">{message}</p></div>{onRetry && <button className="button button--quiet" onClick={onRetry}>{t('common.tryAgain')}</button>}</div>;
}

export function EmptyState({ title, detail, icon = 'leaf' }: { title: string; detail: string; icon?: 'leaf' | 'book' | 'clock' | 'spark' }) {
  return <div className="empty-state"><span className="empty-state__icon"><Icon name={icon} size={22} /></span><strong>{title}</strong><p>{detail}</p></div>;
}
