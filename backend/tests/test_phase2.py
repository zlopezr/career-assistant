from __future__ import annotations

import io
import os
import stat
from types import SimpleNamespace

import docx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from app import ai, applications, config
from app import db as dbmod
from app.errors import AppError

JD = "We are hiring a Data Engineer with Python, SQL and AWS experience to build pipelines. " * 3


def fake_analysis(*_a, **_k):
    req = ai.Requirement(text_en="Python", text_es="Python", status="demonstrated", evidence_en="Skills line", evidence_es="Línea de habilidades")
    pt = ai.BilingualPoint(text_en="Acme pipelines", text_es="Pipelines en Acme")
    return ai.FitAnalysisResult(
        match_score=140,  # out of range on purpose: the app clamps it
        score_explanation_en="Strong match", score_explanation_es="Buena compatibilidad",
        required_qualifications=[req], preferred_qualifications=[], technical_skills=[req], soft_skills=[],
        relevant_experience=[pt], gaps=[], recommendations=[pt],
    )


def make_fake_tailor(lang_texts):
    def fake(language, cv_text, *_a, **_k):
        # Paragraph numbers of the synthetic CV (see conftest): summary 4, skills 6-7,
        # job header 10, subheading 11, bullets 12-13, education heading 14, bullet 15.
        t = lang_texts[language]
        return ai.TailoredCV(
            summary=t["summary"],
            skill_groups=[
                ai.TailoredSkillGroup(source_para=6, items=["SQL", "Python", "Kubernetes"]),  # Kubernetes is not in the CV
            ],
            groups=[
                ai.TailoredGroup(
                    group_para=11,
                    bullets=[
                        ai.TailoredBullet(source_para=13, text=t["b2"]),
                        ai.TailoredBullet(source_para=12, text=t["b1"]),
                        ai.TailoredBullet(source_para=15, text="Stolen from education"),  # wrong group
                    ],
                )
            ],
            change_notes=["Reordered bullets"],
        )

    return fake


TEXTS = {
    "en": {"summary": "Data engineer with 8 years of experience building Python pipelines.", "b1": "Reduced processing time by 40%.", "b2": "Built the customer dimension for 12 markets using Snowflake."},
    "es": {"summary": "Ingeniera de datos con 8 años de experiencia.", "b1": "Reduje el tiempo de procesamiento en un 40%.", "b2": "Construí la dimensión de clientes."},
}


@pytest.fixture
def ready(signed_in, cv_en, cv_es, monkeypatch):
    for lang, data in (("en", cv_en), ("es", cv_es)):
        r = signed_in.post(f"/api/masters/{lang}", files={"file": (f"cv_{lang}.docx", data)})
        assert r.status_code == 200
    assert signed_in.post("/api/profile/build").status_code == 200
    monkeypatch.setattr(applications.ai, "analyze_fit", fake_analysis)
    monkeypatch.setattr(applications.ai, "tailor_cv", make_fake_tailor(TEXTS))
    return signed_in


def new_app(c, language="both"):
    r = c.post("/api/applications", json={"company": "Globex", "job_title": "Data Engineer", "job_description": JD, "language": language})
    assert r.status_code == 200, r.text
    return r.json()


