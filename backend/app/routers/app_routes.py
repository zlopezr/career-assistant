from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..auth import current_user
from ..db import get_db
from ..errors import AppError
from ..masters import active_master, master_path, save_master, verify_integrity
from ..models import ROLES, SECTIONS, CVParagraph, MasterCV, ProfileItem, ProfileItemRevision, User, UserSettings
from ..profile import build_profile, structured, update_item

router = APIRouter(prefix="/api", tags=["app"])


# ---- Settings --------------------------------------------------------------------------------


class SettingsIn(BaseModel):
    ui_language: Literal["en", "es"] | None = None
    default_application_language: Literal["en", "es", "both"] | None = None
    english_level: Literal["A2", "B1", "B2", "C1"] | None = None


@router.get("/settings")
def get_settings(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    s = db.get(UserSettings, user.id) or UserSettings(user_id=user.id)
    return {
        "ui_language": s.ui_language or "es",
        "default_application_language": s.default_application_language or "both",
        "english_level": s.english_level or "B1",
    }


@router.put("/settings")
def put_settings(body: SettingsIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    s = db.get(UserSettings, user.id)
    if s is None:
        s = UserSettings(user_id=user.id)
        db.add(s)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(s, k, v)
    db.commit()
    return get_settings(user, db)


# ---- Master CVs ------------------------------------------------------------------------------


def _master_out(m: MasterCV) -> dict:
    return {
        "id": m.id,
        "language": m.language,
        "original_filename": m.original_filename,
        "file_type": m.file_type,
        "size_bytes": m.size_bytes,
        "uploaded_at": m.uploaded_at.isoformat(),
        "is_active": m.is_active,
        "archived_at": m.archived_at.isoformat() if m.archived_at else None,
        "map_confirmed": m.map_confirmed,
        "intact": verify_integrity(m),
        "format_preservable": m.file_type == "docx",
    }


def _own_master(db: Session, user: User, master_id: int) -> MasterCV:
    m = db.get(MasterCV, master_id)
    if not m or m.user_id != user.id:
        raise AppError("not_found", 404)
    return m


@router.get("/masters")
def list_masters(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(MasterCV).where(MasterCV.user_id == user.id).order_by(MasterCV.uploaded_at.desc())).all()
    return {
        "active": {lang: (_master_out(m) if (m := active_master(db, user.id, lang)) else None) for lang in ("en", "es")},
        "history": [_master_out(m) for m in rows if not m.is_active],
    }


@router.post("/masters/{language}")
async def upload_master(
    language: str, file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    m = save_master(db, user.id, language, file.filename or "cv", data)
    return _master_out(m)


@router.get("/masters/{master_id}/file")
def download_master(master_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = _own_master(db, user, master_id)
    path = master_path(m)
    if not path.exists():
        raise AppError("file_missing", 410)
    return FileResponse(path, filename=m.original_filename)


@router.get("/masters/{master_id}/map")
def get_map(master_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    m = _own_master(db, user, master_id)
    return {
        "master": _master_out(m),
        "roles": list(ROLES),
        "sections": list(SECTIONS),
        "paragraphs": [
            {"index": p.index, "text": p.text, "role": p.role, "section": p.section, "detected_role": p.detected_role}
            for p in m.paragraphs
        ],
    }


class ParagraphFix(BaseModel):
    index: int
    role: str
    section: str


class MapFixIn(BaseModel):
    paragraphs: list[ParagraphFix]


@router.put("/masters/{master_id}/map")
def fix_map(master_id: int, body: MapFixIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    m = _own_master(db, user, master_id)
    by_index = {p.index: p for p in m.paragraphs}
    for fix in body.paragraphs:
        if fix.role not in ROLES or fix.section not in SECTIONS:
            raise AppError("bad_label", 422)
        p: CVParagraph | None = by_index.get(fix.index)
        if p is None:
            raise AppError("not_found", 404)
        p.role, p.section = fix.role, fix.section
    m.map_confirmed = False
    db.commit()
    return get_map(master_id, user, db)


@router.post("/masters/{master_id}/confirm-map")
def confirm_map(master_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    m = _own_master(db, user, master_id)
    m.map_confirmed = True
    db.commit()
    return _master_out(m)


# ---- Profile ---------------------------------------------------------------------------------


def _profile_out(db: Session, user: User) -> dict:
    items = db.scalars(select(ProfileItem).where(ProfileItem.user_id == user.id)).all()
    return {
        "built": bool(items),
        "item_count": len(items),
        "unpaired_count": sum(1 for i in items if i.text_en is None or i.text_es is None),
        "sections": structured(list(items)),
    }


@router.get("/profile")
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _profile_out(db, user)


@router.post("/profile/build")
def post_build(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if not active_master(db, user.id, "en") and not active_master(db, user.id, "es"):
        raise AppError("no_master", 409)
    build_profile(db, user.id)
    return _profile_out(db, user)


class ItemIn(BaseModel):
    text_en: str | None = None
    text_es: str | None = None


@router.patch("/profile/items/{item_id}")
def patch_item(item_id: int, body: ItemIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    item = db.get(ProfileItem, item_id)
    if not item or item.user_id != user.id:
        raise AppError("not_found", 404)
    update_item(db, item, body.text_en, body.text_es)
    return {"id": item.id, "text_en": item.text_en, "text_es": item.text_es, "fields_en": item.fields_en, "fields_es": item.fields_es}


@router.get("/profile/items/{item_id}/history")
def item_history(item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(
        select(ProfileItemRevision)
        .where(ProfileItemRevision.user_id == user.id, ProfileItemRevision.item_id == item_id)
        .order_by(ProfileItemRevision.id.desc())
    ).all()
    return [
        {"text_en": r.text_en, "text_es": r.text_es, "reason": r.reason, "created_at": r.created_at.isoformat()} for r in rows
    ]


# ---- Dashboard -------------------------------------------------------------------------------


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from ..models import Application

    items = db.scalars(select(ProfileItem.id).where(ProfileItem.user_id == user.id)).all()
    apps = db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.created_at.desc())).all()
    closed = {"offer_received", "rejected", "withdrawn"}
    interviews = {"interview_scheduled", "technical_interview", "final_interview"}
    return {
        "total_applications": len(apps),
        "in_progress": sum(1 for a in apps if a.status not in closed),
        "interviews_scheduled": sum(1 for a in apps if a.status in interviews),
        "offers": sum(1 for a in apps if a.status == "offer_received"),
        "recent_applications": [
            {"id": a.id, "company": a.company, "job_title": a.job_title, "status": a.status, "created_at": a.created_at.isoformat()}
            for a in apps[:5]
        ],
        "masters": {lang: active_master(db, user.id, lang) is not None for lang in ("en", "es")},
        "profile_built": bool(items),
    }
