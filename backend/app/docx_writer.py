"""Write tailored content into a copy of the master DOCX, keeping its formatting.

Only the text inside existing paragraphs changes. Reordered or dropped bullets are made by
copying the original bullet paragraphs (with their numbering, spacing and fonts) and removing
the old ones, so every bullet keeps exactly the style it had. Then the DOCX can be turned
into a PDF with Microsoft Word (on Windows) or LibreOffice.
"""
from __future__ import annotations

import copy
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import docx
from docx.text.paragraph import Paragraph

from .errors import AppError

_pdf_lock = threading.Lock()


def _is_bold(run, p: Paragraph) -> bool:
    if run.bold is not None:
        return bool(run.bold)
    return bool(run.style is not None and run.style.font.bold) or bool(p.style.font.bold)


def set_text(p: Paragraph, text: str, keep_label: bool = False) -> None:
    """Replace a paragraph's text, keeping the formatting of its runs.

    keep_label=True keeps the leading bold label (e.g. "Programming:") and replaces the rest."""
    runs = p.runs
    start = 0
    if keep_label:
        # The label is the leading bold text, possibly split over several runs.
        last_bold = -1
        for i, r in enumerate(runs):
            if not r.text.strip():
                continue
            if not _is_bold(r, p):
                break
            last_bold = i
        start = last_bold + 1
        if start > 0 and runs[start - 1].text[-1:].isspace():
            text = text.lstrip()  # the label already ends with a space ("Programming: ")
    targets = runs[start:]
    if not targets:
        new = p.add_run(text)
        if runs:
            src_rpr = runs[-1]._r.rPr
            if src_rpr is not None:
                new._r.insert(0, copy.deepcopy(src_rpr))
            new.bold = False
        return
    targets[0].text = text
    for r in targets[1:]:
        r.text = ""


def write_tailored(master_path: Path, content: dict, roles: dict[int, str], out_path: Path) -> None:
    document = docx.Document(str(master_path))
    paras = list(document.paragraphs)  # body paragraphs, same numbering as the paragraph map

    if content.get("summary"):
        set_text(paras[content["summary"]["para"]], content["summary"]["text"])

    for s in content.get("skills", []):
        set_text(paras[s["para"]], " " + " | ".join(s["items"]), keep_label=True)

    for g in content.get("groups", []):
        bullets = g["bullets"]
        if not bullets:
            continue
        # All original bullets of the group are replaced (dropped ones simply are not re-added).
        group_elems = [paras[i]._p for i in g["original_paras"]]
        first = group_elems[0]
        for b in bullets:
            src = paras[b["source_para"]]
            new_el = copy.deepcopy(src._p)
            first.addprevious(new_el)
            new_p = Paragraph(new_el, src._parent)
            if roles.get(b["source_para"]) == "labeled_bullet":
                set_text(new_p, " " + b["text"].lstrip(), keep_label=True)
            else:
                set_text(new_p, b["text"])
        for el in group_elems:
            el.getparent().remove(el)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(out_path))


# ---- PDF -------------------------------------------------------------------------------------


def _word_to_pdf(src: Path, dst: Path) -> None:
    import pythoncom  # type: ignore[import-not-found]
    import win32com.client  # type: ignore[import-not-found]

    pythoncom.CoInitialize()
    word = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(str(src), ReadOnly=True, AddToRecentFiles=False)
        try:
            doc.SaveAs2(str(dst), FileFormat=17)  # 17 = PDF
        finally:
            doc.Close(False)
    finally:
        if word is not None:
            word.Quit()
        pythoncom.CoUninitialize()


def _soffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "win32":
        for base in (Path("C:/Program Files/LibreOffice"), Path("C:/Program Files (x86)/LibreOffice")):
            exe = base / "program" / "soffice.exe"
            if exe.exists():
                return str(exe)
    return None


def _libreoffice_to_pdf(src: Path, dst: Path) -> None:
    exe = _soffice()
    if not exe:
        raise AppError("pdf_unavailable", 503)
    with tempfile.TemporaryDirectory() as tmp:
        profile = Path(tmp) / "profile"
        subprocess.run(
            [exe, f"-env:UserInstallation=file:///{profile.as_posix().lstrip('/')}", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
            check=True,
            capture_output=True,
            timeout=180,
        )
        produced = Path(tmp) / (src.stem + ".pdf")
        shutil.move(str(produced), str(dst))


def to_pdf(src: Path, dst: Path) -> None:
    """Convert a DOCX to PDF. Word first (identical to what you see in Word), then LibreOffice."""
    with _pdf_lock:
        if sys.platform == "win32":
            try:
                _word_to_pdf(src, dst)
                return
            except ImportError:
                pass
            except Exception:  # noqa: BLE001 - Word missing or failed: try LibreOffice
                if not _soffice():
                    raise AppError("pdf_failed", 500) from None
        try:
            _libreoffice_to_pdf(src, dst)
        except AppError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise AppError("pdf_failed", 500) from exc


def page_count(pdf: Path) -> int | None:
    try:
        import pdfplumber

        with pdfplumber.open(str(pdf)) as doc:
            return len(doc.pages)
    except Exception:  # noqa: BLE001
        return None
