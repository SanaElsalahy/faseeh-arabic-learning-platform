import { useState, type FormEvent, type ReactNode } from 'react';
import { useAuth } from '../components/AuthContext';
import { Icon } from '../components/Icon';
import { LanguageToggle } from '../components/LanguageToggle';
import { errorMessage, useI18n, type MessageKey } from '../i18n';
import { ApiError, authApi } from '../services/api';

/**
 * First screen: learner sign-in / sign-up, developer sign-in, and (Stage 1 only) continuing
 * without an account.
 *
 * The forms call the real endpoints (Stage 2: Argon2id accounts, server-side sessions). Only a
 * session the server confirms signs anyone in; nothing here pretends a sign-in succeeded. The
 * "continue without an account" path appears only against an older server without accounts.
 * Passwords and the developer key are sent once over the request and never stored in the browser.
 */
type Tab = 'learner' | 'developer';
type Mode = 'signin' | 'signup';
type FieldErrors = Partial<Record<'username' | 'password' | 'confirm' | 'key' | 'name', MessageKey>>;

const USERNAME = /^[A-Za-z0-9_.-]{3,32}$/;

function validateUsername(value: string): MessageKey | undefined {
  if (!value.trim()) return 'auth.err.usernameRequired';
  if (!USERNAME.test(value.trim())) return 'auth.err.usernameFormat';
  return undefined;
}

/** Server answer → message. Developer failures are always generic (no hint which part was wrong). */
function signInError(err: unknown, tab: Tab, mode: Mode, t: (key: MessageKey) => string): string {
  if (err instanceof ApiError) {
    if (err.code === 'auth_not_available') return t(tab === 'developer' ? 'auth.unavailable.developer' : 'auth.unavailable.learner');
    if (err.status === 429) return t('auth.err.tooMany');
    if (tab === 'developer' && (err.status === 401 || err.status === 403 || err.status === 422)) return t('auth.err.developerGeneric');
    if (err.status === 401) return t('auth.err.invalid');
    if (err.status === 409 && mode === 'signup') return t('auth.err.usernameTaken');
  }
  return errorMessage(err);
}

function Field({ id, label, error, hint, children }: { id: string; label: string; error?: string; hint?: string; children: ReactNode }) {
  return <div className={`auth-field ${error ? 'auth-field--error' : ''}`}>
    <label htmlFor={id}>{label}</label>
    {children}
    {error ? <p className="auth-field__error" id={`${id}-error`} role="alert">{error}</p>
      : hint ? <p className="auth-field__hint" id={`${id}-hint`}>{hint}</p> : null}
  </div>;
}

function PasswordInput({ id, value, onChange, autoComplete, invalid, describedBy }: {
  id: string; value: string; onChange: (value: string) => void; autoComplete: string; invalid: boolean; describedBy?: string;
}) {
  const { t } = useI18n();
  const [visible, setVisible] = useState(false);
  return <div className="auth-password">
    <input id={id} type={visible ? 'text' : 'password'} value={value} onChange={e => onChange(e.target.value)} autoComplete={autoComplete}
      dir="ltr" spellCheck={false} aria-invalid={invalid} aria-describedby={describedBy} maxLength={128} />
    <button type="button" className="auth-password__toggle" onClick={() => setVisible(v => !v)} aria-pressed={visible}>
      {visible ? t('auth.hide') : t('auth.show')}
    </button>
  </div>;
}

