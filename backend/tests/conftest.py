from __future__ import annotations

import io

import docx
import pytest
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from fastapi.testclient import TestClient

from app import config


def _cv(lang: str) -> bytes:
    """A small synthetic CV with the same structure as a real one-column ATS CV."""
    t = {
        "en": dict(
            headline="Data Engineer", profile="PROFESSIONAL PROFILE", summary="Data engineer with 8 years of experience.",
            skills="SKILLS", s1=("Programming:", " Python | SQL"), s2=("Cloud:", " AWS | Azure"),
            exp="EXPERIENCE", job=("Acme Corp — Data Engineer", "\tJanuary 2020 – Present"), sub="Achievements:",
            b1="Cut processing time by 40%.", b2="Built the customer dimension.",
            edu="EDUCATION", e1="Systems Engineering – Some University. 2019",
        ),
        "es": dict(
            headline="Ingeniera de Datos", profile="PERFIL PROFESIONAL", summary="Ingeniera de datos con 8 años de experiencia.",
            skills="HABILIDADES", s1=("Programación:", " Python | SQL"), s2=("Nube:", " AWS | Azure"),
            exp="EXPERIENCIA", job=("Acme Corp — Ingeniera de Datos", "\tEnero 2020 – Actualidad"), sub="Logros:",
            b1="Reduje el tiempo de procesamiento en un 40%.", b2="Construí la dimensión de clientes.",
            edu="EDUCACIÓN", e1="Ingeniería de Sistemas – Alguna Universidad. 2019",
        ),
    }[lang]
    d = docx.Document()

    def para(text="", bold=None, size=None, center=False, style=None):
        p = d.add_paragraph(style=style)
        if text:
            r = p.add_run(text)
            r.bold = bold
            if size:
                r.font.size = Pt(size)
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return p

    def labeled(label, rest):
        p = d.add_paragraph()
        p.add_run(label).bold = True
        p.add_run(rest)

    para("Test Person", bold=True, size=20, center=True)
    para(t["headline"], size=13, center=True)
    para("555 1234 | test@example.com | Bogotá", size=9, center=True)
    para(t["profile"], bold=True, size=13)
    para(t["summary"])
    para(t["skills"], bold=True, size=13)
    labeled(*t["s1"])
    labeled(*t["s2"])
    para()
    para(t["exp"], bold=True, size=13)
    p = d.add_paragraph()
    r = p.add_run(t["job"][0])
    r.bold = True
    p.add_run(t["job"][1])
    para(t["sub"], bold=True)
    para(t["b1"], style="List Bullet")
    para(t["b2"], style="List Bullet")
    para(t["edu"], bold=True, size=13)
    para(t["e1"], style="List Bullet")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


@pytest.fixture
def cv_en() -> bytes:
    return _cv("en")


@pytest.fixture
def cv_es() -> bytes:
    return _cv("es")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "MASTERS_DIR", tmp_path / "masters")
    monkeypatch.setattr(config, "APPLICATIONS_DIR", tmp_path / "applications")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    from app.main import create_app

    with TestClient(create_app(f"sqlite:///{tmp_path / 'test.db'}")) as c:
        yield c


@pytest.fixture
def signed_in(client):
    r = client.post("/api/auth/setup", json={"name": "Test", "email": "t@example.com", "password": "secret-pass"})
    assert r.status_code == 200, r.text
    return client
