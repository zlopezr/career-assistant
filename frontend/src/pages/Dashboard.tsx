import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Icon } from "../components/Layout";
import ErrorBox, { errorCode } from "../components/ErrorBox";
import { StatusBadge } from "./ApplicationDetail";

type Dash = {
  total_applications: number;
  in_progress: number;
  interviews_scheduled: number;
  offers: number;
  recent_applications: { id: number; company: string; job_title: string; status: string; created_at: string }[];
  masters: { en: boolean; es: boolean };
  profile_built: boolean;
};

export default function Dashboard() {
  const { t } = useTranslation();
  const [d, setD] = useState<Dash | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<Dash>("/api/dashboard").then(setD).catch((e) => setError(errorCode(e)));
  }, []);

  const stats = d
    ? [
        { label: t("dashboard.total"), value: d.total_applications },
        { label: t("dashboard.inProgress"), value: d.in_progress },
        { label: t("dashboard.interviews"), value: d.interviews_scheduled },
        { label: t("dashboard.offers"), value: d.offers },
      ]
    : [];
  const steps = d
    ? [
        { done: d.masters.en, label: t("dashboard.stepEn") },
        { done: d.masters.es, label: t("dashboard.stepEs") },
        { done: d.profile_built, label: t("dashboard.stepProfile") },
      ]
    : [];
  const allDone = steps.length > 0 && steps.every((s) => s.done);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-slate-800">{t("dashboard.title")}</h1>
      <ErrorBox code={error} />

      {d && !allDone && (
        <section className="card border-brand-100 bg-brand-50">
          <h2 className="mb-3 font-semibold text-slate-800">{t("dashboard.gettingStarted")}</h2>
          <ol className="space-y-2">
            {steps.map((s) => (
              <li key={s.label} className="flex items-center gap-2 text-sm">
                <span className={`flex h-5 w-5 items-center justify-center rounded-full text-xs ${s.done ? "bg-emerald-500 text-white" : "border border-slate-400 bg-white"}`}>
                  {s.done ? "✓" : ""}
                </span>
                <span className={s.done ? "text-slate-500 line-through" : "text-slate-800"}>{s.label}</span>
              </li>
            ))}
          </ol>
          <Link to="/profile" className="btn-primary mt-4">{t("dashboard.uploadMaster")}</Link>
        </section>
      )}

      <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map((s) => (
          <div key={s.label} className="card">
            <div className="text-sm text-slate-500">{s.label}</div>
            <div className="mt-1 text-3xl font-bold text-slate-800">{s.value}</div>
          </div>
        ))}
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="card lg:col-span-2">
          <h2 className="mb-3 font-semibold text-slate-800">{t("dashboard.recent")}</h2>
          {d && d.recent_applications.length === 0 && <p className="text-sm text-slate-500">{t("dashboard.noRecent")}</p>}
          <ul className="divide-y divide-slate-100">
            {d?.recent_applications.map((a) => (
              <li key={a.id}>
                <Link to={`/applications/${a.id}`} className="flex items-center justify-between gap-3 py-2 text-sm hover:bg-slate-50">
                  <span><span className="font-medium text-slate-800">{a.company}</span> <span className="text-slate-500">· {a.job_title}</span></span>
                  <StatusBadge status={a.status} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <section className="card">
          <h2 className="mb-3 font-semibold text-slate-800">{t("dashboard.quick")}</h2>
          <div className="flex flex-col gap-2">
            <Link to="/profile" className="btn-secondary justify-start"><Icon d="M12 16V4M6 10l6-6 6 6M4 20h16" />{t("dashboard.uploadMaster")}</Link>
            <Link to="/new" className="btn-secondary justify-start"><Icon d="M12 5v14M5 12h14" />{t("dashboard.newApplication")}</Link>
            <Link to="/coach" className="btn-secondary justify-start"><Icon d="M4 5h16v10H8l-4 4V5z" />{t("dashboard.practice")}</Link>
          </div>
        </section>
      </div>
    </div>
  );
}
