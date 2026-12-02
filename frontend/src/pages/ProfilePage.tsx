import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, type MapResponse, type Master, type Profile, type ProfileNode } from "../api";
import ErrorBox, { errorCode } from "../components/ErrorBox";

type Masters = { active: { en: Master | null; es: Master | null }; history: Master[] };

export default function ProfilePage() {
  const { t } = useTranslation();
  const [masters, setMasters] = useState<Masters | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [m, p] = await Promise.all([api.get<Masters>("/api/masters"), api.get<Profile>("/api/profile")]);
      setMasters(m);
      setProfile(p);
    } catch (e) {
      setError(errorCode(e));
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800">{t("profile.title")}</h1>
        <p className="mt-1 text-sm text-slate-600">{t("profile.intro")}</p>
      </div>
      <ErrorBox code={error} />
      {masters && (
        <div className="grid gap-6 lg:grid-cols-2">
          <MasterCard lang="en" master={masters.active.en} onChanged={load} />
          <MasterCard lang="es" master={masters.active.es} onChanged={load} />
        </div>
      )}
      {masters && masters.history.length > 0 && (
        <details className="card">
          <summary className="cursor-pointer font-semibold text-slate-800">{t("profile.history")} ({masters.history.length})</summary>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {masters.history.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>
                  <span className="badge mr-2 bg-slate-100 text-slate-600">{m.language.toUpperCase()}</span>
                  {m.original_filename}
                  <span className="ml-2 text-slate-500">
                    {t("profile.archived")} {m.archived_at ? new Date(m.archived_at).toLocaleDateString() : ""}
                  </span>
                </span>
                <a className="btn-ghost" href={`/api/masters/${m.id}/file`}>{t("profile.download")}</a>
              </li>
            ))}
          </ul>
        </details>
      )}
      {profile && <ProfileSection profile={profile} hasMaster={!!(masters?.active.en || masters?.active.es)} onBuilt={setProfile} />}
    </div>
  );
}

