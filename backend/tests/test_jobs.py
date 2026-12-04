from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from app import applications, jobs
from test_phase2 import JD, fake_analysis


def _ready(signed_in, cv_en, cv_es, monkeypatch):
    for lang, data in (("en", cv_en), ("es", cv_es)):
        assert signed_in.post(f"/api/masters/{lang}", files={"file": (f"cv_{lang}.docx", data)}).status_code == 200
    assert signed_in.post("/api/profile/build").status_code == 200
    calls = []

    def counting(*a, **k):
        calls.append(1)
        return fake_analysis(*a, **k)

    monkeypatch.setattr(jobs.ai, "analyze_fit", counting)
    monkeypatch.setattr(applications.ai, "analyze_fit", counting)
    return calls


def test_search_links_are_plain_portal_urls(signed_in):
    r = signed_in.get("/api/jobs/links", params={"keywords": "Senior  Data Engineer", "location": "Bogotá", "remote": True}).json()
    by = {l["portal"]: urlparse(l["url"]) for l in r["links"]}
    assert set(by) == {"linkedin", "indeed", "workana", "getonboard", "torre"}
    assert by["getonboard"].geturl() == "https://www.getonbrd.com/empleos-senior-data-engineer"
    assert by["torre"].hostname == "torre.ai"
    li = parse_qs(by["linkedin"].query)
    assert by["linkedin"].hostname == "www.linkedin.com"
    assert li["keywords"] == ["Senior Data Engineer"] and li["location"] == ["Bogotá"] and li["f_WT"] == ["2"]
    assert by["indeed"].hostname == "co.indeed.com" and parse_qs(by["indeed"].query)["q"] == ["Senior Data Engineer"]
    assert parse_qs(by["workana"].query)["query"] == ["Senior Data Engineer"]

    mx = signed_in.get("/api/jobs/links", params={"keywords": "Data", "country": "mx", "recent": False}).json()["links"]
    ind = urlparse(mx[1]["url"])
    assert ind.hostname == "mx.indeed.com" and "fromage" not in parse_qs(ind.query)
    assert signed_in.get("/api/jobs/links", params={"keywords": "  "}).json()["code"] == "keywords_required"


def test_suggestions_come_from_profile(signed_in, cv_en, cv_es, monkeypatch):
    _ready(signed_in, cv_en, cv_es, monkeypatch)
    s = signed_in.get("/api/jobs/suggestions").json()
    assert "Data Engineer" in s["titles"] and "Ingeniera de Datos" in s["titles"]
    assert "Python" in s["skills"]


def test_lead_flow_analyze_discard_and_apply(signed_in, cv_en, cv_es, monkeypatch):
    calls = _ready(signed_in, cv_en, cv_es, monkeypatch)
    body = {"title": "Data Engineer", "company": "Globex", "url": "https://www.linkedin.com/jobs/view/123", "description": JD}
    lead = signed_in.post("/api/jobs/leads", json=body).json()
    assert lead["portal"] == "linkedin" and lead["status"] == "new" and lead["match_score"] is None and not lead["duplicate"]

    # Pasting the same link again does not create a second offer
    again = signed_in.post("/api/jobs/leads", json=body).json()
    assert again["duplicate"] and again["id"] == lead["id"]

    lead = signed_in.post(f"/api/jobs/leads/{lead['id']}/analyze").json()
    assert lead["match_score"] == 100 and lead["analysis"]["gaps"] == []

    other = signed_in.post("/api/jobs/leads", json={**body, "url": "", "company": "Initech"}).json()
    assert other["portal"] == "other"
    gob = signed_in.post("/api/jobs/leads", json={**body, "url": "https://www.getonbrd.com/empleos/data-science-analytics/x"}).json()
    assert gob["portal"] == "getonboard"
    signed_in.patch(f"/api/jobs/leads/{gob['id']}", json={"status": "discarded"})
    assert signed_in.patch(f"/api/jobs/leads/{other['id']}", json={"status": "discarded"}).json()["status"] == "discarded"
    assert [l["company"] for l in signed_in.get("/api/jobs/leads", params={"status": "discarded"}).json()] == ["Globex", "Initech"]
    # Scored offers are listed first
    assert [l["company"] for l in signed_in.get("/api/jobs/leads").json()][0] == "Globex"

    r = signed_in.post(f"/api/jobs/leads/{lead['id']}/apply", json={}).json()
    assert r["lead"]["status"] == "applied"
    a = signed_in.get(f"/api/applications/{r['application_id']}").json()
    assert a["company"] == "Globex" and a["analysis"]["match_score"] == 100 and a["language"] == "both"
    assert len(calls) == 1  # the analysis was reused, not run again
    # Applying twice returns the same application; status stays "applied"
    assert signed_in.post(f"/api/jobs/leads/{lead['id']}/apply", json={}).json()["application_id"] == r["application_id"]
    assert signed_in.patch(f"/api/jobs/leads/{lead['id']}", json={"status": "discarded"}).json()["status"] == "applied"


def test_lead_validation_and_ownership(signed_in):
    bad = signed_in.post("/api/jobs/leads", json={"title": "x", "company": "y", "url": "javascript:alert(1)", "description": JD})
    assert bad.json()["code"] == "bad_url"
    short = signed_in.post("/api/jobs/leads", json={"title": "x", "company": "y", "description": "too short"})
    assert short.status_code == 422
    assert signed_in.post("/api/jobs/leads/999/analyze").json()["code"] == "not_found"
    lead = signed_in.post("/api/jobs/leads", json={"title": "x", "company": "y", "description": JD}).json()
    assert signed_in.post(f"/api/jobs/leads/{lead['id']}/analyze").json()["code"] == "no_profile"
