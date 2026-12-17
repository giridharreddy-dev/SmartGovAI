# SmartGov AI

SmartGov AI is a Python + Flask prototype that simplifies Indian government welfare scheme descriptions and PDFs into plain 6th-grade English, Telugu translations, and spoken Telugu MP3 audio narration (`gTTS` + Gemini).

## Core Features

- **Curated Scheme Library & PDF Simplification:** Simplifies schemes in `schemes_complex.json` or uploaded PDFs (`pdfplumber` + optional OCR fallback) into `eligibility`, `benefits`, `documents`, and `steps`.
- **Bilingual Output & Audio:** Produces plain English and Telugu summaries with cached MP3 voice output.
- **SQLite Analytics & Hardening:** Tracks usage and 1–5 star ratings in SQLite (`/analytics`), protected by CSP headers, HTML escaping, PDF magic-byte validation, and parameterized queries.

## Quick Start

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements-dev.txt
copy .env.example .env
.venv\Scripts\python.exe app.py
```

**Linux / macOS:**
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
.venv/bin/python app.py
```

Set `GEMINI_API_KEY` and `SECRET_KEY` inside `.env`.

## Testing & Linting

```powershell
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m pytest -v
```

## Documentation

See [Detailed Setup, Utilities & API Reference](docs/DETAILS.md) for the directory layout, production WSGI commands (`waitress` / `gunicorn`), CLI tools (`view_db.py`, `generate_audio.py`), OCR dependencies, and API endpoints.
