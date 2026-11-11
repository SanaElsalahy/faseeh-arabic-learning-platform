import { useState, type FormEvent, type ReactNode } from 'react';
import { Icon, type IconName } from './Icon';
import type { PageName } from '../App';

const navItems: { id: PageName; label: string; icon: IconName }[] = [
  { id: 'dashboard', label: 'Overview', icon: 'grid' },
  { id: 'learn', label: 'My learning', icon: 'book' },
  { id: 'progress', label: 'Progress', icon: 'chart' },
  { id: 'profile', label: 'My profile', icon: 'user' },
];
const pageTitles: Record<PageName, string> = {
  dashboard: 'Your learning space', learn: 'A little practice, every day', progress: 'Your progress', profile: 'Your learner profile',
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
          <span className="brand__mark" lang="ar" dir="rtl">ف</span><span className="brand__word"><span className="brand__arabic" lang="ar" dir="rtl">فصيح</span><span className="brand__divider">|</span><span className="brand__english">Faseeh</span></span>
        </button>
        <div className="sidebar__section-label">YOUR SPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          {navItems.map(item => <button key={item.id} aria-label={item.label} title={item.label} className={`side-nav__item ${page === item.id ? 'side-nav__item--active' : ''}`} onClick={() => navigate(item.id)}>
            <Icon name={item.icon} size={19} /><span>{item.label}</span>{page === item.id && <span className="side-nav__active-dot" />}
          </button>)}
        </nav>
        <div className="sidebar__bottom">
          <div className="sidebar-note"><span className="sidebar-note__leaf"><Icon name="leaf" size={18} /></span><p>Small steps add up.<br /><strong>Keep your rhythm.</strong></p></div>
          <div className="sidebar__footer"><span className={`api-status__dot ${apiOnline === false ? 'api-status__dot--offline' : ''}`} />{apiOnline === true ? 'Learning server connected' : apiOnline === false ? 'Server unavailable' : 'Connecting…'}</div>
        </div>
      </aside>
      {mobileNavOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} />}

      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu" aria-label="Open navigation" onClick={() => setMobileNavOpen(true)}><Icon name="menu" /></button>
          <div className="topbar__breadcrumb"><span>Faseeh · فصيح</span><span className="breadcrumb-divider">/</span><strong>{pageTitles[page]}</strong></div>
          <div className="topbar__right">
            {editingId ? <form className="learner-edit" onSubmit={saveLearner}><input aria-label="Learner ID" autoFocus value={draftId} onChange={e => setDraftId(e.target.value)} /><button type="submit">Use ID</button></form> : <button className="learner-chip" onClick={() => { setDraftId(learnerId); setEditingId(true); }} title="Change demo learner"><span className="avatar">{learnerId.slice(0, 1).toUpperCase()}</span><span className="learner-chip__text"><small>LEARNER</small><strong>{learnerId}</strong></span><span className="chevron">⌄</span></button>}
          </div>
        </header>
        <div className="page-content">{children}</div>
        <footer className="app-footer"><span>Faseeh · Learn Arabic with intention</span><span>Modern Standard Arabic · English guidance</span></footer>
      </main>
    </div>
  );
}
