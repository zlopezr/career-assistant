import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, type Application, type Lang, type Point, type Requirement } from "../api";
import ErrorBox, { errorCode } from "../components/ErrorBox";

export function ScoreBar({ score }: { score: number }) {
  const color = score >= 75 ? "bg-emerald-500" : score >= 50 ? "bg-amber-500" : "bg-red-500";
  return (
    <div className="flex items-center gap-3">
      <div className="text-4xl font-bold text-slate-800">{score}%</div>
      <div className="h-2 flex-1 rounded-full bg-slate-100">
        <div className={`h-2 rounded-full ${color}`} style={{ width: `${score}%` }} />
      </div>
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  return <span className="badge bg-slate-100 text-slate-700">{t(`statuses.${status}`)}</span>;
}

const REQ_STYLE: Record<Requirement["status"], string> = {
  demonstrated: "bg-emerald-100 text-emerald-800",
  transferable: "bg-amber-100 text-amber-800",
  missing: "bg-red-100 text-red-800",
};

function Requirements({ title, items, lang }: { title: string; items: Requirement[]; lang: Lang }) {
  const { t } = useTranslation();
  if (!items.length) return null;
  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-slate-700">{title}</h3>
      <ul className="space-y-2">
        {items.map((r, i) => (
          <li key={i} className="rounded-lg border border-slate-100 p-3 text-sm">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <span className="font-medium text-slate-800">{lang === "en" ? r.text_en : r.text_es}</span>
              <span className={`badge ${REQ_STYLE[r.status]}`}>{t(`analysis.status.${r.status}`)}</span>
            </div>
            <p className="mt-1 text-slate-500">{lang === "en" ? r.evidence_en : r.evidence_es}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Points({ title, items, lang }: { title: string; items: Point[]; lang: Lang }) {
  if (!items.length) return null;
  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-slate-700">{title}</h3>
      <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
        {items.map((p, i) => (
          <li key={i}>{lang === "en" ? p.text_en : p.text_es}</li>
        ))}
      </ul>
    </div>
  );
}

export default function ApplicationDetail() {
  const { t, i18n } = useTranslation();
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const [app, setApp] = useState<Application | null>(null);
  const [busy, setBusy] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [lang, setLang] = useState<Lang>((i18n.language as Lang) || "es");
  const [showJd, setShowJd] = useState(false);
  const autoRan = useRef(false);

  const run = useCallback(
    async (what: string, fn: () => Promise<Application>) => {
      setError(null);
      setBusy(what);
      try {
        setApp(await fn());
      } catch (e) {
        setError(errorCode(e));
      } finally {
        setBusy("");
      }
    },
    [],
  );

  const analyze = useCallback(() => run("analyze", () => api.post<Application>(`/api/applications/${id}/analyze`)), [id, run]);
  const tailor = (languages?: Lang[]) =>
    run(`tailor-${languages?.join("") ?? "all"}`, () => api.post<Application>(`/api/applications/${id}/tailor`, { languages: languages ?? null }));

  useEffect(() => {
    api
      .get<Application>(`/api/applications/${id}`)
      .then((a) => {
        setApp(a);
        if (params.get("analyze") && !a.analysis && !autoRan.current) {
          autoRan.current = true;
          setParams({}, { replace: true });
          analyze();
        }
      })
      .catch((e) => setError(errorCode(e)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  if (!app) return <div className="space-y-4"><ErrorBox code={error} />{!error && <p className="text-slate-500">{t("app.loading")}</p>}</div>;

  const a = app.analysis;
  const languages: Lang[] = app.language === "both" ? ["en", "es"] : [app.language];

  return (
    <div className="space-y-6">
      <div>
        <Link to="/applications" className="text-sm text-brand-600 hover:underline">← {t("nav.applications")}</Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold text-slate-800">{app.job_title}</h1>
          <StatusBadge status={app.status} />
        </div>
        <p className="text-slate-600">{app.company}</p>
        <button className="btn-ghost mt-2 text-xs" onClick={() => setShowJd(!showJd)}>
          {showJd ? t("detail.hideJd") : t("detail.showJd")}
        </button>
        {showJd && <pre className="card mt-2 max-h-80 overflow-auto whitespace-pre-wrap text-xs text-slate-700">{app.job_description}</pre>}
      </div>

      <ErrorBox code={error} />
      {error?.startsWith("ai_not_configured") && (
        <Link to="/settings" className="btn-secondary">{t("detail.goToSettings")}</Link>
      )}

      {/* Fit analysis */}
      <section className="card space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold text-slate-800">
            {t("analysis.title")}
            {a && <span className="ml-2 text-xs font-normal text-slate-400">v{a.version}</span>}
          </h2>
          <div className="flex items-center gap-2">
            {a && (
              <div className="inline-flex rounded-lg border border-slate-300 p-0.5 text-xs font-semibold" role="group">
                {(["es", "en"] as const).map((l) => (
                  <button key={l} onClick={() => setLang(l)} className={`rounded-md px-2 py-0.5 ${lang === l ? "bg-slate-700 text-white" : "text-slate-600"}`} aria-pressed={lang === l}>
                    {l.toUpperCase()}
                  </button>
                ))}
              </div>
            )}
            <button className={a ? "btn-secondary" : "btn-primary"} disabled={busy !== ""} onClick={analyze}>
              {busy === "analyze" ? t("analysis.running") : a ? t("analysis.rerun") : t("analysis.run")}
            </button>
          </div>
        </div>
        {busy === "analyze" && <p className="text-sm text-slate-500">{t("analysis.wait")}</p>}
        {!a && busy !== "analyze" && <p className="text-sm text-slate-500">{t("analysis.none")}</p>}
        {a && (
          <>
            <div>
              <ScoreBar score={a.match_score} />
              <p className="mt-2 text-sm text-slate-700">{lang === "en" ? a.data.score_explanation_en : a.data.score_explanation_es}</p>
              <p className="mt-1 text-xs text-slate-400">{t("analysis.estimate")}</p>
            </div>
            <div className="grid gap-5 lg:grid-cols-2">
              <Requirements title={t("analysis.required")} items={a.data.required_qualifications} lang={lang} />
              <Requirements title={t("analysis.preferred")} items={a.data.preferred_qualifications} lang={lang} />
              <Requirements title={t("analysis.technical")} items={a.data.technical_skills} lang={lang} />
              <Requirements title={t("analysis.soft")} items={a.data.soft_skills} lang={lang} />
            </div>
            <div className="grid gap-5 lg:grid-cols-3">
              <Points title={t("analysis.experience")} items={a.data.relevant_experience} lang={lang} />
              <Points title={t("analysis.gaps")} items={a.data.gaps} lang={lang} />
              <Points title={t("analysis.recommendations")} items={a.data.recommendations} lang={lang} />
            </div>
          </>
        )}
      </section>

      {/* Interview preparation (Phase 3) */}
      <section className="card flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold text-slate-800">{t("coach.prepTitle")}</h2>
          <p className="text-sm text-slate-500">{t("coach.practiceIntro")}</p>
        </div>
        <Link to={`/applications/${app.id}/interview`} className="btn-secondary">{t("coach.open")}</Link>
      </section>

      {/* Tailored CVs */}
      <section className="card space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold text-slate-800">{t("detail.cvs")}</h2>
            <p className="text-sm text-slate-500">{t("detail.cvsIntro")}</p>
          </div>
          {languages.length > 1 && (
            <button className="btn-primary" disabled={!a || busy !== ""} onClick={() => tailor()}>
              {busy === "tailor-all" ? t("detail.tailoring") : t("detail.tailorBoth")}
            </button>
          )}
        </div>
        {busy.startsWith("tailor") && <p className="text-sm text-slate-500">{t("detail.tailorWait")}</p>}
        <div className="grid gap-4 md:grid-cols-2">
          {languages.map((l) => (
            <div key={l} className="rounded-lg border border-slate-200 p-4">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h3 className="font-medium text-slate-800">{t(`detail.cv_${l}`)}</h3>
                <button className="btn-secondary text-xs" disabled={!a || busy !== ""} onClick={() => tailor([l])}>
                  {busy === `tailor-${l}` ? t("detail.tailoring") : app.resumes[l].length ? t("detail.regenerate") : t("detail.tailor")}
                </button>
              </div>
              {!app.resumes[l].length && <p className="text-sm text-slate-500">{a ? t("detail.noCv") : t("detail.needAnalysis")}</p>}
              <ul className="space-y-2">
                {app.resumes[l].map((r) => (
                  <li key={r.id}>
                    <Link to={`/resumes/${r.id}`} className="flex items-center justify-between gap-2 rounded-lg border border-slate-100 px-3 py-2 text-sm hover:bg-slate-50">
                      <span>
                        <span className="font-medium">v{r.version}</span>
                        <span className="ml-2 text-slate-500">{t(`resume.origin.${r.origin}`)} · {new Date(r.created_at).toLocaleString(i18n.language)}</span>
                      </span>
                      <span className="flex items-center gap-1">
                        {r.warnings.length > 0 && r.status === "draft" && <span className="badge bg-amber-100 text-amber-800">⚠ {r.warnings.length}</span>}
                        <span className={`badge ${r.status === "approved" ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-700"}`}>{t(`resume.status.${r.status}`)}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
