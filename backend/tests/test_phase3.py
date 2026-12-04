from __future__ import annotations

import io

import docx
import pytest

from app import coach

JD = "We are hiring a Data Engineer with Python, SQL and AWS experience to build pipelines. " * 3


def bi(en: str, es: str | None = None) -> coach.Bi:
    return coach.Bi(en=en, es=es or f"ES {en}")


calls: list[tuple[str, str, str]] = []


def fake_call(output, system, user, effort="medium", max_tokens=16000):
    calls.append((output.__name__, system, user))
    if output is coach.InterviewPrepResult:
        q = coach.PrepQuestion(category="behavioral", question=bi("Tell me about a pipeline you built"),
                               why_they_ask=bi("Impact"), answer=bi("At Acme I built the customer dimension."), tips=bi("Use STAR"))
        return coach.InterviewPrepResult(
            pitch_short=bi("I am a data engineer with 8 years of experience."), pitch_long=bi("Longer intro"),
            why_company=bi("Because"), why_role=bi("Because role"), questions=[q], questions_to_ask=[bi("What does success look like?")],
            gap_strategies=[coach.GapStrategy(gap=bi("Kafka"), how_to_address=bi("Related streaming work"))],
            negotiation=[coach.NegotiationPoint(topic=bi("Planned leave"), when_to_raise=bi("After the offer"), script=bi("I have a commitment in June."))],
        )
    if output is coach.FirstQuestion:
        return coach.FirstQuestion(greeting_and_question="Hello! Tell me about yourself.")
    if output is coach.TurnFeedback:
        last = "set next_question to null" in user
        return coach.TurnFeedback(
            score=9, strengths=bi("Clear"), improve=bi("Add a result"), better_answer="I built pipelines at Acme.",
            english=coach.EnglishFeedback(corrected_answer="I have worked", corrections=[
                coach.Correction(original="I have work", corrected="I have worked", explanation=bi("Past participle"))
            ], level_note=bi("Good")),
            next_question=None if last else "Why do you want this job?",
        )
    if output is coach.SessionSummary:
        return coach.SessionSummary(overall=bi("Good interview"), strengths=[bi("Clarity")], to_improve=[bi("Results")],
                                    english_summary=bi("Solid B1"), vocabulary=[coach.Vocab(term="stakeholder", meaning_es="parte interesada", example_en="I met stakeholders.")])
    raise AssertionError(output)


@pytest.fixture
def app_id(signed_in, cv_en, monkeypatch):
    signed_in.post("/api/masters/en", files={"file": ("cv.docx", cv_en)})
    signed_in.post("/api/profile/build")
    monkeypatch.setattr(coach.ai, "_call", fake_call)
    calls.clear()
    r = signed_in.post("/api/applications", json={"company": "Globex", "job_title": "Data Engineer", "job_description": JD, "language": "en"})
    return r.json()["id"]


def test_prep_generation_versions_and_export(signed_in, app_id):
    c = signed_in
    assert c.get(f"/api/applications/{app_id}/interview").json()["prep"] is None
    r = c.post(f"/api/applications/{app_id}/interview/prep", json={"context": "7 weeks in Canada in June 2027"}).json()
    assert r["prep"]["version"] == 1 and r["prep"]["english_level"] == "B1"
    assert r["prep"]["data"]["negotiation"][0]["topic"]["en"] == "Planned leave"
    name, system, user = calls[-1]
    assert "CEFR level B1" in system and "7 weeks in Canada" in user and "Acme" in user  # profile is in the prompt
    r = c.post(f"/api/applications/{app_id}/interview/prep", json={}).json()
    assert [v["version"] for v in r["prep_versions"]] == [2, 1]

    for lang, heading in (("en", "Likely questions"), ("es", "Preguntas probables")):
        res = c.get(f"/api/applications/{app_id}/interview/prep.docx?lang={lang}")
        assert res.status_code == 200 and "Globex" in res.headers["content-disposition"]
        texts = [p.text for p in docx.Document(io.BytesIO(res.content)).paragraphs]
        assert heading in texts
    assert c.get("/api/coach/overview").json()["applications"][0]["prep_version"] == 2


def test_practice_session_flow(signed_in, app_id):
    c = signed_in
    s = c.post("/api/coach/sessions", json={"application_id": app_id, "language": "en", "question_count": 3}).json()
    assert s["turns"][0]["role"] == "interviewer" and s["status"] == "active"
    assert c.post(f"/api/coach/sessions/{s['id']}/finish").json()["code"] == "no_answers_yet"
    for i in range(3):
        s = c.post(f"/api/coach/sessions/{s['id']}/answer", json={"text": f"I have work in data {i}"}).json()
    roles = [t["role"] for t in s["turns"]]
    assert roles == ["interviewer", "candidate"] * 3  # no question after the last answer
    fb = s["turns"][1]["feedback"]
    assert fb["score"] == 5  # clamped
    assert fb["english"]["corrections"][0]["corrected"] == "I have worked"
    assert s["answered"] == 3 and s["average_score"] == 5
    done = c.post(f"/api/coach/sessions/{s['id']}/finish").json()
    assert done["status"] == "finished" and done["summary"]["vocabulary"][0]["term"] == "stakeholder"
    assert c.post(f"/api/coach/sessions/{s['id']}/answer", json={"text": "more"}).json()["code"] == "session_finished"


def test_spanish_session_has_no_english_feedback(signed_in, app_id):
    c = signed_in
    s = c.post("/api/coach/sessions", json={"application_id": app_id, "language": "es"}).json()
    s = c.post(f"/api/coach/sessions/{s['id']}/answer", json={"text": "Trabajé en Acme"}).json()
    assert s["turns"][1]["feedback"]["english"] is None
    assert "Spanish" in calls[-1][1]
    done = c.post(f"/api/coach/sessions/{s['id']}/finish").json()
    assert done["summary"]["vocabulary"] == [] and done["summary"]["english_summary"] is None


def test_other_users_cannot_see_sessions(signed_in, app_id):
    s = signed_in.post("/api/coach/sessions", json={"application_id": app_id}).json()
    assert signed_in.get(f"/api/coach/sessions/{s['id'] + 99}").json()["code"] == "not_found"
    assert signed_in.post("/api/coach/sessions", json={"application_id": app_id + 99}).json()["code"] == "not_found"
