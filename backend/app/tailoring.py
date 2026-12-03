"""Turn Claude's tailored CV into content tied to the master CV's paragraphs, and check it.

The content format (stored on each resume version):
    {
      "summary": {"para": 4, "text": "..."} | None,
      "skills":  [{"para": 6, "items": ["Python", "SQL"]}, ...],
      "groups":  [{"group_para": 19, "bullets": [{"source_para": 21, "text": "..."}, ...]}, ...]
    }
Every piece of text points at the original paragraph it replaces, which is what lets the
DOCX writer keep the original formatting. The checks below enforce the no-invention rule
as far as a program can: skill items must exist in the original line, bullets must come
from the same group, and new numbers or new technical terms are flagged for review.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field

from .cv_map import parse_fields
from .models import CVParagraph, MasterCV

BULLET_ROLES = {"bullet", "labeled_bullet"}
GROUP_ROLES = {"job_header", "subheading"}
GROWTH_LIMIT = 0.15


@dataclass
class Structure:
    paras: dict[int, CVParagraph]
    summary_para: int | None
    skill_paras: list[int]
    groups: dict[int, list[int]] = field(default_factory=dict)  # group heading -> bullet paragraphs, in order
    cv_text_lower: str = ""


def structure(master: MasterCV) -> Structure:
    paras = {p.index: p for p in master.paragraphs}
    summary = next((p.index for p in master.paragraphs if p.role == "summary"), None)
    skills = [p.index for p in master.paragraphs if p.role == "skill_group"]
    groups: dict[int, list[int]] = {}
    current: int | None = None
    section = None
    for p in master.paragraphs:
        if p.role == "section_heading" or p.section != section:
            section = p.section
            current = p.index if p.role == "section_heading" else None
        if p.role in GROUP_ROLES:
            current = p.index
        elif p.role in BULLET_ROLES and current is not None:
            groups.setdefault(current, []).append(p.index)
    text = " ".join(p.text for p in master.paragraphs)
    return Structure(paras, summary, skills, groups, text.lower())


def cv_prompt_text(master: MasterCV) -> str:
    lines = []
    for p in master.paragraphs:
        if p.role == "blank":
            continue
        line = f"[{p.index}] ({p.section} / {p.role}) {p.text.replace(chr(9), '  ')}"
        if p.role == "skill_group":
            # Exact item list, so skill_groups can return items verbatim.
            items = (parse_fields("skill_group", p.text) or {}).get("items", [])
            line += f"\n    items={json.dumps(items, ensure_ascii=False)}"
        lines.append(line)
    return "\n".join(lines)


# ---- Checks ------------------------------------------------------------------------------------

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
TERM = re.compile(r"[A-Za-zÁÉÍÓÚÑáéíóúñ][\w+#./-]*")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in NUMBER.findall(text)}


def _looks_technical(word: str) -> bool:
    core = word.strip(".,;:()")
    if len(core) < 2:
        return False
    return any(c.isdigit() for c in core) or any(c in "+#" for c in core) or any(c.isupper() for c in core[1:])


def new_terms(text: str, cv_lower: str) -> list[str]:
    """Words that look like tools or technologies and appear nowhere in the original CV."""
    found = []
    for sentence in re.split(r"(?<=[.;:!?])\s+", text):
        words = TERM.findall(sentence)
        for i, w in enumerate(words):
            core = w.strip(".,;:()/-")
            capital_mid = i > 0 and core[:1].isupper()
            if (capital_mid or _looks_technical(core)) and core.lower() not in cv_lower and core not in found:
                found.append(core)
    return found


def _warn(warnings: list, code: str, para: int | None, detail: str = "") -> None:
    warnings.append({"code": code, "para": para, "detail": detail})


def validate(content: dict, st: Structure) -> tuple[dict, list[dict]]:
    """Clean the content against the master structure. Returns (clean content, warnings)."""
    warnings: list[dict] = []
    clean: dict = {"summary": None, "skills": [], "groups": []}

    # Summary
    s = content.get("summary")
    if st.summary_para is not None and s and (s.get("text") or "").strip():
        text = s["text"].strip()
        original = st.paras[st.summary_para].text
        for n in sorted(_numbers(text) - _numbers(st.cv_text_lower)):
            _warn(warnings, "new_number", st.summary_para, n)
        for t in new_terms(text, st.cv_text_lower):
            _warn(warnings, "new_term", st.summary_para, t)
        if len(text) > len(original) * (1 + GROWTH_LIMIT):
            _warn(warnings, "longer_text", st.summary_para, f"{len(original)}→{len(text)}")
        clean["summary"] = {"para": st.summary_para, "text": text}

    # Skill lines: reorder or drop only
    given = {g.get("para"): g for g in content.get("skills", []) if isinstance(g, dict)}
    for para in st.skill_paras:
        original_items = (parse_fields("skill_group", st.paras[para].text) or {}).get("items", [])
        by_norm = {_norm(i): i for i in original_items}
        g = given.get(para)
        if not g:
            clean["skills"].append({"para": para, "items": original_items})
            continue
        items: list[str] = []
        for item in g.get("items", []):
            match = by_norm.get(_norm(item))
            if match is None:
                _warn(warnings, "skill_not_in_cv", para, item)
            elif match not in items:
                items.append(match)
        clean["skills"].append({"para": para, "items": items or original_items})
    for para in given:
        if para not in st.skill_paras:
            _warn(warnings, "unknown_paragraph", para)

    # Bullet groups: reorder, reword, drop; each bullet from its own group
    given_groups = {g.get("group_para"): g for g in content.get("groups", []) if isinstance(g, dict)}
    for group_para, originals in st.groups.items():
        g = given_groups.get(group_para)
        if not g:
            clean["groups"].append(
                {"group_para": group_para, "bullets": [{"source_para": i, "text": st.paras[i].text} for i in originals]}
            )
            continue
        bullets, used = [], set()
        for b in g.get("bullets", []):
            src, text = b.get("source_para"), (b.get("text") or "").strip()
            if src not in originals or src in used or not text:
                _warn(warnings, "bullet_not_in_group", src, text[:80])
                continue
            used.add(src)
            source_text = st.paras[src].text
            if st.paras[src].role == "labeled_bullet":
                # The bold label stays as in the original; only the body is rewritten.
                label = (parse_fields("labeled_bullet", source_text) or {}).get("label", "")
                if label and text.lower().startswith(label.lower()):
                    text = text[len(label):].lstrip(" :")
            for n in sorted(_numbers(text) - _numbers(source_text)):
                _warn(warnings, "new_number", src, n)
            for t in new_terms(text, st.cv_text_lower):
                _warn(warnings, "new_term", src, t)
            body_len = len((parse_fields("labeled_bullet", source_text) or {}).get("body", source_text)) if st.paras[src].role == "labeled_bullet" else len(source_text)
            if len(text) > body_len * (1 + GROWTH_LIMIT):
                _warn(warnings, "longer_text", src, f"{body_len}→{len(text)}")
            bullets.append({"source_para": src, "text": text})
        if not bullets:
            bullets = [{"source_para": i, "text": st.paras[i].text} for i in originals]
            _warn(warnings, "empty_group_restored", group_para)
        clean["groups"].append({"group_para": group_para, "bullets": bullets})
    for gp in given_groups:
        if gp not in st.groups:
            _warn(warnings, "unknown_paragraph", gp)
    return clean, warnings


def from_ai(tailored) -> dict:
    """Convert Claude's TailoredCV into the content format (before validation)."""
    return {
        "summary": {"text": tailored.summary},
        "skills": [{"para": g.source_para, "items": g.items} for g in tailored.skill_groups],
        "groups": [
            {"group_para": g.group_para, "bullets": [{"source_para": b.source_para, "text": b.text} for b in g.bullets]}
            for g in tailored.groups
        ],
    }


