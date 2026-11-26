import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Icon, type IconName } from '../components/Icon';
import { ApiError, api, devApi, type DevPage, type DevSection } from '../services/api';
import type { SystemStatus } from '../types/api';

/**
 * Developer monitoring dashboard (English only).
 *
 * Every section reads real database records from a protected backend endpoint, GET /dev/<section>,
 * which the server authorises on each request from the developer session (role, allow-list and
 * developer key). Learner data is read-only here. The only actions are account configuration in
 * "User accounts" (link an existing learner record, reset a password, end sessions); each one is
 * confirmed, runs on the server in a transaction and is written to the audit log.
 *
 * Never shown: passwords, password hashes, session tokens, keys or other secrets. The server never
 * selects them; columns whose name suggests one are also masked here as a second line of defence.
 */
interface SectionConfig {
  id: DevSection;
  title: string;
  icon: IconName;
  description: string;
  columns: string[];
  filters: { name: string; label: string; options: string[] }[];
}

const SKILLS = ['reading', 'writing', 'listening', 'speaking', 'vocabulary', 'grammar'];
const LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2'];

const GROUPS: { label: string; sections: SectionConfig[] }[] = [
  { label: 'Learning data', sections: [
    { id: 'learners', title: 'Learners', icon: 'user', description: 'Learner records: level, demo flag, linked account, attempts and last activity. Select a record for its full overview.', columns: ['learner_id', 'username', 'current_level', 'level_source', 'is_demo', 'attempts', 'created_at', 'last_active'], filters: [{ name: 'level', label: 'Level', options: LEVELS }, { name: 'is_demo', label: 'Demo records', options: ['true', 'false'] }, { name: 'linked', label: 'Linked to account', options: ['true', 'false'] }] },
    { id: 'users', title: 'User accounts', icon: 'lock', description: 'Accounts linked to learners. Password hashes are never sent to this page. Select an account for account actions.', columns: ['user_id', 'username', 'display_name', 'role', 'learner_id', 'disabled', 'active_sessions', 'created_at', 'last_active'], filters: [{ name: 'role', label: 'Role', options: ['learner', 'developer'] }, { name: 'disabled', label: 'Disabled', options: ['true', 'false'] }] },
    { id: 'progress', title: 'Progress', icon: 'chart', description: 'Mastery, approved attempts and accuracy per learner and skill.', columns: ['learner_id', 'skill', 'mastery', 'attempts', 'approved_attempts', 'correct_attempts', 'accuracy', 'last_attempt_at'], filters: [{ name: 'skill', label: 'Skill', options: SKILLS }] },
    { id: 'mastery', title: 'Skill mastery', icon: 'spark', description: 'BKT mastery per skill, vocabulary and grammar topic.', columns: ['learner_id', 'kind', 'item', 'mastery', 'status', 'updated_at'], filters: [{ name: 'kind', label: 'Kind', options: ['skill', 'vocabulary', 'grammar'] }, { name: 'skill', label: 'Skill', options: SKILLS }] },
    { id: 'activities', title: 'Lessons and activities', icon: 'book', description: 'Approved and draft content records served to learners.', columns: ['activity_id', 'skill', 'task', 'level', 'source', 'review_status'], filters: [{ name: 'skill', label: 'Skill', options: SKILLS }, { name: 'level', label: 'Level', options: LEVELS }] },
    { id: 'attempts', title: 'Assessment attempts', icon: 'check', description: 'Each submitted answer (first 200 characters) with its score and Critic decision.', columns: ['created_at', 'learner_id', 'skill', 'activity_id', 'level', 'correct', 'score', 'critic_decision', 'state_updated'], filters: [{ name: 'skill', label: 'Skill', options: SKILLS }, { name: 'critic_decision', label: 'Critic', options: ['approved', 'rejected', 'requires_review'] }, { name: 'level', label: 'Level', options: LEVELS }] },
    { id: 'placements', title: 'Placement results', icon: 'flag', description: 'Completed and in-progress placement tests with per-skill levels.', columns: ['created_at', 'learner_id', 'overall_level', 'skill_levels', 'status'], filters: [{ name: 'level', label: 'Overall level', options: LEVELS }] },
    { id: 'recommendations', title: 'Recommendations', icon: 'compass', description: 'Latest recommendation snapshot from the Progress agent, per learner.', columns: ['created_at', 'learner_id', 'skill', 'priority', 'reason'], filters: [{ name: 'priority', label: 'Priority', options: ['review', 'weakness', 'practice', 'stretch'] }, { name: 'skill', label: 'Skill', options: SKILLS }] },
    { id: 'sessions', title: 'Learning sessions', icon: 'clock', description: 'Learning sessions per learner: start, last activity and request count.', columns: ['learner_id', 'learning_session', 'started_at', 'last_active_at', 'request_count'], filters: [] },
  ] },
  { label: 'AI agents', sections: [
    { id: 'runs', title: 'Graph executions', icon: 'spark', description: 'One row per Supervisor graph run. Select a run to see its full trace.', columns: ['created_at', 'flow', 'learner_id', 'routed_to', 'status', 'duration_ms', 'critic_decision', 'revisions', 'error'], filters: [{ name: 'flow', label: 'Flow', options: ['select', 'submit', 'request'] }, { name: 'status', label: 'Status', options: ['ok', 'error'] }, { name: 'routed_to', label: 'Routed to', options: SKILLS }] },
    { id: 'agents', title: 'Agent activity', icon: 'chat', description: 'Agent activations with duration and status. Select a row to see its run.', columns: ['created_at', 'agent', 'node', 'flow', 'learner_id', 'status', 'duration_ms', 'error'], filters: [{ name: 'agent', label: 'Agent', options: [...SKILLS, 'critic', 'progress', 'speech', 'supervisor'] }, { name: 'status', label: 'Status', options: ['ok', 'error'] }] },
    { id: 'routing', title: 'Supervisor routing', icon: 'compass', description: 'How the Supervisor understood each request and which agent it chose.', columns: ['created_at', 'learner_id', 'flow', 'intent_skill', 'intent_level', 'method', 'reason', 'routed_to'], filters: [{ name: 'method', label: 'Method', options: ['rules', 'llm'] }, { name: 'routed_to', label: 'Routed to', options: SKILLS }] },
    { id: 'critic', title: 'Critic decisions', icon: 'shield', description: 'Critic decisions, failed checks and revisions per assessment.', columns: ['created_at', 'learner_id', 'activity_id', 'decision', 'revisions', 'failed_checks', 'reviewed_by'], filters: [{ name: 'decision', label: 'Decision', options: ['approved', 'rejected', 'requires_review'] }] },
  ] },
  { label: 'System', sections: [
    { id: 'logs', title: 'Application logs', icon: 'words', description: 'Backend log records (warning and above), API refusals and errors.', columns: ['created_at', 'level', 'event_type', 'logger', 'route', 'status', 'message'], filters: [{ name: 'level', label: 'Level', options: ['WARNING', 'ERROR', 'CRITICAL'] }, { name: 'event_type', label: 'Type', options: ['backend', 'api', 'agent', 'security'] }] },
    { id: 'errors', title: 'Errors', icon: 'flag', description: 'API errors, backend exceptions and agent failures.', columns: ['created_at', 'kind', 'route', 'status', 'message', 'error'], filters: [{ name: 'kind', label: 'Kind', options: ['api', 'backend', 'agent'] }] },
    { id: 'audit', title: 'Audit log', icon: 'shield', description: 'Developer sign-ins, role changes, password resets and record links.', columns: ['created_at', 'actor', 'action', 'target_type', 'target_id', 'detail'], filters: [{ name: 'action', label: 'Action', options: ['developer_login', 'developer_login_failed', 'password_reset', 'link_learner', 'sessions_revoked', 'role_change'] }] },
  ] },
];
const ALL_SECTIONS = GROUPS.flatMap(group => group.sections);
const SENSITIVE = /pass(word)?|hash|token|secret|key|cookie|^session_id$/i;
const RUN_SECTIONS = new Set<DevSection>(['runs', 'agents', 'routing', 'critic']);

