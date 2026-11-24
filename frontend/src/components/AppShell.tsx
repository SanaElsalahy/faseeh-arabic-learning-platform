import { useState, type FormEvent, type ReactNode } from 'react';
import { useDevMode } from './DevMode';
import { Icon, type IconName } from './Icon';
import type { PageName } from '../App';

const navGroups: { label: string; items: { id: PageName; label: string; icon: IconName }[] }[] = [
  { label: 'YOUR SPACE', items: [{ id: 'dashboard', label: 'Overview', icon: 'grid' }, { id: 'placement', label: 'Placement test', icon: 'flag' }] },
  { label: 'FOUR SKILLS', items: [
    { id: 'reading', label: 'Reading', icon: 'book' }, { id: 'writing', label: 'Writing', icon: 'pen' },
    { id: 'listening', label: 'Listening', icon: 'ear' }, { id: 'speaking', label: 'Speaking', icon: 'mic' }] },
  { label: 'SUPPORT', items: [{ id: 'vocabulary', label: 'Vocabulary', icon: 'words' }, { id: 'grammar', label: 'Grammar', icon: 'rules' }] },
  { label: 'GUIDANCE', items: [
    { id: 'progress', label: 'Progress', icon: 'chart' }, { id: 'recommendations', label: 'Next steps', icon: 'compass' },
    { id: 'agent', label: 'Learning guide', icon: 'chat' }, { id: 'profile', label: 'My profile', icon: 'user' }, { id: 'settings', label: 'Settings', icon: 'gear' }] },
];
// Shown only in developer mode (Settings → Developer mode, or ?dev=1).
const developerGroup: typeof navGroups[number] = { label: 'DEVELOPER', items: [{ id: 'developer', label: 'Developer console', icon: 'gear' }] };
const pageTitles: Record<PageName, string> = {
  dashboard: 'Your learning space', onboarding: 'Welcome', placement: 'Placement test', reading: 'Reading', writing: 'Writing',
  listening: 'Listening', speaking: 'Speaking', vocabulary: 'Vocabulary', grammar: 'Grammar', progress: 'Your progress',
  recommendations: 'Next steps', agent: 'Learning guide', profile: 'Your learner profile', settings: 'Settings',
  developer: 'Developer console',
};

interface Props {
  page: PageName;
  learnerId: string;
  apiOnline: boolean | null;
  onNavigate: (page: PageName) => void;
  onLearnerChange: (id: string) => void;
  children: ReactNode;
}

export function AppShell({ page, learnerId, apiOnline, onNavigate, onLearnerChange, children }: Props) {
  const { devMode } = useDevMode();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [draftId, setDraftId] = useState(learnerId);
  const [editingId, setEditingId] = useState(false);

  function saveLearner(event: FormEvent) {
    event.preventDefault();
    const trimmed = draftId.trim();
    if (trimmed) onLearnerChange(trimmed);
    setEditingId(false);
  }

  function navigate(nextPage: PageName) {
    onNavigate(nextPage);
    setMobileNavOpen(false);
  }

  return (
    <div className="app-frame">
      <aside className={`sidebar ${mobileNavOpen ? 'sidebar--open' : ''}`}>
        <button className="brand" onClick={() => navigate('dashboard')} aria-label="Faseeh home">
          <img className="brand__logo" src="/faseeh-logo.png" alt="" width="44" height="43" /><span className="brand__word"><span className="brand__arabic" lang="ar" dir="rtl">فصيح</span><span className="brand__divider">|</span><span className="brand__english">Faseeh</span></span>
        </button>
        {(devMode ? [...navGroups, developerGroup] : navGroups).map(group => <div key={group.label}>
          <div className="sidebar__section-label">{group.label}</div>
          <nav className="side-nav" aria-label={group.label}>
            {group.items.map(item => <button key={item.id} className={`side-nav__item ${page === item.id ? 'side-nav__item--active' : ''}`} onClick={() => navigate(item.id)} aria-current={page === item.id ? 'page' : undefined}><Icon name={item.icon} size={18} /><span>{item.label}</span>{page === item.id && <span className="side-nav__active-dot" />}</button>)}
          </nav>
        </div>)}
        <div className="sidebar__bottom">
          <div className="sidebar-note"><span className="sidebar-note__leaf"><Icon name="leaf" size={16} /></span><p><strong>Modern Standard Arabic</strong>English guidance · reviewed content · feedback you can trust</p></div>
          <div className="sidebar__footer"><span className={`api-status__dot ${apiOnline === false ? 'api-status__dot--offline' : ''}`} />{apiOnline === null ? 'Checking server…' : apiOnline ? 'Server connected' : 'Server offline'}</div>
        </div>
      </aside>
      {mobileNavOpen && <button className="sidebar-backdrop" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} />}
      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu" aria-label="Open navigation" onClick={() => setMobileNavOpen(true)}><Icon name="menu" /></button>
          <div className="topbar__breadcrumb"><span>Faseeh · فصيح</span><span className="breadcrumb-divider">/</span><strong>{pageTitles[page]}</strong></div>
          <div className="topbar__right">
            {editingId ? <form className="learner-edit" onSubmit={saveLearner}><input aria-label="Learner ID" autoFocus value={draftId} onChange={e => setDraftId(e.target.value)} /><button type="submit">Use ID</button></form> : <button className="learner-chip" onClick={() => { setDraftId(learnerId); setEditingId(true); }} title="Change learner"><span className="avatar">{learnerId.slice(0, 1).toUpperCase()}</span><span className="learner-chip__text"><small>LEARNER</small><strong>{learnerId}</strong></span><span className="chevron">⌄</span></button>}
          </div>
        </header>
        <div className="page-content">{children}</div>
        <footer className="app-footer"><span>Faseeh · Learn Arabic with intention</span><span>Modern Standard Arabic · English guidance</span></footer>
      </main>
    </div>
  );
}
