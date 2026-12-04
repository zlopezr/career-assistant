import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { api, type JobLead, type Lang, type LeadStatus, type Portal, type SearchLink } from "../api";
import ErrorBox, { errorCode } from "../components/ErrorBox";

const SEARCH_KEY = "jobSearch.last";
const COUNTRIES = ["co", "mx", "es", "ar", "cl", "pe", "us", "uk"] as const;
const PORTAL_STYLE: Record<Portal, string> = {
  linkedin: "bg-sky-100 text-sky-800",
  indeed: "bg-indigo-100 text-indigo-800",
  workana: "bg-teal-100 text-teal-800",
  getonboard: "bg-violet-100 text-violet-800",
  torre: "bg-orange-100 text-orange-800",
  other: "bg-slate-100 text-slate-700",
};

type Search = { keywords: string; location: string; remote: boolean; recent: boolean; country: (typeof COUNTRIES)[number] };

function loadSearch(): Search {
  const base: Search = { keywords: "", location: "Colombia", remote: false, recent: true, country: "co" };
  try {
    return { ...base, ...JSON.parse(localStorage.getItem(SEARCH_KEY) || "{}") };
  } catch {
    return base;
  }
}

function MatchBadge({ score }: { score: number | null }) {
  const { t } = useTranslation();
  if (score == null) return <span className="badge bg-slate-100 text-slate-500">{t("jobs.notScored")}</span>;
  const color = score >= 75 ? "bg-emerald-100 text-emerald-800" : score >= 50 ? "bg-amber-100 text-amber-800" : "bg-red-100 text-red-800";
  return <span className={`badge text-sm ${color}`}>{score}%</span>;
}