function cell(column: string, value: unknown): string {
  if (SENSITIVE.test(column)) return '••••••••';
  if (value === null || value === undefined) return '—';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

type Load = { state: 'idle' | 'loading' } | { state: 'ready'; page: DevPage } | { state: 'unavailable'; reason: 'not_built' | 'forbidden' | 'error'; message: string };

function masked(record: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(record).map(([k, v]) => [k, SENSITIVE.test(k) ? '••••••••' : v]));
}

/** Full trace of one graph run (agent_events in order). */
function RunTrace({ runId }: { runId: string }) {
  const [events, setEvents] = useState<Record<string, unknown>[] | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { devApi.runEvents(runId).then(r => setEvents(r.events)).catch(() => setError('The run trace could not be loaded.')); }, [runId]);
  if (error) return <p className="form-error">{error}</p>;
  if (!events) return <div className="state-card state-card--loading"><span className="spinner" aria-hidden="true" />Loading trace…</div>;
  return <div className="dev-table-wrap"><table className="dev-table"><thead><tr>{['event_type', 'node', 'agent', 'routed_to', 'status', 'duration_ms', 'critic_decision', 'error'].map(c => <th key={c} scope="col">{c}</th>)}</tr></thead>
    <tbody>{events.map((e, i) => <tr key={i}>{['event_type', 'node', 'agent', 'routed_to', 'status', 'duration_ms', 'critic_decision', 'error'].map(c => <td key={c}>{cell(c, e[c])}</td>)}</tr>)}</tbody></table></div>;
}