function LearnerForm({ onNotice }: { onNotice: (message: string) => void }) {
  const { t } = useI18n();
  const { acceptSession } = useAuth();
  const [mode, setMode] = useState<Mode>('signin');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);

  function switchMode(next: Mode) { setMode(next); setErrors({}); setFormError(''); setPassword(''); setConfirm(''); }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: FieldErrors = { username: validateUsername(username) };
    if (!password) next.password = 'auth.err.passwordRequired';
    else if (mode === 'signup' && password.length < 8) next.password = 'auth.err.passwordShort';
    if (mode === 'signup' && password && confirm !== password) next.confirm = 'auth.err.passwordMismatch';
    setErrors(next); setFormError('');
    if (Object.values(next).some(Boolean)) return;
    setBusy(true);
    try {
      const session = mode === 'signup' ? await authApi.signup(username.trim(), password) : await authApi.login(username.trim(), password);
      acceptSession(session);
    } catch (err) {
      const text = signInError(err, 'learner', mode, t);
      if (err instanceof ApiError && err.code === 'auth_not_available') onNotice(text); else setFormError(text);
    } finally { setBusy(false); setPassword(''); setConfirm(''); }
  }

  return <form className="auth-form" onSubmit={submit} noValidate>
    <div className="auth-switch" role="group" aria-label={t('auth.modeLabel')}>
      <button type="button" className={mode === 'signin' ? 'auth-switch__item auth-switch__item--active' : 'auth-switch__item'} aria-pressed={mode === 'signin'} onClick={() => switchMode('signin')}>{t('auth.signIn')}</button>
      <button type="button" className={mode === 'signup' ? 'auth-switch__item auth-switch__item--active' : 'auth-switch__item'} aria-pressed={mode === 'signup'} onClick={() => switchMode('signup')}>{t('auth.createAccount')}</button>
    </div>
    <Field id="learner-username" label={t('auth.username')} error={errors.username && t(errors.username)} hint={mode === 'signup' ? t('auth.usernameHint') : undefined}>
      <input id="learner-username" value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" dir="ltr" spellCheck={false}
        maxLength={32} aria-invalid={Boolean(errors.username)} aria-describedby={errors.username ? 'learner-username-error' : mode === 'signup' ? 'learner-username-hint' : undefined} />
    </Field>
    <Field id="learner-password" label={t('auth.password')} error={errors.password && t(errors.password)} hint={mode === 'signup' ? t('auth.passwordHint') : undefined}>
      <PasswordInput id="learner-password" value={password} onChange={setPassword} autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
        invalid={Boolean(errors.password)} describedBy={errors.password ? 'learner-password-error' : undefined} />
    </Field>
    {mode === 'signup' && <Field id="learner-confirm" label={t('auth.confirmPassword')} error={errors.confirm && t(errors.confirm)}>
      <PasswordInput id="learner-confirm" value={confirm} onChange={setConfirm} autoComplete="new-password" invalid={Boolean(errors.confirm)} describedBy={errors.confirm ? 'learner-confirm-error' : undefined} />
    </Field>}
    {formError && <p className="form-error" role="alert">{formError}</p>}
    <button className="button button--primary auth-submit" type="submit" disabled={busy}>
      {busy ? <><span className="spinner spinner--inline" aria-hidden="true" />{mode === 'signup' ? t('auth.creating') : t('auth.signingIn')}</> : mode === 'signup' ? t('auth.createAccount') : t('auth.signIn')}
    </button>
  </form>;
}

function DeveloperForm({ onNotice }: { onNotice: (message: string) => void }) {
  const { t } = useI18n();
  const { acceptSession } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [key, setKey] = useState('');
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: FieldErrors = { username: username.trim() ? undefined : 'auth.err.usernameRequired' };
    if (!password) next.password = 'auth.err.passwordRequired';
    if (!key) next.key = 'auth.err.keyRequired';
    setErrors(next); setFormError('');
    if (Object.values(next).some(Boolean)) return;
    setBusy(true);
    try {
      acceptSession(await authApi.developerLogin(username.trim(), password, key));
    } catch (err) {
      const text = signInError(err, 'developer', 'signin', t);
      if (err instanceof ApiError && err.code === 'auth_not_available') onNotice(text); else setFormError(text);
    } finally { setBusy(false); setPassword(''); setKey(''); }
  }

  return <form className="auth-form" onSubmit={submit} noValidate>
    <p className="auth-form__intro"><Icon name="shield" size={16} /> {t('auth.developerIntro')}</p>
    <Field id="dev-username" label={t('auth.username')} error={errors.username && t(errors.username)}>
      <input id="dev-username" value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" dir="ltr" spellCheck={false}
        maxLength={32} aria-invalid={Boolean(errors.username)} aria-describedby={errors.username ? 'dev-username-error' : undefined} />
    </Field>
    <Field id="dev-password" label={t('auth.password')} error={errors.password && t(errors.password)}>
      <PasswordInput id="dev-password" value={password} onChange={setPassword} autoComplete="current-password" invalid={Boolean(errors.password)} describedBy={errors.password ? 'dev-password-error' : undefined} />
    </Field>
    <Field id="dev-key" label={t('auth.developerKey')} error={errors.key && t(errors.key)}>
      <input id="dev-key" type="password" value={key} onChange={e => setKey(e.target.value)} autoComplete="off" dir="ltr" spellCheck={false}
        maxLength={512} aria-invalid={Boolean(errors.key)} aria-describedby={errors.key ? 'dev-key-error' : undefined} />
    </Field>
    {formError && <p className="form-error" role="alert">{formError}</p>}
    <button className="button button--primary auth-submit" type="submit" disabled={busy}>
      {busy ? <><span className="spinner spinner--inline" aria-hidden="true" />{t('auth.signingIn')}</> : <><Icon name="lock" size={16} /> {t('auth.developerSignIn')}</>}
    </button>
  </form>;
}