def comparison(content: dict, st: Structure) -> list[dict]:
    """Original and tailored text side by side, in CV order, for the compare view."""
    rows: list[dict] = []
    if content.get("summary"):
        p = content["summary"]["para"]
        rows.append({"kind": "summary", "para": p, "original": st.paras[p].text, "tailored": content["summary"]["text"]})
    for s in content.get("skills", []):
        original = st.paras[s["para"]].text
        label = (parse_fields("skill_group", original) or {}).get("label", "")
        original_items = (parse_fields("skill_group", original) or {}).get("items", [])
        rows.append(
            {
                "kind": "skills", "para": s["para"], "label": label, "original": original,
                "tailored": f"{label}: " + " | ".join(s["items"]), "original_items": original_items,
            }
        )
    for g in content.get("groups", []):
        heading = st.paras[g["group_para"]].text
        originals = st.groups.get(g["group_para"], [])
        kept = {b["source_para"] for b in g["bullets"]}
        rows.append(
            {
                "kind": "group",
                "para": g["group_para"],
                "heading": heading.replace("\t", "  ·  "),
                "original": [st.paras[i].text for i in originals],
                "tailored": [b["text"] for b in g["bullets"]],
                "dropped": [st.paras[i].text for i in originals if i not in kept],
                "original_bullets": [{"source_para": i, "text": st.paras[i].text} for i in originals],
            }
        )
    return rows
