"""Claude calls: job fit analysis and CV tailoring.

Claude only ever sees the user's own profile and the job description, and is told to use
facts from the profile only. Every answer comes back as validated JSON (structured outputs),
and the app checks the tailored content again before showing it (see tailoring.py).
"""
from __future__ import annotations

import json
from typing import Literal, TypeVar

import anthropic
from pydantic import BaseModel, ConfigDict, Field

from . import config
from .errors import AppError

T = TypeVar("T", bound=BaseModel)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- Job fit analysis ------------------------------------------------------------------------


class Requirement(_Strict):
    text_en: str
    text_es: str
    status: Literal["demonstrated", "transferable", "missing"]
    evidence_en: str = Field(description="Where the CV shows it (or why it is transferable / missing), in English")
    evidence_es: str = Field(description="The same, in natural professional Spanish")


class BilingualPoint(_Strict):
    text_en: str
    text_es: str


class FitAnalysisResult(_Strict):
    match_score: int = Field(description="Estimated compatibility from 0 to 100")
    score_explanation_en: str
    score_explanation_es: str
    required_qualifications: list[Requirement]
    preferred_qualifications: list[Requirement]
    technical_skills: list[Requirement]
    soft_skills: list[Requirement]
    relevant_experience: list[BilingualPoint]
    gaps: list[BilingualPoint]
    recommendations: list[BilingualPoint]


FIT_SYSTEM = """You are an expert recruiter and ATS specialist helping a candidate assess a job opening.
You receive the candidate's professional profile (taken from their own CVs, in English and Spanish)
and a job description.

Rules:
- Use only facts stated in the profile. Never assume experience, tools, certifications or metrics
  that the profile does not show.
- Classify each requirement:
  * demonstrated: the profile clearly shows it; cite where (job, project, skill line).
  * transferable: not shown directly, but closely related experience in the profile supports it;
    explain the link honestly.
  * missing: the profile does not show it.
- relevant_experience lists the profile items most relevant to this job.
- gaps lists missing or weak requirements. recommendations are concrete, honest ways to strengthen
  the application (what to emphasise, what to prepare for the interview, what to learn). Never
  recommend claiming something the candidate does not have.
- match_score is an estimate of compatibility, not a prediction of selection.
- Write every _en field in natural professional English and every _es field in natural
  professional Spanish (Latin American). Translate meaning, not word by word; keep standard
  technical terms (Databricks, PySpark, ETL) as they are.
"""


# ---- Tailoring -------------------------------------------------------------------------------


class TailoredBullet(_Strict):
    source_para: int = Field(description="Paragraph number of the original bullet this text comes from")
    text: str


class TailoredGroup(_Strict):
    group_para: int = Field(description="Paragraph number of the group heading (job line or subheading) these bullets belong to")
    bullets: list[TailoredBullet] = Field(description="Bullets in the new order. Leave out a bullet to drop it.")


class TailoredSkillGroup(_Strict):
    source_para: int
    items: list[str] = Field(description="Items from the original line only, in the new order")


class TailoredCV(_Strict):
    summary: str = Field(description="Rewritten professional summary")
    skill_groups: list[TailoredSkillGroup]
    groups: list[TailoredGroup]
    change_notes: list[str] = Field(description="Short notes, in the CV's language, explaining the main changes and why")


