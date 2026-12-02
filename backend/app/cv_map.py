"""Read a master CV and label each paragraph (the paragraph map).

The labels let later phases put tailored text back into the exact paragraph it came from,
so the original layout, fonts and spacing are kept. Detection uses formatting clues
(bold runs, font size, numbering, tabs) with English and Spanish section keywords.
The user reviews and can correct every label on screen.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import docx
from docx.text.paragraph import Paragraph


@dataclass
class MappedParagraph:
    index: int
    text: str
    role: str
    section: str


SECTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "summary": ("profile", "summary", "about", "perfil", "resumen", "acerca", "objetivo", "objective"),
    "skills": ("skills", "habilidades", "competencias", "aptitudes", "conocimientos"),
    "experience": ("experience", "experiencia", "employment", "work history", "trayectoria"),
    "projects": ("project", "proyecto"),
    "education": ("education", "educacion", "formacion", "estudios", "academic"),
    "certifications": ("certification", "certificacion", "certificates", "certificados", "licenses"),
    "languages": ("languages", "idiomas"),
}

DATE_HINT = re.compile(r"(19|20)\d{2}|present|actualidad|presente|current", re.IGNORECASE)


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def section_for_heading(text: str) -> str:
    t = _plain(text)
    for section, words in SECTION_KEYWORDS.items():
        if any(w in t for w in words):
            return section
    return "other"


def _has_numbering(p: Paragraph) -> bool:
    ppr = p._p.pPr
    if ppr is not None and ppr.numPr is not None:
        return True
    style = p.style
    while style is not None:
        sppr = style.element.pPr
        if sppr is not None and sppr.numPr is not None:
            return True
        style = style.base_style
    return False


def _run_is_bold(run, p: Paragraph) -> bool:
    if run.bold is not None:
        return bool(run.bold)
    if run.style is not None and run.style.font.bold:
        return True
    return bool(p.style.font.bold)


def _max_size(p: Paragraph) -> float | None:
    sizes = [r.font.size.pt for r in p.runs if r.font.size is not None and r.text.strip()]
    if sizes:
        return max(sizes)
    if p.style.font.size is not None:
        return p.style.font.size.pt
    return None


def _letters_upper(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return len(letters) >= 3 and all(c.isupper() for c in letters)


def classify_docx_paragraph(p: Paragraph, position: int, seen_heading: bool) -> str:
    text = p.text.strip()
    if not text:
        return "blank"
    runs = [r for r in p.runs if r.text.strip()]
    all_bold = bool(runs) and all(_run_is_bold(r, p) for r in runs)
    first_bold = bool(runs) and _run_is_bold(runs[0], p)
    size = _max_size(p)
    centered = p.alignment is not None and int(p.alignment) == 1

    if not seen_heading:
        if position == 0 or (all_bold and size and size >= 16):
            return "name"
        if "@" in text or "|" in text or re.search(r"\+?\d[\d\s-]{6,}", text):
            return "contact"
        if centered or position <= 2:
            return "headline"
    if _letters_upper(text) and (all_bold or (size and size >= 12)) and len(text) <= 60:
        return "section_heading"
    numbered = _has_numbering(p)
    # Text of the leading bold runs (a label can be split across several runs).
    bold_prefix = ""
    for r in p.runs:
        if r.text and not r.text.strip():
            bold_prefix += r.text
            continue
        if not _run_is_bold(r, p):
            break
        bold_prefix += r.text
    first_text = bold_prefix.strip()
    if numbered:
        if first_bold and not all_bold and first_text.endswith(":"):
            return "labeled_bullet"
        return "bullet"
    if first_bold and "\t" in p.text and DATE_HINT.search(p.text):
        return "job_header"
    if all_bold and text.endswith(":"):
        return "subheading"
    if first_bold and not all_bold and first_text.endswith(":"):
        return "skill_group"
    if all_bold and DATE_HINT.search(text):
        return "job_header"
    return "text"


def map_docx(path: str | Path) -> list[MappedParagraph]:
    document = docx.Document(str(path))
    out: list[MappedParagraph] = []
    section = "header"
    seen_heading = False
    for i, p in enumerate(document.paragraphs):
        role = classify_docx_paragraph(p, i, seen_heading)
        if role == "section_heading":
            seen_heading = True
            section = section_for_heading(p.text)
        elif section == "summary" and role == "text":
            role = "summary"
        out.append(MappedParagraph(index=i, text=p.text, role=role, section=section))
    return out


def map_pdf(path: str | Path) -> list[MappedParagraph]:
    """PDF fallback: text lines only, no formatting. Good enough to build the profile;
    format preservation needs the DOCX."""
    import pdfplumber

    lines: list[str] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            lines.extend((page.extract_text() or "").splitlines())
    out: list[MappedParagraph] = []
    section = "header"
    seen_heading = False
    for i, line in enumerate(lines):
        text = line.strip()
        if not text:
            role = "blank"
        elif _letters_upper(text) and len(text) <= 60 and i > 0:
            role, seen_heading, section = "section_heading", True, section_for_heading(text)
        elif not seen_heading:
            role = "name" if i == 0 else ("contact" if ("@" in text or "|" in text) else "headline")
        elif text[:1] in "•-–·▪●":
            role, text = "bullet", text[1:].strip()
        elif DATE_HINT.search(text) and (" — " in text or " - " in text or " | " in text):
            role = "job_header"
        elif text.endswith(":"):
            role = "subheading"
        elif ":" in text[:60] and section == "skills":
            role = "skill_group"
        else:
            role = "summary" if section == "summary" else "text"
        out.append(MappedParagraph(index=i, text=text, role=role, section=section))
    return out


def map_file(path: str | Path, file_type: str) -> list[MappedParagraph]:
    return map_docx(path) if file_type == "docx" else map_pdf(path)


# ---- Structured fields parsed from a paragraph's text -------------------------------------

JOB_SPLIT = re.compile(r"\s+[—–-]\s+")


def parse_fields(role: str, text: str) -> dict | None:
    t = text.strip()
    if role == "job_header":
        main, _, dates = t.partition("\t")
        if not dates:
            m = re.search(r"((?:[A-Za-zÁÉÍÓÚáéíóúñ]+\.?\s+)?(?:19|20)\d{2}\s*[–-].*)$", main)
            if m:
                dates, main = m.group(1), main[: m.start()]
        parts = JOB_SPLIT.split(main.strip(), maxsplit=1)
        company = parts[0].strip()
        title = parts[1].strip() if len(parts) > 1 else ""
        return {"company": company, "title": title, "dates": dates.strip()}
    if role in ("skill_group", "labeled_bullet"):
        label, _, rest = t.partition(":")
        fields: dict = {"label": label.strip(), "body": rest.strip()}
        if role == "skill_group":
            fields["items"] = [s.strip() for s in rest.split("|") if s.strip()]
        return fields
    if role == "subheading":
        return {"label": t.rstrip(":").strip()}
    return None
