import type { ActivityHistoryItem } from '../types/api';
import { EmptyState } from './FeedbackStates';
import { Icon } from './Icon';

const skillNames: Record<string, string> = { reading: 'Reading', listening: 'Listening', speaking: 'Speaking', writing: 'Writing', vocabulary: 'Vocabulary', grammar: 'Grammar' };

function timeLabel(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Recently';
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(date);
}

export function ActivityHistory({ items }: { items: ActivityHistoryItem[] }) {
  if (!items.length) return <EmptyState title="Your story starts here" detail="Finish an activity and it will appear in your learning history." icon="book" />;
  return <div className="activity-list">{[...items].reverse().map((item, index) => (
    <div className="activity-row" key={`${item.activity_id}-${item.timestamp}-${index}`}>
      <span className={`activity-row__icon ${item.approved && item.correct ? 'activity-row__icon--success' : 'activity-row__icon--neutral'}`}>
        <Icon name={item.approved && item.correct ? 'check' : 'book'} size={16} />
      </span>
      <div className="activity-row__main"><strong>{skillNames[item.skill] ?? item.skill} practice</strong><span>{item.activity_id.replace(/^[a-z]+:/, '').replace(/[_#]/g, ' ')}{item.approved ? (item.correct === false ? ' · not correct' : item.correct ? ' · correct' : '') : ' · awaiting review'}</span></div>
      <time>{timeLabel(item.timestamp)}</time>
    </div>
  ))}</div>;
}
