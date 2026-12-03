import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api, type Application } from "../api";
import { useSession } from "../App";
import ErrorBox, { errorCode } from "../components/ErrorBox";

export default function NewApplication() {
  const { t } = useTranslation();
  const { user } = useSession();
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState({
    company: "",
    job_title: "",
    job_description: "",
    language: user.settings.default_application_language,
    job_description_filename: null as string | null,
  });
  const [busy, setBusy] = useState<"" | "extract" | "save">("");
  const [error, setError] = useState<string | null>(null);

  async function extract(file: File) {
    setError(null);
    setBusy("extract");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await api.post<{ text: string; filename: string }>("/api/jd/extract", fd);
      setForm((f) => ({ ...f, job_description: r.text, job_description_filename: r.filename }));
    } catch (e) {
      setError(errorCode(e));
    } finally {
      setBusy("");
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (form.job_description.trim().length < 50) {
      setError("jd_too_short");
      return;
    }
    setBusy("save");
    try {
      const a = await api.post<Application>("/api/applications", form);
      navigate(`/applications/${a.id}?analyze=1`);
    } catch (err) {
      setError(errorCode(err));
      setBusy("");
    }
  }

  return (
    <form onSubmit={submit} className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800">{t("newApp.title")}</h1>
        <p className="mt-1 text-sm text-slate-500">{t("newApp.intro")}</p>
      </div>
      <section className="card space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="company">{t("newApp.company")}</label>
            <input id="company" className="input" required maxLength={300} value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="title">{t("newApp.jobTitle")}</label>
            <input id="title" className="input" required maxLength={300} value={form.job_title} onChange={(e) => setForm({ ...form, job_title: e.target.value })} />
          </div>
        </div>
        <div>
          <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
            <label className="label mb-0" htmlFor="jd">{t("newApp.jobDescription")}</label>
            <div className="flex items-center gap-2 text-xs text-slate-500">
              {form.job_description_filename && <span>{form.job_description_filename}</span>}
              <button type="button" className="btn-ghost text-xs" disabled={busy !== ""} onClick={() => fileRef.current?.click()}>
                {busy === "extract" ? t("app.loading") : t("newApp.fromFile")}
              </button>
              <input ref={fileRef} type="file" accept=".docx,.pdf,.txt" className="hidden" onChange={(e) => e.target.files?.[0] && extract(e.target.files[0])} />
            </div>
          </div>
          <textarea
            id="jd"
            className="input min-h-[260px] font-mono text-xs leading-relaxed"
            required
            maxLength={60000}
            placeholder={t("newApp.jdPlaceholder")}
            value={form.job_description}
            onChange={(e) => setForm({ ...form, job_description: e.target.value })}
          />
        </div>
        <div className="max-w-xs">
          <label className="label" htmlFor="lang">{t("newApp.language")}</label>
          <select id="lang" className="input" value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value as typeof form.language })}>
            <option value="both">{t("settings.both")}</option>
            <option value="en">English</option>
            <option value="es">Español</option>
          </select>
        </div>
        <ErrorBox code={error} />
        <button className="btn-primary" disabled={busy !== ""}>
          {busy === "save" ? t("app.loading") : t("newApp.submit")}
        </button>
      </section>
    </form>
  );
}
