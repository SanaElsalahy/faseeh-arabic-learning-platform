import { Fragment, useEffect, useRef, useState, type ClipboardEvent, type KeyboardEvent } from 'react';
import { useI18n } from '../i18n';
import { findDisallowed, hasFormatting, isAllowedChar, keepAllowed, parseFormatted, type FormattedSpan } from '../lib/arabicInput';
import { Icon } from './Icon';

/**
 * Answer text box with optional Arabic-only input and an optional formatting toolbar.
 *
 * Arabic-only (`arabicOnly`):
 * - typed non-Arabic characters are not inserted, and a short message explains why;
 * - pasted or dropped text keeps its Arabic part, and the message says how many characters were left out;
 * - anything that still gets through (e.g. an input-method composition) is listed under the box;
 * - existing text is never cleared. The server checks the answer again before grading.
 *
 * Formatting (`formatting`): bold (**text**), bulleted lines (- ) and numbered lines (1. ). The markers
 * stay in the text the learner sees; the server removes them before grading. The preview is built
 * from parsed data with React text nodes, so nothing typed is ever rendered as HTML.
 */
interface Props {
  id: string;
  value: string;
  onChange: (value: string) => void;
  label: string;
  placeholder: string;
  arabicOnly: boolean;
  formatting: boolean;
  rows: number;
  disabled?: boolean;
  describedBy?: string;
}

type Notice = { kind: 'typed' } | { kind: 'pasted'; removed: number } | { kind: 'pasteEmpty' } | null;

function Spans({ spans }: { spans: FormattedSpan[] }) {
  return <>{spans.map((span, i) => span.bold ? <strong key={i}>{span.text}</strong> : <Fragment key={i}>{span.text}</Fragment>)}</>;
}

