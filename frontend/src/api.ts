export class ApiError extends Error {
  constructor(public code: string, public status: number) {
    super(code);
  }
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    const init: RequestInit = { method, credentials: "same-origin" };
    if (body instanceof FormData) init.body = body;
    else if (body !== undefined) {
      init.body = JSON.stringify(body);
      init.headers = { "Content-Type": "application/json" };
    }
    res = await fetch(url, init);
  } catch {
    throw new ApiError("network", 0);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(data.code || "unexpected", res.status);
  return data as T;
}

export const api = {
  get: <T,>(url: string) => request<T>("GET", url),
  post: <T,>(url: string, body?: unknown) => request<T>("POST", url, body),
  put: <T,>(url: string, body?: unknown) => request<T>("PUT", url, body),
  patch: <T,>(url: string, body?: unknown) => request<T>("PATCH", url, body),
};

export type Settings = {
  ui_language: "en" | "es";
  default_application_language: "en" | "es" | "both";
  english_level: "A2" | "B1" | "B2" | "C1";
};
export type User = { id: number; name: string; email: string; settings: Settings };

export type Master = {
  id: number;
  language: "en" | "es";
  original_filename: string;
  file_type: "docx" | "pdf";
  size_bytes: number;
  uploaded_at: string;
  is_active: boolean;
  archived_at: string | null;
  map_confirmed: boolean;
  intact: boolean;
  format_preservable: boolean;
};

export type MapParagraph = { index: number; text: string; role: string; section: string; detected_role: string };
export type MapResponse = { master: Master; roles: string[]; sections: string[]; paragraphs: MapParagraph[] };

export type ProfileNode = {
  id: number;
  section: string;
  role: string;
  text_en: string | null;
  text_es: string | null;
  fields_en: Record<string, unknown> | null;
  fields_es: Record<string, unknown> | null;
  paired: boolean;
  children: ProfileNode[];
};
export type Profile = {
  built: boolean;
  item_count: number;
  unpaired_count: number;
  sections: Record<string, ProfileNode[]>;
};
