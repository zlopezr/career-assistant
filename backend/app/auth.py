"""Local password login. Passwords are hashed with scrypt; sessions are random tokens
stored (hashed) in the database and sent as an HttpOnly cookie."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import AuthSession, User

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt_hex), n=int(n), r=int(r), p=int(p), dklen=32
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            token_hash=_token_hash(token),
            user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=config.SESSION_DAYS),
        )
    )
    db.commit()
    return token


def end_session(db: Session, token: str | None) -> None:
    if not token:
        return
    row = db.get(AuthSession, _token_hash(token))
    if row:
        db.delete(row)
        db.commit()


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(config.SESSION_COOKIE)
    if token:
        row = db.get(AuthSession, _token_hash(token))
        if row:
            expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
            if expires > datetime.now(timezone.utc):
                user = db.get(User, row.user_id)
                if user:
                    return user
            db.delete(row)
            db.commit()
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "not_signed_in"})


def user_count(db: Session) -> int:
    return len(db.scalars(select(User.id)).all())