/** Read-only overview of one learner record. */
function LearnerOverview({ learnerId }: { learnerId: string }) {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { devApi.learnerOverview(learnerId).then(setData).catch(() => setError('The learner overview could not be loaded.')); }, [learnerId]);
  if (error) return <p className="form-error">{error}</p>;
  if (!data) return <div className="state-card state-card--loading"><span className="spinner" aria-hidden="true" />Loading learner…</div>;
  return <pre className="dev-panel__json">{JSON.stringify(data, null, 2)}</pre>;
}

/** Audited account actions for one user. Learner progress is never changed here. */
function AccountActions({ user, onDone }: { user: Record<string, unknown>; onDone: () => void }) {
  const userId = Number(user.user_id);
  const [learnerId, setLearnerId] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true); setMessage(null);
    try { await action(); setMessage({ ok: true, text: success }); onDone(); }
    catch (err) { setMessage({ ok: false, text: err instanceof ApiError ? err.message : 'The action failed.' }); }
    finally { setBusy(false); setPassword(''); }
  }

  return <div className="dev-actions">
    <p className="dev-section__description">Account actions for <strong>{String(user.username)}</strong>. Each action asks for confirmation and is written to the audit log.</p>
    <form className="dev-filters" onSubmit={e => { e.preventDefault(); const target = learnerId.trim(); if (!target) return;
      if (window.confirm(`Link learner record "${target}" to ${String(user.username)}? Its progress is kept as it is and nothing is merged. The account's current record (${String(user.learner_id)}) stays in the database, unlinked.`))
        void run(() => devApi.linkLearner(userId, target), `Linked ${target}. The person must sign in again.`); }}>
      <label>Link existing learner record<input value={learnerId} onChange={e => setLearnerId(e.target.value)} placeholder="learner_id, e.g. Arwa" /></label>
      <button className="button button--outline button--small" type="submit" disabled={busy || !learnerId.trim()}>Link record</button>
    </form>
    <form className="dev-filters" onSubmit={e => { e.preventDefault(); if (password.length < 8) { setMessage({ ok: false, text: 'Use at least 8 characters.' }); return; }
      if (window.confirm(`Set a new password for ${String(user.username)}? All of their sessions end.`))
        void run(() => devApi.resetPassword(userId, password), 'Password reset. Give the new password to the person through a private channel.'); }}>
      <label>New password<input type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="new-password" minLength={8} maxLength={128} /></label>
      <button className="button button--outline button--small" type="submit" disabled={busy}>Reset password</button>
    </form>
    <button className="button button--quiet button--small" disabled={busy} onClick={() => { if (window.confirm(`End every session of ${String(user.username)}?`)) void run(() => devApi.revokeSessions(userId), 'Sessions ended.'); }}>End all sessions</button>
    {message && <p className={message.ok ? 'inline-note' : 'form-error'} role="status">{message.text}</p>}
  </div>;
}

