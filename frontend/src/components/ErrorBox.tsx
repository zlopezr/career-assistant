import { useTranslation } from "react-i18next";
import { ApiError } from "../api";

export function errorCode(e: unknown): string {
  // "code|detail": the detail (technical reason) is shown in small print under the message.
  if (!(e instanceof ApiError)) return "unexpected";
  return e.detail && ["unexpected", "ai_bad_request", "ai_unavailable"].includes(e.code) ? `${e.code}|${e.detail}` : e.code;
}

export default function ErrorBox({ code }: { code: string | null }) {
  const { t } = useTranslation();
  if (!code) return null;
  const [base, detail] = code.split(/\|(.*)/s);
  const key = `errors.${base}`;
  const msg = t(key);
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
      {msg === key ? t("errors.unexpected") : msg}
      {detail && <div className="mt-1 break-all font-mono text-xs text-red-500">{detail}</div>}
    </div>
  );
}