function MasterCard({ lang, master, onChanged }: { lang: "en" | "es"; master: Master | null; onChanged: () => void }) {
  const { t } = useTranslation();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showMap, setShowMap] = useState(false);

  function pick() {
    if (master && !window.confirm(t("profile.replaceConfirm"))) return;
    input.current?.click();
  }

  async function upload(file: File) {
    setBusy(true);
    setError(null);
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.post<Master>(`/api/masters/${lang}`, fd);
      setShowMap(true);
      onChanged();
    } catch (e) {
      setError(errorCode(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <section className="card space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold text-slate-800">{lang === "en" ? t("profile.masterEn") : t("profile.masterEs")}</h2>
        {master && (
          <span className={`badge ${master.map_confirmed ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"}`}>
            {master.map_confirmed ? t("profile.mapConfirmed") : t("profile.mapNotConfirmed")}
          </span>
        )}
      </div>
      {master ? (
        <div className="space-y-1 text-sm">
          <div className="font-medium text-slate-800">{master.original_filename}</div>
          <div className="text-slate-500">
            {t("profile.uploaded")} {new Date(master.uploaded_at).toLocaleString()} · {(master.size_bytes / 1024).toFixed(0)} KB
          </div>
          <div className={master.intact ? "text-emerald-600" : "font-medium text-red-600"}>
            {master.intact ? `✓ ${t("profile.intact")}` : t("profile.notIntact")}
          </div>
          {!master.format_preservable && <div className="text-amber-700">{t("profile.pdfWarning")}</div>}
        </div>
      ) : (
        <p className="text-sm text-slate-500">{t("profile.noFile")}</p>
      )}
      <ErrorBox code={error} />
      <div className="flex flex-wrap gap-2">
        <button className={master ? "btn-secondary" : "btn-primary"} onClick={pick} disabled={busy}>
          {busy ? t("app.loading") : master ? t("profile.replace") : t("profile.upload")}
        </button>
        {master && <a className="btn-secondary" href={`/api/masters/${master.id}/file`}>{t("profile.download")}</a>}
        {master && (
          <button className="btn-ghost" onClick={() => setShowMap(!showMap)}>
            {showMap ? t("profile.hideMap") : t("profile.reviewMap")}
          </button>
        )}
      </div>
      <input
        ref={input}
        type="file"
        accept=".docx,.pdf,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        className="hidden"
        onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
      />
      {master && showMap && <MapEditor masterId={master.id} onChanged={onChanged} />}
    </section>
  );
}

function MapEditor({ masterId, onChanged }: { masterId: number; onChanged: () => void }) {
  const { t } = useTranslation();
  const [data, setData] = useState<MapResponse | null>(null);
  const [edits, setEdits] = useState<Record<number, { role: string; section: string }>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<MapResponse>(`/api/masters/${masterId}/map`).then(setData).catch((e) => setError(errorCode(e)));
  }, [masterId]);

  async function save() {
    try {
      const paragraphs = Object.entries(edits).map(([index, v]) => ({ index: Number(index), ...v }));
      setData(await api.put<MapResponse>(`/api/masters/${masterId}/map`, { paragraphs }));
      setEdits({});
      onChanged();
    } catch (e) {
      setError(errorCode(e));
    }
  }

  async function confirm() {
    try {
      if (Object.keys(edits).length) await save();
      await api.post(`/api/masters/${masterId}/confirm-map`);
      onChanged();
    } catch (e) {
      setError(errorCode(e));
    }
  }

  if (!data) return <ErrorBox code={error} />;
  return (
    <div className="space-y-3 border-t border-slate-100 pt-3">
      <p className="text-sm text-slate-600">{t("profile.mapIntro")}</p>
      <div className="max-h-[28rem] overflow-auto rounded-lg border border-slate-200">
        <table className="w-full text-left text-sm">
          <thead className="sticky top-0 bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-2 py-2">{t("profile.paragraph")}</th>
              <th className="px-2 py-2">{t("profile.role")}</th>
              <th className="px-2 py-2">{t("profile.section")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.paragraphs
              .filter((p) => p.role !== "blank" || p.text.trim())
              .map((p) => {
                const cur = edits[p.index] ?? { role: p.role, section: p.section };
                const set = (patch: Partial<typeof cur>) => setEdits({ ...edits, [p.index]: { ...cur, ...patch } });
                return (
                  <tr key={p.index} className={edits[p.index] ? "bg-amber-50" : ""}>
                    <td className="min-w-[10rem] px-2 py-1.5 align-top text-slate-700">
                      <div className="line-clamp-2 break-words" title={p.text}>{p.text}</div>
                    </td>
                    <td className="px-2 py-1.5 align-top">
                      <select className="input w-40 py-1 text-xs" value={cur.role} onChange={(e) => set({ role: e.target.value })} aria-label={t("profile.role")}>
                        {data.roles.map((r) => <option key={r} value={r}>{t(`roles.${r}`)}</option>)}
                      </select>
                    </td>
                    <td className="px-2 py-1.5 align-top">
                      <select className="input w-40 py-1 text-xs" value={cur.section} onChange={(e) => set({ section: e.target.value })} aria-label={t("profile.section")}>
                        {data.sections.map((s) => <option key={s} value={s}>{t(`sections.${s}`)}</option>)}
                      </select>
                    </td>
                  </tr>
                );
              })}
          </tbody>
        </table>
      </div>
      <ErrorBox code={error} />
      <div className="flex flex-wrap gap-2">
        <button className="btn-secondary" onClick={save} disabled={!Object.keys(edits).length}>{t("profile.saveMap")}</button>
        <button className="btn-primary" onClick={confirm}>{t("profile.confirmMap")}</button>
      </div>
    </div>
  );
}

