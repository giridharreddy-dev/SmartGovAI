# SmartGov AI

SmartGov AI is a Flask web application that simplifies complex Indian central and state government welfare scheme descriptions and PDFs into plain 6th-grade English, accurate Telugu translations, and spoken Telugu audio narration.

## Features

- **Pre-loaded Scheme Library:** Simplifies curated welfare schemes defined in `schemes_complex.json` (e.g., PM-JAY, PM-KISAN, Atal Pension Yojana, YSR Aarogyasri, YSR Rythu Bharosa).
- **PDF Upload & OCR Fallback:** Extracts embedded PDF text with `pdfplumber` and optionally falls back to `pytesseract` + `pdf2image` for scanned documents.
- **Bilingual Simplification:** Uses Google Gemini (`google-genai`) to return structured `eligibility`, `benefits`, `documents`, and `steps` summaries in simple English and Telugu.
- **Telugu Voice Output:** Generates MP3 narration via `gTTS` (with graceful degradation to text-only results if TTS is unavailable).
- **Feedback & Analytics:** Persists request logs and 1–5 star citizen feedback in SQLite (`feedback.db`) and renders aggregated statistics at `/analytics`.
- **Security Hardening:** Strict Content Security Policy (`script-src 'self'`, `style-src 'self'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, client-side HTML escaping, PDF magic-byte validation, and parameterized SQLite queries.

## Project Structure

```text
SmartGovAI/
├── app.py                    # Flask app factory (create_app) and routes
├── wsgi.py                   # Production WSGI entry point
├── database.py               # SQLite schema, parameterized queries, and analytics
├── generate_audio.py         # Optional batch script for pre-generating Telugu MP3s
├── view_db.py                # CLI tool to inspect logged requests and feedback
├── schemes_complex.json      # Curated government schemes dataset
├── templates/
│   ├── index.html            # Main bilingual simplification UI
│   └── analytics.html        # Scheme feedback analytics table
├── static/
│   ├── css/                  # Stylesheets (style.css, analytics.css)
│   ├── js/                   # Frontend logic (app.js)
│   └── audio/                # Generated Telugu MP3 files (gitignored)
├── tests/                    # Pytest unit and integration tests
├── .github/workflows/ci.yml  # GitHub Actions CI (Ruff + Pytest)
├── .env.example              # Environment variable template
├── requirements.txt          # Runtime dependencies
└── requirements-dev.txt      # Development and test dependencies
```

## Setup & Local Development

### 1. Create a virtual environment and install dependencies

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements-dev.txt
```

**Linux / macOS:**

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and set your keys:

```bash
cp .env.example .env
```

Required / recommended variables:

- `GEMINI_API_KEY`: Google Gemini API key used by `/simplify`.
- `SECRET_KEY`: Long random secret key for Flask session signing in production.
- `DATABASE_PATH`: Path to SQLite database (defaults to `feedback.db`).
- `SESSION_COOKIE_SECURE`: Set to `true` when serving over HTTPS.

### 3. Run the application

**Development:**

```powershell
.venv\Scripts\python.exe app.py
```

**Production (Windows with Waitress):**

```powershell
.venv\Scripts\waitress-serve.exe --host=0.0.0.0 --port=5000 wsgi:app
```

**Production (Linux with Gunicorn):**

```bash
.venv/bin/gunicorn -w 4 -b 0.0.0.0:5000 wsgi:app
```

### 4. Optional Utilities

- Inspect database records:
  ```powershell
  .venv\Scripts\python.exe view_db.py
  ```
- Pre-generate audio from a localized schemes JSON (`*_te` fields):
  ```powershell
  .venv\Scripts\python.exe generate_audio.py --schemes schemes.json
  ```

## API Endpoints

- `GET /` — Main web interface.
- `GET /health` — Health check returning database and configuration readiness.
- `POST /simplify` — Accepts JSON `{"scheme_name": "..."}` or multipart `document` (`.pdf`) and returns `request_id`, `simplified`, `telugu`, and `voice_url`.
- `POST /feedback` — Accepts JSON `{"request_id": int, "rating": 1..5, "comment": "..."}`.
- `GET /analytics` — Renders feedback counts and average ratings per scheme.

## Testing & Linting

```powershell
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m pytest -v
```

> **Note:** For scanned PDF OCR fallback, install system binaries for [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) and [Poppler](https://poppler.freedesktop.org/) (`pdf2image`).
