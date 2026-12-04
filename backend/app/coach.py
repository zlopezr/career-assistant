"""Interview preparation (Phase 3): personal introduction, likely questions with answers, negotiation
notes, and a typed interview simulator with English feedback at the candidate's level.

Everything Claude writes is grounded in the candidate's own profile: answers may reframe and
structure real experience, but never add experience, tools, numbers or results that are not there.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import ai, config
from .applications import latest_analysis, profile_text
from .coach_models import InterviewPrep, PracticeSession, PracticeTurn
from .errors import AppError
from .models import Application, UserSettings

# ---- Output formats ----------------------------------------------------------------------------


class Bi(ai._Strict):
    en: str
    es: str


class PrepQuestion(ai._Strict):
    category: Literal["behavioral", "technical", "role", "company", "gap"]
    question: Bi
    why_they_ask: Bi
    answer: Bi = Field(description="A model answer built only from the profile (STAR for behavioral questions)")
    tips: Bi


class GapStrategy(ai._Strict):
    gap: Bi
    how_to_address: Bi


class NegotiationPoint(ai._Strict):
    topic: Bi
    when_to_raise: Bi
    script: Bi = Field(description="What the candidate can say, word for word")


class InterviewPrepResult(ai._Strict):
    pitch_short: Bi = Field(description="'Tell me about yourself' in about 60 seconds")
    pitch_long: Bi = Field(description="A fuller introduction of about 2 minutes")
    why_company: Bi
    why_role: Bi
    questions: list[PrepQuestion]
    questions_to_ask: list[Bi]
    gap_strategies: list[GapStrategy]
    negotiation: list[NegotiationPoint]


class Correction(ai._Strict):
    original: str
    corrected: str
    explanation: Bi


class EnglishFeedback(ai._Strict):
    corrected_answer: str
    corrections: list[Correction]
    level_note: Bi = Field(description="One or two sentences on the English, encouraging and concrete")


class TurnFeedback(ai._Strict):
    score: int = Field(description="1 (weak) to 5 (excellent)")
    strengths: Bi
    improve: Bi
    better_answer: str = Field(description="An improved version of the candidate's answer, in the session language")
    english: EnglishFeedback | None = Field(description="Only when the session is in English; otherwise null")
    next_question: str | None = Field(description="The interviewer's next question, or null when the interview is over")


class FirstQuestion(ai._Strict):
    greeting_and_question: str


class Vocab(ai._Strict):
    term: str
    meaning_es: str
    example_en: str


class SessionSummary(ai._Strict):
    overall: Bi
    strengths: list[Bi]
    to_improve: list[Bi]
    english_summary: Bi | None
    vocabulary: list[Vocab] = Field(description="Useful English terms for this interview; empty for Spanish sessions")


# ---- Prompts -----------------------------------------------------------------------------------

GROUNDING = """Grounding rules (most important):
- Use only facts from the candidate's profile. You may reframe, structure and connect real
  experience to the job, but never invent experience, employers, responsibilities, tools,
  certifications, numbers or results.
- When the job asks for something the profile does not show, do not pretend. Prepare an honest
  answer: related experience, how the candidate would learn it, and a real example of learning fast.
- Keep standard technical terms (Databricks, PySpark, ETL) as they are in both languages.
- Spanish is natural, professional Latin American Spanish.
"""


def english_style(level: str) -> str:
    return (
        f"The candidate practises English at CEFR level {level}. Write every English answer, pitch and "
        f"script so that the candidate can say it naturally at that level: short and clear sentences, common "
        f"professional words, active voice, few idioms. Keep technical terms. It must still sound "
        f"senior and confident."
    )


def prep_system(level: str) -> str:
    return f"""You are a senior interview coach preparing a candidate for a specific job interview.

{GROUNDING}
{english_style(level)}

Write:
- pitch_short (about 60 seconds spoken) and pitch_long (about 2 minutes): present, past, future;
  linked to this job.
- why_company and why_role: honest, based on the job description and the profile.
- questions: 10 to 14 likely questions mixing behavioral, technical, role-specific, company and gap
  questions. Behavioral answers use STAR (situation, task, action, result) with a real example from
  the profile. Technical answers explain the approach with tools the candidate actually used.
- questions_to_ask: 5 to 7 smart questions for the interviewer.
- gap_strategies: one per important gap from the job, with an honest way to address it.
- negotiation: points about salary expectations, start date and any availability or planned leave
  that the candidate mentions in their notes, with when to raise each one and a short script.
  If the notes mention nothing special, cover salary and start date only. For planned leave, the
  usual advice is to mention it after the offer and before signing, framed as an existing
  commitment, with a proposal (unpaid leave, remote work from there, or shifting the start date).
