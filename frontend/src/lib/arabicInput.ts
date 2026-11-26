/**
 * Arabic-only answer rules for the browser.
 *
 * Mirrors app/services/arabic_input.py; both are tested against tests/fixtures/arabic_input_cases.json.
 * This check only helps the learner while typing. The server repeats it before grading, and the
 * server's answer is the one that counts.
 *
 * No imports, so the Node test runner can load this file directly (frontend/tests).
 */

// Arabic, Arabic Supplement, Arabic Extended-A, Presentation Forms-A and -B (FEFF excluded).
const ARABIC_BLOCKS = '\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFC';
// Whitespace, joiners and direction marks, Western digits, punctuation and formatting markers.
const EXTRA = ' \\n\\r\\t\u00A0\u200C\u200D\u200E\u200F0-9.,!?:;()\\[\\]"\'\\-\u2013\u2014\u00AB\u00BB\u2026/%*\u2022';
const ALLOWED_CHAR = new RegExp(`^[${ARABIC_BLOCKS}${EXTRA}]$`, 'u');
const ARABIC_LETTER = /[\u0621-\u064A\u066E-\u066F\u0671-\u06D3\u06D5\u06EE-\u06EF\u06FA-\u06FC\u06FF\u0750-\u077F\u08A0-\u08C9\uFB50-\uFDFF\uFE70-\uFEFC]/u;
const BOLD = /\*\*([\s\S]+?)\*\*/g;
const LIST_MARKER = /^[ \t]*(?:[-•*]|[0-9\u0660-\u0669\u06F0-\u06F9]+[.)])[ \t]+/gm;

export const ENGLISH_ANSWER_TASKS = new Set(['ar_to_en', 'word_meaning', 'read_sentence', 'recognise']);
export const ARABIC_ANSWER_TASKS = new Set(['translate_to_arabic', 'dictation', 'free_writing', 'en_to_ar']);

export type ArabicCheckReason = 'empty' | 'no_arabic' | 'disallowed';
export interface ArabicCheck { ok: boolean; reason: ArabicCheckReason | null; invalid: string[]; plain: string }

export function isAllowedChar(char: string): boolean {
  return ALLOWED_CHAR.test(char);
}

/** Distinct disallowed characters in order of first appearance (code points, so emoji count once). */
export function findDisallowed(text: string): string[] {
  const seen: string[] = [];
  for (const char of text) if (!isAllowedChar(char) && !seen.includes(char)) seen.push(char);
  return seen;
}

/** Removes disallowed characters and reports how many were removed (used for pasted text). */
export function keepAllowed(text: string): { text: string; removed: number } {
  let kept = '';
  let removed = 0;
  for (const char of text) { if (isAllowedChar(char)) kept += char; else removed += 1; }
  return { text: kept, removed };
}

/** Formatting markers removed, as the server does before grading. */
export function stripFormatting(text: string): string {
  if (!text) return '';
  let plain = text.replace(BOLD, '$1').replace(LIST_MARKER, '').split('**').join('');
  plain = plain.split(/\r?\n/).map(line => line.replace(/\s+$/u, '')).join('\n');
  return plain.trim();
}

export function validateArabicAnswer(text: string): ArabicCheck {
  const invalid = findDisallowed(text);
  const plain = stripFormatting(text);
  if (invalid.length) return { ok: false, reason: 'disallowed', invalid, plain };
  if (!plain.trim()) return { ok: false, reason: 'empty', invalid: [], plain };
  if (!ARABIC_LETTER.test(plain)) return { ok: false, reason: 'no_arabic', invalid: [], plain };
  return { ok: true, reason: null, invalid: [], plain };
}

/**
 * Same decision as the server's requires_arabic_answer. The browser never receives the answer key,
 * so it decides from the skill and task only.
 */
export function requiresArabicAnswer(activity: { skill: string; task?: string | null; choices: string[] }): boolean {
  if (activity.choices.length > 0) return false;
  const task = activity.task ?? '';
  if (ENGLISH_ANSWER_TASKS.has(task)) return false;
  return activity.skill === 'speaking' || ARABIC_ANSWER_TASKS.has(task) || activity.skill === 'writing';
}

// ------------------------------------------------------------------ formatting markup

export type FormattedBlock =
  | { kind: 'paragraph'; spans: FormattedSpan[] }
  | { kind: 'bullets'; items: FormattedSpan[][] }
  | { kind: 'numbers'; items: FormattedSpan[][] };
export interface FormattedSpan { text: string; bold: boolean }

function spans(line: string): FormattedSpan[] {
  const out: FormattedSpan[] = [];
  const parts = line.split(/(\*\*[^*]+?\*\*)/u);
  for (const part of parts) {
    if (!part) continue;
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) out.push({ text: part.slice(2, -2), bold: true });
    else out.push({ text: part, bold: false });
  }
  return out;
}

/**
 * Parses the answer-box markers into plain data (never HTML), so a preview can be rendered with
 * normal React text nodes. Nothing the learner types is ever interpreted as markup.
 */
export function parseFormatted(text: string): FormattedBlock[] {
  const blocks: FormattedBlock[] = [];
  for (const line of text.split(/\r?\n/)) {
    const bullet = /^[ \t]*[-•*][ \t]+(.*)$/u.exec(line);
    const number = /^[ \t]*[0-9\u0660-\u0669\u06F0-\u06F9]+[.)][ \t]+(.*)$/u.exec(line);
    const last = blocks[blocks.length - 1];
    if (bullet) {
      if (last?.kind === 'bullets') last.items.push(spans(bullet[1])); else blocks.push({ kind: 'bullets', items: [spans(bullet[1])] });
    } else if (number) {
      if (last?.kind === 'numbers') last.items.push(spans(number[1])); else blocks.push({ kind: 'numbers', items: [spans(number[1])] });
    } else if (line.trim()) {
      blocks.push({ kind: 'paragraph', spans: spans(line) });
    }
  }
  return blocks;
}

export function hasFormatting(text: string): boolean {
  return /\*\*[^*]+?\*\*/u.test(text) || /^[ \t]*(?:[-•*]|[0-9\u0660-\u0669\u06F0-\u06F9]+[.)])[ \t]+/mu.test(text);
}