function LeadCard({ lead, onChange }: { lead: JobLead; onChange: (l: JobLead | null) => void }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const lang: Lang = i18n.language === "en" ? "en" : "es";
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [showDetails, setShowDetails] = useState(false);
  const [showText, setShowText] = useState(false);
  const a = lead.analysis;

  async function act(what: string, fn: () => Promise<void>) {
    setError(null);
    setBusy(what);
    try {
      await fn();
    } catch (e) {
      setError(errorCode(e));
    } finally {
      setBusy("");
    }
  }
  const setStatus = (status: "new" | "saved" | "discarded") =>
    act(status, async () => onChange(await api.patch<JobLead>(`/api/jobs/leads/${lead.id}`, { status })));
  const analyze = () => act("analyze", async () => onChange(await api.post<JobLead>(`/api/jobs/leads/${lead.id}/analyze`)));
  const apply = () =>
    act("apply", async () => {
      const r = await api.post<{ application_id: number }>(`/api/jobs/leads/${lead.id}/apply`, {});
      navigate(`/applications/${r.application_id}`);
    });

  return (
    <li className="rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="font-semibold text-slate-800">{lead.title}</div>
          <div className="text-sm text-slate-600">
            {lead.company}
            {lead.location && <span className="text-slate-400"> · {lead.location}</span>}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
            <span className={`badge ${PORTAL_STYLE[lead.portal]}`}>{t(`jobs.portals.${lead.portal}`)}</span>
            {lead.url && (
              <a href={lead.url} target="_blank" rel="noopener noreferrer" className="text-brand-600 hover:underline">
                {t("jobs.viewOffer")} ↗
              </a>
            )}
            <span className="text-slate-400">{new Date(lead.created_at).toLocaleDateString(i18n.language)}</span>
          </div>
        </div>
        <MatchBadge score={lead.match_score} />
      </div>

      {busy === "analyze" && <p className="mt-2 text-sm text-slate-500">{t("jobs.analyzing")}</p>}
      {a && <p className="mt-2 text-sm text-slate-700">{lang === "en" ? a.score_explanation_en : a.score_explanation_es}</p>}
      {a && showDetails && (
        <div className="mt-3 grid gap-4 text-sm md:grid-cols-2">
          {a.gaps.length > 0 && (
            <div>
              <h4 className="mb-1 font-semibold text-slate-700">{t("analysis.gaps")}</h4>
              <ul className="list-disc space-y-1 pl-5 text-slate-700">
                {a.gaps.map((g, i) => <li key={i}>{lang === "en" ? g.text_en : g.text_es}</li>)}
              </ul>
            </div>
          )}
          {a.recommendations.length > 0 && (
            <div>
              <h4 className="mb-1 font-semibold text-slate-700">{t("analysis.recommendations")}</h4>
              <ul className="list-disc space-y-1 pl-5 text-slate-700">
                {a.recommendations.map((g, i) => <li key={i}>{lang === "en" ? g.text_en : g.text_es}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}
      {showText && <pre className="mt-3 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-xs text-slate-700">{lead.description}</pre>}

      <ErrorBox code={error} />
      {error === "ai_not_configured" && <Link to="/settings" className="btn-secondary mt-2 text-xs">{t("detail.goToSettings")}</Link>}

      <div className="mt-3 flex flex-wrap gap-2">
        {lead.status === "applied" && lead.application_id ? (
          <Link to={`/applications/${lead.application_id}`} className="btn-primary text-xs">{t("jobs.openApplication")}</Link>
        ) : (
          <>
            <button className="btn-primary text-xs" disabled={busy !== ""} onClick={apply}>{busy === "apply" ? t("app.loading") : t("jobs.apply")}</button>
            {lead.status !== "saved" && lead.status !== "discarded" && (
              <button className="btn-secondary text-xs" disabled={busy !== ""} onClick={() => setStatus("saved")}>{t("jobs.save")}</button>
            )}
            {lead.status !== "discarded" ? (
              <button className="btn-secondary text-xs" disabled={busy !== ""} onClick={() => setStatus("discarded")}>{t("jobs.discard")}</button>
            ) : (
              <button className="btn-secondary text-xs" disabled={busy !== ""} onClick={() => setStatus("new")}>{t("jobs.restore")}</button>
            )}
            <button className="btn-ghost text-xs" disabled={busy !== ""} onClick={analyze}>{a ? t("jobs.reanalyze") : t("jobs.analyze")}</button>
          </>
        )}
        {a && <button className="btn-ghost text-xs" onClick={() => setShowDetails(!showDetails)}>{showDetails ? t("jobs.hideDetails") : t("jobs.details")}</button>}
        <button className="btn-ghost text-xs" onClick={() => setShowText(!showText)}>{showText ? t("jobs.hideText") : t("jobs.showText")}</button>
      </div>
    </li>
  );
}

export default function JobSearchPage() {
  const { t } = useTranslation();
  const fileRef = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState<Search>(loadSearch);
  const [links, setLinks] = useState<SearchLink[] | null>(null);
  const [suggest, setSuggest] = useState<{ titles: string[]; skills: string[] }>({ titles: [], skills: [] });
  const [searchError, setSearchError] = useState<string | null>(null);

  const emptyForm = { title: "", company: "", location: "", url: "", portal: "" as Portal | "", description: "" };
  const [form, setForm] = useState(emptyForm);
  const [busy, setBusy] = useState<"" | "extract" | "save" | "analyze">("");
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [tab, setTab] = useState<LeadStatus>("new");
  const [leads, setLeads] = useState<JobLead[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);

  const loadLeads = useCallback(() => {
    api.get<JobLead[]>("/api/jobs/leads").then(setLeads).catch((e) => setListError(errorCode(e)));
  }, []);

  useEffect(() => {
    loadLeads();
    api.get<{ titles: string[]; skills: string[] }>("/api/jobs/suggestions").then(setSuggest).catch(() => undefined);
  }, [loadLeads]);

  async function makeLinks(e: FormEvent) {
    e.preventDefault();
    setSearchError(null);
    localStorage.setItem(SEARCH_KEY, JSON.stringify(search));
    const q = new URLSearchParams({
      keywords: search.keywords,
      location: search.location,
      remote: String(search.remote),
      recent: String(search.recent),
      country: search.country,
    });
    try {
      setLinks((await api.get<{ links: SearchLink[] }>(`/api/jobs/links?${q}`)).links);
    } catch (err) {
      setSearchError(errorCode(err));
    }
  }

  function addKeyword(k: string) {
    setSearch((s) => (s.keywords.toLowerCase().includes(k.toLowerCase()) ? s : { ...s, keywords: `${s.keywords} ${k}`.trim() }));
  }

  async function extract(file: File) {
    setFormError(null);
    setBusy("extract");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await api.post<{ text: string }>("/api/jd/extract", fd);
      setForm((f) => ({ ...f, description: r.text }));
    } catch (err) {
      setFormError(errorCode(err));
    } finally {
      setBusy("");
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  function upsert(l: JobLead) {
    setLeads((rows) => {
      const others = (rows || []).filter((r) => r.id !== l.id);
      return [l, ...others].sort((x, y) => (y.match_score ?? -1) - (x.match_score ?? -1));
    });
  }

  async function addLead(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    setNotice(null);
    if (form.description.trim().length < 50) {
      setFormError("jd_too_short");
      return;
    }
    setBusy("save");
    try {
      const lead = await api.post<JobLead>("/api/jobs/leads", { ...form, portal: form.portal || null });
      upsert(lead);
      setTab(lead.status);
      if (lead.duplicate) {
        setNotice("duplicate");
        return;
      }
      setForm(emptyForm);
      setBusy("analyze");
      try {
        upsert(await api.post<JobLead>(`/api/jobs/leads/${lead.id}/analyze`));
      } catch (err) {
        // The offer is saved; the match can be calculated later from its card.
        setFormError(errorCode(err));
      }
    } catch (err) {
      setFormError(errorCode(err));
    } finally {
      setBusy("");
    }
  }

  const tabs: LeadStatus[] = ["new", "saved", "discarded", "applied"];
  const shown = (leads || []).filter((l) => l.status === tab);
  const chips = [...suggest.titles, ...suggest.skills];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800">{t("jobs.title")}</h1>
        <p className="mt-1 text-sm text-slate-500">{t("jobs.intro")}</p>
      </div>

      {/* 1. Search links */}
      <form onSubmit={makeLinks} className="card space-y-4">
        <div>
          <h2 className="font-semibold text-slate-800">{t("jobs.searchTitle")}</h2>
          <p className="text-sm text-slate-500">{t("jobs.searchIntro")}</p>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label" htmlFor="kw">{t("jobs.keywords")}</label>
            <input id="kw" className="input" required maxLength={200} placeholder={t("jobs.keywordsPlaceholder")} value={search.keywords} onChange={(e) => setSearch({ ...search, keywords: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="loc">{t("jobs.location")}</label>
            <input id="loc" className="input" maxLength={200} placeholder={t("jobs.locationPlaceholder")} value={search.location} onChange={(e) => setSearch({ ...search, location: e.target.value })} />
          </div>
        </div>
        {chips.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-slate-500">{t("jobs.fromProfile")}</span>
            {chips.map((c) => (
              <button type="button" key={c} onClick={() => addKeyword(c)} className="rounded-full border border-slate-300 px-2.5 py-0.5 text-slate-700 hover:bg-slate-100">
                + {c}
              </button>
            ))}
          </div>
        )}
        <div className="flex flex-wrap items-end gap-5">
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={search.remote} onChange={(e) => setSearch({ ...search, remote: e.target.checked })} />
            {t("jobs.remote")}
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={search.recent} onChange={(e) => setSearch({ ...search, recent: e.target.checked })} />
            {t("jobs.recent")}
          </label>
          <div>
            <label className="label" htmlFor="country">{t("jobs.indeedCountry")}</label>
            <select id="country" className="input" value={search.country} onChange={(e) => setSearch({ ...search, country: e.target.value as Search["country"] })}>
              {COUNTRIES.map((c) => <option key={c} value={c}>{c.toUpperCase()}</option>)}
            </select>
          </div>
          <button className="btn-primary">{t("jobs.makeLinks")}</button>
        </div>
        <ErrorBox code={searchError} />
        {links && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {links.map((l) => (
              <a key={l.portal} href={l.url} target="_blank" rel="noopener noreferrer" className="rounded-lg border border-slate-200 p-4 hover:border-brand-400 hover:bg-brand-50">
                <div className="font-semibold text-brand-700">{t("jobs.open", { portal: t(`jobs.portals.${l.portal}`) })} ↗</div>
                {l.portal === "workana" && <div className="mt-1 text-xs text-slate-500">{t("jobs.workanaNote")}</div>}
                {l.portal === "getonboard" && <div className="mt-1 text-xs text-slate-500">{t("jobs.getonboardNote")}</div>}
                {l.portal === "torre" && <div className="mt-1 text-xs text-slate-500">{t("jobs.torreNote")}</div>}
              </a>
            ))}
          </div>
        )}
      </form>

      {/* 2. Paste an offer */}
      <form onSubmit={addLead} className="card space-y-4">
        <div>
          <h2 className="font-semibold text-slate-800">{t("jobs.addTitle")}</h2>
          <p className="text-sm text-slate-500">{t("jobs.addIntro")}</p>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <div>
            <label className="label" htmlFor="lt">{t("newApp.jobTitle")}</label>
            <input id="lt" className="input" required maxLength={300} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="lc">{t("newApp.company")}</label>
            <input id="lc" className="input" required maxLength={300} value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="ll">{t("jobs.location")}</label>
            <input id="ll" className="input" maxLength={300} value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
          </div>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <div className="md:col-span-2">
            <label className="label" htmlFor="lu">{t("jobs.url")}</label>
            <input id="lu" type="url" className="input" maxLength={2000} placeholder="https://" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="lp">{t("jobs.portal")}</label>
            <select id="lp" className="input" value={form.portal} onChange={(e) => setForm({ ...form, portal: e.target.value as Portal | "" })}>
              <option value="">—</option>
              {(["linkedin", "indeed", "workana", "getonboard", "torre", "other"] as const).map((p) => <option key={p} value={p}>{t(`jobs.portals.${p}`)}</option>)}
            </select>
          </div>
        </div>
        <div>
          <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
            <label className="label mb-0" htmlFor="ld">{t("newApp.jobDescription")}</label>
            <button type="button" className="btn-ghost text-xs" disabled={busy !== ""} onClick={() => fileRef.current?.click()}>
              {busy === "extract" ? t("app.loading") : t("newApp.fromFile")}
            </button>
            <input ref={fileRef} type="file" accept=".docx,.pdf,.txt" className="hidden" onChange={(e) => e.target.files?.[0] && extract(e.target.files[0])} />
          </div>
          <textarea id="ld" className="input min-h-[200px] font-mono text-xs leading-relaxed" required maxLength={60000} placeholder={t("newApp.jdPlaceholder")} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        </div>
        <ErrorBox code={formError} />
        {formError === "ai_not_configured" && <Link to="/settings" className="btn-secondary">{t("detail.goToSettings")}</Link>}
        {notice && <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">{t(`jobs.${notice}`)}</p>}
        {busy === "analyze" && <p className="text-sm text-slate-500">{t("jobs.analyzing")}</p>}
        <div className="flex flex-wrap items-center gap-4">
          <button className="btn-primary" disabled={busy !== ""}>
            {busy === "save" ? t("jobs.saving") : busy === "analyze" ? t("analysis.running") : t("jobs.saveAnalyze")}
          </button>
          <Link to="/new" className="text-sm text-brand-600 hover:underline">{t("jobs.directLink")}</Link>
        </div>
      </form>

      {/* 3. Offers found */}
      <section className="card space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold text-slate-800">{t("jobs.listTitle")}</h2>
          <div className="inline-flex flex-wrap rounded-lg border border-slate-300 p-0.5 text-xs font-semibold" role="tablist">
            {tabs.map((s) => {
              const n = (leads || []).filter((l) => l.status === s).length;
              return (
                <button key={s} role="tab" aria-selected={tab === s} onClick={() => setTab(s)} className={`rounded-md px-3 py-1 ${tab === s ? "bg-slate-700 text-white" : "text-slate-600 hover:bg-slate-100"}`}>
                  {t(`jobs.tabs.${s}`)} ({n})
                </button>
              );
            })}
          </div>
        </div>
        <ErrorBox code={listError} />
        {leads && shown.length === 0 && <p className="text-sm text-slate-500">{t("jobs.empty")}</p>}
        <ul className="space-y-3">
          {shown.map((l) => (
            <LeadCard key={l.id} lead={l} onChange={(updated) => updated && upsert(updated)} />
          ))}
        </ul>
      </section>
    </div>
  );
}
