import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { PageName } from '../App';
import { useI18n, type MessageKey } from '../i18n';
import { useAuth, type CurrentUser } from './AuthContext';
import { Icon, type IconName } from './Icon';
import { LanguageToggle } from './LanguageToggle';
import { ThemeToggle, useTheme } from './Theme';

interface NavItem { id: PageName; label: MessageKey; icon: IconName }
const navGroups: { label: MessageKey; items: NavItem[] }[] = [
  { label: 'nav.group.learn', items: [
    { id: 'dashboard', label: 'nav.home', icon: 'grid' },
    { id: 'reading', label: 'skill.reading', icon: 'book' }, { id: 'writing', label: 'skill.writing', icon: 'pen' },
    { id: 'listening', label: 'skill.listening', icon: 'ear' }, { id: 'speaking', label: 'skill.speaking', icon: 'mic' }] },
  { label: 'nav.group.you', items: [
    { id: 'progress', label: 'nav.progress', icon: 'chart' }, { id: 'agent', label: 'nav.guide', icon: 'chat' },
    { id: 'settings', label: 'nav.settings', icon: 'gear' }] },
];
const developerGroup = { label: 'nav.group.developer' as MessageKey, items: [{ id: 'developer' as PageName, label: 'nav.devDashboard' as MessageKey, icon: 'database' as IconName }] };

const pageTitles: Record<PageName, MessageKey> = {
  dashboard: 'nav.home', onboarding: 'onboarding.eyebrow', placement: 'placement.title', reading: 'skill.reading', writing: 'skill.writing',
  listening: 'skill.listening', speaking: 'skill.speaking', vocabulary: 'skill.vocabulary', grammar: 'skill.grammar',
  progress: 'nav.progress', agent: 'nav.guide', settings: 'nav.settings', developer: 'nav.devDashboard',
};

interface Props {
  page: PageName;
  user: CurrentUser;
  apiOnline: boolean | null;
  showDeveloper: boolean;
  onNavigate: (page: PageName) => void;
  children: ReactNode;
}

export function AppShell({ page, user, apiOnline, showDeveloper, onNavigate, children }: Props) {
  const { t } = useI18n();
  const { signOut } = useAuth();
  const { dark } = useTheme();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Each page starts at the top of the content area.
  useEffect(() => { scrollRef.current?.scrollTo({ top: 0 }); }, [page]);

  function navigate(nextPage: PageName) {
    onNavigate(nextPage);
    setMobileNavOpen(false);
  }

  const groups = showDeveloper ? [...navGroups, developerGroup] : navGroups;
  const roleLabel = user.kind === 'prototype' ? t('account.prototype') : user.isDeveloper ? t('account.developer') : t('account.learner');

  return (
    <div className="app-frame">
      <aside className={`sidebar ${mobileNavOpen ? 'sidebar--open' : ''}`} aria-label={t('nav.label')}>
        <button className="brand" onClick={() => navigate('dashboard')} aria-label={t('nav.homeAria')}>
          <img className="brand__logo" src={dark ? '/faseeh-logo-dark.png' : '/faseeh-logo.png'} alt="" width="44" height="43" /><span className="brand__word"><span className="brand__arabic" lang="ar" dir="rtl">فصيح</span><span className="brand__divider">|</span><span className="brand__english">Faseeh</span></span>
        </button>
        <div className="sidebar__nav">
          {groups.map(group => <div key={group.label}>
            <div className="sidebar__section-label">{t(group.label)}</div>
            <nav className="side-nav" aria-label={t(group.label)}>
              {group.items.map(item => <button key={item.id} className={`side-nav__item ${page === item.id ? 'side-nav__item--active' : ''}`} onClick={() => navigate(item.id)} aria-current={page === item.id ? 'page' : undefined} title={t(item.label)}>
                <Icon name={item.icon} size={18} /><span>{t(item.label)}{item.id === 'developer' && !user.isDeveloper ? ` · ${t('nav.preview')}` : ''}</span>{page === item.id && <span className="side-nav__active-dot" />}
              </button>)}
            </nav>
          </div>)}
        </div>
        <div className="sidebar__bottom">
          <div className="sidebar__footer"><span className={`api-status__dot ${apiOnline === false ? 'api-status__dot--offline' : ''}`} />{apiOnline === null ? t('server.checking') : apiOnline ? t('server.online') : t('server.offline')}</div>
        </div>
      </aside>
      {mobileNavOpen && <button className="sidebar-backdrop" aria-label={t('nav.close')} onClick={() => setMobileNavOpen(false)} />}
      {/* The content area is its own scroll container, with its scrollbar on the left in both languages. */}
      <div className="main-area" ref={scrollRef}>
        <div className="main-area__inner">
          <header className="topbar">
            <button className="mobile-menu" aria-label={t('nav.open')} onClick={() => setMobileNavOpen(true)}><Icon name="menu" /></button>
            <div className="topbar__breadcrumb"><span>{t('app.name')}</span><span className="breadcrumb-divider">/</span><strong>{t(pageTitles[page])}</strong></div>
            <div className="topbar__right">
              <ThemeToggle />
              <LanguageToggle compact />
              <div className="learner-chip" title={roleLabel}>
                <span className="avatar" aria-hidden="true">{user.name.slice(0, 1).toUpperCase()}</span>
                <span className="learner-chip__text"><small>{roleLabel}</small><strong dir="auto">{user.name}</strong></span>
              </div>
              <button className="button button--quiet button--small topbar__signout" onClick={() => void signOut()} title={t('account.signOut')}>
                <Icon name="logout" size={16} /><span>{t('account.signOut')}</span>
              </button>
            </div>
          </header>
          <main className="page-content" id="main-content">{children}</main>
          <footer className="app-footer"><span>{t('app.footer')}</span></footer>
        </div>
      </div>
    </div>
  );
}
