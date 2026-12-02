import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api, type User } from "../api";
import ErrorBox, { errorCode } from "../components/ErrorBox";

export default function AuthScreen({ setupNeeded, onSignedIn }: { setupNeeded: boolean; onSignedIn: (u: User) => void }) {
  const { t, i18n } = useTranslation();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = setupNeeded
        ? await api.post<User>("/api/auth/setup", { ...form, ui_language: i18n.language })
        : await api.post<User>("/api/auth/login", { email: form.email, password: form.password });
      onSignedIn(user);
    } catch (err) {
      setError(errorCode(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <form onSubmit={submit} className="card w-full max-w-sm space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="text-sm font-semibold text-brand-600">{t("app.name")}</div>
            <h1 className="text-xl font-bold text-slate-800">{setupNeeded ? t("auth.setupTitle") : t("auth.loginTitle")}</h1>
          </div>
          <div className="inline-flex rounded-lg border border-slate-300 p-0.5 text-xs font-semibold">
            {(["es", "en"] as const).map((l) => (
              <button
                type="button"
                key={l}
                onClick={() => i18n.changeLanguage(l)}
                className={`rounded-md px-2 py-1 ${i18n.language === l ? "bg-brand-600 text-white" : "text-slate-600"}`}
              >
                {l.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
        {setupNeeded && <p className="text-sm text-slate-600">{t("auth.setupIntro")}</p>}
        {setupNeeded && (
          <div>
            <label className="label" htmlFor="name">{t("auth.name")}</label>
            <input id="name" className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </div>
        )}
        <div>
          <label className="label" htmlFor="email">{t("auth.email")}</label>
          <input id="email" type="email" className="input" required autoComplete="username" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </div>
        <div>
          <label className="label" htmlFor="password">{t("auth.password")}</label>
          <input
            id="password"
            type="password"
            className="input"
            required
            minLength={setupNeeded ? 8 : undefined}
            autoComplete={setupNeeded ? "new-password" : "current-password"}
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
          />
          {setupNeeded && <p className="mt-1 text-xs text-slate-500">{t("auth.passwordHint")}</p>}
        </div>
        <ErrorBox code={error} />
        <button className="btn-primary w-full" disabled={busy}>
          {setupNeeded ? t("auth.create") : t("auth.login")}
        </button>
      </form>
    </div>
  );
}
