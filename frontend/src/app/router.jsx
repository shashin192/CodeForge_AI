import { Route, Routes } from 'react-router-dom';
import AppLayout from '../components/layout/AppLayout.jsx';
import AgentsPage from '../pages/AgentsPage.jsx';
import AnalysisPage from '../pages/AnalysisPage.jsx';
import DocumentationPage from '../pages/DocumentationPage.jsx';
import FindingsPage from '../pages/FindingsPage.jsx';
import HistoryPage from '../pages/HistoryPage.jsx';
import NotFoundPage from '../pages/NotFoundPage.jsx';
import OverviewPage from '../pages/OverviewPage.jsx';
import RepositoriesPage from '../pages/RepositoriesPage.jsx';
import RepositoryDetailsPage from '../pages/RepositoryDetailsPage.jsx';
import SettingsPage from '../pages/SettingsPage.jsx';

export default function AppRouter() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/repositories" element={<RepositoriesPage />} />
        <Route path="/repositories/:repositoryKey" element={<RepositoryDetailsPage />} />
        <Route path="/agents" element={<AgentsPage />} />
        <Route path="/analysis" element={<AnalysisPage />} />
        <Route path="/findings" element={<FindingsPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/documentation" element={<DocumentationPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
