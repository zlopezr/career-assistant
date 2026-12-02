import { useTranslation } from "react-i18next";
import { ApiError } from "../api";

export function errorCode(e: unknown): string {
  return e instanceof ApiError ? e.code : "unexpected";
}

export default function ErrorBox({ code }: { code: string | null }) {
  const { t } = useTranslation();
  if (!code) return null;
  const key = `errors.${code}`;
  const msg = t(key);
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
      {msg === key ? t("errors.unexpected") : msg}
    </div>
  );
}
