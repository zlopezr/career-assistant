"""Paths and settings. Everything lives inside the project folder on the user's PC."""
from __future__ import annotations

import os
from pathlib import Path

# backend/app/config.py -> project root is two levels up from backend/
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = Path(os.environ.get("CA_DATA_DIR", PROJECT_ROOT / "data")).resolve()
MASTERS_DIR = DATA_DIR / "masters"
APPLICATIONS_DIR = DATA_DIR / "applications"
DB_PATH = DATA_DIR / "career.db"
STATIC_DIR = Path(__file__).resolve().parent / "static"

HOST = os.environ.get("CA_HOST", "127.0.0.1")  # local only, never exposed to the network
PORT = int(os.environ.get("CA_PORT", "8765"))

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
SESSION_DAYS = 14
SESSION_COOKIE = "ca_session"


def ensure_dirs() -> None:
    for d in (DATA_DIR, MASTERS_DIR, APPLICATIONS_DIR):
        d.mkdir(parents=True, exist_ok=True)
