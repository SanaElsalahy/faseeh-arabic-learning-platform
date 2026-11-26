import { skillName, useI18n } from '../i18n';
import type { ActivityHistoryItem } from '../types/api';
import { EmptyState } from './FeedbackStates';
import { Icon } from './Icon';

export function ActivityHistory({ items }: { items: ActivityHistoryItem[] }) {
  const { t, lang, formatDate } = useI18n();
  if (!items.length) return <EmptyState title={t('history.emptyTitle')} detail={t('history.emptyDetail')} icon="book" />;
  return <div className="activity-list">{[...items].reverse().map((item, index) => {
    const outcome = !item.approved ? t('history.awaitingReview') : item.correct === false ? t('history.notCorrect') : item.correct ? t('history.correct') : '';
    return <div className="activity-row" key={`${item.activity_id}-${item.timestamp}-${index}`}>
      <span className={`activity-row__icon ${item.approved && item.correct ? 'activity-row__icon--success' : 'activity-row__icon--neutral'}`}>
        <Icon name={item.approved && item.correct ? 'check' : 'book'} size={16} />
      </span>
      <div className="activity-row__main"><strong>{skillName(item.skill, lang)}</strong><span><bdi dir="ltr">{item.activity_id.replace(/^[a-z]+:/, '').replace(/[_#]/g, ' ')}</bdi>{outcome ? ` · ${outcome}` : ''}</span></div>
      <time dateTime={item.timestamp}>{formatDate(item.timestamp)}</time>
    </div>;
  })}</div>;
}
