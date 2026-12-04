from __future__ import annotations

import io
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import coach
from ..applications import own_application
from ..auth import current_user
from ..coach_models import InterviewPrep, PracticeSession
from ..db import get_db
from ..errors import AppError
from ..models import Application, User

router = APIRouter(prefix="/api", tags=["coach"])


def _prep_out(p: InterviewPrep | None) -> dict | None:
    if not p:
        return None
    return {
        "id": p.id, "version": p.version, "context": p.context, "english_level": p.english_level,
        "data": p.data, "created_at": p.created_at.isoformat(),
    }


def _session_out(db: Session, s: PracticeSession, full: bool = False) -> dict:
    ts = coach.turns(db, s.id)
    scores = [t.feedback["score"] for t in ts if t.feedback]
    out = {
        "id": s.id, "application_id": s.application_id, "language": s.language, "focus": s.focus,
        "english_level": s.english_level, "question_count": s.question_count, "status": s.status,
        "answered": len(scores), "average_score": round(sum(scores) / len(scores), 1) if scores else None,
        "created_at": s.created_at.isoformat(), "finished_at": s.finished_at.isoformat() if s.finished_at else None,
    }
    if full:
        a = db.get(Application, s.application_id)
        out["company"] = a.company if a else ""
        out["job_title"] = a.job_title if a else ""
        out["summary"] = s.summary
        out["turns"] = [
            {"id": t.id, "position": t.position, "role": t.role, "text": t.text, "feedback": t.feedback} for t in ts
        ]
    return out


@router.get("/coach/overview")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    apps = db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.created_at.desc())).all()
    rows = []
    for a in apps:
        prep = coach.latest_prep(db, a.id)
        sessions = db.scalar(select(func.count()).select_from(PracticeSession).where(PracticeSession.application_id == a.id))
        rows.append({
            "id": a.id, "company": a.company, "job_title": a.job_title, "status": a.status,
            "prep_version": prep.version if prep else None, "sessions": sessions or 0,
        })
    recent = db.scalars(
        select(PracticeSession).where(PracticeSession.user_id == user.id).order_by(PracticeSession.created_at.desc()).limit(10)
    ).all()
    return {"applications": rows, "recent_sessions": [_session_out(db, s) | {"company": db.get(Application, s.application_id).company} for s in recent]}


@router.get("/applications/{application_id}/interview")
def get_interview(application_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = own_application(db, user.id, application_id)
    versions = db.scalars(select(InterviewPrep).where(InterviewPrep.application_id == a.id).order_by(InterviewPrep.version.desc())).all()
    sessions = db.scalars(
        select(PracticeSession).where(PracticeSession.application_id == a.id).order_by(PracticeSession.created_at.desc())
    ).all()
    return {
        "application": {"id": a.id, "company": a.company, "job_title": a.job_title, "language": a.language},
        "prep": _prep_out(versions[0] if versions else None),
        "prep_versions": [{"version": p.version, "created_at": p.created_at.isoformat()} for p in versions],
        "sessions": [_session_out(db, s) for s in sessions],
    }


class PrepIn(BaseModel):
    context: str = Field(default="", max_length=4000)


@router.post("/applications/{application_id}/interview/prep")
def create_prep(application_id: int, body: PrepIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = own_application(db, user.id, application_id)
    coach.generate_prep(db, a, body.context)
    return get_interview(application_id, user, db)


@router.get("/applications/{application_id}/interview/prep.docx")
def prep_docx(application_id: int, lang: Literal["en", "es"] = "en", user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = own_application(db, user.id, application_id)
    prep = coach.latest_prep(db, a.id)
    if not prep:
        raise AppError("no_prep", 404)
    data = coach.prep_document(prep.data, lang, a.company, a.job_title)
    safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in f"Interview {a.company} {a.job_title} {lang.upper()}").strip()
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{safe}.docx"'},
    )


class SessionIn(BaseModel):
    application_id: int
    language: Literal["en", "es"] = "en"
    focus: Literal["mixed", "behavioral", "technical"] = "mixed"
    question_count: int = Field(default=6, ge=3, le=10)


@router.post("/coach/sessions")
def create_session(body: SessionIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = own_application(db, user.id, body.application_id)
    s = coach.start_session(db, a, body.language, body.focus, body.question_count)
    return _session_out(db, s, full=True)


@router.get("/coach/sessions/{session_id}")
def get_session(session_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _session_out(db, coach.own_session(db, user.id, session_id), full=True)


class AnswerIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


@router.post("/coach/sessions/{session_id}/answer")
def answer(session_id: int, body: AnswerIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    s = coach.own_session(db, user.id, session_id)
    coach.answer(db, s, own_application(db, user.id, s.application_id), body.text)
    return _session_out(db, s, full=True)


@router.post("/coach/sessions/{session_id}/finish")
def finish(session_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    s = coach.own_session(db, user.id, session_id)
    coach.finish(db, s, own_application(db, user.id, s.application_id))
    return _session_out(db, s, full=True)