def test_full_flow_analysis_tailor_edit_approve_download(ready):
    a = new_app(ready)
    # Tailoring needs an analysis first
    assert ready.post(f"/api/applications/{a['id']}/tailor", json={}).json()["code"] == "no_analysis"
    a = ready.post(f"/api/applications/{a['id']}/analyze").json()
    assert a["analysis"]["match_score"] == 100
    assert a["analysis"]["data"]["required_qualifications"][0]["status"] == "demonstrated"

    a = ready.post(f"/api/applications/{a['id']}/tailor", json={}).json()
    en = a["resumes"]["en"][0]
    assert a["resumes"]["es"][0]["status"] == "draft"
    assert en["has_pdf"], en["pdf_error"]
    codes = {(w["code"], w["detail"]) for w in en["warnings"]}
    assert ("skill_not_in_cv", "Kubernetes") in codes
    assert ("new_number", "12") in codes
    assert ("new_term", "Snowflake") in codes
    assert any(c == "bullet_not_in_group" for c, _ in codes)

    detail = ready.get(f"/api/resumes/{en['id']}").json()
    assert detail["content"]["skills"][0]["items"] == ["SQL", "Python"]
    group = next(g for g in detail["content"]["groups"] if g["group_para"] == 11)
    assert [b["source_para"] for b in group["bullets"]] == [13, 12]
    assert any(row["kind"] == "group" for row in detail["comparison"])

    # Drafts can be previewed but not downloaded
    assert ready.get(f"/api/resumes/{en['id']}/preview.pdf").status_code == 200
    assert ready.get(f"/api/resumes/{en['id']}/download/docx").json()["code"] == "not_approved"

    # Editing makes a new version and keeps the old one
    edited = ready.post(
        f"/api/resumes/{en['id']}/edit",
        json={"summary": {"text": "Data engineer with 8 years of experience."}, "skills": [{"para": 6, "items": ["SQL", "Python"]}],
              "groups": [{"group_para": 11, "bullets": [{"source_para": 12, "text": "Reduced processing time by 40%."}]}]},
    ).json()
    assert edited["version"] == 2 and edited["based_on_id"] == en["id"] and edited["warnings"] == []

    # Warnings must be acknowledged on the first version
    assert ready.post(f"/api/resumes/{en['id']}/approve", json={}).json()["code"] == "warnings_not_reviewed"
    ok = ready.post(f"/api/resumes/{edited['id']}/approve", json={}).json()
    assert ok["status"] == "approved"
    dl = ready.get(f"/api/resumes/{edited['id']}/download/docx")
    assert dl.status_code == 200 and "Globex" in dl.headers["content-disposition"]
    assert ready.get(f"/api/resumes/{edited['id']}/download/pdf").status_code == 200
    path = config.APPLICATIONS_DIR / str(a["id"]) / "en-v2.docx"
    assert not (os.stat(path).st_mode & stat.S_IWUSR)

    # Approved versions are locked in the database
    gen = dbmod.get_db()
    s = next(gen)
    with pytest.raises((IntegrityError, OperationalError)):
        s.execute(text("UPDATE resume_versions SET content='{}' WHERE id=:i"), {"i": edited["id"]})
    s.rollback()
    with pytest.raises((IntegrityError, OperationalError)):
        s.execute(text("DELETE FROM resume_versions WHERE id=:i"), {"i": edited["id"]})
    s.rollback()
    gen.close()

    # Regenerating never replaces the approved version
    a2 = ready.post(f"/api/applications/{a['id']}/tailor", json={"languages": ["en"]}).json()
    assert [r["status"] for r in a2["resumes"]["en"]] == ["draft", "approved", "draft"]

    # Masters are untouched by all of this
    assert all(m["intact"] for m in ready.get("/api/masters").json()["active"].values())


def test_docx_keeps_formatting_and_order(ready):
    a = new_app(ready, language="en")
    ready.post(f"/api/applications/{a['id']}/analyze")
    ready.post(f"/api/applications/{a['id']}/tailor", json={})
    out = docx.Document(str(config.APPLICATIONS_DIR / str(a["id"]) / "en-v1.docx"))
    texts = [p.text for p in out.paragraphs]
    i = texts.index("Achievements:")
    assert texts[i + 1].startswith("Built the customer dimension")
    assert texts[i + 2] == "Reduced processing time by 40%."
    assert out.paragraphs[i + 1].style.name == "List Bullet"
    # Skill line keeps its bold label and gets the new order
    skill = next(p for p in out.paragraphs if p.text.startswith("Programming:"))
    assert skill.text == "Programming: SQL | Python"
    assert skill.runs[0].bold is True and skill.runs[0].text == "Programming:"
    # Name, headings and education are unchanged
    assert texts[0] == "Test Person" and out.paragraphs[0].runs[0].font.size.pt == 20
    assert "Systems Engineering – Some University. 2019" in texts
    # The summary run keeps its paragraph
    assert texts[4] == TEXTS["en"]["summary"]