function ProfileSection({ profile, hasMaster, onBuilt }: { profile: Profile; hasMaster: boolean; onBuilt: (p: Profile) => void }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function build() {
    if (profile.built && !window.confirm(t("profile.rebuildConfirm"))) return;
    setBusy(true);
    setError(null);
    try {
      onBuilt(await api.post<Profile>("/api/profile/build"));
    } catch (e) {
      setError(errorCode(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-800">{t("profile.profileTitle")}</h2>
          {profile.built && (
            <p className="text-sm text-slate-500">
              {t("profile.items", { count: profile.item_count })}
              {profile.unpaired_count > 0 && <span className="ml-2 text-amber-700">· {t("profile.unpaired", { count: profile.unpaired_count })}</span>}
            </p>
          )}
        </div>
        <button className={profile.built ? "btn-secondary" : "btn-primary"} onClick={build} disabled={busy || !hasMaster}>
          {busy ? t("app.loading") : profile.built ? t("profile.rebuild") : t("profile.build")}
        </button>
      </div>
      <ErrorBox code={error} />
      {!profile.built && <p className="text-sm text-slate-500">{t("profile.notBuilt")}</p>}
      {Object.entries(profile.sections).map(([section, nodes]) => (
        <div key={section}>
          <h3 className="mb-2 border-b border-slate-200 pb-1 text-sm font-bold uppercase tracking-wide text-brand-700">{t(`sections.${section}`)}</h3>
          <div className="space-y-2">
            {nodes.map((n) => <Item key={n.id} node={n} depth={0} />)}
          </div>
        </div>
      ))}
    </section>
  );
}

type Revision = { text_en: string | null; text_es: string | null; reason: "created" | "edited" | "rebuilt"; created_at: string };

function Item({ node, depth }: { node: ProfileNode; depth: number }) {
  const { t } = useTranslation();
  const [n, setN] = useState(node);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ text_en: node.text_en ?? "", text_es: node.text_es ?? "" });
  const [history, setHistory] = useState<Revision[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    try {
      const body: Record<string, string> = {};
      if (n.text_en !== null || draft.text_en) body.text_en = draft.text_en;
      if (n.text_es !== null || draft.text_es) body.text_es = draft.text_es;
      const r = await api.patch<Partial<ProfileNode>>(`/api/profile/items/${n.id}`, body);
      setN({ ...n, ...r });
      setEditing(false);
      setHistory(null);
    } catch (e) {
      setError(errorCode(e));
    }
  }

  async function toggleHistory() {
    if (history) return setHistory(null);
    try {
      setHistory(await api.get<Revision[]>(`/api/profile/items/${n.id}/history`));
    } catch (e) {
      setError(errorCode(e));
    }
  }

  const strong = ["job_header", "subheading", "name"].includes(n.role);
  const text = (v: string | null) =>
    v === null ? <span className="italic text-slate-400">{t("profile.missing")}</span> : <span className={strong ? "font-semibold text-slate-800" : "text-slate-700"}>{v.replace(/\t/g, "  ·  ")}</span>;

  return (
    <div className={depth ? "ml-3 border-l border-slate-200 pl-3 sm:ml-5" : ""}>
      <div className={`group rounded-lg p-2 hover:bg-slate-50 ${!n.paired ? "bg-amber-50/60" : ""}`}>
        <div className="mb-1 flex items-center gap-2 text-xs text-slate-400">
          <span>{t(`roles.${n.role}`)}</span>
          <button className="text-brand-600 opacity-70 hover:underline group-hover:opacity-100" onClick={() => setEditing(!editing)}>{t("profile.edit")}</button>
          <button className="text-brand-600 opacity-70 hover:underline group-hover:opacity-100" onClick={toggleHistory}>{t("profile.showHistory")}</button>
        </div>
        {editing ? (
          <div className="grid gap-2 md:grid-cols-2">
            {(["text_en", "text_es"] as const).map((k) => (
              <label key={k} className="text-xs text-slate-500">
                {k === "text_en" ? t("profile.english") : t("profile.spanish")}
                <textarea className="input mt-1 min-h-[5rem]" value={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} />
              </label>
            ))}
            <div className="flex gap-2 md:col-span-2">
              <button className="btn-primary" onClick={save}>{t("profile.save")}</button>
              <button className="btn-secondary" onClick={() => setEditing(false)}>{t("profile.cancel")}</button>
            </div>
          </div>
        ) : (
          <div className="grid gap-2 text-sm md:grid-cols-2">
            <div><span className="mr-1 text-xs font-semibold text-slate-400">EN</span>{text(n.text_en)}</div>
            <div><span className="mr-1 text-xs font-semibold text-slate-400">ES</span>{text(n.text_es)}</div>
          </div>
        )}
        <ErrorBox code={error} />
        {history && (
          <ul className="mt-2 space-y-1 rounded-lg bg-slate-50 p-2 text-xs text-slate-600">
            {history.map((h, i) => (
              <li key={i}>
                <span className="font-semibold">{t(`profile.reasons.${h.reason}`)}</span> · {new Date(h.created_at).toLocaleString()}
                <div className="truncate">EN: {h.text_en ?? "—"}</div>
                <div className="truncate">ES: {h.text_es ?? "—"}</div>
              </li>
            ))}
          </ul>
        )}
      </div>
      {n.children.length > 0 && (
        <div className="space-y-1">
          {n.children.map((c) => <Item key={c.id} node={c} depth={depth + 1} />)}
        </div>
      )}
    </div>
  );
}