export function AnswerBox({ id, value, onChange, label, placeholder, arabicOnly, formatting, rows, disabled, describedBy }: Props) {
  const { t } = useI18n();
  const ref = useRef<HTMLTextAreaElement>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const valueRef = useRef(value);
  valueRef.current = value;

  /** Replaces the current selection with `text` (keeps undo-friendly caret placement). */
  function insertAtSelection(text: string, selectInserted = false) {
    const el = ref.current;
    if (!el) return;
    const start = el.selectionStart ?? valueRef.current.length;
    const end = el.selectionEnd ?? start;
    const next = valueRef.current.slice(0, start) + text + valueRef.current.slice(end);
    onChange(next);
    requestAnimationFrame(() => {
      el.focus();
      if (selectInserted) el.setSelectionRange(start, start + text.length);
      else el.setSelectionRange(start + text.length, start + text.length);
    });
  }

  // Native beforeinput: the only event that reports typed text before it reaches the box.
  useEffect(() => {
    const el = ref.current;
    if (!el || !arabicOnly) return;
    function onBeforeInput(event: Event) {
      const input = event as InputEvent;
      if (input.isComposing || input.inputType === 'insertCompositionText') return; // checked after composing
      if (input.inputType === 'insertFromPaste' || input.inputType === 'insertFromDrop') return; // handled below
      const data = input.data;
      if (data && [...data].some(ch => !isAllowedChar(ch))) {
        event.preventDefault();
        setNotice({ kind: 'typed' });
      }
    }
    function onDrop(event: DragEvent) {
      const text = event.dataTransfer?.getData('text/plain') ?? '';
      if (!text || findDisallowed(text).length === 0) return;
      event.preventDefault();
      const kept = keepAllowed(text);
      if (kept.text.trim()) { insertAtSelection(kept.text); setNotice({ kind: 'pasted', removed: kept.removed }); }
      else setNotice({ kind: 'pasteEmpty' });
    }
    el.addEventListener('beforeinput', onBeforeInput);
    el.addEventListener('drop', onDrop);
    return () => { el.removeEventListener('beforeinput', onBeforeInput); el.removeEventListener('drop', onDrop); };
  }, [arabicOnly]); // eslint-disable-line react-hooks/exhaustive-deps

  function onPaste(event: ClipboardEvent<HTMLTextAreaElement>) {
    if (!arabicOnly) return;
    const text = event.clipboardData.getData('text/plain');
    if (findDisallowed(text).length === 0) return;
    event.preventDefault();
    const kept = keepAllowed(text);
    if (kept.text.trim()) { insertAtSelection(kept.text); setNotice({ kind: 'pasted', removed: kept.removed }); }
    else setNotice({ kind: 'pasteEmpty' });
  }

  // ---------------------------------------------------------------- formatting

  function wrapBold() {
    const el = ref.current;
    if (!el) return;
    const start = el.selectionStart, end = el.selectionEnd;
    const selected = value.slice(start, end);
    if (selected.startsWith('**') && selected.endsWith('**') && selected.length >= 4) { insertAtSelection(selected.slice(2, -2), true); return; }
    if (!selected) {
      onChange(value.slice(0, start) + '****' + value.slice(end));
      requestAnimationFrame(() => { el.focus(); el.setSelectionRange(start + 2, start + 2); });
      return;
    }
    insertAtSelection(`**${selected}**`, true);
  }

  function toggleList(kind: 'bullets' | 'numbers') {
    const el = ref.current;
    if (!el) return;
    const lineStart = value.lastIndexOf('\n', el.selectionStart - 1) + 1;
    const nextBreak = value.indexOf('\n', el.selectionEnd);
    const lineEnd = nextBreak === -1 ? value.length : nextBreak;
    const lines = value.slice(lineStart, lineEnd).split('\n');
    const pattern = kind === 'bullets' ? /^[ \t]*[-•*][ \t]+/u : /^[ \t]*[0-9٠-٩]+[.)][ \t]+/u;
    const allMarked = lines.every(line => !line.trim() || pattern.test(line));
    let n = 0;
    const updated = lines.map(line => {
      const bare = line.replace(/^[ \t]*(?:[-•*]|[0-9٠-٩]+[.)])[ \t]+/u, '');
      if (allMarked) return bare;
      if (!line.trim()) return line;
      n += 1;
      return kind === 'bullets' ? `- ${bare}` : `${n}. ${bare}`;
    }).join('\n');
    onChange(value.slice(0, lineStart) + updated + value.slice(lineEnd));
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(lineStart, lineStart + updated.length); });
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (formatting && (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'b') { event.preventDefault(); wrapBold(); }
  }

  const leftovers = arabicOnly ? findDisallowed(value) : [];
  const noticeText = notice?.kind === 'typed' ? t('answer.notice.typed')
    : notice?.kind === 'pasted' ? t('answer.notice.pasted', { n: notice.removed })
      : notice?.kind === 'pasteEmpty' ? t('answer.notice.pasteEmpty') : '';
  const preview = formatting && hasFormatting(value) ? parseFormatted(value) : null;
  const messageId = `${id}-message`;

  return <div className="answer-box">
    <label className="answer-input-label" htmlFor={id}>{label}</label>
    {formatting && <div className="answer-toolbar" role="toolbar" aria-label={t('answer.toolbar')} aria-controls={id}>
      <button type="button" onClick={wrapBold} disabled={disabled} title={t('answer.bold')} aria-label={t('answer.bold')}><Icon name="bold" size={16} /></button>
      <button type="button" onClick={() => toggleList('bullets')} disabled={disabled} title={t('answer.bullets')} aria-label={t('answer.bullets')}><Icon name="listBullets" size={16} /></button>
      <button type="button" onClick={() => toggleList('numbers')} disabled={disabled} title={t('answer.numbers')} aria-label={t('answer.numbers')}><Icon name="listNumbers" size={16} /></button>
    </div>}
    <textarea ref={ref} id={id} value={value} disabled={disabled}
      onChange={event => { onChange(event.target.value); if (notice?.kind === 'typed') setNotice(null); }}
      onPaste={onPaste} onKeyDown={onKeyDown}
      placeholder={placeholder} dir={arabicOnly ? 'rtl' : 'auto'} lang={arabicOnly ? 'ar' : undefined}
      className={arabicOnly ? 'answer-textarea answer-textarea--arabic' : 'answer-textarea'}
      rows={rows} autoComplete="off" spellCheck={false}
      aria-invalid={leftovers.length > 0} aria-describedby={[describedBy, messageId].filter(Boolean).join(' ')} />
    <div id={messageId} aria-live="polite">
      {leftovers.length > 0
        ? <p className="answer-message answer-message--error">{t('answer.leftovers')} <bdi dir="ltr" className="answer-message__chars">{leftovers.slice(0, 10).join(' ')}</bdi></p>
        : noticeText ? <p className="answer-message">{noticeText}</p> : null}
    </div>
    {preview && <div className="answer-preview" aria-label={t('answer.preview')}>
      <p className="answer-preview__label">{t('answer.preview')}</p>
      <div className="answer-preview__body" lang="ar" dir="rtl">
        {preview.map((block, i) => block.kind === 'paragraph' ? <p key={i}><Spans spans={block.spans} /></p>
          : block.kind === 'bullets' ? <ul key={i}>{block.items.map((item, j) => <li key={j}><Spans spans={item} /></li>)}</ul>
            : <ol key={i}>{block.items.map((item, j) => <li key={j}><Spans spans={item} /></li>)}</ol>)}
      </div>
    </div>}
  </div>;
}