function SectionPanel({ config }: { config: SectionConfig }) {
  const [query, setQuery] = useState('');
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [load, setLoad] = useState<Load>({ state: 'idle' });
  const [selected, setSelected] = useState<Record<string, unknown> | null>(null);
  const [params, setParams] = useState<Record<string, string>>({});
  const [loadingMore, setLoadingMore] = useState(false);

  const fetchPage = useCallback(async (next: Record<string, string>) => {
    setLoad({ state: 'loading' }); setSelected(null); setParams(next);
    try { setLoad({ state: 'ready', page: await devApi.section(config.id, next) }); }
    catch (err) {
      if (err instanceof ApiError && (err.status === 501 || err.status === 404))
        setLoad({ state: 'unavailable', reason: 'not_built', message: `GET /dev/${config.id} is not available on this server.` });
      else if (err instanceof ApiError && (err.status === 401 || err.status === 403))
        setLoad({ state: 'unavailable', reason: 'forbidden', message: 'A verified developer session is required. Your session may have ended: sign in again through Developer sign-in.' });
      else setLoad({ state: 'unavailable', reason: 'error', message: err instanceof ApiError && err.code === 'network' ? 'The backend could not be reached.' : 'The request failed.' });
    }
  }, [config.id]);

  useEffect(() => { setQuery(''); setFilters({}); void fetchPage({}); }, [fetchPage]);

  function apply(event: FormEvent) {
    event.preventDefault();
    void fetchPage({ q: query.trim(), ...filters });
  }

  async function loadMore() {
    if (load.state !== 'ready' || !load.page.next_cursor) return;
    setLoadingMore(true);
    try {
      const next = await devApi.section(config.id, { ...params, cursor: load.page.next_cursor });
      setLoad({ state: 'ready', page: { ...next, items: [...load.page.items, ...next.items] } });
    } catch { /* keep what is shown */ } finally { setLoadingMore(false); }
  }

  // Search and filters run on the server, so the table shows exactly what it returned.
  const visible = load.state === 'ready' ? load.page.items : [];

  return <section className="surface-card dev-section" aria-labelledby={`dev-${config.id}`}>
    <div className="card-heading"><div><p className="eyebrow">GET /dev/{config.id}</p><h2 id={`dev-${config.id}`}>{config.title}</h2></div><span className="card-heading__icon"><Icon name={config.icon} size={18} /></span></div>
    <p className="dev-section__description">{config.description}</p>
    <form className="dev-filters" onSubmit={apply}>
      <label className="dev-filters__search"><span className="visually-hidden">Search</span><Icon name="search" size={15} /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search records…" /></label>
      {config.filters.map(f => <label key={f.name}>{f.label}<select value={filters[f.name] ?? ''} onChange={e => setFilters({ ...filters, [f.name]: e.target.value })}><option value="">All</option>{f.options.map(o => <option key={o} value={o}>{o}</option>)}</select></label>)}
      <button className="button button--outline button--small" type="submit" disabled={load.state === 'loading'}>Apply</button>
    </form>
    {load.state === 'loading' && <div className="state-card state-card--loading"><span className="spinner" aria-hidden="true" />Loading…</div>}
    {load.state === 'unavailable' && <div className={`dev-placeholder dev-placeholder--${load.reason}`} role="status">
      <Icon name={load.reason === 'forbidden' ? 'lock' : 'database'} size={20} />
      <div><strong>{load.reason === 'not_built' ? 'Not available' : load.reason === 'forbidden' ? 'Developer access required' : 'Unavailable'}</strong><p>{load.message}</p></div>
    </div>}
    {load.state === 'ready' && (visible.length === 0 ? <p className="inline-note">{load.page.total === 0 && !params.q && Object.keys(params).length === 0 ? 'No records yet.' : 'No records match.'}</p> : <div className="dev-table-wrap"><table className="dev-table">
      <thead><tr>{config.columns.map(c => <th key={c} scope="col">{c}</th>)}</tr></thead>
      <tbody>{visible.map((row, i) => <tr key={i} onClick={() => setSelected(row)} className={selected === row ? 'dev-table__row--selected' : ''} tabIndex={0} onKeyDown={e => { if (e.key === 'Enter') setSelected(row); }}>
        {config.columns.map(c => <td key={c}>{cell(c, row[c])}</td>)}</tr>)}</tbody>
    </table></div>)}
    {load.state === 'ready' && <div className="dev-section__count">{visible.length} of {load.page.total} records
      {load.page.next_cursor && <button className="button button--quiet button--small" onClick={() => void loadMore()} disabled={loadingMore}>{loadingMore ? 'Loading…' : 'Load more'}</button>}</div>}
    {selected && <div className="dev-record"><div className="dev-record__head"><strong>Record</strong><button className="text-link" onClick={() => setSelected(null)}>Close</button></div>
      <pre className="dev-panel__json">{JSON.stringify(masked(selected), null, 2)}</pre>
      {RUN_SECTIONS.has(config.id) && typeof selected.run_id === 'string' && <><strong>Run trace</strong><RunTrace runId={selected.run_id} /></>}
      {config.id === 'learners' && typeof selected.learner_id === 'string' && <><strong>Learner overview (read-only)</strong><LearnerOverview learnerId={selected.learner_id} /></>}
      {config.id === 'users' && selected.user_id !== undefined && <AccountActions user={selected} onDone={() => void fetchPage(params)} />}
    </div>}
  </section>;
}

