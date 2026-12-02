from __future__ import annotations

import hashlib
import os
import stat

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from app import config, db as dbmod


def upload(client, lang, data, name=None):
    name = name or f"cv_{lang}.docx"
    return client.post(f"/api/masters/{lang}", files={"file": (name, data, "application/octet-stream")})


# ---- Auth ------------------------------------------------------------------------------------


def test_setup_once_then_login(client):
    assert client.get("/api/status").json() == {"setup_needed": True, "user": None}
    r = client.post("/api/auth/setup", json={"name": "Z", "email": "Z@Example.com", "password": "longenough"})
    assert r.status_code == 200
    assert r.json()["settings"]["english_level"] == "B1"
    # A second setup is refused
    r2 = client.post("/api/auth/setup", json={"name": "X", "email": "x@example.com", "password": "longenough"})
    assert r2.status_code == 409 and r2.json()["code"] == "already_set_up"
    client.post("/api/auth/logout")
    assert client.get("/api/profile").status_code == 401
    assert client.post("/api/auth/login", json={"email": "z@example.com", "password": "wrong"}).json()["code"] == "wrong_credentials"
    assert client.post("/api/auth/login", json={"email": "z@example.com", "password": "longenough"}).status_code == 200
    assert client.get("/api/profile").status_code == 200


def test_short_password_rejected(client):
    r = client.post("/api/auth/setup", json={"name": "Z", "email": "z@example.com", "password": "short"})
    assert r.status_code == 422 and r.json()["code"] == "invalid_input"


def test_settings_roundtrip(signed_in):
    r = signed_in.put("/api/settings", json={"ui_language": "en", "english_level": "B2"})
    assert r.json()["ui_language"] == "en" and r.json()["english_level"] == "B2"
    assert signed_in.put("/api/settings", json={"english_level": "Z9"}).status_code == 422


# ---- Master CVs ------------------------------------------------------------------------------


def test_upload_keeps_original_bytes_and_is_read_only(signed_in, cv_en):
    r = upload(signed_in, "en", cv_en)
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["intact"] and m["format_preservable"]
    stored = next(config.MASTERS_DIR.iterdir())
    assert stored.read_bytes() == cv_en
    assert not (os.stat(stored).st_mode & stat.S_IWUSR)
    dl = signed_in.get(f"/api/masters/{m['id']}/file")
    assert hashlib.sha256(dl.content).hexdigest() == hashlib.sha256(cv_en).hexdigest()


def test_replace_archives_previous_never_deletes(signed_in, cv_en, cv_es):
    first = upload(signed_in, "en", cv_en).json()
    second = upload(signed_in, "en", cv_es, name="new.docx").json()
    listing = signed_in.get("/api/masters").json()
    assert listing["active"]["en"]["id"] == second["id"]
    assert [h["id"] for h in listing["history"]] == [first["id"]]
    assert len(list(config.MASTERS_DIR.iterdir())) == 2


def test_database_blocks_deleting_or_swapping_masters(signed_in, cv_en):
    mid = upload(signed_in, "en", cv_en).json()["id"]
    gen = dbmod.get_db()
    session = next(gen)
    with pytest.raises((IntegrityError, OperationalError)):
        session.execute(text("DELETE FROM master_cvs WHERE id=:i"), {"i": mid})
    session.rollback()
    with pytest.raises((IntegrityError, OperationalError)):
        session.execute(text("UPDATE master_cvs SET sha256='x' WHERE id=:i"), {"i": mid})
    session.rollback()
    gen.close()


@pytest.mark.parametrize(
    "name,data,code",
    [
        ("cv.txt", b"hello", "unsupported_file"),
        ("cv.docx", b"not a zip", "corrupt_file"),
        ("cv.pdf", b"PK\x03\x04nope", "corrupt_file"),
        ("cv.docx", b"", "empty_file"),
    ],
)
def test_bad_uploads_give_clear_codes(signed_in, name, data, code):
    r = upload(signed_in, "en", data, name=name)
    assert r.json()["code"] == code
    assert not config.MASTERS_DIR.exists() or not any(config.MASTERS_DIR.iterdir())


def test_too_large(signed_in, monkeypatch, cv_en):
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 100)
    assert upload(signed_in, "en", cv_en).json()["code"] == "file_too_large"


