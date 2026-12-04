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

# ---- AI (Claude) ----------------------------------------------------------------------------
ENV_FILE = PROJECT_ROOT / ".env"  # local secrets file, git-ignored
AI_MODEL = os.environ.get("CA_AI_MODEL", "claude-opus-5-5")
PROMPT_VERSION = "2026-12-03.2"


def read_env_file() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_FILE.exists():
        # utf-8-sig: a .env saved with Notepad starts with a BOM, which would hide the first key.
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def write_env_value(key: str, value: str) -> None:
    values = read_env_file()
    values[key] = value
    ENV_FILE.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass


def anthropic_api_key() -> str | None:
    """The key saved on this PC (.env) wins; otherwise the environment, if any."""
    return read_env_file().get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or None
