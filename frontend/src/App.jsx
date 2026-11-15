import React, { useEffect } from 'react';
import { HashRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { useProjectStore } from './store/useProjectStore';

import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import LandingPage from './pages/LandingPage';
import ProfilePage from './pages/ProfilePage';
import DashboardPage from './pages/DashboardPage';
import CreateProjectPage from './pages/CreateProjectPage';
import ProjectOverviewPage from './pages/ProjectOverviewPage';
import DatasetIntelligencePage from './pages/DatasetIntelligencePage';
import EdaPage from './pages/EdaPage';
import FeatureEngineeringPage from './pages/FeatureEngineeringPage';
import TrainingPage from './pages/TrainingPage';
import ExplainabilityPage from './pages/ExplainabilityPage';
import TimelinePage from './pages/TimelinePage';
import KnowledgeCardPage from './pages/KnowledgeCardPage';
import AiAssistantPage from './pages/AiAssistantPage';
import ModelRegistryPage from './pages/ModelRegistryPage';
import MonitoringPage from './pages/MonitoringPage';
import SettingsPage from './pages/SettingsPage';

// Guard component to protect pages requiring active login sessions
function PrivateRoute({ children }) {
  const currentUser = useProjectStore((state) => state.currentUser);
  return currentUser ? children : <Navigate to="/login" replace />;
}

export default function App() {
  const { authReady, initializeAuth, currentUser } = useProjectStore();
  useEffect(() => {
    initializeAuth();
  }, [initializeAuth]);

  if (!authReady) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-brand-dark-bg text-zinc-300 font-mono text-sm">
        <div className="flex items-center gap-3">
          <span className="w-2.5 h-2.5 rounded-full bg-primary animate-ping"></span>
          <span>Initializing ADS Platform runtime...</span>
        </div>
      </div>
    );
  }

  return (
    <Router>
      <Routes>
        {/* Public Landing & Authentication Routes */}
        <Route path="/landing" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />

        {/* Root Route: If authenticated go to Dashboard inside Layout; otherwise LandingPage */}
        <Route
          path="/"
          element={
            currentUser ? (
              <Layout>
                <DashboardPage />
              </Layout>
            ) : (
              <LandingPage />
            )
          }
        />

        {/* Protected Application Workspace Routes */}
        <Route
          path="/*"
          element={
            <PrivateRoute>
              <Layout>
                <Routes>
                  <Route path="/create-project" element={<CreateProjectPage />} />
                  <Route path="/overview" element={<ProjectOverviewPage />} />
                  <Route path="/dataset" element={<DatasetIntelligencePage />} />
                  <Route path="/eda" element={<EdaPage />} />
                  <Route path="/features" element={<FeatureEngineeringPage />} />
                  <Route path="/training" element={<TrainingPage />} />
                  <Route path="/explainability" element={<ExplainabilityPage />} />
                  <Route path="/timeline" element={<TimelinePage />} />
                  <Route path="/knowledge-card" element={<KnowledgeCardPage />} />
                  <Route path="/assistant" element={<AiAssistantPage />} />
                  <Route path="/registry" element={<ModelRegistryPage />} />
                  <Route path="/monitoring" element={<MonitoringPage />} />
                  <Route path="/profile" element={<ProfilePage />} />
                  <Route path="/settings" element={<SettingsPage />} />
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Routes>
              </Layout>
            </PrivateRoute>
          }
        />
      </Routes>
    </Router>
  );
}