def test_bad_language(signed_in, cv_en):
    assert upload(signed_in, "fr", cv_en).json()["code"] == "bad_language"


# ---- Paragraph map ---------------------------------------------------------------------------


def test_map_detects_structure(signed_in, cv_en):
    mid = upload(signed_in, "en", cv_en).json()["id"]
    paras = signed_in.get(f"/api/masters/{mid}/map").json()["paragraphs"]
    roles = [(p["section"], p["role"]) for p in paras if p["role"] != "blank"]
    assert roles == [
        ("header", "name"),
        ("header", "headline"),
        ("header", "contact"),
        ("summary", "section_heading"),
        ("summary", "summary"),
        ("skills", "section_heading"),
        ("skills", "skill_group"),
        ("skills", "skill_group"),
        ("experience", "section_heading"),
        ("experience", "job_header"),
        ("experience", "subheading"),
        ("experience", "bullet"),
        ("experience", "bullet"),
        ("education", "section_heading"),
        ("education", "bullet"),
    ]


def test_fix_and_confirm_map(signed_in, cv_en):
    mid = upload(signed_in, "en", cv_en).json()["id"]
    r = signed_in.put(f"/api/masters/{mid}/map", json={"paragraphs": [{"index": 4, "role": "text", "section": "summary"}]})
    p4 = next(p for p in r.json()["paragraphs"] if p["index"] == 4)
    assert p4["role"] == "text" and p4["detected_role"] == "summary"
    assert signed_in.put(f"/api/masters/{mid}/map", json={"paragraphs": [{"index": 4, "role": "nope", "section": "summary"}]}).status_code == 422
    assert signed_in.post(f"/api/masters/{mid}/confirm-map").json()["map_confirmed"] is True


# ---- Profile ---------------------------------------------------------------------------------


def test_build_profile_pairs_languages(signed_in, cv_en, cv_es):
    assert signed_in.post("/api/profile/build").json()["code"] == "no_master"
    upload(signed_in, "en", cv_en)
    upload(signed_in, "es", cv_es)
    prof = signed_in.post("/api/profile/build").json()
    assert prof["built"] and prof["unpaired_count"] == 0
    job = prof["sections"]["experience"][0]
    assert job["fields_en"] == {"company": "Acme Corp", "title": "Data Engineer", "dates": "January 2020 – Present"}
    assert job["fields_es"]["dates"] == "Enero 2020 – Actualidad"
    sub = job["children"][0]
    assert sub["role"] == "subheading" and len(sub["children"]) == 2
    assert sub["children"][0]["text_es"].startswith("Reduje")
    skills = prof["sections"]["skills"]
    assert skills[0]["fields_en"]["items"] == ["Python", "SQL"]


def test_edit_profile_keeps_history_and_original(signed_in, cv_en, cv_es):
    upload(signed_in, "en", cv_en)
    upload(signed_in, "es", cv_es)
    prof = signed_in.post("/api/profile/build").json()
    summary = prof["sections"]["summary"][0]
    r = signed_in.patch(f"/api/profile/items/{summary['id']}", json={"text_en": "Edited summary."})
    assert r.json()["text_en"] == "Edited summary."
    hist = signed_in.get(f"/api/profile/items/{summary['id']}/history").json()
    assert [h["reason"] for h in hist] == ["edited", "created"]
    # The original file is untouched
    assert all(m["intact"] for m in signed_in.get("/api/masters").json()["active"].values())


def test_one_language_only(signed_in, cv_es):
    upload(signed_in, "es", cv_es)
    prof = signed_in.post("/api/profile/build").json()
    assert prof["built"] and prof["unpaired_count"] == prof["item_count"]


def test_dashboard(signed_in, cv_en):
    d = signed_in.get("/api/dashboard").json()
    assert d["total_applications"] == 0 and d["masters"] == {"en": False, "es": False}
    upload(signed_in, "en", cv_en)
    assert signed_in.get("/api/dashboard").json()["masters"]["en"] is True


def test_unknown_api_path_is_json_404(signed_in):
    r = signed_in.get("/api/nope")
    assert r.status_code == 404 and r.json()["code"] == "not_found"
