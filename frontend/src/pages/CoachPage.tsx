import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { CoachOverview } from "../coachApi";
import ErrorBox, { errorCode } from "../components/ErrorBox";
import { SessionRow } from "./InterviewPage";

export default function CoachPage() {
  const { t } = useTranslation();
  const [data, setData] = useState<CoachOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<CoachOverview>("/api/coach/overview").then(setData).catch((e) => setError(errorCode(e)));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800">{t("coach.title")}</h1>
        <p className="mt-1 text-sm text-slate-500">{t("coach.intro")}</p>
      </div>
      <ErrorBox code={error} />
      {data && data.applications.length === 0 && (
        <div className="card space-y-3 text-sm text-slate-600">
          <p>{t("coach.noApps")}</p>
          <Link to="/new" className="btn-primary">+ {t("dashboard.newApplication")}</Link>
        </div>
      )}
      {data && data.applications.length > 0 && (
        <section className="grid gap-3 md:grid-cols-2">
          {data.applications.map((a) => (
            <Link key={a.id} to={`/applications/${a.id}/interview`} className="card block hover:border-brand-300">
              <div className="font-semibold text-slate-800">{a.job_title}</div>
              <div className="text-sm text-slate-500">{a.company}</div>
              <div className="mt-3 flex flex-wrap gap-2 text-xs">
                <span className={`badge ${a.prep_version ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-600"}`}>
                  {a.prep_version ? t("coach.prepared", { version: a.prep_version }) : t("coach.notPrepared")}
                </span>
                <span className="badge bg-slate-100 text-slate-600">{t("coach.sessions", { count: a.sessions })}</span>
              </div>
            </Link>
          ))}
        </section>
      )}
      {data && data.recent_sessions.length > 0 && (
        <section className="card">
          <h2 className="mb-3 font-semibold text-slate-800">{t("coach.recent")}</h2>
          <ul className="divide-y divide-slate-100">
            {data.recent_sessions.map((s) => (
              <SessionRow key={s.id} s={s} />
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
