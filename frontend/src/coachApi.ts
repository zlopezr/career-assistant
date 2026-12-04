// Types for the Interview Coach (Phase 3).
export type Bi = { en: string; es: string };
export type PrepQuestion = {
  category: "behavioral" | "technical" | "role" | "company" | "gap";
  question: Bi;
  why_they_ask: Bi;
  answer: Bi;
  tips: Bi;
};
export type PrepData = {
  pitch_short: Bi;
  pitch_long: Bi;
  why_company: Bi;
  why_role: Bi;
  questions: PrepQuestion[];
  questions_to_ask: Bi[];
  gap_strategies: { gap: Bi; how_to_address: Bi }[];
  negotiation: { topic: Bi; when_to_raise: Bi; script: Bi }[];
};
export type Prep = { id: number; version: number; context: string; english_level: string; data: PrepData; created_at: string };
export type SessionSummaryRow = {
  id: number;
  application_id: number;
  language: "en" | "es";
  focus: "mixed" | "behavioral" | "technical";
  english_level: string;
  question_count: number;
  status: "active" | "finished";
  answered: number;
  average_score: number | null;
  created_at: string;
  finished_at: string | null;
  company?: string;
};
export type Feedback = {
  score: number;
  strengths: Bi;
  improve: Bi;
  better_answer: string;
  english: { corrected_answer: string; corrections: { original: string; corrected: string; explanation: Bi }[]; level_note: Bi } | null;
  next_question: string | null;
};
export type Turn = { id: number; position: number; role: "interviewer" | "candidate"; text: string; feedback: Feedback | null };
export type PracticeSummary = {
  overall: Bi;
  strengths: Bi[];
  to_improve: Bi[];
  english_summary: Bi | null;
  vocabulary: { term: string; meaning_es: string; example_en: string }[];
};
export type PracticeSession = SessionSummaryRow & {
  company: string;
  job_title: string;
  summary: PracticeSummary | null;
  turns: Turn[];
};
export type InterviewData = {
  application: { id: number; company: string; job_title: string; language: string };
  prep: Prep | null;
  prep_versions: { version: number; created_at: string }[];
  sessions: SessionSummaryRow[];
};
export type CoachOverview = {
  applications: { id: number; company: string; job_title: string; status: string; prep_version: number | null; sessions: number }[];
  recent_sessions: SessionSummaryRow[];
};
