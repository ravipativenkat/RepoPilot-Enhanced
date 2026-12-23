import { Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import { ToastProvider } from './components/ui';
import ActivityPage from './pages/Activity';
import BranchesPage from './pages/Branches';
import Dashboard from './pages/Dashboard';
import ProjectDetail from './pages/ProjectDetail';
import ProjectHealth from './pages/ProjectHealth';
import Projects from './pages/Projects';
import ReportsPage from './pages/Reports';
import NotFoundPage from './pages/NotFound';
import SecurityCenter from './pages/SecurityCenter';
import SettingsPage from './pages/Settings';
import TasksPage from './pages/Tasks';
import TeamPage from './pages/Team';

export default function App() {
  return (
    <ToastProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/projects" element={<Projects />} />
          <Route path="/projects/:projectId" element={<ProjectDetail />} />
          <Route path="/security" element={<SecurityCenter />} />
          <Route path="/health" element={<ProjectHealth />} />
          <Route path="/activity" element={<ActivityPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/branches" element={<BranchesPage />} />
          <Route path="/team" element={<TeamPage />} />
          <Route path="/tasks" element={<TasksPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </ToastProvider>
  );
}
