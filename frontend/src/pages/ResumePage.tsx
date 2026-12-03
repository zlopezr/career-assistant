import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type ComparisonRow, type ResumeContent, type ResumeDetail } from "../api";
import ErrorBox, { errorCode } from "../components/ErrorBox";

type Tab = "preview" | "compare" | "edit";

function move<T>(list: T[], i: number, d: number): T[] {
  const j = i + d;
  if (j < 0 || j >= list.length) return list;
  const out = [...list];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
}

function Compare({ rows }: { rows: ComparisonRow[] }) {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <div className="hidden grid-cols-2 gap-4 text-xs font-semibold uppercase text-slate-400 md:grid">
        <div>{t("resume.original")}</div>
        <div>{t("resume.tailored")}</div>
      </div>
      {rows.map((r) => (
        <div key={`${r.kind}-${r.para}`} className="rounded-lg border border-slate-200 p-3">
          {r.kind === "group" && <div className="mb-2 text-sm font-semibold text-slate-700">{r.heading}</div>}
          <div className="grid gap-4 text-sm md:grid-cols-2">
            <div className="text-slate-500">
              {r.kind === "group" ? (
                <ul className="list-disc space-y-1 pl-5">
                  {r.original.map((b, i) => (
                    <li key={i} className={r.dropped.includes(b) ? "line-through decoration-red-400" : ""}>{b}</li>
                  ))}
                </ul>
              ) : (
                r.original
              )}
            </div>
            <div className="text-slate-800">
              {r.kind === "group" ? (
                <ul className="list-disc space-y-1 pl-5">
                  {r.tailored.map((b, i) => <li key={i}>{b}</li>)}
                </ul>
              ) : (
                r.tailored
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

function Editor({ resume, onSaved }: { resume: ResumeDetail; onSaved: (r: ResumeDetail) => void }) {
  const { t } = useTranslation();
  const [c, setC] = useState<ResumeContent>(() => JSON.parse(JSON.stringify(resume.content)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const skillRows = Object.fromEntries(resume.comparison.filter((r) => r.kind === "skills").map((r) => [r.para, r]));
  const groupRows = Object.fromEntries(resume.comparison.filter((r) => r.kind === "group").map((r) => [r.para, r]));

  async function save() {
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.post<ResumeDetail>(`/api/resumes/${resume.id}/edit`, c));
    } catch (e) {
      setError(errorCode(e));
      setBusy(false);
    }
  }

  const setSkills = (gi: number, items: string[]) => setC({ ...c, skills: c.skills.map((s, i) => (i === gi ? { ...s, items } : s)) });
  const setBullets = (gi: number, bullets: ResumeContent["groups"][number]["bullets"]) =>
    setC({ ...c, groups: c.groups.map((g, i) => (i === gi ? { ...g, bullets } : g)) });

  return (
    <div className="space-y-6">
      <p className="text-sm text-slate-500">{t("resume.editIntro")}</p>
      {c.summary && (
        <div>
          <label className="label" htmlFor="summary">{t("sections.summary")}</label>
          <textarea id="summary" className="input min-h-[110px]" value={c.summary.text} onChange={(e) => setC({ ...c, summary: { ...c.summary!, text: e.target.value } })} />
        </div>
      )}

      {c.skills.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-700">{t("sections.skills")}</h3>
          {c.skills.map((s, gi) => {
            const row = skillRows[s.para] as Extract<ComparisonRow, { kind: "skills" }> | undefined;
            const removed = (row?.original_items ?? []).filter((x) => !s.items.includes(x));
            return (
              <div key={s.para} className="rounded-lg border border-slate-200 p-3">
                <div className="mb-2 text-sm font-medium text-slate-700">{row?.label}</div>
                <div className="flex flex-wrap gap-2">
                  {s.items.map((item, i) => (
                    <span key={item} className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-1 text-xs text-brand-800">
                      <button type="button" aria-label={t("resume.moveUp")} onClick={() => setSkills(gi, move(s.items, i, -1))}>◀</button>
                      {item}
                      <button type="button" aria-label={t("resume.moveDown")} onClick={() => setSkills(gi, move(s.items, i, 1))}>▶</button>
                      {s.items.length > 1 && (
                        <button type="button" aria-label={t("resume.remove")} className="text-red-500" onClick={() => setSkills(gi, s.items.filter((x) => x !== item))}>✕</button>
                      )}
                    </span>
                  ))}
                  {removed.map((item) => (
                    <button key={item} type="button" className="rounded-full border border-dashed border-slate-300 px-2 py-1 text-xs text-slate-500" onClick={() => setSkills(gi, [...s.items, item])}>
                      + {item}
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {c.groups.map((g, gi) => {
        const row = groupRows[g.group_para] as Extract<ComparisonRow, { kind: "group" }> | undefined;
        const used = new Set(g.bullets.map((b) => b.source_para));
        const restorable = (row?.original_bullets ?? []).filter((b) => !used.has(b.source_para));
        return (
          <div key={g.group_para} className="space-y-2 rounded-lg border border-slate-200 p-3">
            <h3 className="text-sm font-semibold text-slate-700">{row?.heading}</h3>
            {g.bullets.map((b, i) => (
              <div key={b.source_para} className="flex gap-2">
                <div className="flex flex-col">
                  <button type="button" className="btn-ghost px-1 py-0 text-xs" aria-label={t("resume.moveUp")} onClick={() => setBullets(gi, move(g.bullets, i, -1))}>▲</button>
                  <button type="button" className="btn-ghost px-1 py-0 text-xs" aria-label={t("resume.moveDown")} onClick={() => setBullets(gi, move(g.bullets, i, 1))}>▼</button>
                </div>
                <textarea
                  className="input min-h-[84px] flex-1"
                  value={b.text}
                  onChange={(e) => setBullets(gi, g.bullets.map((x, k) => (k === i ? { ...x, text: e.target.value } : x)))}
                />
                {g.bullets.length > 1 && (
                  <button type="button" className="btn-ghost self-start text-red-500" aria-label={t("resume.remove")} onClick={() => setBullets(gi, g.bullets.filter((_, k) => k !== i))}>✕</button>
                )}
              </div>
            ))}
            {restorable.map((b) => (
              <button key={b.source_para} type="button" className="block w-full rounded-lg border border-dashed border-slate-300 px-3 py-2 text-left text-xs text-slate-500 hover:bg-slate-50" onClick={() => setBullets(gi, [...g.bullets, { ...b }])}>
                + {t("resume.restore")}: {b.text}
              </button>
            ))}
          </div>
        );
      })}

      <ErrorBox code={error} />
      <button className="btn-primary" disabled={busy} onClick={save}>{busy ? t("app.loading") : t("resume.saveVersion")}</button>
    </div>
  );
}

export default function ResumePage() {
  const { t, i18n } = useTranslation();
  const { id } = useParams();
  const navigate = useNavigate();
  const [r, setR] = useState<ResumeDetail | null>(null);
  const [tab, setTab] = useState<Tab>("preview");
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setR(null);
    setAck(false);
    setTab("preview");
    api.get<ResumeDetail>(`/api/resumes/${id}`).then(setR).catch((e) => setError(errorCode(e)));
  }, [id]);

  async function approve() {
    setBusy(true);
    setError(null);
    try {
      setR(await api.post<ResumeDetail>(`/api/resumes/${id}/approve`, { acknowledge_warnings: ack }));
    } catch (e) {
      setError(errorCode(e));
    } finally {
      setBusy(false);
    }
  }

  if (!r) return <div className="space-y-4"><ErrorBox code={error} />{!error && <p className="text-slate-500">{t("app.loading")}</p>}</div>;

  const approved = r.status === "approved";
  const tabs: Tab[] = approved ? ["preview", "compare"] : ["preview", "compare", "edit"];

  return (
    <div className="space-y-6">
      <div>
        <Link to={`/applications/${r.application_id}`} className="text-sm text-brand-600 hover:underline">← {t("resume.back")}</Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold text-slate-800">{t(`detail.cv_${r.language}`)} · v{r.version}</h1>
          <span className={`badge ${approved ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-700"}`}>{t(`resume.status.${r.status}`)}</span>
        </div>
        <p className="text-sm text-slate-500">
          {t(`resume.origin.${r.origin}`)} · {new Date(r.created_at).toLocaleString(i18n.language)}
          {r.based_on_id && <> · {t("resume.basedOn")} <Link className="text-brand-600 hover:underline" to={`/resumes/${r.based_on_id}`}>#{r.based_on_id}</Link></>}
          {r.page_count && <> · {t("resume.pages", { count: r.page_count })}</>}
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <div className="flex gap-1 border-b border-slate-200">
            {tabs.map((x) => (
              <button key={x} onClick={() => setTab(x)} className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${tab === x ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500 hover:text-slate-700"}`}>
                {t(`resume.tab.${x}`)}
              </button>
            ))}
          </div>
          {tab === "preview" &&
            (r.has_pdf ? (
              <iframe title="preview" src={`/api/resumes/${r.id}/preview.pdf`} className="h-[80vh] w-full rounded-lg border border-slate-200 bg-white" />
            ) : (
              <div className="card text-sm text-slate-600">
                <ErrorBox code={r.pdf_error ?? "pdf_unavailable"} />
                <p className="mt-2">{t("resume.noPreview")}</p>
              </div>
            ))}
          {tab === "compare" && <Compare rows={r.comparison} />}
          {tab === "edit" && <Editor resume={r} onSaved={(n) => navigate(`/resumes/${n.id}`)} />}
        </div>

        <aside className="space-y-4">
          {r.warnings.length > 0 && (
            <section className="card border-amber-200 bg-amber-50">
              <h2 className="mb-2 font-semibold text-amber-900">{t("resume.warningsTitle")}</h2>
              <p className="mb-2 text-xs text-amber-800">{t("resume.warningsIntro")}</p>
              <ul className="space-y-1 text-sm text-amber-900">
                {r.warnings.map((w, i) => (
                  <li key={i}>• {t(`warnings.${w.code}`, { detail: w.detail })}</li>
                ))}
              </ul>
            </section>
          )}
          {r.change_notes.length > 0 && (
            <section className="card">
              <h2 className="mb-2 font-semibold text-slate-800">{t("resume.changeNotes")}</h2>
              <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
                {r.change_notes.map((n, i) => <li key={i}>{n}</li>)}
              </ul>
            </section>
          )}
          <section className="card space-y-3">
            {approved ? (
              <>
                <p className="text-sm text-emerald-700">✓ {t("resume.approvedOn", { date: new Date(r.approved_at!).toLocaleString(i18n.language) })}</p>
                <p className="text-xs text-slate-500">{t("resume.lockedNote")}</p>
                <div className="flex flex-col gap-2">
                  <a className="btn-primary" href={`/api/resumes/${r.id}/download/docx`}>{t("resume.downloadDocx")}</a>
                  {r.has_pdf && <a className="btn-secondary" href={`/api/resumes/${r.id}/download/pdf`}>{t("resume.downloadPdf")}</a>}
                </div>
              </>
            ) : (
              <>
                <p className="text-sm text-slate-600">{t("resume.approveIntro")}</p>
                {r.warnings.length > 0 && (
                  <label className="flex items-start gap-2 text-sm text-slate-700">
                    <input type="checkbox" className="mt-1" checked={ack} onChange={(e) => setAck(e.target.checked)} />
                    {t("resume.ackWarnings")}
                  </label>
                )}
                <ErrorBox code={error} />
                <button className="btn-primary w-full" disabled={busy || (r.warnings.length > 0 && !ack)} onClick={approve}>
                  {t("resume.approve")}
                </button>
              </>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}
