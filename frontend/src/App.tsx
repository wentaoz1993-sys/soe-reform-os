import { Navigate, Route, Routes } from "react-router-dom";
import Shell from "./Shell";
import TodayPage from "./pages/TodayPage";
import CasesPage from "./pages/CasesPage";
import CasePage from "./pages/CasePage";
import TrainingPage from "./pages/TrainingPage";
import DraftPage from "./pages/DraftPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Navigate to="/today" replace />} />
        <Route path="today" element={<TodayPage />} />
        <Route path="cases" element={<CasesPage />} />
        <Route path="cases/:id" element={<CasePage />} />
        <Route path="training" element={<TrainingPage />} />
        <Route path="drafts/:id" element={<DraftPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/today" replace />} />
      </Route>
    </Routes>
  );
}