def test_no_profile_and_missing_master(signed_in, cv_es, monkeypatch):
    monkeypatch.setattr(applications.ai, "analyze_fit", fake_analysis)
    a = new_app(signed_in, language="en")
    assert signed_in.post(f"/api/applications/{a['id']}/analyze").json()["code"] == "no_profile"
    signed_in.post("/api/masters/es", files={"file": ("cv.docx", cv_es)})
    signed_in.post("/api/profile/build")
    signed_in.post(f"/api/applications/{a['id']}/analyze")
    assert signed_in.post(f"/api/applications/{a['id']}/tailor", json={}).json()["code"] == "no_master_for_language"


def test_short_job_description_rejected(signed_in):
    r = signed_in.post("/api/applications", json={"company": "X", "job_title": "Y", "job_description": "too short"})
    assert r.json()["code"] == "invalid_input"


def test_job_description_file_extract(signed_in):
    d = docx.Document()
    d.add_paragraph("Senior Data Engineer")
    d.add_paragraph("Requirements: Python, SQL")
    buf = io.BytesIO()
    d.save(buf)
    r = signed_in.post("/api/jd/extract", files={"file": ("jd.docx", buf.getvalue())})
    assert "Requirements: Python, SQL" in r.json()["text"]
    assert signed_in.post("/api/jd/extract", files={"file": ("jd.exe", b"MZ")}).json()["code"] == "unsupported_file"


def test_dashboard_counts(ready):
    new_app(ready)
    d = ready.get("/api/dashboard").json()
    assert d["total_applications"] == 1 and d["in_progress"] == 1 and d["recent_applications"][0]["company"] == "Globex"


def test_api_key_saved_locally(signed_in, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert signed_in.get("/api/ai/status").json()["configured"] is False
    assert signed_in.put("/api/ai/key", json={"api_key": "not-a-real-key-123456789"}).json()["code"] == "bad_api_key_format"
    r = signed_in.put("/api/ai/key", json={"api_key": "sk-ant-api03-abcdefghijklmnopqrstuvwxyz1234"}).json()
    assert r == {"configured": True, "key_hint": "…1234", "model": config.AI_MODEL}
    assert "sk-ant-api03-abcdefghijklmnopqrstuvwxyz1234" in (tmp_path / ".env").read_text()


def test_refusal_and_truncation_are_clear_errors(monkeypatch):
    def fake_client(stop_reason, parsed):
        parse = lambda **_k: SimpleNamespace(stop_reason=stop_reason, parsed_output=parsed)  # noqa: E731
        return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))

    monkeypatch.setattr(ai, "client", lambda: fake_client("refusal", None))
    with pytest.raises(AppError) as e:
        ai.analyze_fit("p", "c", "t", "jd")
    assert e.value.code == "ai_refused"
    monkeypatch.setattr(ai, "client", lambda: fake_client("max_tokens", None))
    with pytest.raises(AppError) as e:
        ai.analyze_fit("p", "c", "t", "jd")
    assert e.value.code == "ai_incomplete"


def test_new_terms_heuristic():
    from app.tailoring import new_terms

    cv = "built pipelines in databricks with pyspark and power bi"
    assert new_terms("Built pipelines in Databricks with PySpark and Power BI.", cv) == []
    assert new_terms("Built pipelines with dbt and Airflow 2.0 on GCP.", cv) == ["Airflow", "GCP"]  # numbers: new_number check


def test_missing_key_is_a_clear_error(signed_in, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(AppError) as e:
        ai.client()
    assert e.value.code == "ai_not_configured"
    # Through the app: a clear code instead of a 500
    a = new_app(signed_in, language="en")
    monkeypatch.setattr(applications, "profile_text", lambda *_a: "- profile")
    r = signed_in.post(f"/api/applications/{a['id']}/analyze")
    assert r.status_code == 400 and r.json()["code"] == "ai_not_configured"
    # Saving the key in Settings works right away, without restarting
    signed_in.put("/api/ai/key", json={"api_key": "sk-ant-api03-abcdefghijklmnopqrstuvwxyz1234"})
    assert ai.client().api_key.endswith("1234")


def test_env_file_with_bom(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=sk-ant-api03-from-notepad-5678\n", encoding="utf-8-sig")
    monkeypatch.setattr(config, "ENV_FILE", env)
    assert config.anthropic_api_key() == "sk-ant-api03-from-notepad-5678"
