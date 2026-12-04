"""Database tables for Phase 1 (foundation).

Every table that holds personal data carries user_id, so more accounts can be added later
without changing the schema.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


LANGUAGES = ("en", "es")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UserSettings(Base):
    __tablename__ = "user_settings"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    ui_language: Mapped[str] = mapped_column(String(2), default="es")
    default_application_language: Mapped[str] = mapped_column(String(4), default="both")
    english_level: Mapped[str] = mapped_column(String(2), default="B1")


class MasterCV(Base):
    """An uploaded original CV. The file is write-once: replacing it adds a new row."""

    __tablename__ = "master_cvs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(2))
    original_filename: Mapped[str] = mapped_column(String(500))
    stored_filename: Mapped[str] = mapped_column(String(200), unique=True)
    file_type: Mapped[str] = mapped_column(String(10))  # docx | pdf
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    map_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)

    paragraphs: Mapped[list[CVParagraph]] = relationship(
        back_populates="master", order_by="CVParagraph.index", cascade="all, delete-orphan"
    )


# Paragraph roles found in a CV. "section" holds which CV section the paragraph belongs to.
ROLES = (
    "name",
    "headline",
    "contact",
    "section_heading",
    "summary",
    "skill_group",
    "job_header",
    "subheading",
    "bullet",
    "labeled_bullet",
    "text",
    "blank",
)
SECTIONS = ("header", "summary", "skills", "experience", "projects", "education", "certifications", "languages", "other")


class CVParagraph(Base):
    """Which paragraph of a master DOCX holds which piece of content (the paragraph map)."""

    __tablename__ = "cv_paragraphs"
    __table_args__ = (UniqueConstraint("master_id", "index"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    master_id: Mapped[int] = mapped_column(ForeignKey("master_cvs.id", ondelete="CASCADE"), index=True)
    index: Mapped[int] = mapped_column(Integer)  # position among the document body paragraphs
    text: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(30))
    section: Mapped[str] = mapped_column(String(30))
    detected_role: Mapped[str] = mapped_column(String(30))  # what the app guessed, kept for reference

    master: Mapped[MasterCV] = relationship(back_populates="paragraphs")


class ProfileItem(Base):
    """One fact of the professional profile, with its English and Spanish wording side by side."""

    __tablename__ = "profile_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    section: Mapped[str] = mapped_column(String(30))
    role: Mapped[str] = mapped_column(String(30))
    position: Mapped[int] = mapped_column(Integer)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("profile_items.id", ondelete="CASCADE"), nullable=True)
    text_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    text_es: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Structured fields parsed from the text (company, title, dates, label, items...), per language.
    fields_en: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    fields_es: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_para_en: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_para_es: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_master_en: Mapped[int | None] = mapped_column(ForeignKey("master_cvs.id"), nullable=True)
    source_master_es: Mapped[int | None] = mapped_column(ForeignKey("master_cvs.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProfileItemRevision(Base):
    """History of every edit to a profile item."""

    __tablename__ = "profile_item_revisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)  # kept even if the item is later rebuilt
    text_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    text_es: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str] = mapped_column(String(30))  # created | edited | rebuilt
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---- Phase 2: applications, fit analysis, tailored resumes -------------------------------------

APPLICATION_STATUSES = (
    "interested",
    "preparing_cv",
    "applied",
    "recruiter_contacted",
    "interview_scheduled",
    "technical_interview",
    "final_interview",
    "offer_received",
    "rejected",
    "withdrawn",
)


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    company: Mapped[str] = mapped_column(String(300))
    job_title: Mapped[str] = mapped_column(String(300))
    job_description: Mapped[str] = mapped_column(Text)
    job_description_filename: Mapped[str | None] = mapped_column(String(500), nullable=True)
    language: Mapped[str] = mapped_column(String(4))  # en | es | both
    status: Mapped[str] = mapped_column(String(30), default="preparing_cv")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FitAnalysis(Base):
    """A job fit analysis. Re-running adds a new version; older ones are kept."""

    __tablename__ = "fit_analyses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    match_score: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ResumeVersion(Base):
    """One version of a tailored CV for one application and language.

    Append-only: edits create a new version. An approved version is locked by a database rule."""

    __tablename__ = "resume_versions"
    __table_args__ = (UniqueConstraint("application_id", "language", "version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(2))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="draft")  # draft | approved
    content: Mapped[dict] = mapped_column(JSON)  # tailored content keyed to master paragraphs
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    change_notes: Mapped[list] = mapped_column(JSON, default=list)
    source_master_id: Mapped[int] = mapped_column(ForeignKey("master_cvs.id"))
    based_on_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    origin: Mapped[str] = mapped_column(String(10))  # ai | edit
    docx_filename: Mapped[str] = mapped_column(String(300))
    pdf_filename: Mapped[str | None] = mapped_column(String(300), nullable=True)
    pdf_error: Mapped[str | None] = mapped_column(String(50), nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def install_triggers(engine) -> None:
    """Database-level guards: a master CV row can never be deleted or have its file swapped."""
    stmts = [
        """
        CREATE TRIGGER IF NOT EXISTS master_cvs_no_delete
        BEFORE DELETE ON master_cvs
        BEGIN SELECT RAISE(ABORT, 'master CVs cannot be deleted'); END;
        """,
        """
        CREATE TRIGGER IF NOT EXISTS master_cvs_immutable_file
        BEFORE UPDATE OF stored_filename, sha256, size_bytes, language, file_type, original_filename, user_id
        ON master_cvs
        BEGIN SELECT RAISE(ABORT, 'master CV files are write-once'); END;
        """,
        """
        CREATE TRIGGER IF NOT EXISTS resume_approved_locked
        BEFORE UPDATE ON resume_versions WHEN OLD.status = 'approved'
        BEGIN SELECT RAISE(ABORT, 'approved resume versions are locked'); END;
        """,
        """
        CREATE TRIGGER IF NOT EXISTS resume_approved_no_delete
        BEFORE DELETE ON resume_versions WHEN OLD.status = 'approved'
        BEGIN SELECT RAISE(ABORT, 'approved resume versions cannot be deleted'); END;
        """,
    ]
    with engine.begin() as conn:
        for s in stmts:
            conn.execute(text(s))


# ---- Job search: offers found on job portals ---------------------------------------------------

JOB_PORTALS = ("linkedin", "indeed", "workana", "getonboard", "torre", "other")
LEAD_STATUSES = ("new", "saved", "discarded", "applied")


class JobLead(Base):
    """A job offer the user found on a portal and pasted into the app.

    The app never reads job portals by itself: the text and link always come from the user."""

    __tablename__ = "job_leads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    company: Mapped[str] = mapped_column(String(300))
    location: Mapped[str] = mapped_column(String(300), default="")
    portal: Mapped[str] = mapped_column(String(20), default="other")
    url: Mapped[str] = mapped_column(String(2000), default="")
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="new")
    match_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
