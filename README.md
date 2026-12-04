# AI Career Assistant

A local, bilingual (English/Spanish) app to manage master CVs, tailor them to job offers while
keeping the original ATS-friendly format, track applications and prepare interviews.

Everything runs on your own computer. Your CVs, database and generated files stay in the
`data/` folder next to this file, which is never uploaded to GitHub. Only AI requests (from Phase 2)
go over the internet.

## Uso en Windows (español)

1. Instala Python 3.11 o superior desde https://www.python.org/downloads/ (marca **Add python.exe to PATH**).
2. Copia esta carpeta en `C:\Users\<tu usuario>\Documents\CV projects`.
3. Haz doble clic en **install.bat** (solo la primera vez).
4. Haz doble clic en **start.bat**. Se abre el navegador con la app. Deja la ventana negra abierta mientras la usas.
5. Para usar Claude, ve a **Configuración → Conexión con Claude** y pega tu clave de API. Se guarda solo en el archivo
   `.env` de esta carpeta (nunca se sube a GitHub).

## Usage (English)

1. Install Python 3.11+ (tick "Add python.exe to PATH").
2. Double-click `install.bat` once, then `start.bat` every time.
3. The app opens at http://127.0.0.1:8765 and only listens on this computer.

## Status

| Phase | Scope | Status |
| --- | --- | --- |
| 1. Foundation | Screens (EN/ES), local login, database, master CV upload, paragraph map, profile | Done |
| 2. Job application intelligence | Job fit analysis, tailored CV (DOCX + PDF via Word), compare, edit, approve, download | Done |
| Job search | "Find Jobs" tab: portal search links, paste offers, match %, save/discard, turn into application | Done |
| 3. Interview preparation | Pitches, Q&A with grounded answers, negotiation notes, typed simulator with English feedback | Done |
| 4. Application management | Tracker with 10 statuses, document history | Planned |
| 5. Testing and deployment | End-to-end tests, installer | Planned |

## How it works

- `backend/` – Python (FastAPI). SQLite database at `data/career.db`; master CVs in `data/masters/`.
  - Master CVs are stored read-only with a SHA-256 checksum. The database refuses to delete a master
    or swap its file; replacing one archives the old row.
  - `app/cv_map.py` labels every paragraph of the DOCX (name, summary, skill group, job, bullet…).
    Later phases write tailored text back into those exact paragraphs, so the layout is preserved.
  - `app/profile.py` pairs the English and Spanish paragraphs into one profile item per fact.
    Every edit is kept in history.
  - `app/ai.py` calls Claude with structured outputs (fit analysis, tailored CV). The API key lives in
    `.env` (gitignored) and is never sent to the browser.
  - `app/tailoring.py` ties every tailored sentence to the master paragraph it replaces and checks the
    no-invention rules: skills can only be reordered or dropped, bullets stay in their own job, and new
    numbers or new technical terms are flagged for review before approval.
  - `app/jobs.py` builds search links for LinkedIn, Indeed, Workana, Get on Board and Torre and keeps the offers you paste
    (job leads) with their match %. The app never reads the portals by itself: that can break and may
    go against their terms. Turning an offer into an application copies its analysis, so Claude is not
    called twice.
  - `app/docx_writer.py` writes the text into a copy of the master DOCX (fonts, bullets and spacing
    kept) and converts it to PDF with Microsoft Word, or LibreOffice as fallback.
  - Approved CV versions are locked in the database and their files are made read-only.
  - `app/coach.py` prepares interviews (introduction, likely questions with answers, questions to ask,
    gaps, negotiation) from the profile and the job, in English and Spanish, exportable to Word, and runs
    the typed interview simulator with feedback and English corrections at your practice level.
- `frontend/` – React + TypeScript + Tailwind. `npm run build` writes the screens into
  `backend/app/static`, which is committed so the app runs with Python only.

## Development

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m pytest            # backend tests
python -m app               # run the app on http://127.0.0.1:8765
cd ../frontend && npm install && npm run dev   # screens with hot reload (proxies /api)
```
