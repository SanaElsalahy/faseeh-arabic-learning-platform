import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useI18n } from '../i18n';
import { Icon } from './Icon';

/**
 * Light / dark appearance. The choice ("light", "dark" or "system") is a display preference kept
 * in this browser; index.html applies it before the first paint so dark mode never flashes white.
 */
export type ThemeChoice = 'light' | 'dark' | 'system';
const STORAGE_KEY = 'faseeh.theme';

function storedChoice(): ThemeChoice {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    if (value === 'light' || value === 'dark' || value === 'system') return value;
  } catch { /* storage can be unavailable */ }
  return 'system';
}

function systemDark(): boolean {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches;
}

interface ThemeValue { choice: ThemeChoice; dark: boolean; setChoice: (choice: ThemeChoice) => void }
const ThemeContext = createContext<ThemeValue>({ choice: 'system', dark: false, setChoice: () => undefined });

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [choice, setChoiceState] = useState<ThemeChoice>(storedChoice);
  const [prefersDark, setPrefersDark] = useState(systemDark);
  useEffect(() => {
    const query = window.matchMedia?.('(prefers-color-scheme: dark)');
    if (!query) return;
    const listener = (event: MediaQueryListEvent) => setPrefersDark(event.matches);
    query.addEventListener('change', listener);
    return () => query.removeEventListener('change', listener);
  }, []);
  const dark = choice === 'dark' || (choice === 'system' && prefersDark);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#1b1a17' : '#f6f4ee');
  }, [dark]);
  const setChoice = useCallback((next: ThemeChoice) => {
    setChoiceState(next);
    try { window.localStorage.setItem(STORAGE_KEY, next); } catch { /* ignore */ }
  }, []);
  const value = useMemo(() => ({ choice, dark, setChoice }), [choice, dark, setChoice]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeValue {
  return useContext(ThemeContext);
}

/** Top-bar switch between light and dark. */
export function ThemeToggle() {
  const { dark, setChoice } = useTheme();
  const { t } = useI18n();
  const label = dark ? t('theme.toLight') : t('theme.toDark');
  return <button type="button" className="theme-toggle" onClick={() => setChoice(dark ? 'light' : 'dark')}
    aria-label={label} title={label}>
    <Icon name={dark ? 'sun' : 'moon'} size={17} />
  </button>;
}

/** Settings: light, dark, or follow the device. */
export function ThemeChoices() {
  const { choice, setChoice } = useTheme();
  const { t } = useI18n();
  const options: { id: ThemeChoice; label: string; icon: 'sun' | 'moon' | 'monitor' }[] = [
    { id: 'light', label: t('theme.light'), icon: 'sun' },
    { id: 'dark', label: t('theme.dark'), icon: 'moon' },
    { id: 'system', label: t('theme.system'), icon: 'monitor' },
  ];
  return <div className="theme-choices" role="radiogroup" aria-label={t('settings.themeTitle')}>
    {options.map(option => <button key={option.id} type="button" role="radio" aria-checked={choice === option.id}
      className={`theme-choice ${choice === option.id ? 'theme-choice--active' : ''}`} onClick={() => setChoice(option.id)}>
      <Icon name={option.icon} size={18} /><span>{option.label}</span>
    </button>)}
  </div>;
}
