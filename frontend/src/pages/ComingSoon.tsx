import { useTranslation } from "react-i18next";

export default function ComingSoon({ titleKey, textKey }: { titleKey: string; textKey: string }) {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <h1 className="text-2xl font-bold text-slate-800">{t(titleKey)}</h1>
        <span className="badge bg-amber-100 text-amber-800">{t("soon.badge")}</span>
      </div>
      <div className="card text-slate-600">{t(textKey)}</div>
    </div>
  );
}
