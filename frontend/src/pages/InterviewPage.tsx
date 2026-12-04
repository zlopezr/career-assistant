import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import type { Bi, InterviewData, PracticeSession, PrepData, SessionSummaryRow } from "../coachApi";
import ErrorBox, { errorCode } from "../components/ErrorBox";

type Lang = "en" | "es";
type Tab = "intro" | "questions" | "ask" | "gaps";

export function SessionRow({ s }: { s: SessionSummaryRow }) {
  const { t, i18n } = useTranslation();
  return (
    <li>
      <Link to={`/practice/${s.id}`} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm hover:bg-slate-50">
        <span>
          {s.company && <span className="font-medium text-slate-800">{s.company} · </span>}
          <span className="text-slate-600">
            {s.language.toUpperCase()} · {t(`coach.focusOpt.${s.focus}`)} · {new Date(s.created_at).toLocaleDateString(i18n.language)}
          </span>
        </span>
        <span className="flex items-center gap-2 text-xs">
          <span className="text-slate-500">{t("coach.answered", { count: s.answered })}</span>
          {s.average_score != null && <span className="badge bg-brand-50 text-brand-700">{t("coach.avg", { score: s.average_score })}</span>}
          <span className={`badge ${s.status === "finished" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>{t(`coach.status.${s.status}`)}</span>
        </span>
      </Link>
    </li>
  );
}

function Block({ title, text }: { title: string; text: string }) {
  return (
    <div>
      <h3 className="mb-1 text-sm font-semibold text-slate-700">{title}</h3>
      <p className="whitespace-pre-line text-sm leading-relaxed text-slate-800">{text}</p>
    </div>
  );
}

function PrepView({ data, lang }: { data: PrepData; lang: Lang }) {
  const { t } = useTranslation();
  const [tab, setTab] = useState<Tab>("intro");
  const [cat, setCat] = useState<string>("all");
  const [open, setOpen] = useState<number | null>(0);
  const L = (b: Bi) => b[lang];
  const cats = Array.from(new Set(data.questions.map((q) => q.category)));
  const questions = data.questions.map((q, i) => ({ q, i })).filter(({ q }) => cat === "all" || q.category === cat);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1 border-b border-slate-200">
        {(["intro", "questions", "ask", "gaps"] as Tab[]).map((x) => (
          <button key={x} onClick={() => setTab(x)} className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${tab === x ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500 hover:text-slate-700"}`}>
            {t(`coach.tab.${x}`)}
            {x === "questions" && <span className="ml-1 text-xs text-slate-400">({data.questions.length})</span>}
          </button>
        ))}
      </div>

      {tab === "intro" && (
        <div className="space-y-5">
          <Block title={t("coach.pitchShort")} text={L(data.pitch_short)} />
          <Block title={t("coach.pitchLong")} text={L(data.pitch_long)} />
          <Block title={t("coach.whyCompany")} text={L(data.why_company)} />
          <Block title={t("coach.whyRole")} text={L(data.why_role)} />
        </div>
      )}

      {tab === "questions" && (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {["all", ...cats].map((c) => (
              <button key={c} onClick={() => setCat(c)} className={`badge cursor-pointer px-3 py-1 ${cat === c ? "bg-slate-700 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>
                {c === "all" ? t("coach.all") : t(`coach.cat.${c}`)}
              </button>
            ))}
          </div>
          {questions.map(({ q, i }) => (
            <div key={i} className="rounded-lg border border-slate-200">
              <button className="flex w-full items-start justify-between gap-3 px-4 py-3 text-left" onClick={() => setOpen(open === i ? null : i)} aria-expanded={open === i}>
                <span className="text-sm font-medium text-slate-800">{i + 1}. {L(q.question)}</span>
                <span className="badge shrink-0 bg-slate-100 text-slate-600">{t(`coach.cat.${q.category}`)}</span>
              </button>
              {open === i && (
                <div className="space-y-3 border-t border-slate-100 px-4 py-3">
                  <Block title={t("coach.whyTheyAsk")} text={L(q.why_they_ask)} />
                  <div className="rounded-lg bg-brand-50 p-3"><Block title={t("coach.answer")} text={L(q.answer)} /></div>
                  <Block title={t("coach.tips")} text={L(q.tips)} />
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "ask" && (
        <ul className="list-disc space-y-2 pl-5 text-sm text-slate-800">
          {data.questions_to_ask.map((q, i) => <li key={i}>{L(q)}</li>)}
        </ul>
      )}

      {tab === "gaps" && (
        <div className="space-y-5">
          {data.gap_strategies.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold text-slate-700">{t("coach.gaps")}</h3>
              <ul className="space-y-2">
                {data.gap_strategies.map((g, i) => (
                  <li key={i} className="rounded-lg border border-slate-100 p-3 text-sm">
                    <div className="font-medium text-slate-800">{L(g.gap)}</div>
                    <p className="mt-1 text-slate-600">{L(g.how_to_address)}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {data.negotiation.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold text-slate-700">{t("coach.negotiation")}</h3>
              <ul className="space-y-3">
                {data.negotiation.map((n, i) => (
                  <li key={i} className="space-y-2 rounded-lg border border-slate-100 p-3 text-sm">
                    <div className="font-medium text-slate-800">{L(n.topic)}</div>
                    <p className="text-slate-600"><span className="font-medium">{t("coach.whenToRaise")}: </span>{L(n.when_to_raise)}</p>
                    <p className="rounded-lg bg-brand-50 p-2 text-slate-800"><span className="font-medium">{t("coach.script")}: </span>{L(n.script)}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function InterviewPage() {
  const { t, i18n } = useTranslation();
  const { id } = useParams();
  const navigate = useNavigate();
  const [d, setD] = useState<InterviewData | null>(null);
  const [context, setContext] = useState("");
  const [lang, setLang] = useState<Lang>((i18n.language as Lang) || "es");
  const [busy, setBusy] = useState<"" | "prep" | "start">("");
  const [error, setError] = useState<string | null>(null);
  const [practice, setPractice] = useState({ language: "en" as Lang, focus: "mixed", question_count: 6 });

  useEffect(() => {
    api
      .get<InterviewData>(`/api/applications/${id}/interview`)
      .then((x) => {
        setD(x);
        setContext(x.prep?.context ?? "");
      })
      .catch((e) => setError(errorCode(e)));
  }, [id]);

  async function generate() {
    setBusy("prep");
    setError(null);
    try {
      setD(await api.post<InterviewData>(`/api/applications/${id}/interview/prep`, { context }));
    } catch (e) {
      setError(errorCode(e));
    } finally {
      setBusy("");
    }
  }

  async function start() {
    setBusy("start");
    setError(null);
    try {
      const s = await api.post<PracticeSession>("/api/coach/sessions", { application_id: Number(id), ...practice });
      navigate(`/practice/${s.id}`);
    } catch (e) {
      setError(errorCode(e));
      setBusy("");
    }
  }

  if (!d) return <div className="space-y-4"><ErrorBox code={error} />{!error && <p className="text-slate-500">{t("app.loading")}</p>}</div>;
  const prep = d.prep;

  return (
    <div className="space-y-6">
      <div>
        <Link to={`/applications/${d.application.id}`} className="text-sm text-brand-600 hover:underline">← {t("coach.back")}</Link>
        <h1 className="mt-2 text-2xl font-bold text-slate-800">{t("coach.prepTitle")}</h1>
        <p className="text-slate-600">{d.application.job_title} · {d.application.company}</p>
      </div>
      <ErrorBox code={error} />
      {error?.startsWith("ai_not_configured") && <Link to="/settings" className="btn-secondary">{t("detail.goToSettings")}</Link>}

      <section className="card space-y-4">
        <p className="text-sm text-slate-500">{t("coach.prepIntro")}</p>
        <div>
          <label className="label" htmlFor="ctx">{t("coach.context")}</label>
          <textarea id="ctx" className="input min-h-[70px]" maxLength={4000} placeholder={t("coach.contextHint")} value={context} onChange={(e) => setContext(e.target.value)} />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button className={prep ? "btn-secondary" : "btn-primary"} disabled={busy !== ""} onClick={generate}>
            {busy === "prep" ? t("coach.generating") : prep ? t("coach.regenerate") : t("coach.generate")}
          </button>
          {prep && (
            <>
              <a className="btn-ghost" href={`/api/applications/${d.application.id}/interview/prep.docx?lang=en`}>{t("coach.download", { lang: "EN" })}</a>
              <a className="btn-ghost" href={`/api/applications/${d.application.id}/interview/prep.docx?lang=es`}>{t("coach.download", { lang: "ES" })}</a>
            </>
          )}
        </div>
        {busy === "prep" && <p className="text-sm text-slate-500">{t("coach.generatingWait")}</p>}
      </section>

      {prep && (
        <section className="card space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs text-slate-400">
              v{prep.version} · {new Date(prep.created_at).toLocaleString(i18n.language)} · {t("coach.level", { level: prep.english_level })}
            </div>
            <div className="inline-flex rounded-lg border border-slate-300 p-0.5 text-xs font-semibold" role="group">
              {(["es", "en"] as const).map((l) => (
                <button key={l} onClick={() => setLang(l)} className={`rounded-md px-2 py-0.5 ${lang === l ? "bg-slate-700 text-white" : "text-slate-600"}`} aria-pressed={lang === l}>
                  {l.toUpperCase()}
                </button>
              ))}
            </div>
          </div>
          <PrepView data={prep.data} lang={lang} />
        </section>
      )}

      <section className="card space-y-4">
        <div>
          <h2 className="font-semibold text-slate-800">{t("coach.practiceTitle")}</h2>
          <p className="text-sm text-slate-500">{t("coach.practiceIntro")}</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="label" htmlFor="plang">{t("coach.language")}</label>
            <select id="plang" className="input" value={practice.language} onChange={(e) => setPractice({ ...practice, language: e.target.value as Lang })}>
              <option value="en">English</option>
              <option value="es">Español</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="pfocus">{t("coach.focus")}</label>
            <select id="pfocus" className="input" value={practice.focus} onChange={(e) => setPractice({ ...practice, focus: e.target.value })}>
              {(["mixed", "behavioral", "technical"] as const).map((f) => <option key={f} value={f}>{t(`coach.focusOpt.${f}`)}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="pcount">{t("coach.questions")}</label>
            <select id="pcount" className="input" value={practice.question_count} onChange={(e) => setPractice({ ...practice, question_count: Number(e.target.value) })}>
              {[3, 4, 5, 6, 8, 10].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </div>
        </div>
        <button className="btn-primary" disabled={busy !== ""} onClick={start}>{busy === "start" ? t("coach.starting") : t("coach.start")}</button>
        {d.sessions.length > 0 && (
          <div>
            <h3 className="mb-1 text-sm font-semibold text-slate-700">{t("coach.pastSessions")}</h3>
            <ul className="divide-y divide-slate-100">{d.sessions.map((s) => <SessionRow key={s.id} s={s} />)}</ul>
          </div>
        )}
      </section>
    </div>
  );
}
