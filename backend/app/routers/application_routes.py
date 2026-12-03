from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ai, config
from ..applications import (
    app_dir,
    approve,
    edit_resume,
    extract_job_text,
    generate_resume,
    latest_analysis,
    own_application,
    own_resume,
    run_analysis,
)
from ..auth import current_user
from ..db import get_db
from ..errors import AppError
from ..models import Application, FitAnalysis, MasterCV, ResumeVersion, User
from ..tailoring import comparison, structure

router = APIRouter(prefix="/api", tags=["applications"])


# ---- AI connection -----------------------------------------------------------------------------


@router.get("/ai/status")
def ai_status(user: User = Depends(current_user)) -> dict:
    key = config.anthropic_api_key()
    return {"configured": bool(key), "key_hint": f"…{key[-4:]}" if key else None, "model": config.AI_MODEL}


class KeyIn(BaseModel):
    api_key: str = Field(min_length=20, max_length=300)


@router.put("/ai/key")
def save_key(body: KeyIn, user: User = Depends(current_user)) -> dict:
    key = body.api_key.strip()
    if not key.startswith("sk-ant-") or any(c.isspace() for c in key):
        raise AppError("bad_api_key_format", 422)
    config.write_env_value("ANTHROPIC_API_KEY", key)
    return ai_status(user)


@router.post("/ai/test")
def test_key(user: User = Depends(current_user)) -> dict:
    import anthropic

    try:
        ai.client().models.retrieve(config.AI_MODEL)
    except anthropic.AuthenticationError as exc:
        raise AppError("ai_auth_failed", 400) from exc
    except anthropic.PermissionDeniedError as exc:
        raise AppError("ai_auth_failed", 400) from exc
    except anthropic.APIConnectionError as exc:
        raise AppError("ai_offline", 503) from exc
    except anthropic.APIStatusError as exc:
        raise AppError("ai_unavailable", 503) from exc
    return {"ok": True}


# ---- Applications ------------------------------------------------------------------------------


class ApplicationIn(BaseModel):
    company: str = Field(min_length=1, max_length=300)
    job_title: str = Field(min_length=1, max_length=300)
    job_description: str = Field(min_length=50, max_length=60000)
    language: Literal["en", "es", "both"] = "both"
    job_description_filename: str | None = None


def _resume_out(r: ResumeVersion) -> dict:
    return {
        "id": r.id,
        "language": r.language,
        "version": r.version,
        "status": r.status,
        "origin": r.origin,
        "based_on_id": r.based_on_id,
        "warnings": r.warnings,
        "change_notes": r.change_notes,
        "has_pdf": bool(r.pdf_filename),
        "pdf_error": r.pdf_error,
        "page_count": r.page_count,
        "created_at": r.created_at.isoformat(),
        "approved_at": r.approved_at.isoformat() if r.approved_at else None,
    }


def _analysis_out(f: FitAnalysis | None) -> dict | None:
    if not f:
        return None
    return {"id": f.id, "version": f.version, "match_score": f.match_score, "data": f.data, "created_at": f.created_at.isoformat()}


def _application_out(db: Session, a: Application, full: bool = True) -> dict:
    out = {
        "id": a.id,
        "company": a.company,
        "job_title": a.job_title,
        "language": a.language,
        "status": a.status,
        "created_at": a.created_at.isoformat(),
    }
    latest = latest_analysis(db, a.id)
    out["match_score"] = latest.match_score if latest else None
    if full:
        out["job_description"] = a.job_description
        out["job_description_filename"] = a.job_description_filename
        out["notes"] = a.notes
        out["analysis"] = _analysis_out(latest)
        out["analysis_versions"] = [
            {"version": f.version, "match_score": f.match_score, "created_at": f.created_at.isoformat()}
            for f in db.scalars(select(FitAnalysis).where(FitAnalysis.application_id == a.id).order_by(FitAnalysis.version.desc()))
        ]
        resumes = db.scalars(
            select(ResumeVersion).where(ResumeVersion.application_id == a.id).order_by(ResumeVersion.version.desc())
        ).all()
        out["resumes"] = {lang: [_resume_out(r) for r in resumes if r.language == lang] for lang in ("en", "es")}
    return out


