import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';

/**
 * Learner view vs developer view.
 *
 * Learners see exercises, feedback and progress only. Developer mode adds the technical layer
 * (agent trace, timings, speech-recognition details, Critic checks, mastery updates) and the
 * developer pages. It is off by default and can be switched on from Settings, with `?dev=1` in
 * the URL, or for a whole deployment with VITE_DEVELOPER_TOOLS=true.
 */
const STORAGE_KEY = 'faseeh.devMode';

function initialDevMode(): boolean {
  if (import.meta.env.VITE_DEVELOPER_TOOLS === 'true') return true;
  try {
    const flag = new URLSearchParams(window.location.search).get('dev');
    if (flag === '1' || flag === 'true') { window.localStorage.setItem(STORAGE_KEY, '1'); return true; }
    if (flag === '0' || flag === 'false') { window.localStorage.removeItem(STORAGE_KEY); return false; }
    return window.localStorage.getItem(STORAGE_KEY) === '1';
  } catch { return false; }
}

interface DevModeValue { devMode: boolean; setDevMode: (on: boolean) => void }

const DevModeContext = createContext<DevModeValue>({ devMode: false, setDevMode: () => undefined });

export function DevModeProvider({ children }: { children: ReactNode }) {
  const [devMode, setState] = useState(initialDevMode);
  const setDevMode = useCallback((on: boolean) => {
    setState(on);
    try { if (on) window.localStorage.setItem(STORAGE_KEY, '1'); else window.localStorage.removeItem(STORAGE_KEY); }
    catch { /* storage can be unavailable */ }
  }, []);
  const value = useMemo(() => ({ devMode, setDevMode }), [devMode, setDevMode]);
  return <DevModeContext.Provider value={value}>{children}</DevModeContext.Provider>;
}

export function useDevMode(): DevModeValue {
  return useContext(DevModeContext);
}
