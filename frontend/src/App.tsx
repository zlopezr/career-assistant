import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Route, Routes } from "react-router-dom";
import { api, type Settings, type User } from "./api";
import Layout from "./components/Layout";
import AuthScreen from "./pages/AuthScreen";
import Dashboard from "./pages/Dashboard";
import ProfilePage from "./pages/ProfilePage";
import SettingsPage from "./pages/SettingsPage";
import NewApplication from "./pages/NewApplication";
import ApplicationsPage from "./pages/ApplicationsPage";
import ApplicationDetail from "./pages/ApplicationDetail";
import ResumePage from "./pages/ResumePage";
import CoachPage from "./pages/CoachPage";
import InterviewPage from "./pages/InterviewPage";
import PracticePage from "./pages/PracticePage";
import JobSearchPage from "./pages/JobSearchPage";

type Session = {
  user: User;
  setLanguage: (lang: "en" | "es") => Promise<void>;
  setSettings: (s: Settings) => void;
  signOut: () => Promise<void>;
};
const SessionContext = createContext<Session | null>(null);
export const useSession = () => useContext(SessionContext)!;

export default function App() {
  const { t, i18n } = useTranslation();
  const [state, setState] = useState<{ loading: boolean; setupNeeded: boolean; user: User | null }>({
    loading: true,
    setupNeeded: false,
    user: null,
  });

  const applyUser = useCallback(
    (user: User | null) => {
      if (user) {
        i18n.changeLanguage(user.settings.ui_language);
        document.documentElement.lang = user.settings.ui_language;
      }
      setState({ loading: false, setupNeeded: false, user });
    },
    [i18n],
  );

  useEffect(() => {
    api
      .get<{ setup_needed: boolean; user: User | null }>("/api/status")
      .then((s) => (s.user ? applyUser(s.user) : setState({ loading: false, setupNeeded: s.setup_needed, user: null })))
      .catch(() => setState({ loading: false, setupNeeded: false, user: null }));
  }, [applyUser]);

  if (state.loading) return <div className="p-10 text-slate-500">{t("app.loading")}</div>;
  if (!state.user) return <AuthScreen setupNeeded={state.setupNeeded} onSignedIn={applyUser} />;

  const user = state.user;
  const session: Session = {
    user,
    setSettings: (s) => applyUser({ ...user, settings: s }),
    setLanguage: async (lang) => {
      const s = await api.put<Settings>("/api/settings", { ui_language: lang });
      applyUser({ ...user, settings: s });
    },
    signOut: async () => {
      await api.post("/api/auth/logout").catch(() => undefined);
      setState({ loading: false, setupNeeded: false, user: null });
    },
  };

  return (
    <SessionContext.Provider value={session}>
      <Layout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/jobs" element={<JobSearchPage />} />
          <Route path="/new" element={<NewApplication />} />
          <Route path="/applications" element={<ApplicationsPage />} />
          <Route path="/applications/:id" element={<ApplicationDetail />} />
          <Route path="/resumes/:id" element={<ResumePage />} />
          <Route path="/coach" element={<CoachPage />} />
          <Route path="/applications/:id/interview" element={<InterviewPage />} />
          <Route path="/practice/:id" element={<PracticePage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </SessionContext.Provider>
  );
}
