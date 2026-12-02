"""Master CV storage. Originals are write-once: stored read-only with a checksum, never
modified or deleted. Replacing a master adds a new row and archives the previous one."""
from __future__ import annotations

import hashlib
import io
import os
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .cv_map import map_file
from .errors import AppError
from .models import CVParagraph, MasterCV

ALLOWED = {".docx": "docx", ".pdf": "pdf"}
DOCX_MAGIC = b"PK\x03\x04"
PDF_MAGIC = b"%PDF"


def _detect_type(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED:
        raise AppError("unsupported_file", 415)
    ftype = ALLOWED[ext]
    if ftype == "docx" and not data.startswith(DOCX_MAGIC):
        raise AppError("corrupt_file", 422)
    if ftype == "pdf" and not data.startswith(PDF_MAGIC):
        raise AppError("corrupt_file", 422)
    if ftype == "docx":
        import docx

        try:
            docx.Document(io.BytesIO(data))
        except Exception as exc:  # noqa: BLE001 - any parse failure means an unusable file
            raise AppError("corrupt_file", 422) from exc
    return ftype


def master_path(m: MasterCV) -> Path:
    return config.MASTERS_DIR / m.stored_filename


def active_master(db: Session, user_id: int, language: str) -> MasterCV | None:
    return db.scalars(
        select(MasterCV).where(MasterCV.user_id == user_id, MasterCV.language == language, MasterCV.is_active)
    ).first()


def save_master(db: Session, user_id: int, language: str, filename: str, data: bytes) -> MasterCV:
    if language not in ("en", "es"):
        raise AppError("bad_language", 422)
    if not data:
        raise AppError("empty_file", 422)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise AppError("file_too_large", 413)
    ftype = _detect_type(filename, data)

    config.ensure_dirs()
    stored = f"{language}-{uuid.uuid4().hex}.{ftype}"
    path = config.MASTERS_DIR / stored
    with open(path, "xb") as fh:  # "x": never overwrite an existing file
        fh.write(data)
    os.chmod(path, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)  # read-only on disk

    try:
        mapped = map_file(path, ftype)
    except Exception as exc:  # noqa: BLE001
        _discard(path)
        raise AppError("could_not_read", 422) from exc
    try:
        return _record(db, user_id, language, filename, data, ftype, stored, mapped)
    except Exception:
        db.rollback()
        _discard(path)
        raise


def _discard(path: Path) -> None:
    """Remove a file that was never recorded (failed upload). Recorded masters are never removed."""
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        path.unlink()
    except OSError:
        pass


def _record(db: Session, user_id: int, language: str, filename: str, data: bytes, ftype: str, stored: str, mapped):
    previous = active_master(db, user_id, language)
    if previous:
        previous.is_active = False
        previous.archived_at = datetime.now(timezone.utc)

    master = MasterCV(
        user_id=user_id,
        language=language,
        original_filename=Path(filename).name[:500],
        stored_filename=stored,
        file_type=ftype,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
    )
    master.paragraphs = [
        CVParagraph(index=m.index, text=m.text, role=m.role, section=m.section, detected_role=m.role) for m in mapped
    ]
    db.add(master)
    db.commit()
    return master


def verify_integrity(m: MasterCV) -> bool:
    path = master_path(m)
    if not path.exists():
        return False
    return hashlib.sha256(path.read_bytes()).hexdigest() == m.sha256