@router.post("/jd/extract")
async def jd_extract(file: UploadFile = File(...), user: User = Depends(current_user)) -> dict:
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    return {"text": extract_job_text(file.filename or "", data), "filename": file.filename}


@router.get("/applications")
def list_applications(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.created_at.desc())).all()
    return [_application_out(db, a, full=False) for a in rows]


@router.post("/applications")
def create_application(body: ApplicationIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = Application(
        user_id=user.id,
        company=body.company.strip(),
        job_title=body.job_title.strip(),
        job_description=body.job_description.strip(),
        job_description_filename=body.job_description_filename,
        language=body.language,
        status="preparing_cv",
    )
    db.add(a)
    db.commit()
    return _application_out(db, a)


@router.get("/applications/{application_id}")
def get_application(application_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _application_out(db, own_application(db, user.id, application_id))


@router.post("/applications/{application_id}/analyze")
def analyze(application_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = own_application(db, user.id, application_id)
    run_analysis(db, a)
    return _application_out(db, a)


class TailorIn(BaseModel):
    languages: list[Literal["en", "es"]] | None = None


@router.post("/applications/{application_id}/tailor")
def tailor(application_id: int, body: TailorIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = own_application(db, user.id, application_id)
    languages = body.languages or (["en", "es"] if a.language == "both" else [a.language])
    for lang in languages:
        generate_resume(db, a, lang)
    return _application_out(db, a)


# ---- Resume versions ---------------------------------------------------------------------------


@router.get("/resumes/{resume_id}")
def get_resume(resume_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    r, a = own_resume(db, user.id, resume_id)
    master = db.get(MasterCV, r.source_master_id)
    assert master is not None
    st = structure(master)
    out = _resume_out(r)
    out["application_id"] = a.id
    out["content"] = r.content
    out["comparison"] = comparison(r.content, st)
    out["master_id"] = master.id
    return out


class EditBullet(BaseModel):
    source_para: int
    text: str


class EditGroup(BaseModel):
    group_para: int
    bullets: list[EditBullet]


class EditSkill(BaseModel):
    para: int
    items: list[str]


class EditSummary(BaseModel):
    text: str


class EditIn(BaseModel):
    summary: EditSummary | None = None
    skills: list[EditSkill] = []
    groups: list[EditGroup] = []


@router.post("/resumes/{resume_id}/edit")
def edit(resume_id: int, body: EditIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    r, a = own_resume(db, user.id, resume_id)
    new = edit_resume(db, r, a, body.model_dump())
    return get_resume(new.id, user, db)


class ApproveIn(BaseModel):
    acknowledge_warnings: bool = False


@router.post("/resumes/{resume_id}/approve")
def approve_resume(resume_id: int, body: ApproveIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    r, _ = own_resume(db, user.id, resume_id)
    approve(db, r, body.acknowledge_warnings)
    return get_resume(r.id, user, db)


def _file(r: ResumeVersion, fmt: str):
    name = r.pdf_filename if fmt == "pdf" else r.docx_filename
    if not name:
        raise AppError("pdf_unavailable" if fmt == "pdf" else "file_missing", 404)
    path = app_dir(r.application_id) / name
    if not path.exists():
        raise AppError("file_missing", 410)
    return path


@router.get("/resumes/{resume_id}/preview.pdf")
def preview(resume_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r, _ = own_resume(db, user.id, resume_id)
    return FileResponse(_file(r, "pdf"), media_type="application/pdf", content_disposition_type="inline")


@router.get("/resumes/{resume_id}/download/{fmt}")
def download(resume_id: int, fmt: Literal["pdf", "docx"], user: User = Depends(current_user), db: Session = Depends(get_db)):
    r, a = own_resume(db, user.id, resume_id)
    # Business rule: you always review and approve before downloading.
    if r.status != "approved":
        raise AppError("not_approved", 409)
    safe = "".join(c if c.isalnum() or c in "-_ " else "_" for c in f"CV {a.company} {a.job_title} {r.language.upper()} v{r.version}").strip()
    return FileResponse(_file(r, fmt), filename=f"{safe}.{fmt}")
