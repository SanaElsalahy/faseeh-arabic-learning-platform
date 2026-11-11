import { Icon } from './Icon';

export function LoadingState({ label = 'Loading your learning space…' }: { label?: string }) {
  return <div className="state-card state-card--loading"><span className="spinner" aria-hidden="true" />{label}</div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="state-card state-card--error" role="alert"><div><strong>We couldn’t load this just now.</strong><p>{message}</p></div>{onRetry && <button className="button button--quiet" onClick={onRetry}>Try again</button>}</div>;
}

export function EmptyState({ title, detail, icon = 'leaf' }: { title: string; detail: string; icon?: 'leaf' | 'book' | 'clock' | 'spark' }) {
  return <div className="empty-state"><span className="empty-state__icon"><Icon name={icon} size={22} /></span><strong>{title}</strong><p>{detail}</p></div>;
}