function WithoutAccount() {
  const { t } = useI18n();
  const { continueWithoutAccount, lastLearnerName } = useAuth();
  const [name, setName] = useState(lastLearnerName);
  const [error, setError] = useState('');
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) { setError(t('auth.err.nameRequired')); return; }
    continueWithoutAccount(name);
  }
  return <section className="auth-prototype" aria-labelledby="prototype-title">
    <h2 id="prototype-title">{t('auth.prototype.title')}</h2>
    <p>{t('auth.prototype.body')}</p>
    <form className="auth-prototype__form" onSubmit={submit} noValidate>
      <label htmlFor="prototype-name" className="visually-hidden">{t('auth.prototype.nameLabel')}</label>
      <input id="prototype-name" value={name} onChange={e => { setName(e.target.value); setError(''); }} placeholder={t('auth.prototype.namePlaceholder')}
        dir="auto" maxLength={64} autoComplete="off" aria-invalid={Boolean(error)} aria-describedby={error ? 'prototype-error' : 'prototype-note'} />
      <button className="button button--outline" type="submit">{t('auth.prototype.continue')} <Icon name="arrow" size={16} /></button>
    </form>
    {error ? <p className="auth-field__error" id="prototype-error" role="alert">{error}</p>
      : <p className="auth-field__hint" id="prototype-note">{t('auth.prototype.warning')}</p>}
  </section>;
}

export function LoginPage() {
  const { t } = useI18n();
  const { status, authAvailable, refresh, sessionNotice } = useAuth();
  const [tab, setTab] = useState<Tab>('learner');
  const [notice, setNotice] = useState('');

  return <div className="auth-screen">
    <header className="auth-screen__top">
      <span className="brand brand--static"><img className="brand__logo" src="/faseeh-logo.png" alt="" width="44" height="43" /><span className="brand__word"><span className="brand__arabic" lang="ar" dir="rtl">فصيح</span><span className="brand__divider">|</span><span className="brand__english">Faseeh</span></span></span>
      <LanguageToggle />
    </header>
    <main className="auth-card" aria-labelledby="auth-title">
      <h1 id="auth-title">{t('auth.title')}</h1>
      <p className="auth-card__subtitle">{t('auth.subtitle')}</p>
      {status === 'checking' && <div className="state-card state-card--loading"><span className="spinner" aria-hidden="true" />{t('auth.checking')}</div>}
      {status === 'server_unreachable' && <div className="state-card state-card--error" role="alert"><div><strong>{t('error.title')}</strong><p>{t('error.network')}</p></div><button className="button button--quiet" onClick={() => void refresh()}>{t('common.tryAgain')}</button></div>}
      {(status === 'signed_out' || status === 'signed_in') && <>
        <div className="auth-tabs" role="tablist" aria-label={t('auth.tabsLabel')}>
          <button role="tab" id="tab-learner" aria-controls="panel-learner" aria-selected={tab === 'learner'} className={`auth-tab ${tab === 'learner' ? 'auth-tab--active' : ''}`} onClick={() => { setTab('learner'); setNotice(''); }}><Icon name="user" size={16} /> {t('auth.tab.learner')}</button>
          <button role="tab" id="tab-developer" aria-controls="panel-developer" aria-selected={tab === 'developer'} className={`auth-tab ${tab === 'developer' ? 'auth-tab--active' : ''}`} onClick={() => { setTab('developer'); setNotice(''); }}><Icon name="key" size={16} /> {t('auth.tab.developer')}</button>
        </div>
        {!authAvailable && <p className="auth-notice" role="note"><Icon name="clock" size={16} /> {tab === 'developer' ? t('auth.stage1.developer') : t('auth.stage1.learner')}</p>}
        {sessionNotice === 'expired' && !notice && <p className="auth-notice auth-notice--strong" role="status"><Icon name="clock" size={16} /> {t('auth.expired')}</p>}
        {notice && <p className="auth-notice auth-notice--strong" role="status">{notice}</p>}
        <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
          {tab === 'learner' ? <LearnerForm onNotice={setNotice} /> : <DeveloperForm onNotice={setNotice} />}
        </div>
        {!authAvailable && tab === 'learner' && <WithoutAccount />}
      </>}
    </main>
    <footer className="auth-screen__footer">{t('app.footer')}</footer>
  </div>;
}
