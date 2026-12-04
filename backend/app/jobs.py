"""Job search: links to job portals and offers the user found there.

The app does not read LinkedIn, Indeed or Workana by itself (that can break at any time and may
go against their terms of use). It builds search links that open in the browser; the user picks
an offer, pastes its text here, and the app scores it with the same fit analysis used for
applications.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urlencode, urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ai, config
from .applications import profile_text
from .errors import AppError
from .models import Application, FitAnalysis, JobLead, ProfileItem

# Indeed has one site per country.
INDEED_DOMAINS = {
    "co": "co.indeed.com",
    "mx": "mx.indeed.com",
    "es": "es.indeed.com",
    "ar": "ar.indeed.com",
    "cl": "cl.indeed.com",
    "pe": "pe.indeed.com",
    "us": "www.indeed.com",
    "uk": "uk.indeed.com",
}


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def search_links(keywords: str, location: str = "", remote: bool = False, country: str = "co", recent: bool = True) -> list[dict]:
    """Search pages on each portal for these keywords. Nothing is fetched: these are plain links."""
    keywords = " ".join(keywords.split())
    location = " ".join(location.split())
    if not keywords:
        raise AppError("keywords_required", 422)
    if country not in INDEED_DOMAINS:
        raise AppError("invalid_input", 422)

    li: dict[str, str] = {"keywords": keywords}
    if location:
        li["location"] = location
    if remote:
        li["f_WT"] = "2"  # LinkedIn "Remote" filter
    if recent:
        li["f_TPR"] = "r604800"  # posted in the last 7 days

    ind: dict[str, str] = {"q": keywords}
    if location:
        ind["l"] = location
    if remote:
        ind["sc"] = "0kf:attr(DSQF7);"  # Indeed "Remote" filter
    if recent:
        ind["fromage"] = "7"

    return [
        {"portal": "linkedin", "url": "https://www.linkedin.com/jobs/search/?" + urlencode(li)},
        {"portal": "indeed", "url": f"https://{INDEED_DOMAINS[country]}/jobs?" + urlencode(ind)},
        # Workana is a freelance marketplace: projects are remote, so location does not apply.
        {"portal": "workana", "url": "https://www.workana.com/jobs?" + urlencode({"query": keywords})},
        # Get on Board (tech jobs in Latin America) has one page per search term: /empleos-<term>.
        {"portal": "getonboard", "url": f"https://www.getonbrd.com/empleos-{_slug(keywords)}"},
        # Torre's search page does not take keywords in the link: the user types them there.
        {"portal": "torre", "url": "https://torre.ai/app/search-job"},
    ]


def keyword_suggestions(db: Session, user_id: int) -> dict:
    """Job titles and skills taken from the user's own profile, to start a search."""
    items = db.scalars(select(ProfileItem).where(ProfileItem.user_id == user_id).order_by(ProfileItem.position)).all()
    titles: list[str] = []
    skills: list[str] = []
    for it in items:
        if it.role == "headline":
            for t in (it.text_en, it.text_es):
                if t and t.strip() and t.strip() not in titles:
                    titles.append(t.strip())
        elif it.role == "skill_group" and len(skills) < 8:
            for fields in (it.fields_en, it.fields_es):
                if fields and fields.get("items"):
                    for s in fields["items"][:3]:
                        if s not in skills and len(skills) < 8:
                            skills.append(s)
                    break
    return {"titles": titles, "skills": skills}


def detect_portal(url: str) -> str:
    host = urlparse(url).hostname or ""
    for portal, host_part in (("linkedin", "linkedin"), ("indeed", "indeed"), ("workana", "workana"), ("getonboard", "getonbrd"), ("torre", "torre.ai")):
        if host_part in host:
            return portal
    return "other"


def clean_url(url: str | None) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise AppError("bad_url", 422)
    return url


def own_lead(db: Session, user_id: int, lead_id: int) -> JobLead:
    lead = db.get(JobLead, lead_id)
    if not lead or lead.user_id != user_id:
        raise AppError("not_found", 404)
    return lead


def find_duplicate(db: Session, user_id: int, url: str) -> JobLead | None:
    if not url:
        return None
    return db.scalars(select(JobLead).where(JobLead.user_id == user_id, JobLead.url == url)).first()


def analyze_lead(db: Session, lead: JobLead) -> JobLead:
    """Same fit analysis as for applications: only facts from the profile, never invented."""
    result = ai.analyze_fit(profile_text(db, lead.user_id), lead.company, lead.title, lead.description)
    lead.match_score = max(0, min(100, result.match_score))
    lead.analysis = result.model_dump()
    lead.model = config.AI_MODEL
    lead.prompt_version = config.PROMPT_VERSION
    lead.analyzed_at = datetime.now(timezone.utc)
    db.commit()
    return lead


def lead_to_application(db: Session, lead: JobLead, language: str) -> Application:
    """Turn an offer into an application. Its analysis is copied, so Claude is not called again."""
    if lead.application_id:
        existing = db.get(Application, lead.application_id)
        if existing:
            return existing
    notes = f"{lead.url}\n" if lead.url else ""
    a = Application(
        user_id=lead.user_id,
        company=lead.company,
        job_title=lead.title,
        job_description=lead.description,
        language=language,
        status="preparing_cv",
        notes=notes,
    )
    db.add(a)
    db.flush()
    if lead.analysis and lead.match_score is not None:
        db.add(
            FitAnalysis(
                application_id=a.id,
                version=1,
                match_score=lead.match_score,
                data=lead.analysis,
                model=lead.model or config.AI_MODEL,
                prompt_version=lead.prompt_version or config.PROMPT_VERSION,
            )
        )
    lead.application_id = a.id
    lead.status = "applied"
    db.commit()
    return a
