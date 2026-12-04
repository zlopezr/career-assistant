from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..jobs import (
    INDEED_DOMAINS,
    analyze_lead,
    clean_url,
    detect_portal,
    find_duplicate,
    keyword_suggestions,
    lead_to_application,
    own_lead,
    search_links,
)
from ..models import JobLead, User, UserSettings

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

Portal = Literal["linkedin", "indeed", "workana", "getonboard", "torre", "other"]


def _lead_out(lead: JobLead) -> dict:
    return {
        "id": lead.id,
        "title": lead.title,
        "company": lead.company,
        "location": lead.location,
        "portal": lead.portal,
        "url": lead.url,
        "description": lead.description,
        "status": lead.status,
        "match_score": lead.match_score,
        "analysis": lead.analysis,
        "analyzed_at": lead.analyzed_at.isoformat() if lead.analyzed_at else None,
        "application_id": lead.application_id,
        "created_at": lead.created_at.isoformat(),
    }


@router.get("/links")
def links(
    keywords: str,
    location: str = "",
    remote: bool = False,
    country: str = "co",
    recent: bool = True,
    user: User = Depends(current_user),
) -> dict:
    return {"links": search_links(keywords, location, remote, country, recent), "countries": list(INDEED_DOMAINS)}


@router.get("/suggestions")
def suggestions(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return keyword_suggestions(db, user.id)


@router.get("/leads")
def list_leads(
    status: Literal["new", "saved", "discarded", "applied"] | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    q = select(JobLead).where(JobLead.user_id == user.id)
    if status:
        q = q.where(JobLead.status == status)
    rows = db.scalars(q.order_by(JobLead.created_at.desc())).all()
    # Best matches first; offers not scored yet go last.
    rows = sorted(rows, key=lambda r: -1 if r.match_score is None else r.match_score, reverse=True)
    return [_lead_out(r) for r in rows]


class LeadIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    company: str = Field(min_length=1, max_length=300)
    location: str = Field(default="", max_length=300)
    portal: Portal | None = None
    url: str = Field(default="", max_length=2000)
    description: str = Field(min_length=50, max_length=60000)


@router.post("/leads")
def create_lead(body: LeadIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    url = clean_url(body.url)
    dup = find_duplicate(db, user.id, url)
    if dup:
        return {**_lead_out(dup), "duplicate": True}
    lead = JobLead(
        user_id=user.id,
        title=body.title.strip(),
        company=body.company.strip(),
        location=body.location.strip(),
        portal=body.portal or (detect_portal(url) if url else "other"),
        url=url,
        description=body.description.strip(),
        status="new",
    )
    db.add(lead)
    db.commit()
    return {**_lead_out(lead), "duplicate": False}


@router.post("/leads/{lead_id}/analyze")
def analyze(lead_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _lead_out(analyze_lead(db, own_lead(db, user.id, lead_id)))


class LeadStatusIn(BaseModel):
    status: Literal["new", "saved", "discarded"]


@router.patch("/leads/{lead_id}")
def set_status(lead_id: int, body: LeadStatusIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    lead = own_lead(db, user.id, lead_id)
    if lead.status != "applied":  # an offer already turned into an application keeps that status
        lead.status = body.status
        db.commit()
    return _lead_out(lead)


class ApplyIn(BaseModel):
    language: Literal["en", "es", "both"] | None = None


@router.post("/leads/{lead_id}/apply")
def apply(lead_id: int, body: ApplyIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    lead = own_lead(db, user.id, lead_id)
    settings = db.get(UserSettings, user.id)
    language = body.language or (settings.default_application_language if settings else None) or "both"
    a = lead_to_application(db, lead, language)
    return {"application_id": a.id, "lead": _lead_out(lead)}
