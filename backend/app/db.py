from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal: sessionmaker[Session] | None = None


def init_engine(url: str | None = None):
    """Create the engine (called at startup and by tests with a temp database)."""
    global _engine, _SessionLocal
    config.ensure_dirs()
    url = url or f"sqlite:///{config.DB_PATH}"
    _engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(_engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    from . import coach_models, models  # noqa: F401  (register tables)

    Base.metadata.create_all(_engine)
    models.install_triggers(_engine)
    return _engine


def get_db() -> Iterator[Session]:
    assert _SessionLocal is not None, "init_engine() was not called"
    db = _SessionLocal()
    try:
        yield db
    finally:
        db.close()