function SystemStatusPanel() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { api.systemStatus().then(setStatus).catch(() => setError('The backend could not be reached.')); }, []);
  return <section className="surface-card dev-section">
    <div className="card-heading"><div><p className="eyebrow">GET /system/status</p><h2>Configuration and services</h2></div><span className="card-heading__icon"><Icon name="gear" size={18} /></span></div>
    <p className="dev-section__description">Live data from the existing status endpoint. API keys appear only as configured or missing.</p>
    {error && <p className="form-error">{error}</p>}
    {!status && !error && <div className="state-card state-card--loading"><span className="spinner" aria-hidden="true" />Loading…</div>}
    {status && <div className="dev-status__grid">{(['config', 'agents', 'database', 'speech', 'nlp', 'content'] as const).map(key => key in status
      ? <details key={key} open={key === 'config' || key === 'database'}><summary>{key}</summary><pre className="dev-panel__json">{JSON.stringify((status as unknown as Record<string, unknown>)[key], null, 2)}</pre></details> : null)}</div>}
  </section>;
}

export function DevDashboardPage() {
  const [active, setActive] = useState<DevSection | 'status'>('learners');
  const config = ALL_SECTIONS.find(s => s.id === active);
  return <div className="dev-dashboard" dir="ltr" lang="en">
    <div className="page-heading"><div><p className="eyebrow">DEVELOPER</p><h1>Monitoring dashboard</h1><p className="page-heading__description">Read-only view of learner data, AI agent activity and system health.</p></div></div>
    <div className="dev-layout">
      <nav className="dev-nav" aria-label="Dashboard sections">
        {GROUPS.map(group => <div key={group.label}><p className="sidebar__section-label">{group.label.toUpperCase()}</p>
          {group.sections.map(s => <button key={s.id} className={`dev-nav__item ${active === s.id ? 'dev-nav__item--active' : ''}`} aria-current={active === s.id ? 'true' : undefined} onClick={() => setActive(s.id)}><Icon name={s.icon} size={15} /> {s.title}</button>)}
          {group.label === 'System' && <button className={`dev-nav__item ${active === 'status' ? 'dev-nav__item--active' : ''}`} aria-current={active === 'status' ? 'true' : undefined} onClick={() => setActive('status')}><Icon name="gear" size={15} /> Configuration</button>}
        </div>)}
      </nav>
      <div className="dev-content">{active === 'status' ? <SystemStatusPanel /> : config && <SectionPanel key={config.id} config={config} />}</div>
    </div>
  </div>;
}
