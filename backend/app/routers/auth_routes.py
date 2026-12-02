from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..auth import create_session, current_user, end_session, hash_password, user_count, verify_password
from ..db import get_db
from ..errors import AppError
from ..models import User, UserSettings

router = APIRouter(prefix="/api", tags=["auth"])


class SetupIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=200)
    ui_language: str = "es"


class LoginIn(BaseModel):
    email: str
    password: str


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=200)


def _user_out(u: User, s: UserSettings | None) -> dict:
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "settings": {
            "ui_language": s.ui_language if s else "es",
            "default_application_language": s.default_application_language if s else "both",
            "english_level": s.english_level if s else "B1",
        },
    }


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        config.SESSION_COOKIE,
        token,
        httponly=True,
        samesite="strict",
        max_age=config.SESSION_DAYS * 86400,
        path="/",
    )


@router.get("/status")
def status(request: Request, db: Session = Depends(get_db)) -> dict:
    setup_needed = user_count(db) == 0
    try:
        user = current_user(request, db)
    except Exception:  # noqa: BLE001 - not signed in
        return {"setup_needed": setup_needed, "user": None}
    return {"setup_needed": False, "user": _user_out(user, db.get(UserSettings, user.id))}


@router.post("/auth/setup")
def setup(body: SetupIn, response: Response, db: Session = Depends(get_db)) -> dict:
    # Version 1 is single-user: the first account is created here, more can be added later.
    if user_count(db) > 0:
        raise AppError("already_set_up", 409)
    user = User(name=body.name.strip(), email=body.email.strip().lower(), password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    lang = body.ui_language if body.ui_language in ("en", "es") else "es"
    db.add(UserSettings(user_id=user.id, ui_language=lang))
    db.commit()
    _set_cookie(response, create_session(db, user))
    return _user_out(user, db.get(UserSettings, user.id))


@router.post("/auth/login")
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)) -> dict:
    user = db.scalars(select(User).where(User.email == body.email.strip().lower())).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise AppError("wrong_credentials", 401)
    _set_cookie(response, create_session(db, user))
    return _user_out(user, db.get(UserSettings, user.id))


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    end_session(db, request.cookies.get(config.SESSION_COOKIE))
    response.delete_cookie(config.SESSION_COOKIE, path="/")
    return {"ok": True}


@router.post("/auth/password")
def change_password(body: PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if not verify_password(body.current_password, user.password_hash):
        raise AppError("wrong_credentials", 401)
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}
