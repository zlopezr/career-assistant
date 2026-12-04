import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import type { Bi, Feedback, PracticeSession } from "../coachApi";
import ErrorBox, { errorCode } from "../components/ErrorBox";

function Stars({ n }: { n: number }) {
  return (
    <span aria-label={`${n}/5`} className="text-amber-500">
      {"★".repeat(n)}
      <span className="text-slate-300">{"★".repeat(5 - n)}</span>
    </span>
  );
}

function FeedbackCard({ f }: { f: Feedback }) {
  const { t, i18n } = useTranslation();
  const L = (b: Bi) => (i18n.language === "en" ? b.en : b.es);
  return (
    <div className="space-y-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm">
      <div className="flex items-center gap-2 font-medium text-slate-700">{t("coach.score")}: <Stars n={f.score} /></div>
      <div className="grid gap-3 md:grid-cols-2">
        <div><div className="font-medium text-emerald-800">{t("coach.strengths")}</div><p className="text-slate-700">{L(f.strengths)}</p></div>
        <div><div className="font-medium text-amber-800">{t("coach.improve")}</div><p className="text-slate-700">{L(f.improve)}</p></div>
      </div>
      {f.english && (
        <div className="space-y-2 rounded-lg bg-white p-3">
          <div className="font-medium text-slate-700">{t("coach.english")}</div>
          <ul className="space-y-1">
            {f.english.corrections.map((c, i) => (
              <li key={i}>
                <span className="text-red-600 line-through">{c.original}</span> → <span className="font-medium text-emerald-700">{c.corrected}</span>
                <span className="block text-xs text-slate-500">{L(c.explanation)}</span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-slate-500">{L(f.english.level_note)}</p>
          <details>
            <summary className="cursor-pointer text-xs font-medium text-brand-700">{t("coach.correctedAnswer")}</summary>
            <p className="mt-1 whitespace-pre-line text-slate-700">{f.english.corrected_answer}</p>
          </details>
        </div>
      )}
      <details>
        <summary className="cursor-pointer text-xs font-medium text-brand-700">{t("coach.betterAnswer")}</summary>
        <p className="mt-1 whitespace-pre-line text-slate-700">{f.better_answer}</p>
      </details>
    </div>
  );
}

export default function PracticePage() {
  const { t, i18n } = useTranslation();
  const { id } = useParams();
  const [s, setS] = useState<PracticeSession | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<"" | "answer" | "finish">("");
  const [error, setError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const L = (b: Bi) => (i18n.language === "en" ? b.en : b.es);

  useEffect(() => {
    api.get<PracticeSession>(`/api/coach/sessions/${id}`).then(setS).catch((e) => setError(errorCode(e)));
  }, [id]);
  useEffect(() => {
    // Braces matter: newer browsers return a Promise from scrollIntoView, which React would call as cleanup.
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [s?.turns.length, busy]);

  async function act(kind: "answer" | "finish") {
    setBusy(kind);
    setError(null);
    try {
      const url = `/api/coach/sessions/${id}/${kind}`;
      setS(await api.post<PracticeSession>(url, kind === "answer" ? { text } : undefined));
      if (kind === "answer") setText("");
    } catch (e) {
      setError(errorCode(e));
    } finally {
      setBusy("");
    }
  }

  if (!s) return <div className="space-y-4"><ErrorBox code={error} />{!error && <p className="text-slate-500">{t("app.loading")}</p>}</div>;
  const last = s.turns[s.turns.length - 1];
  const waitingForAnswer = s.status === "active" && last?.role === "interviewer";
  const allAnswered = s.status === "active" && last?.role === "candidate";

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <Link to={`/applications/${s.application_id}/interview`} className="text-sm text-brand-600 hover:underline">← {t("coach.prepTitle")}</Link>
        <h1 className="mt-2 text-2xl font-bold text-slate-800">{t("coach.practiceTitle")}</h1>
        <p className="text-sm text-slate-500">
          {s.job_title} · {s.company} · {s.language.toUpperCase()} · {t(`coach.focusOpt.${s.focus}`)} · {t("coach.answered", { count: s.answered })}/{s.question_count}
        </p>
      </div>

      <div className="space-y-4">
        {s.turns.map((turn) =>
          turn.role === "interviewer" ? (
            <div key={turn.id} className="max-w-[85%] rounded-2xl rounded-tl-sm bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <div className="mb-1 text-xs font-semibold uppercase text-brand-700">{t("coach.interviewer")}</div>
              <p className="whitespace-pre-line text-slate-800">{turn.text}</p>
            </div>
          ) : (
            <div key={turn.id} className="ml-auto max-w-[90%] space-y-2">
              <div className="rounded-2xl rounded-tr-sm bg-brand-600 p-4 text-white">
                <div className="mb-1 text-xs font-semibold uppercase text-brand-100">{t("coach.you")}</div>
                <p className="whitespace-pre-line">{turn.text}</p>
              </div>
              {turn.feedback && <FeedbackCard f={turn.feedback} />}
            </div>
          ),
        )}
      </div>

      <ErrorBox code={error} />
      {error?.startsWith("ai_not_configured") && <Link to="/settings" className="btn-secondary">{t("detail.goToSettings")}</Link>}

      {waitingForAnswer && (
        <div className="card space-y-3">
          <label className="label" htmlFor="ans">{t("coach.yourAnswer")}</label>
          <textarea id="ans" className="input min-h-[140px]" maxLength={8000} value={text} onChange={(e) => setText(e.target.value)} disabled={busy !== ""} />
          {busy === "answer" && <p className="text-sm text-slate-500">{t("coach.sending")}</p>}
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" disabled={busy !== "" || !text.trim()} onClick={() => act("answer")}>{t("coach.send")}</button>
            {s.answered > 0 && <button className="btn-secondary" disabled={busy !== ""} onClick={() => act("finish")}>{t("coach.finish")}</button>}
          </div>
        </div>
      )}
      {allAnswered && (
        <div className="card space-y-3">
          <p className="text-sm text-slate-600">{t("coach.done")}</p>
          <button className="btn-primary" disabled={busy !== ""} onClick={() => act("finish")}>{busy === "finish" ? t("coach.finishing") : t("coach.finish")}</button>
        </div>
      )}
      {busy === "finish" && waitingForAnswer && <p className="text-sm text-slate-500">{t("coach.finishing")}</p>}

      {s.summary && (
        <section className="card space-y-4">
          <h2 className="font-semibold text-slate-800">{t("coach.summary")}</h2>
          <p className="text-sm text-slate-800">{L(s.summary.overall)}</p>
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <h3 className="text-sm font-medium text-emerald-800">{t("coach.strengths")}</h3>
              <ul className="list-disc pl-5 text-sm text-slate-700">{s.summary.strengths.map((x, i) => <li key={i}>{L(x)}</li>)}</ul>
            </div>
            <div>
              <h3 className="text-sm font-medium text-amber-800">{t("coach.improve")}</h3>
              <ul className="list-disc pl-5 text-sm text-slate-700">{s.summary.to_improve.map((x, i) => <li key={i}>{L(x)}</li>)}</ul>
            </div>
          </div>
          {s.summary.english_summary && (
            <div>
              <h3 className="text-sm font-medium text-slate-700">{t("coach.english")}</h3>
              <p className="text-sm text-slate-700">{L(s.summary.english_summary)}</p>
            </div>
          )}
          {s.summary.vocabulary.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-medium text-slate-700">{t("coach.vocabulary")}</h3>
              <ul className="space-y-1 text-sm">
                {s.summary.vocabulary.map((v, i) => (
                  <li key={i}><span className="font-medium text-slate-800">{v.term}</span> — {v.meaning_es}<span className="block text-xs italic text-slate-500">{v.example_en}</span></li>
                ))}
              </ul>
            </div>
          )}
          <Link to={`/applications/${s.application_id}/interview`} className="btn-secondary">{t("coach.newSession")}</Link>
        </section>
      )}
      <div ref={bottom} />
    </div>
  );
}
