"""Tables for interview preparation (Phase 3). Kept apart from models.py to keep that file small."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class InterviewPrep(Base):
    """Pitches, likely questions with answers and negotiation notes for one application (versioned)."""

    __tablename__ = "interview_preps"
    __table_args__ = (UniqueConstraint("application_id", "version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    context: Mapped[str] = mapped_column(Text, default="")  # the candidate's own notes (availability, leave…)
    english_level: Mapped[str] = mapped_column(String(2))
    data: Mapped[dict] = mapped_column(JSON)
    model: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PracticeSession(Base):
    """A typed interview simulation: Claude asks, the candidate answers, each answer gets feedback."""

    __tablename__ = "practice_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(2))  # en | es
    focus: Mapped[str] = mapped_column(String(20))  # mixed | behavioral | technical
    english_level: Mapped[str] = mapped_column(String(2))
    question_count: Mapped[int] = mapped_column(Integer, default=6)
    status: Mapped[str] = mapped_column(String(10), default="active")  # active | finished
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PracticeTurn(Base):
    __tablename__ = "practice_turns"
    __table_args__ = (UniqueConstraint("session_id", "position"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("practice_sessions.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(12))  # interviewer | candidate
    text: Mapped[str] = mapped_column(Text)
    feedback: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # on candidate turns
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
