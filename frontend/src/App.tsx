import { useCallback, useEffect, useState } from 'react';
import { AppShell } from './components/AppShell';
import { AuthProvider, useAuth, type CurrentUser } from './components/AuthContext';
import { LoadingState } from './components/FeedbackStates';
import { I18nProvider } from './i18n';
import { DashboardPage } from './pages/DashboardPage';
import { DevDashboardPage } from './pages/DevDashboardPage';
import { AgentPage, OnboardingPage, ProgressPage, SettingsPage } from './pages/InfoPages';
import { LearningPage } from './pages/LearningPage';
import { LoginPage } from './pages/LoginPage';
import { PlacementPage } from './pages/PlacementPage';
import { GrammarPage, VocabularyPage } from './pages/SupportPages';
import { api } from './services/api';
import type { PrimarySkill, Skill } from './types/api';

export type PageName = 'dashboard' | 'onboarding' | 'placement' | 'reading' | 'writing' | 'listening' | 'speaking'
  | 'vocabulary' | 'grammar' | 'progress' | 'agent' | 'settings' | 'developer';
const PRIMARY = new Set<PageName>(['reading', 'writing', 'listening', 'speaking']);

/**
 * Developer dashboard visibility:
 * - a developer session confirmed by the server (Stage 2), or
 * - the local Vite dev server (`npm run dev`) as a layout preview. A production build removes this
 *   branch entirely, and the preview only ever shows data the backend's protected /dev endpoints
 *   return, which in Stage 1 is none. It is not an access control and is not used as one.
 */
function canOpenDeveloperDashboard(user: CurrentUser): boolean {
  return user.isDeveloper || import.meta.env.DEV;
}

function FaseehApp({ user }: { user: CurrentUser }) {
  const learnerId = user.learnerId;
  const [page, setPage] = useState<PageName | null>(null);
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
  const practise = useCallback((skill: Skill | PrimarySkill) => setPage(skill as PageName), []);
  const showDeveloper = canOpenDeveloperDashboard(user);

  if (page === null) return <AppShell page="dashboard" user={user} apiOnline={apiOnline} showDeveloper={showDeveloper} onNavigate={setPage}><LoadingState /></AppShell>;
  return <AppShell page={page} user={user} apiOnline={apiOnline} showDeveloper={showDeveloper} onNavigate={setPage}>
    {page === 'onboarding' && <OnboardingPage learnerId={learnerId} onPlacement={() => setPage('placement')} onDone={goHome} />}
    {page === 'dashboard' && <DashboardPage learnerId={learnerId} name={user.name} refreshKey={refreshKey} onPractice={practise} onPlacement={() => setPage('placement')} onProgress={() => setPage('progress')} />}
    {page === 'placement' && <PlacementPage learnerId={learnerId} onFinished={goHome} />}
    {PRIMARY.has(page) && <LearningPage learnerId={learnerId} skill={page as PrimarySkill} onProgressUpdated={refreshProgress} />}
    {page === 'vocabulary' && <VocabularyPage learnerId={learnerId} onProgressUpdated={refreshProgress} />}
    {page === 'grammar' && <GrammarPage learnerId={learnerId} onProgressUpdated={refreshProgress} />}
    {page === 'progress' && <ProgressPage learnerId={learnerId} refreshKey={refreshKey} onPractice={practise} onPlacement={() => setPage('placement')} />}
    {page === 'agent' && <AgentPage learnerId={learnerId} onProgressUpdated={refreshProgress} />}
    {page === 'settings' && <SettingsPage />}
    {page === 'developer' && (showDeveloper ? <DevDashboardPage verified={user.isDeveloper} /> : <DashboardPage learnerId={learnerId} name={user.name} refreshKey={refreshKey} onPractice={practise} onPlacement={() => setPage('placement')} onProgress={() => setPage('progress')} />)}
  </AppShell>;
}

function Root() {
  const { status, user } = useAuth();
  if (status !== 'signed_in' || !user) return <LoginPage />;
  // key: switching account remounts the app, so no state from one learner survives into another.
  return <FaseehApp key={`${user.kind}:${user.learnerId}`} user={user} />;
}

export default function App() {
  return <I18nProvider><AuthProvider><Root /></AuthProvider></I18nProvider>;
}
