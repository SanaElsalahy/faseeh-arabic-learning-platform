import { useEffect, useState } from 'react';
import { Icon } from './Icon';

export function LoadingState({ label = 'Loading your learning space…' }: { label?: string }) {
  return <div className="state-card state-card--loading"><span className="spinner" aria-hidden="true" />{label}</div>;
}

/** Shown while an answer or recording is being processed: a spinner and the elapsed time. */
export function ProcessingState({ label = 'Your response is being processed…' }: { label?: string }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds(value => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return <div className="state-card state-card--loading" role="status" aria-live="polite"><span className="spinner" aria-hidden="true" />
    <span>{label}{seconds >= 2 && <small className="state-card__elapsed"> {seconds}s</small>}</span></div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="state-card state-card--error" role="alert"><div><strong>We couldn’t load this just now.</strong><p>{message}</p></div>{onRetry && <button className="button button--quiet" onClick={onRetry}>Try again</button>}</div>;
}

export function EmptyState({ title, detail, icon = 'leaf' }: { title: string; detail: string; icon?: 'leaf' | 'book' | 'clock' | 'spark' }) {
  return <div className="empty-state"><span className="empty-state__icon"><Icon name={icon} size={22} /></span><strong>{title}</strong><p>{detail}</p></div>;
}
