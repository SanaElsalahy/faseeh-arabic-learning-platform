import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { ar } from './ar';
import { en, type MessageKey } from './en';

/**
 * Interface language (English LTR / Arabic RTL).
 *
 * - Every learner-facing string lives in en.ts and ar.ts. ar.ts is typed against en.ts, so a
 *   missing Arabic translation is a TypeScript error, not a blank label.
 * - The provider sets <html lang dir>, so the whole layout (sidebar side, text alignment,
 *   scrollbar side) follows the language through CSS logical properties.
 * - The choice is a display preference kept in this browser (localStorage); it is not account data.
 * - Content from the server (exercise prompts, feedback, lessons) is written in English; it is
 *   wrapped with dir="auto" so it still reads correctly inside the Arabic interface.
 */
export type Lang = 'en' | 'ar';
export type Vars = Record<string, string | number>;
export type { MessageKey };

const DICTIONARIES: Record<Lang, Record<MessageKey, string>> = { en, ar };
const STORAGE_KEY = 'faseeh.lang';

function initialLang(): Lang {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === 'en' || stored === 'ar') return stored;
  } catch { /* storage can be unavailable */ }
  return typeof navigator !== 'undefined' && navigator.language?.toLowerCase().startsWith('ar') ? 'ar' : 'en';
}

let currentLang: Lang = initialLang();

/** Translation outside React components (e.g. error helpers). Prefer useI18n().t in components. */
export function translate(key: MessageKey, vars?: Vars, lang: Lang = currentLang): string {
  let text = DICTIONARIES[lang][key] ?? en[key] ?? key;
  if (vars) for (const [name, value] of Object.entries(vars)) text = text.split(`{${name}}`).join(String(value));
  return text;
}

export function dirFor(lang: Lang): 'ltr' | 'rtl' {
  return lang === 'ar' ? 'rtl' : 'ltr';
}

interface I18nValue {
  lang: Lang;
  dir: 'ltr' | 'rtl';
  t: (key: MessageKey, vars?: Vars) => string;
  setLang: (lang: Lang) => void;
  formatDate: (value: string) => string;
}

const I18nContext = createContext<I18nValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(currentLang);
  const setLang = useCallback((next: Lang) => {
    currentLang = next;
    setLangState(next);
    try { window.localStorage.setItem(STORAGE_KEY, next); } catch { /* ignore */ }
  }, []);
  useEffect(() => {
    const root = document.documentElement;
    root.lang = lang;
    root.dir = dirFor(lang);
    document.title = translate('app.title', undefined, lang);
  }, [lang]);
  const value = useMemo<I18nValue>(() => ({
    lang,
    dir: dirFor(lang),
    t: (key, vars) => translate(key, vars, lang),
    setLang,
    formatDate: (input: string) => {
      const date = new Date(input);
      if (Number.isNaN(date.getTime())) return translate('common.recently', undefined, lang);
      return new Intl.DateTimeFormat(lang === 'ar' ? 'ar-u-nu-latn' : 'en-GB', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(date);
    },
  }), [lang, setLang]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (!value) throw new Error('useI18n must be used inside <I18nProvider>');
  return value;
}

// ------------------------------------------------------------------ domain labels

function keyOr(key: string, fallback: string, lang: Lang): string {
  return key in en ? translate(key as MessageKey, undefined, lang) : fallback;
}

/** reading → "Reading" / "القراءة" (falls back to the raw value for unknown skills). */
export function skillName(skill: string, lang: Lang = currentLang): string {
  return keyOr(`skill.${skill}`, skill, lang);
}

/** Dataset task id → readable label. */
export function taskName(task: string, lang: Lang = currentLang): string {
  return keyOr(`task.${task}`, task.replace(/_/g, ' '), lang);
}

/** placement | self_selected | estimated → how the level was set. */
export function levelSourceName(source: string, lang: Lang = currentLang): string {
  return keyOr(`levelSource.${source}`, source.replace(/_/g, ' '), lang);
}

/** Recommendation priority (review | weakness | practice | stretch). */
export function priorityName(priority: string, lang: Lang = currentLang): string {
  return keyOr(`priority.${priority}`, priority, lang);
}

/**
 * Why a recommendation was made. The server writes detailed reasons in English; the Arabic
 * interface shows a sentence for the recommendation's priority instead of mixing languages.
 */
export function recommendationReason(rec: { priority: string; reason: string }, lang: Lang = currentLang): string {
  if (lang === 'en') return rec.reason;
  return keyOr(`priority.${rec.priority}.reason`, rec.reason, lang);
}

/** Learner-facing message for any error thrown by the API client. */
export function errorMessage(err: unknown, fallback: MessageKey = 'error.generic', lang: Lang = currentLang): string {
  if (err && typeof err === 'object' && 'code' in err) {
    const { code, message } = err as { code: string; message: string };
    if (`error.${code}` in en) return translate(`error.${code}` as MessageKey, undefined, lang);
    // Server messages are English; show them in English mode, and the generic text in Arabic mode.
    if (lang === 'en' && message && !code.startsWith('http_5')) return message;
  }
  return translate(fallback, undefined, lang);
}
