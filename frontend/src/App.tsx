import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { BacklinksPage } from "./pages/BacklinksPage";
import { DataSourcesPage } from "./pages/DataSourcesPage";
import { GuidePage } from "./pages/GuidePage";
import { OverviewPage } from "./pages/OverviewPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ProjectProvider } from "./stores/ProjectContext";

export function App() {
  return (
    <ProjectProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/data-sources" element={<DataSourcesPage />} />
            <Route path="/backlinks" element={<BacklinksPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/guide" element={<GuidePage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ProjectProvider>
  );
}

export default App;
