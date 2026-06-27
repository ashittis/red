import { useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/layout/AppShell";
import TokenGate from "./auth/TokenGate";
import { getToken } from "./api/client";
import BriefsPage from "./pages/BriefsPage";
import LeaderRosterPage from "./pages/LeaderRosterPage";
import LeaderDetailPage from "./pages/LeaderDetailPage";
import DraftsPage from "./pages/DraftsPage";
import NewsWorkflowPage from "./pages/NewsWorkflowPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import LiveFeedPage from "./pages/LiveFeedPage";
import PipelineRunsPage from "./pages/PipelineRunsPage";
import SocialPulsePage from "./pages/SocialPulsePage";
import DashboardPage from "./pages/DashboardPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  const [authed, setAuthed] = useState<boolean>(!!getToken());

  useEffect(() => {
    const onUnauth = () => setAuthed(false);
    window.addEventListener("red-unauthorized", onUnauth);
    return () => window.removeEventListener("red-unauthorized", onUnauth);
  }, []);

  if (!authed) return <TokenGate onAuthed={() => setAuthed(true)} />;

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/briefs" element={<BriefsPage />} />
        <Route path="/leaders" element={<LeaderRosterPage />} />
        <Route path="/leaders/:id" element={<LeaderDetailPage />} />
        <Route path="/drafts" element={<DraftsPage />} />
        <Route path="/news" element={<NewsWorkflowPage />} />
        <Route path="/live" element={<LiveFeedPage />} />
        <Route path="/runs" element={<PipelineRunsPage />} />
        <Route path="/social" element={<SocialPulsePage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </AppShell>
  );
}
