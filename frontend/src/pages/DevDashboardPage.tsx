import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Icon, type IconName } from '../components/Icon';
import { ApiError, api, devApi, type DevPage, type DevSection } from '../services/api';
import type { SystemStatus } from '../types/api';

/**
 * Developer monitoring dashboard (English only, read-only).
 *
 * Every data section reads from a protected backend endpoint, GET /dev/<section>. Stage 1 has no
 * developer authorization, so the backend serves no data there (501 `dev_api_not_available`) and
 * each section shows a "not connected" placeholder. Nothing on this page is invented.
 *
 * Never shown, even when Stage 2 data arrives: passwords, password hashes, session tokens, keys or
 * other secrets. Columns whose name suggests one are masked here as a second line of defence; the
 * server must never select them in the first place.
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
    { id: 'learners', title: 'Learners', icon: 'user', description: 'Learner profiles: level, level source, demo flag, created and last active.', columns: ['learner_id', 'current_level', 'level_source', 'is_demo', 'created_at', 'updated_at'], filters: [{ name: 'level', label: 'Level', options: LEVELS }, { name: 'is_demo', label: 'Demo records', options: ['true', 'false'] }] },
    { id: 'users', title: 'User accounts', icon: 'lock', description: 'Accounts linked to learners. Password hashes are never sent to this page.', columns: ['username', 'role', 'learner_id', 'created_at', 'last_active_at', 'password_hash'], filters: [{ name: 'role', label: 'Role', options: ['learner', 'developer'] }] },
    { id: 'progress', title: 'Progress', icon: 'chart', description: 'Approved attempts and accuracy per learner and skill.', columns: ['learner_id', 'skill', 'approved_attempts', 'correct_attempts', 'accuracy', 'last_attempt_at'], filters: [{ name: 'skill', label: 'Skill', options: SKILLS }] },
    { id: 'mastery', title: 'Skill mastery', icon: 'spark', description: 'BKT mastery per skill, vocabulary and grammar topic.', columns: ['learner_id', 'kind', 'item', 'mastery', 'updated_at'], filters: [{ name: 'kind', label: 'Kind', options: ['skill', 'vocabulary', 'grammar'] }, { name: 'skill', label: 'Skill', options: SKILLS }] },
    { id: 'activities', title: 'Lessons and activities', icon: 'book', description: 'Approved and draft content records served to learners.', columns: ['activity_id', 'skill', 'task', 'level', 'source', 'review_status'], filters: [{ name: 'skill', label: 'Skill', options: SKILLS }, { name: 'level', label: 'Level', options: LEVELS }] },
    { id: 'attempts', title: 'Assessment attempts', icon: 'check', description: 'Each submitted answer with its score and Critic decision.', columns: ['created_at', 'learner_id', 'skill', 'activity_id', 'correct', 'score', 'critic_decision', 'state_updated'], filters: [{ name: 'skill', label: 'Skill', options: SKILLS }, { name: 'critic_decision', label: 'Critic', options: ['approved', 'rejected', 'requires_review'] }] },
    { id: 'placements', title: 'Placement results', icon: 'flag', description: 'Completed and partial placement tests with per-skill levels.', columns: ['created_at', 'learner_id', 'overall_level', 'skill_levels', 'status'], filters: [{ name: 'level', label: 'Overall level', options: LEVELS }] },
    { id: 'recommendations', title: 'Recommendations', icon: 'compass', description: 'Latest recommendation snapshots from the Progress agent.', columns: ['created_at', 'learner_id', 'skill', 'priority', 'reason'], filters: [{ name: 'priority', label: 'Priority', options: ['review', 'weakness', 'practice', 'stretch'] }] },
  ] },
  { label: 'AI agents', sections: [
    { id: 'agents', title: 'Agent activity', icon: 'chat', description: 'Agent activations with inputs, outputs, duration and status.', columns: ['created_at', 'agent', 'flow', 'learner_id', 'status', 'duration_ms', 'error'], filters: [{ name: 'agent', label: 'Agent', options: [...SKILLS, 'critic', 'progress', 'placement'] }, { name: 'status', label: 'Status', options: ['ok', 'error'] }] },
    { id: 'routing', title: 'Supervisor routing', icon: 'compass', description: 'How the Supervisor parsed each request and which agent it chose.', columns: ['created_at', 'learner_id', 'intent_skill', 'intent_level', 'method', 'confidence', 'routed_to'], filters: [{ name: 'method', label: 'Method', options: ['rules', 'llm'] }] },
    { id: 'critic', title: 'Critic decisions', icon: 'shield', description: 'Critic checks, revisions and final decisions per assessment.', columns: ['created_at', 'activity_id', 'decision', 'revisions', 'failed_checks', 'reviewed_by'], filters: [{ name: 'decision', label: 'Decision', options: ['approved', 'rejected', 'requires_review'] }] },
  ] },
  { label: 'System', sections: [
    { id: 'logs', title: 'Application logs', icon: 'words', description: 'Backend log records (warning and above).', columns: ['created_at', 'level', 'logger', 'message'], filters: [{ name: 'level', label: 'Level', options: ['WARNING', 'ERROR', 'CRITICAL'] }] },
    { id: 'errors', title: 'Errors', icon: 'flag', description: 'API errors, backend exceptions and agent failures.', columns: ['created_at', 'kind', 'route', 'status', 'message'], filters: [{ name: 'kind', label: 'Kind', options: ['api', 'backend', 'agent'] }] },
  ] },
];
const ALL_SECTIONS = GROUPS.flatMap(group => group.sections);
const SENSITIVE = /pass(word)?|hash|token|secret|key|cookie|session_id/i;

function cell(column: string, value: unknown): string {
  if (SENSITIVE.test(column)) return '••••••••';
  if (value === null || value === undefined) return '—';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

type Load = { state: 'idle' | 'loading' } | { state: 'ready'; page: DevPage } | { state: 'unavailable'; reason: 'not_built' | 'forbidden' | 'error'; message: string };

function SectionPanel({ config }: { config: SectionConfig }) {
  const [query, setQuery] = useState('');
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [load, setLoad] = useState<Load>({ state: 'idle' });
  const [selected, setSelected] = useState<Record<string, unknown> | null>(null);

  const fetchPage = useCallback(async (params: Record<string, string>) => {
    setLoad({ state: 'loading' }); setSelected(null);
    try { setLoad({ state: 'ready', page: await devApi.section(config.id, params) }); }
    catch (err) {
      if (err instanceof ApiError && (err.code === 'dev_api_not_available' || err.status === 501 || err.status === 404))
        setLoad({ state: 'unavailable', reason: 'not_built', message: `GET /dev/${config.id} is not available yet. It is part of Stage 2 (protected developer API).` });
      else if (err instanceof ApiError && (err.status === 401 || err.status === 403))
        setLoad({ state: 'unavailable', reason: 'forbidden', message: 'A verified developer session is required. Sign in through Developer login.' });
      else setLoad({ state: 'unavailable', reason: 'error', message: err instanceof ApiError && err.code === 'network' ? 'The backend could not be reached.' : 'The request failed.' });
    }
  }, [config.id]);

  useEffect(() => { setQuery(''); setFilters({}); void fetchPage({}); }, [fetchPage]);

  function apply(event: FormEvent) {
    event.preventDefault();
    void fetchPage({ q: query.trim(), ...filters });
  }

  const rows = load.state === 'ready' ? load.page.items : [];
  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return rows;
    return rows.filter(row => config.columns.some(column => !SENSITIVE.test(column) && cell(column, row[column]).toLowerCase().includes(needle)));
  }, [rows, query, config.columns]);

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
      <div><strong>{load.reason === 'not_built' ? 'Not connected yet' : load.reason === 'forbidden' ? 'Developer access required' : 'Unavailable'}</strong><p>{load.message}</p>
        <p className="dev-placeholder__columns">Planned columns: {config.columns.map(c => SENSITIVE.test(c) ? `${c} (always masked)` : c).join(' · ')}</p></div>
    </div>}
    {load.state === 'ready' && (visible.length === 0 ? <p className="inline-note">No records match.</p> : <div className="dev-table-wrap"><table className="dev-table">
      <thead><tr>{config.columns.map(c => <th key={c} scope="col">{c}</th>)}</tr></thead>
      <tbody>{visible.map((row, i) => <tr key={i} onClick={() => setSelected(row)} className={selected === row ? 'dev-table__row--selected' : ''} tabIndex={0} onKeyDown={e => { if (e.key === 'Enter') setSelected(row); }}>
        {config.columns.map(c => <td key={c}>{cell(c, row[c])}</td>)}</tr>)}</tbody>
    </table></div>)}
    {load.state === 'ready' && <p className="dev-section__count">{visible.length} of {load.page.total} records</p>}
    {selected && <div className="dev-record"><div className="dev-record__head"><strong>Record</strong><button className="text-link" onClick={() => setSelected(null)}>Close</button></div>
      <pre className="dev-panel__json">{JSON.stringify(Object.fromEntries(Object.entries(selected).map(([k, v]) => [k, SENSITIVE.test(k) ? '••••••••' : v])), null, 2)}</pre></div>}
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

export function DevDashboardPage({ verified }: { verified: boolean }) {
  const [active, setActive] = useState<DevSection | 'status'>('learners');
  const config = ALL_SECTIONS.find(s => s.id === active);
  return <div className="dev-dashboard" dir="ltr" lang="en">
    <div className="page-heading"><div><p className="eyebrow">DEVELOPER</p><h1>Monitoring dashboard</h1><p className="page-heading__description">Read-only view of learner data, AI agent activity and system health.</p></div></div>
    {!verified && <div className="dev-banner" role="note"><Icon name="shield" size={18} /><div>
      <strong>Preview: local development build only</strong>
      <p>Developer sign-in is not enforced yet, so this page receives no learner data. Each section connects to its protected <code>/dev</code> endpoint in Stage 2. Production builds do not include this preview.</p>
    </div></div>}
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
