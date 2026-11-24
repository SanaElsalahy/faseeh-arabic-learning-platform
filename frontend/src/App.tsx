import { useCallback, useEffect, useState } from 'react';
import { AppShell } from './components/AppShell';
import { DevModeProvider, useDevMode } from './components/DevMode';
import { DashboardPage } from './pages/DashboardPage';
import { AgentPage, DeveloperPage, OnboardingPage, ProfilePage, ProgressPage, RecommendationsPage, SettingsPage } from './pages/InfoPages';
import { LearningPage } from './pages/LearningPage';
import { PlacementPage } from './pages/PlacementPage';
import { GrammarPage, VocabularyPage } from './pages/SupportPages';
import { api } from './services/api';
import type { PrimarySkill, Skill } from './types/api';

export type PageName = 'dashboard' | 'onboarding' | 'placement' | 'reading' | 'writing' | 'listening' | 'speaking'
  | 'vocabulary' | 'grammar' | 'progress' | 'recommendations' | 'agent' | 'profile' | 'settings' | 'developer';
const configuredDemoId = import.meta.env.VITE_DEMO_LEARNER_ID || 'demo_student';
const PRIMARY = new Set<PageName>(['reading', 'writing', 'listening', 'speaking']);

function initialLearnerId() {
  try { return window.localStorage.getItem('faseeh.learnerId') || configuredDemoId; }
  catch { return configuredDemoId; }
}

function initialPage(): PageName {
  try { return window.localStorage.getItem('faseeh.onboarded') ? 'dashboard' : 'onboarding'; }
  catch { return 'dashboard'; }
}

function FaseehApp() {
  const { devMode } = useDevMode();
  const [page, setPage] = useState<PageName>(initialPage);
  const [learnerId, setLearnerId] = useState(initialLearnerId);
  const [refreshKey, setRefreshKey] = useState(0);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  useEffect(() => { void api.health().then(() => setApiOnline(true)).catch(() => setApiOnline(false)); }, [refreshKey]);
  const changeLearner = useCallback((id: string) => {
    setLearnerId(id);
    try { window.localStorage.setItem('faseeh.learnerId', id); } catch { /* storage can be unavailable */ }
  }, []);
  const refreshProgress = useCallback(() => setRefreshKey(value => value + 1), []);
  const finishOnboarding = useCallback(() => {
    try { window.localStorage.setItem('faseeh.onboarded', '1'); } catch { /* ignore */ }
    refreshProgress();
    setPage('dashboard');
  }, [refreshProgress]);
  const practise = useCallback((skill: Skill | PrimarySkill) => setPage(skill as PageName), []);

  return <AppShell page={page} learnerId={learnerId} apiOnline={apiOnline} onNavigate={setPage} onLearnerChange={changeLearner}>
    {page === 'onboarding' && <OnboardingPage learnerId={learnerId} onLearnerChange={changeLearner} onPlacement={() => { try { window.localStorage.setItem('faseeh.onboarded', '1'); } catch { /* ignore */ } setPage('placement'); }} onDone={finishOnboarding} />}
    {page === 'dashboard' && <DashboardPage learnerId={learnerId} refreshKey={refreshKey} onPractice={practise} onPlacement={() => setPage('placement')} />}
    {page === 'placement' && <PlacementPage learnerId={learnerId} onFinished={finishOnboarding} />}
    {PRIMARY.has(page) && <LearningPage learnerId={learnerId} skill={page as PrimarySkill} onProgressUpdated={refreshProgress} onChangeSkill={skill => setPage(skill)} />}
    {page === 'vocabulary' && <VocabularyPage learnerId={learnerId} onProgressUpdated={refreshProgress} />}
    {page === 'grammar' && <GrammarPage learnerId={learnerId} onProgressUpdated={refreshProgress} />}
    {page === 'progress' && <ProgressPage learnerId={learnerId} refreshKey={refreshKey} />}
    {page === 'recommendations' && <RecommendationsPage learnerId={learnerId} refreshKey={refreshKey} onPractice={practise} />}
    {page === 'agent' && <AgentPage learnerId={learnerId} onProgressUpdated={refreshProgress} />}
    {page === 'developer' && (devMode
      ? <DeveloperPage learnerId={learnerId} onProgressUpdated={refreshProgress} />
      : <DashboardPage learnerId={learnerId} refreshKey={refreshKey} onPractice={practise} onPlacement={() => setPage('placement')} />)}
    {page === 'profile' && <ProfilePage learnerId={learnerId} refreshKey={refreshKey} />}
    {page === 'settings' && <SettingsPage learnerId={learnerId} onLearnerChange={changeLearner} />}
  </AppShell>;
}

export default function App() {
  return <DevModeProvider><FaseehApp /></DevModeProvider>;
}
