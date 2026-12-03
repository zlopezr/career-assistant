"""Job applications: fit analysis and tailored CV versions."""
from __future__ import annotations

import io
import os
import stat
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import ai, config, docx_writer
from .errors import AppError
from .masters import active_master, master_path
from .models import Application, FitAnalysis, MasterCV, ProfileItem, ResumeVersion
from .tailoring import Structure, cv_prompt_text, from_ai, structure, validate


def app_dir(application_id: int) -> Path:
    return config.APPLICATIONS_DIR / str(application_id)


def own_application(db: Session, user_id: int, application_id: int) -> Application:
    a = db.get(Application, application_id)
    if not a or a.user_id != user_id:
        raise AppError("not_found", 404)
    return a


def own_resume(db: Session, user_id: int, resume_id: int) -> tuple[ResumeVersion, Application]:
    r = db.get(ResumeVersion, resume_id)
    if not r:
        raise AppError("not_found", 404)
    return r, own_application(db, user_id, r.application_id)


# ---- Job description files ---------------------------------------------------------------------


def extract_job_text(filename: str, data: bytes) -> str:
    name = filename.lower()
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise AppError("file_too_large", 413)
    try:
        if name.endswith(".docx"):
            import docx

            d = docx.Document(io.BytesIO(data))
            parts = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            text = "\n".join(parts)
        elif name.endswith(".pdf"):
            import pdfplumber

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        elif name.endswith(".txt"):
            text = data.decode("utf-8", errors="replace")
        else:
            raise AppError("unsupported_file", 415)
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AppError("could_not_read", 422) from exc
    text = text.strip()
    if not text:
        raise AppError("no_text_found", 422)
    return text


# ---- Fit analysis ------------------------------------------------------------------------------


def profile_text(db: Session, user_id: int) -> str:
    items = db.scalars(select(ProfileItem).where(ProfileItem.user_id == user_id).order_by(ProfileItem.position)).all()
    if not items:
        raise AppError("no_profile", 409)
    lines = []
    for i in items:
        en = (i.text_en or "").replace("\t", "  ")
        es = (i.text_es or "").replace("\t", "  ")
        lines.append(f"- ({i.section} / {i.role}) EN: {en or '—'} | ES: {es or '—'}")
    return "\n".join(lines)


def run_analysis(db: Session, a: Application) -> FitAnalysis:
    result = ai.analyze_fit(profile_text(db, a.user_id), a.company, a.job_title, a.job_description)
    version = (db.scalar(select(func.max(FitAnalysis.version)).where(FitAnalysis.application_id == a.id)) or 0) + 1
    fa = FitAnalysis(
        application_id=a.id,
        version=version,
        match_score=max(0, min(100, result.match_score)),
        data=result.model_dump(),
        model=config.AI_MODEL,
        prompt_version=config.PROMPT_VERSION,
    )
    db.add(fa)
    db.commit()
    return fa


def latest_analysis(db: Session, application_id: int) -> FitAnalysis | None:
    return db.scalars(
        select(FitAnalysis).where(FitAnalysis.application_id == application_id).order_by(FitAnalysis.version.desc())
    ).first()


# ---- Tailored CVs ------------------------------------------------------------------------------


def _next_version(db: Session, application_id: int, language: str) -> int:
    current = db.scalar(
        select(func.max(ResumeVersion.version)).where(
            ResumeVersion.application_id == application_id, ResumeVersion.language == language
        )
    )
    return (current or 0) + 1


def master_page_count(master: MasterCV) -> int | None:
    """Pages of the original CV (converted once and cached), to warn if tailoring adds a page."""
    cache = config.DATA_DIR / "cache" / f"master-{master.id}.pdf"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        try:
            docx_writer.to_pdf(master_path(master), cache)
        except AppError:
            return None
    return docx_writer.page_count(cache)


def _build_files(db: Session, a: Application, rv: ResumeVersion, master: MasterCV, st: Structure) -> None:
    folder = app_dir(a.id)
    base = f"{rv.language}-v{rv.version}"
    docx_path = folder / f"{base}.docx"
    content = dict(rv.content)
    content["groups"] = [dict(g, original_paras=st.groups.get(g["group_para"], [])) for g in content.get("groups", [])]
    roles = {i: p.role for i, p in st.paras.items()}
    try:
        docx_writer.write_tailored(master_path(master), content, roles, docx_path)
    except Exception as exc:  # noqa: BLE001
        raise AppError("docx_failed", 500) from exc
    rv.docx_filename = docx_path.name
    pdf_path = folder / f"{base}.pdf"
    try:
        docx_writer.to_pdf(docx_path, pdf_path)
        rv.pdf_filename = pdf_path.name
        rv.page_count = docx_writer.page_count(pdf_path)
        original_pages = master_page_count(master)
        if rv.page_count and original_pages and rv.page_count > original_pages:
            rv.warnings = list(rv.warnings) + [
                {"code": "more_pages", "para": None, "detail": f"{original_pages}→{rv.page_count}"}
            ]
    except AppError as exc:
        rv.pdf_error = exc.code


def _create_version(
    db: Session, a: Application, language: str, master: MasterCV, content: dict, *, origin: str,
    change_notes: list[str], based_on: ResumeVersion | None,
) -> ResumeVersion:
    st = structure(master)
    clean, warnings = validate(content, st)
    rv = ResumeVersion(
        application_id=a.id,
        language=language,
        version=_next_version(db, a.id, language),
        status="draft",
        content=clean,
        warnings=warnings,
        change_notes=change_notes,
        source_master_id=master.id,
        based_on_id=based_on.id if based_on else None,
        origin=origin,
        docx_filename="",
        model=config.AI_MODEL if origin == "ai" else None,
        prompt_version=config.PROMPT_VERSION if origin == "ai" else None,
    )
    _build_files(db, a, rv, master, st)
    db.add(rv)
    db.commit()
    return rv


def generate_resume(db: Session, a: Application, language: str) -> ResumeVersion:
    master = active_master(db, a.user_id, language)
    if master is None:
        raise AppError("no_master_for_language", 409, detail=language)
    if master.file_type != "docx":
        raise AppError("master_not_docx", 409, detail=language)
    analysis = latest_analysis(db, a.id)
    if analysis is None:
        raise AppError("no_analysis", 409)
    tailored = ai.tailor_cv(language, cv_prompt_text(master), a.job_description, a.company, a.job_title, analysis.data)
    return _create_version(
        db, a, language, master, from_ai(tailored), origin="ai", change_notes=tailored.change_notes, based_on=None
    )


def edit_resume(db: Session, base: ResumeVersion, a: Application, content: dict) -> ResumeVersion:
    """Your edits always create a new draft version; the version you started from is kept."""
    master = db.get(MasterCV, base.source_master_id)
    assert master is not None
    return _create_version(
        db, a, base.language, master, content, origin="edit", change_notes=base.change_notes, based_on=base
    )


def approve(db: Session, rv: ResumeVersion, acknowledge_warnings: bool) -> ResumeVersion:
    if rv.status == "approved":
        return rv
    if rv.warnings and not acknowledge_warnings:
        raise AppError("warnings_not_reviewed", 409)
    rv.status = "approved"
    rv.approved_at = datetime.now(timezone.utc)
    db.commit()
    for name in (rv.docx_filename, rv.pdf_filename):
        if name:
            path = app_dir(rv.application_id) / name
            if path.exists():
                os.chmod(path, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    return rv
