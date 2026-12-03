import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api, type ApplicationSummary } from "../api";
import ErrorBox, { errorCode } from "../components/ErrorBox";
import { StatusBadge } from "./ApplicationDetail";

export default function ApplicationsPage() {
  const { t, i18n } = useTranslation();
  const [rows, setRows] = useState<ApplicationSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<ApplicationSummary[]>("/api/applications").then(setRows).catch((e) => setError(errorCode(e)));
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-slate-800">{t("nav.applications")}</h1>
        <Link to="/new" className="btn-primary">+ {t("dashboard.newApplication")}</Link>
      </div>
      <ErrorBox code={error} />
      {rows && rows.length === 0 && <p className="card text-sm text-slate-500">{t("apps.empty")}</p>}
      {rows && rows.length > 0 && (
        <div className="card overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">{t("newApp.company")}</th>
                <th className="px-4 py-3">{t("newApp.jobTitle")}</th>
                <th className="px-4 py-3">{t("apps.match")}</th>
                <th className="px-4 py-3">{t("apps.status")}</th>
                <th className="px-4 py-3">{t("apps.date")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.id} className="border-b border-slate-100 last:border-0 hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium"><Link to={`/applications/${a.id}`} className="text-brand-700 hover:underline">{a.company}</Link></td>
                  <td className="px-4 py-3">{a.job_title}</td>
                  <td className="px-4 py-3">{a.match_score ?? "—"}{a.match_score != null && "%"}</td>
                  <td className="px-4 py-3"><StatusBadge status={a.status} /></td>
                  <td className="px-4 py-3 text-slate-500">{new Date(a.created_at).toLocaleDateString(i18n.language)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
