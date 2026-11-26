import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { SESSION_ENDED_EVENT, authApi, type SessionInfo } from '../services/api';

/**
 * Who is using the app.
 *
 * Two ways in, and the difference is never hidden:
 * - `account`: a signed-in account confirmed by the server (`GET /auth/session`). Roles come only
 *   from the server; the browser never decides who is a developer. The session itself is an
 *   HttpOnly cookie that JavaScript cannot read, so nothing secret is kept here. When any API call
 *   answers that the session has ended (401 `session_expired` / `not_authenticated`), the app
 *   returns to sign-in with a message (`sessionNotice`).
 * - `prototype`: offered ONLY while the server reports `auth_available: false` (Stage 1). It is the
 *   platform's existing behaviour: progress is saved under a learner name, with no password. It is
 *   not a login and is labelled as such. The chosen name is kept for this browser tab
 *   (sessionStorage); the last name is remembered only to prefill the field.
 */
export type AccessKind = 'account' | 'prototype';
export interface CurrentUser { name: string; learnerId: string; kind: AccessKind; isDeveloper: boolean }

type Status = 'checking' | 'signed_out' | 'signed_in' | 'server_unreachable';

interface AuthValue {
  status: Status;
  authAvailable: boolean;
  user: CurrentUser | null;
  /** Re-reads the server session (after sign-in, or to retry when the server was unreachable). */
  refresh: () => Promise<void>;
  /** Applies a session returned by a sign-in call. */
  acceptSession: (session: SessionInfo) => void;
  /** Stage 1 only: continue under a learner name, without an account. */
  continueWithoutAccount: (name: string) => void;
  signOut: () => Promise<void>;
  lastLearnerName: string;
  /** Why the person is back on the sign-in screen (e.g. the session expired), or null. */
  sessionNotice: 'expired' | null;
}

const PROTOTYPE_KEY = 'faseeh.prototypeLearner';  // sessionStorage: this tab only
const LAST_NAME_KEY = 'faseeh.learnerId';         // localStorage: prefill only (same key as before)

function read(storage: () => Storage, key: string): string {
  try { return storage().getItem(key) ?? ''; } catch { return ''; }
}
function write(storage: () => Storage, key: string, value: string | null): void {
  try { if (value === null) storage().removeItem(key); else storage().setItem(key, value); } catch { /* ignore */ }
}
const session = () => window.sessionStorage;
const local = () => window.localStorage;

function fromSession(info: SessionInfo): CurrentUser | null {
  if (!info.authenticated || !info.user) return null;
  return { name: info.user.username, learnerId: info.user.learner_id, kind: 'account', isDeveloper: info.user.role === 'developer' };
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>('checking');
  const [authAvailable, setAuthAvailable] = useState(false);
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [sessionNotice, setSessionNotice] = useState<'expired' | null>(null);

  const acceptSession = useCallback((info: SessionInfo) => {
    setAuthAvailable(info.auth_available);
    const account = fromSession(info);
    if (account) { setUser(account); setStatus('signed_in'); setSessionNotice(null); return; }
    const prototypeName = info.auth_available ? '' : read(session, PROTOTYPE_KEY);
    if (!info.auth_available) {
      if (prototypeName) { setUser({ name: prototypeName, learnerId: prototypeName, kind: 'prototype', isDeveloper: false }); setStatus('signed_in'); return; }
    } else {
      write(session, PROTOTYPE_KEY, null); // accounts exist now: the prototype way in is closed
    }
    setUser(null);
    setStatus('signed_out');
  }, []);

  const refresh = useCallback(async () => {
    setStatus('checking');
    try { acceptSession(await authApi.session()); }
    catch { setStatus('server_unreachable'); }
  }, [acceptSession]);

  useEffect(() => { void refresh(); }, [refresh]);

  // The server ended the session (expired, revoked or signed out elsewhere): back to sign-in.
  useEffect(() => {
    const ended = () => {
      setUser(current => {
        if (current?.kind === 'account') { setSessionNotice('expired'); setStatus('signed_out'); return null; }
        return current;
      });
    };
    window.addEventListener(SESSION_ENDED_EVENT, ended);
    return () => window.removeEventListener(SESSION_ENDED_EVENT, ended);
  }, []);

  const continueWithoutAccount = useCallback((name: string) => {
    const trimmed = name.trim();
    if (!trimmed || authAvailable) return;
    write(session, PROTOTYPE_KEY, trimmed);
    write(local, LAST_NAME_KEY, trimmed);
    setUser({ name: trimmed, learnerId: trimmed, kind: 'prototype', isDeveloper: false });
    setStatus('signed_in');
  }, [authAvailable]);

  const signOut = useCallback(async () => {
    if (user?.kind === 'account') { try { await authApi.logout(); } catch { /* the server may be down; sign out locally anyway */ } }
    write(session, PROTOTYPE_KEY, null);
    setSessionNotice(null);
    setUser(null);
    setStatus('signed_out');
  }, [user]);

  const value = useMemo<AuthValue>(() => ({
    status, authAvailable, user, refresh, acceptSession, continueWithoutAccount, signOut, lastLearnerName: read(local, LAST_NAME_KEY),
    sessionNotice,
  }), [status, authAvailable, user, refresh, acceptSession, continueWithoutAccount, signOut, sessionNotice]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>');
  return value;
}
