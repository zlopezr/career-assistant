import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { NavLink } from "react-router-dom";
import { useSession } from "../App";

const NAV = [
  { to: "/", key: "nav.dashboard", icon: "M3 12l9-9 9 9M5 10v10h14V10" },
  { to: "/profile", key: "nav.profile", icon: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0" },
  { to: "/jobs", key: "nav.jobs", icon: "M11 4a7 7 0 100 14 7 7 0 000-14zM21 21l-5-5" },
  { to: "/new", key: "nav.newApplication", icon: "M12 5v14M5 12h14" },
  { to: "/applications", key: "nav.applications", icon: "M4 6h16M4 12h16M4 18h10" },
  { to: "/coach", key: "nav.coach", icon: "M4 5h16v10H8l-4 4V5z" },
  { to: "/settings", key: "nav.settings", icon: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12h2M3 12h2M12 3v2M12 19v2" },
];

export function Icon({ d, className = "h-5 w-5" }: { d: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden>
      <path d={d} />
    </svg>
  );
}

export function LanguageToggle() {
  const { i18n } = useTranslation();
  const { setLanguage } = useSession();
  return (
    <div className="inline-flex rounded-lg border border-slate-300 bg-white p-0.5 text-xs font-semibold" role="group" aria-label="Language">
      {(["es", "en"] as const).map((l) => (
        <button
          key={l}
          onClick={() => setLanguage(l)}
          className={`rounded-md px-2.5 py-1 ${i18n.language === l ? "bg-brand-600 text-white" : "text-slate-600 hover:bg-slate-100"}`}
          aria-pressed={i18n.language === l}
        >
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}

export default function Layout({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const { user, signOut } = useSession();
  const [open, setOpen] = useState(false);

  const nav = (
    <nav className="flex flex-col gap-1">
      {NAV.map((n) => (
        <NavLink
          key={n.to}
          to={n.to}
          end={n.to === "/"}
          onClick={() => setOpen(false)}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${
              isActive ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100"
            }`
          }
        >
          <Icon d={n.icon} />
          {t(n.key)}
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen md:flex">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-white p-4 md:flex">
        <div className="mb-6 px-3 text-lg font-bold text-brand-700">{t("app.name")}</div>
        {nav}
        <div className="mt-auto border-t border-slate-200 px-3 pt-4 text-sm text-slate-500">
          <div className="truncate font-medium text-slate-700">{user.name}</div>
          <button onClick={signOut} className="mt-1 text-brand-600 hover:underline">
            {t("app.signOut")}
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 md:px-8">
          <button className="btn-ghost md:hidden" onClick={() => setOpen(!open)} aria-label="Menu" aria-expanded={open}>
            <Icon d="M4 6h16M4 12h16M4 18h16" />
          </button>
          <div className="text-base font-bold text-brand-700 md:hidden">{t("app.name")}</div>
          <div className="ml-auto">
            <LanguageToggle />
          </div>
        </header>
        {open && (
          <div className="border-b border-slate-200 bg-white p-4 md:hidden">
            {nav}
            <button onClick={signOut} className="mt-3 px-3 text-sm text-brand-600">
              {t("app.signOut")}
            </button>
          </div>
        )}
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 md:px-8 md:py-8">{children}</main>
      </div>
    </div>
  );
}
