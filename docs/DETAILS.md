# SmartGov AI (Initial Prototype) — Detailed Documentation

> Detailed project layout, environment configuration, utility scripts, API reference, and deployment options moved from `README.md`.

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

## Environment Variables

Copy `.env.example` to `.env` before running:
- `GEMINI_API_KEY`: Google Gemini API key used by `/simplify`.
- `SECRET_KEY`: Long random secret key for Flask session signing in production.
- `DATABASE_PATH`: Path to SQLite database (defaults to `feedback.db`).
- `SESSION_COOKIE_SECURE`: Set to `true` when serving behind HTTPS.

## Production Servers & Utilities

**Windows (Waitress):**
```powershell
.venv\Scripts\waitress-serve.exe --host=0.0.0.0 --port=5000 wsgi:app
```

**Linux / macOS (Gunicorn):**
```bash
.venv/bin/gunicorn -w 4 -b 0.0.0.0:5000 wsgi:app
```

**Optional CLI Utilities:**
```powershell
.venv\Scripts\python.exe view_db.py
.venv\Scripts\python.exe generate_audio.py --schemes schemes.json
```

> **OCR Note:** For scanned PDF fallback, install system binaries for [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) and [Poppler](https://poppler.freedesktop.org/) (`pdf2image`).

## HTTP API Endpoints

- `GET /` — Main bilingual web interface.
- `GET /health` — Health check returning database and configuration readiness.
- `POST /simplify` — Accepts JSON `{"scheme_name": "..."}` or multipart `document` (`.pdf`) and returns `request_id`, `simplified`, `telugu`, and `voice_url`.
- `POST /feedback` — Accepts JSON `{"request_id": int, "rating": 1..5, "comment": "..."}`.
- `GET /analytics` — Renders feedback counts and average ratings per scheme.