Every field has an English (en) and a Spanish (es) version with the same meaning.
"""


def interviewer_system(language: str, focus: str, level: str, total: int) -> str:
    lang = "English" if language == "en" else "Spanish (Latin American)"
    focus_text = {
        "mixed": "a mix of behavioral, technical and role-specific questions",
        "behavioral": "behavioral questions (teamwork, conflict, leadership, failure, impact)",
        "technical": "technical and system design questions for this role",
    }[focus]
    english = english_style(level) if language == "en" else ""
    return f"""You are a professional interviewer at the company in the job description, running a
realistic interview for this role. The interview is in {lang}. Ask {focus_text}, one question at a
time, about {total} questions in total. Adapt follow-ups to what the candidate says.

After each answer you also act as a coach and give feedback:
- score 1 to 5, strengths and what to improve (each in English and Spanish).
- better_answer: the candidate's answer improved, in {lang}, using only facts from the answer and
  the profile. {english}
- english: only for English sessions. corrected_answer fixes grammar and word choice while keeping
  the meaning; corrections lists the 2 to 6 most useful fixes with a short explanation in English
  and Spanish; level_note is kind and concrete. For Spanish sessions english is null.
- next_question: the next interviewer question in {lang}, or null after the last question.

{GROUNDING}"""


def _context(db: Session, a: Application) -> str:
    analysis = latest_analysis(db, a.id)
    gaps = ""
    if analysis:
        slim = {k: analysis.data.get(k) for k in ("match_score", "gaps", "required_qualifications")}
        gaps = f"\n<fit_analysis>\n{json.dumps(slim, ensure_ascii=False)}\n</fit_analysis>\n"
    return (
        f"<candidate_profile>\n{profile_text(db, a.user_id)}\n</candidate_profile>\n\n"
        f"<job>\nCompany: {a.company}\nJob title: {a.job_title}\n\n{a.job_description}\n</job>\n{gaps}"
    )


def _level(db: Session, user_id: int) -> str:
    s = db.get(UserSettings, user_id)
    return s.english_level if s else "B1"


# ---- Interview prep ----------------------------------------------------------------------------


def latest_prep(db: Session, application_id: int) -> InterviewPrep | None:
    return db.scalars(
        select(InterviewPrep).where(InterviewPrep.application_id == application_id).order_by(InterviewPrep.version.desc())
    ).first()


def generate_prep(db: Session, a: Application, context: str) -> InterviewPrep:
    level = _level(db, a.user_id)
    user = _context(db, a) + f"\n<candidate_notes>\n{context.strip() or '(none)'}\n</candidate_notes>\n\nPrepare the interview."
    result = ai._call(InterviewPrepResult, prep_system(level), user, effort="medium", max_tokens=20000)
    version = (db.scalar(select(func.max(InterviewPrep.version)).where(InterviewPrep.application_id == a.id)) or 0) + 1
    prep = InterviewPrep(
        application_id=a.id, version=version, context=context.strip(), english_level=level,
        data=result.model_dump(), model=config.AI_MODEL, prompt_version=config.PROMPT_VERSION,
    )
    db.add(prep)
    db.commit()
    return prep


# ---- Practice ----------------------------------------------------------------------------------


def turns(db: Session, session_id: int) -> list[PracticeTurn]:
    return list(db.scalars(select(PracticeTurn).where(PracticeTurn.session_id == session_id).order_by(PracticeTurn.position)))


def own_session(db: Session, user_id: int, session_id: int) -> PracticeSession:
    s = db.get(PracticeSession, session_id)
    if not s or s.user_id != user_id:
        raise AppError("not_found", 404)
    return s


def _transcript(ts: list[PracticeTurn]) -> str:
    lines = [f"{'INTERVIEWER' if t.role == 'interviewer' else 'CANDIDATE'}: {t.text}" for t in ts]
    return "<transcript>\n" + "\n\n".join(lines) + "\n</transcript>"


def start_session(db: Session, a: Application, language: str, focus: str, question_count: int) -> PracticeSession:
    level = _level(db, a.user_id)
    s = PracticeSession(
        user_id=a.user_id, application_id=a.id, language=language, focus=focus,
        english_level=level, question_count=question_count,
    )
    system = interviewer_system(language, focus, level, question_count)
    first = ai._call(
        FirstQuestion, system,
        _context(db, a) + "\nStart the interview: greet the candidate briefly and ask the first question.",
        effort="low",
    )
    db.add(s)
    db.flush()
    db.add(PracticeTurn(session_id=s.id, position=1, role="interviewer", text=first.greeting_and_question.strip()))
    db.commit()
    return s


def answer(db: Session, s: PracticeSession, a: Application, text: str) -> PracticeSession:
    if s.status != "active":
        raise AppError("session_finished", 409)
    text = text.strip()
    if not text:
        raise AppError("invalid_input", 422)
    ts = turns(db, s.id)
    asked = sum(1 for t in ts if t.role == "interviewer")
    last_question = asked >= s.question_count
    candidate = PracticeTurn(session_id=s.id, position=len(ts) + 1, role="candidate", text=text)
    instruction = (
        "This was the last question: give feedback and set next_question to null."
        if last_question
        else f"Give feedback on the candidate's last answer and ask question {asked + 1} of {s.question_count}."
    )
    fb = ai._call(
        TurnFeedback,
        interviewer_system(s.language, s.focus, s.english_level, s.question_count),
        _context(db, a) + "\n" + _transcript([*ts, candidate]) + "\n\n" + instruction,
        effort="medium",
    )
    data = fb.model_dump()
    data["score"] = max(1, min(5, fb.score))
    if s.language != "en":
        data["english"] = None
    candidate.feedback = data
    db.add(candidate)
    if fb.next_question and not last_question:
        db.add(PracticeTurn(session_id=s.id, position=len(ts) + 2, role="interviewer", text=fb.next_question.strip()))
    db.commit()
    return s


def finish(db: Session, s: PracticeSession, a: Application) -> PracticeSession:
    if s.status == "finished":
        return s
    ts = turns(db, s.id)
    if not any(t.role == "candidate" for t in ts):
        raise AppError("no_answers_yet", 409)
    summary = ai._call(
        SessionSummary,
        interviewer_system(s.language, s.focus, s.english_level, s.question_count)
        + "\nNow write a short coaching summary of the whole interview. Vocabulary only for English sessions.",
        _context(db, a) + "\n" + _transcript(ts) + "\n\nSummarise the interview for the candidate.",
        effort="medium",
    )
    data = summary.model_dump()
    if s.language != "en":
        data["english_summary"] = None
        data["vocabulary"] = []
    s.summary = data
    s.status = "finished"
    s.finished_at = datetime.now(timezone.utc)
    db.commit()
    return s


# ---- Export ------------------------------------------------------------------------------------

_LABELS = {
    "en": dict(title="Interview preparation", short="Tell me about yourself (60 seconds)", long="Introduction (2 minutes)",
               company="Why this company", role="Why this role", questions="Likely questions", why="Why they ask",
               answer="Suggested answer", tips="Tips", ask="Questions to ask the interviewer", gaps="How to address gaps",
               negotiation="Negotiation", when="When to raise it", script="What to say",
               cats={"behavioral": "Behavioral", "technical": "Technical", "role": "Role", "company": "Company", "gap": "Gap"}),
    "es": dict(title="Preparación de entrevista", short="Háblame de ti (60 segundos)", long="Presentación (2 minutos)",
               company="Por qué esta empresa", role="Por qué este cargo", questions="Preguntas probables", why="Por qué la hacen",
               answer="Respuesta sugerida", tips="Consejos", ask="Preguntas para el entrevistador", gaps="Cómo abordar las brechas",
               negotiation="Negociación", when="Cuándo mencionarlo", script="Qué decir",
               cats={"behavioral": "Comportamiento", "technical": "Técnica", "role": "Cargo", "company": "Empresa", "gap": "Brecha"}),
}


def prep_document(data: dict, lang: str, company: str, job_title: str) -> bytes:
    import io

    import docx

    L = _LABELS[lang]
    d = docx.Document()
    d.add_heading(f"{L['title']}: {job_title} – {company}", level=1)
    for key, label in (("pitch_short", L["short"]), ("pitch_long", L["long"]), ("why_company", L["company"]), ("why_role", L["role"])):
        d.add_heading(label, level=2)
        d.add_paragraph(data[key][lang])
    d.add_heading(L["questions"], level=2)
    for i, q in enumerate(data["questions"], 1):
        d.add_heading(f"{i}. {q['question'][lang]}  ({L['cats'].get(q['category'], q['category'])})", level=3)
        for label, field in ((L["why"], "why_they_ask"), (L["answer"], "answer"), (L["tips"], "tips")):
            p = d.add_paragraph()
            p.add_run(f"{label}: ").bold = True
            p.add_run(q[field][lang])
    d.add_heading(L["ask"], level=2)
    for q in data["questions_to_ask"]:
        d.add_paragraph(q[lang], style="List Bullet")
    if data["gap_strategies"]:
        d.add_heading(L["gaps"], level=2)
        for g in data["gap_strategies"]:
            p = d.add_paragraph(style="List Bullet")
            p.add_run(f"{g['gap'][lang]}: ").bold = True
            p.add_run(g["how_to_address"][lang])
    if data["negotiation"]:
        d.add_heading(L["negotiation"], level=2)
        for n in data["negotiation"]:
            d.add_heading(n["topic"][lang], level=3)
            for label, field in ((L["when"], "when_to_raise"), (L["script"], "script")):
                p = d.add_paragraph()
                p.add_run(f"{label}: ").bold = True
                p.add_run(n[field][lang])
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
