import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api, type Settings } from "../api";
import { useSession } from "../App";
import ErrorBox, { errorCode } from "../components/ErrorBox";

export default function SettingsPage() {
  const { t } = useTranslation();
  const { user, setSettings } = useSession();
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwError, setPwError] = useState<string | null>(null);

  async function update(patch: Partial<Settings>) {
    setError(null);
    try {
      const s = await api.put<Settings>("/api/settings", patch);
      setSettings(s);
      setSaved(true);
      setTimeout(() => setSaved(false), 1500);
    } catch (e) {
      setError(errorCode(e));
    }
  }

  async function changePassword(e: FormEvent) {
    e.preventDefault();
    setPwError(null);
    setPwMsg(null);
    try {
      await api.post("/api/auth/password", pw);
      setPw({ current_password: "", new_password: "" });
      setPwMsg(t("settings.passwordChanged"));
    } catch (err) {
      setPwError(errorCode(err));
    }
  }

  const s = user.settings;
  return (
    <div className="max-w-xl space-y-6">
      <h1 className="text-2xl font-bold text-slate-800">{t("settings.title")}</h1>
      <section className="card space-y-4">
        <div>
          <label className="label" htmlFor="ui">{t("settings.uiLanguage")}</label>
          <select id="ui" className="input" value={s.ui_language} onChange={(e) => update({ ui_language: e.target.value as Settings["ui_language"] })}>
            <option value="es">Español</option>
            <option value="en">English</option>
          </select>
        </div>
        <div>
          <label className="label" htmlFor="app">{t("settings.appLanguage")}</label>
          <select id="app" className="input" value={s.default_application_language} onChange={(e) => update({ default_application_language: e.target.value as Settings["default_application_language"] })}>
            <option value="both">{t("settings.both")}</option>
            <option value="en">English</option>
            <option value="es">Español</option>
          </select>
        </div>
        <div>
          <label className="label" htmlFor="lvl">{t("settings.englishLevel")}</label>
          <select id="lvl" className="input" value={s.english_level} onChange={(e) => update({ english_level: e.target.value as Settings["english_level"] })}>
            {["A2", "B1", "B2", "C1"].map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
        </div>
        {saved && <p className="text-sm text-emerald-600">{t("settings.saved")}</p>}
        <ErrorBox code={error} />
      </section>

      <form onSubmit={changePassword} className="card space-y-4">
        <h2 className="font-semibold text-slate-800">{t("settings.changePassword")}</h2>
        <div>
          <label className="label" htmlFor="cur">{t("settings.currentPassword")}</label>
          <input id="cur" type="password" className="input" required autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
        </div>
        <div>
          <label className="label" htmlFor="new">{t("settings.newPassword")}</label>
          <input id="new" type="password" className="input" required minLength={8} autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
        </div>
        {pwMsg && <p className="text-sm text-emerald-600">{pwMsg}</p>}
        <ErrorBox code={pwError} />
        <button className="btn-primary">{t("settings.update")}</button>
      </form>
    </div>
  );
}
