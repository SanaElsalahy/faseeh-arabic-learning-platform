import { useCallback, useEffect, useState } from 'react';
import { AppShell } from './components/AppShell';
import { AuthProvider, useAuth, type CurrentUser } from './components/AuthContext';
import { LoadingState } from './components/FeedbackStates';
import { I18nProvider } from './i18n';
import { ThemeProvider } from './components/Theme';
import { DashboardPage } from './pages/DashboardPage';
import { DevDashboardPage } from './pages/DevDashboardPage';
import { AgentPage, OnboardingPage, ProgressPage, SettingsPage } from './pages/InfoPages';
import { LearningPage, type SkillTab } from './pages/LearningPage';
import { LoginPage } from './pages/LoginPage';
import { PlacementPage } from './pages/PlacementPage';
import { api } from './services/api';
import type { PrimarySkill, Skill } from './types/api';

export type PageName = 'dashboard' | 'onboarding' | 'placement' | 'reading' | 'writing' | 'listening' | 'speaking'
  | 'vocabulary' | 'grammar' | 'progress' | 'agent' | 'settings' | 'developer';
const PRIMARY = new Set<PageName>(['reading', 'writing', 'listening', 'speaking']);

/**
 * The developer dashboard is shown only for a developer session confirmed by the server. This is
 * navigation only: every /dev request is authorised again by the backend from its own session.
 */
function canOpenDeveloperDashboard(user: CurrentUser): boolean {
  return user.isDeveloper;
}

function FaseehApp({ user }: { user: CurrentUser }) {
  const learnerId = user.learnerId;
  const [page, setPage] = useState<PageName | null>(null);
  const [tab, setTab] = useState<SkillTab>('practice');
  const [refreshKey, setRefreshKey] = useState(0);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  // New learners (no level chosen, no practice yet) start with onboarding; everyone else at Home.
  useEffect(() => {
    let active = true;
    api.progress(learnerId)
      .then(p => { if (active) setPage(p.level_source === 'estimated' && p.activities_completed === 0 && p.recent_history.length === 0 ? 'onboarding' : 'dashboard'); })
      .catch(() => { if (active) setPage('dashboard'); });
    return () => { active = false; };
  }, [learnerId]);
  useEffect(() => { void api.health().then(() => setApiOnline(true)).catch(() => setApiOnline(false)); }, [refreshKey]);

  const refreshProgress = useCallback(() => setRefreshKey(value => value + 1), []);
  const goHome = useCallback(() => { refreshProgress(); setPage('dashboard'); }, [refreshProgress]);
  // Vocabulary and grammar open as tabs of Reading and Writing.
  const practise = useCallback((skill: Skill | PrimarySkill) => {
    if (skill === 'vocabulary') { setTab('vocabulary'); setPage('reading'); }
    else if (skill === 'grammar') { setTab('grammar'); setPage('writing'); }
    else { setTab('practice'); setPage(skill as PageName); }
  }, []);
  const navigate = useCallback((next: PageName) => {
    if (next === 'vocabulary' || next === 'grammar') { practise(next); return; }
    setTab('practice'); setPage(next);
  }, [practise]);
  const showDeveloper = canOpenDeveloperDashboard(user);

  if (page === null) return <AppShell page="dashboard" user={user} apiOnline={apiOnline} showDeveloper={showDeveloper} onNavigate={navigate}><LoadingState /></AppShell>;
  return <AppShell page={page} user={user} apiOnline={apiOnline} showDeveloper={showDeveloper} onNavigate={navigate}>
    {page === 'onboarding' && <OnboardingPage learnerId={learnerId} onPlacement={() => setPage('placement')} onDone={goHome} />}
    {page === 'dashboard' && <DashboardPage learnerId={learnerId} name={user.name} refreshKey={refreshKey} onPractice={practise} onPlacement={() => setPage('placement')} onProgress={() => setPage('progress')} />}
    {page === 'placement' && <PlacementPage learnerId={learnerId} onFinished={goHome} />}
    {PRIMARY.has(page) && <LearningPage key={`${page}:${tab}`} learnerId={learnerId} skill={page as PrimarySkill} initialTab={tab} onProgressUpdated={refreshProgress} />}
    {page === 'progress' && <ProgressPage learnerId={learnerId} refreshKey={refreshKey} onPractice={practise} onPlacement={() => setPage('placement')} />}
    {page === 'agent' && <AgentPage learnerId={learnerId} onProgressUpdated={refreshProgress} />}
    {page === 'settings' && <SettingsPage />}
    {page === 'developer' && (showDeveloper ? <DevDashboardPage /> : <DashboardPage learnerId={learnerId} name={user.name} refreshKey={refreshKey} onPractice={practise} onPlacement={() => setPage('placement')} onProgress={() => setPage('progress')} />)}
  </AppShell>;
}

function Root() {
  const { status, user } = useAuth();
  if (status !== 'signed_in' || !user) return <LoginPage />;
  // key: switching account remounts the app, so no state from one learner survives into another.
  return <FaseehApp key={`${user.kind}:${user.learnerId}`} user={user} />;
}

export default function App() {
  return <ThemeProvider><I18nProvider><AuthProvider><Root /></AuthProvider></I18nProvider></ThemeProvider>;
}