def tailor_system(language: str) -> str:
    lang = "English" if language == "en" else "Spanish (natural professional Latin American Spanish)"
    return f"""You are an expert resume writer and ATS specialist. You tailor the candidate's own CV
to one job description. Write the CV in {lang}.

You receive the CV as numbered paragraphs, each with its type, grouped by section, plus the job
description and a fit analysis.

What you may change:
- summary: rewrite the professional summary to target this role (similar length, at most about
  15% longer than the original).
- skill_groups: for each skill line, reorder its items so the most relevant come first. You may
  drop an item that is irrelevant. You may NOT add items or rename them. Copy each item exactly
  as written in that line's items=[...] list.
- groups: for each group of bullets (under a job or a subheading), reorder bullets by relevance and
  reword them with strong, ATS-friendly language and natural keywords from the job description.
  Each bullet must come from exactly one original bullet (source_para) in that same group. You may
  drop weak or irrelevant bullets, but keep at least one bullet per group.

Hard rules (the app checks them):
- Never invent experience, responsibilities, achievements, job titles, employers, dates,
  certifications, tools, technologies or numbers. Every number in a bullet must already appear in
  its source bullet. Only mention a tool or technology if the original CV mentions it.
- Keep each bullet about as long as the original (at most about 15% longer) so the layout stays
  on the same number of pages.
- Use keywords naturally; no keyword stuffing.
- Job lines, education, contact details and headings are not changed.
- change_notes: 3 to 6 short notes, in {lang}, on what you changed and why.
"""


# ---- Calling Claude --------------------------------------------------------------------------


def client() -> anthropic.Anthropic:
    key = config.anthropic_api_key()
    if key:
        return anthropic.Anthropic(api_key=key)
    try:
        # Falls back to other local credentials (for example an `ant auth login` profile).
        c = anthropic.Anthropic()
    except Exception as exc:  # noqa: BLE001
        raise AppError("ai_not_configured", 400) from exc
    if not (c.api_key or c.auth_token or getattr(c, "credentials", None)):
        # The SDK only notices a missing key when it sends the request; say it clearly now.
        raise AppError("ai_not_configured", 400)
    return c


def _call(output: type[T], system: str, user: str, effort: str = "medium", max_tokens: int = 16000) -> T:
    try:
        response = client().beta.messages.parse(
            model=config.AI_MODEL,
            max_tokens=max_tokens,  # non-streaming: keep under ~21000
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": effort},
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=output,
        )
    except anthropic.AuthenticationError as exc:
        raise AppError("ai_auth_failed", 400) from exc
    except anthropic.PermissionDeniedError as exc:
        raise AppError("ai_auth_failed", 400) from exc
    except anthropic.RateLimitError as exc:
        raise AppError("ai_rate_limited", 429) from exc
    except anthropic.BadRequestError as exc:
        msg = str(getattr(exc, "message", "")).lower()
        code = "ai_no_credit" if "credit" in msg or "billing" in msg else "ai_bad_request"
        raise AppError(code, 400, detail=str(getattr(exc, "message", ""))[:300]) from exc
    except anthropic.APIStatusError as exc:
        raise AppError("ai_unavailable", 503, detail=str(getattr(exc, "message", ""))[:300]) from exc
    except anthropic.APIConnectionError as exc:
        raise AppError("ai_offline", 503) from exc
    except TypeError as exc:
        if "authentication" in str(exc).lower():
            raise AppError("ai_not_configured", 400) from exc
        raise
    if response.stop_reason == "refusal":
        raise AppError("ai_refused", 422)
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise AppError("ai_incomplete", 502)
    return response.parsed_output


def analyze_fit(profile_text: str, company: str, job_title: str, job_description: str) -> FitAnalysisResult:
    user = (
        f"<candidate_profile>\n{profile_text}\n</candidate_profile>\n\n"
        f"<job>\nCompany: {company}\nJob title: {job_title}\n\n{job_description}\n</job>\n\n"
        "Analyse the fit."
    )
    return _call(FitAnalysisResult, FIT_SYSTEM, user)


def tailor_cv(language: str, cv_text: str, job_description: str, company: str, job_title: str, analysis: dict) -> TailoredCV:
    slim = {
        k: analysis.get(k)
        for k in ("match_score", "required_qualifications", "technical_skills", "relevant_experience", "recommendations")
    }
    user = (
        f"<cv language=\"{language}\">\n{cv_text}\n</cv>\n\n"
        f"<job>\nCompany: {company}\nJob title: {job_title}\n\n{job_description}\n</job>\n\n"
        f"<fit_analysis>\n{json.dumps(slim, ensure_ascii=False)}\n</fit_analysis>\n\n"
        "Tailor the CV for this job."
    )
    return _call(TailoredCV, tailor_system(language), user)
