export class ApiError extends Error {
  constructor(public code: string, public status: number, public detail: string | null = null) {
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
  if (!res.ok) throw new ApiError(data.code || "unexpected", res.status, typeof data.detail === "string" ? data.detail : null);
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

// ---- Phase 2: applications ----

export type Lang = "en" | "es";
export type Requirement = {
  text_en: string;
  text_es: string;
  status: "demonstrated" | "transferable" | "missing";
  evidence_en: string;
  evidence_es: string;
};
export type Point = { text_en: string; text_es: string };
export type AnalysisData = {
  match_score: number;
  score_explanation_en: string;
  score_explanation_es: string;
  required_qualifications: Requirement[];
  preferred_qualifications: Requirement[];
  technical_skills: Requirement[];
  soft_skills: Requirement[];
  relevant_experience: Point[];
  gaps: Point[];
  recommendations: Point[];
};
export type Analysis = { id: number; version: number; match_score: number; data: AnalysisData; created_at: string };
export type ResumeWarning = { code: string; para: number | null; detail: string };
export type ResumeSummary = {
  id: number;
  language: Lang;
  version: number;
  status: "draft" | "approved";
  origin: "ai" | "edit";
  based_on_id: number | null;
  warnings: ResumeWarning[];
  change_notes: string[];
  has_pdf: boolean;
  pdf_error: string | null;
  page_count: number | null;
  created_at: string;
  approved_at: string | null;
};
export type ApplicationSummary = {
  id: number;
  company: string;
  job_title: string;
  language: Lang | "both";
  status: string;
  created_at: string;
  match_score: number | null;
};
export type Application = ApplicationSummary & {
  job_description: string;
  job_description_filename: string | null;
  notes: string | null;
  analysis: Analysis | null;
  analysis_versions: { version: number; match_score: number; created_at: string }[];
  resumes: Record<Lang, ResumeSummary[]>;
};
export type ResumeContent = {
  summary: { para: number; text: string } | null;
  skills: { para: number; items: string[] }[];
  groups: { group_para: number; bullets: { source_para: number; text: string }[] }[];
};
export type ComparisonRow =
  | { kind: "summary"; para: number; original: string; tailored: string }
  | { kind: "skills"; para: number; label: string; original: string; tailored: string; original_items: string[] }
  | { kind: "group"; para: number; heading: string; original: string[]; tailored: string[]; dropped: string[]; original_bullets: { source_para: number; text: string }[] };
export type ResumeDetail = ResumeSummary & {
  application_id: number;
  content: ResumeContent;
  comparison: ComparisonRow[];
  master_id: number;
};
export type AiStatus = { configured: boolean; key_hint: string | null; model: string };

// ---- Job search ----

export type Portal = "linkedin" | "indeed" | "workana" | "getonboard" | "torre" | "other";
export type LeadStatus = "new" | "saved" | "discarded" | "applied";
export type JobLead = {
  id: number;
  title: string;
  company: string;
  location: string;
  portal: Portal;
  url: string;
  description: string;
  status: LeadStatus;
  match_score: number | null;
  analysis: AnalysisData | null;
  analyzed_at: string | null;
  application_id: number | null;
  created_at: string;
  duplicate?: boolean;
};
export type SearchLink = { portal: Portal; url: string };
