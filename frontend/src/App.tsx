import { useCallback, useEffect, useState } from 'react';
import { AppShell } from './components/AppShell';
import { DashboardPage } from './pages/DashboardPage';
import { LearningPage } from './pages/LearningPage';
import { ProfilePage } from './pages/ProfilePage';
import { ProgressPage } from './pages/ProgressPage';
import { api } from './services/api';

export type PageName = 'dashboard' | 'learn' | 'progress' | 'profile';
const configuredDemoId = import.meta.env.VITE_DEMO_LEARNER_ID || 'demo_student';

function initialLearnerId() {
  try { return window.localStorage.getItem('faseeh.learnerId') || window.localStorage.getItem('bayan.learnerId') || configuredDemoId; }
  catch { return configuredDemoId; }
}

export default function App() {
  const [page, setPage] = useState<PageName>('dashboard');
  const [learnerId, setLearnerId] = useState(initialLearnerId);
  const [refreshKey, setRefreshKey] = useState(0);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  useEffect(() => { void api.health().then(() => setApiOnline(true)).catch(() => setApiOnline(false)); }, []);
  const changeLearner = useCallback((id: string) => {
    setLearnerId(id);
    try { window.localStorage.setItem('faseeh.learnerId', id); } catch { /* storage can be unavailable */ }
  }, []);
  const refreshProgress = useCallback(() => setRefreshKey(value => value + 1), []);

  return <AppShell page={page} learnerId={learnerId} apiOnline={apiOnline} onNavigate={setPage} onLearnerChange={changeLearner}>
    {page === 'dashboard' && <DashboardPage learnerId={learnerId} refreshKey={refreshKey} onPractice={() => setPage('learn')} />}
    {page === 'learn' && <LearningPage learnerId={learnerId} onProgressUpdated={refreshProgress} />}
    {page === 'progress' && <ProgressPage learnerId={learnerId} refreshKey={refreshKey} />}
    {page === 'profile' && <ProfilePage learnerId={learnerId} />}
  </AppShell>;
}
