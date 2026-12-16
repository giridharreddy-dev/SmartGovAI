"""Flask web application for SmartGovAI welfare scheme simplification."""

from __future__ import annotations

import json
import logging
import os
import secrets
import uuid
from typing import Any

import pdfplumber
from dotenv import load_dotenv
from flask import Flask, current_app, jsonify, render_template, request, url_for
from google import genai
from google.genai import types
from gtts import gTTS
from werkzeug.utils import secure_filename

import database

try:
    import pytesseract
    from pdf2image import convert_from_path

    OCR_AVAILABLE = True
except ImportError:
    pytesseract = None
    convert_from_path = None
    OCR_AVAILABLE = False

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REQUIRED_SECTIONS = ("eligibility", "benefits", "documents", "steps")
MAX_SCHEME_NAME_LEN = 120
MAX_COMMENT_LEN = 1000
MAX_COMPLEX_TEXT_LEN = 25000


class ServiceUnavailableError(RuntimeError):
    """Raised when an upstream AI service is not configured or unavailable."""


def _configure_logging() -> None:
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=os.environ.get("LOG_LEVEL", "INFO").upper(),
            format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        )


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def load_schemes(schemes_path: str) -> dict[str, dict[str, Any]]:
    """Load pre-configured welfare schemes from JSON."""
    if not os.path.exists(schemes_path):
        logger.warning("Schemes file not found at %s; starting with empty scheme list.", schemes_path)
        return {}
    with open(schemes_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("Schemes JSON must map scheme names to scheme objects.")
    return data


def extract_text_from_pdf(file_path: str) -> str:
    """Extract embedded text from a PDF file using pdfplumber."""
    chunks: list[str] = []
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                chunks.append(page_text)
    return "\n".join(chunks).strip()


def extract_text_with_ocr_fallback(file_path: str) -> str:
    """Extract text from PDF, falling back to OCR when text is sparse and OCR is installed."""
    text = extract_text_from_pdf(file_path)
    if len(text) > 100 or not OCR_AVAILABLE:
        return text
    try:
        logger.info("Low embedded PDF text (%d chars); attempting OCR fallback.", len(text))
        images = convert_from_path(file_path, dpi=200)
        ocr_chunks = [
            pytesseract.image_to_string(img, lang="hin+eng") for img in images
        ]
        ocr_text = "\n".join(ocr_chunks).strip()
        return ocr_text or text
    except Exception:
        logger.exception("OCR fallback failed; returning extracted text.")
        return text


def _sanitize_scheme_name(raw_name: str, fallback: str = "Uploaded Document") -> str:
    cleaned = " ".join(raw_name.replace("\r", " ").replace("\n", " ").split()).strip()
    if not cleaned:
        return fallback
    return cleaned[:MAX_SCHEME_NAME_LEN]


def _validate_ai_payload(payload: Any) -> dict[str, dict[str, str]]:
    """Validate that Gemini returned the expected simplified + telugu schema."""
    if not isinstance(payload, dict):
        raise ValueError("AI response is not a JSON object.")

    validated: dict[str, dict[str, str]] = {}
    for lang_key in ("simplified", "telugu"):
        section = payload.get(lang_key)
        if not isinstance(section, dict):
            raise ValueError(f"Missing or invalid '{lang_key}' object in AI response.")
        normalized: dict[str, str] = {}
        for field in REQUIRED_SECTIONS:
            value = section.get(field)
            if value is None or not str(value).strip():
                raise ValueError(f"Missing '{lang_key}.{field}' in AI response.")
            normalized[field] = str(value).strip()
        validated[lang_key] = normalized
    return validated


def _get_gemini_client() -> genai.Client:
    """Lazily initialize and cache the Gemini API client on the Flask app."""
    client = current_app.extensions.get("gemini_client")
    if client is not None:
        return client

    api_key = current_app.config.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ServiceUnavailableError(
            "GEMINI_API_KEY is not configured. Set it in your environment to simplify schemes."
        )

    client = genai.Client(api_key=api_key)
    current_app.extensions["gemini_client"] = client
    return client


def call_gemini_simplify(
    complex_text: str,
    scheme_name: str,
    client: genai.Client | None = None,
    model_name: str | None = None,
) -> dict[str, dict[str, str]]:
    """Call Gemini to simplify a scheme description into English and Telugu."""
    safe_name = _sanitize_scheme_name(scheme_name, fallback="Government Scheme")
    bounded_text = complex_text.strip()[:MAX_COMPLEX_TEXT_LEN]
    prompt = f"""
You are an expert at simplifying complex government schemes for rural citizens.

Analyze the following scheme description (Name: {safe_name}):
\"\"\"{bounded_text}\"\"\"

Extract and simplify the information into four categories using clear, easy-to-understand English (6th grade level). Then provide an accurate Telugu translation for each category.

You MUST return the output strictly as a JSON object matching this schema:
{{
    "simplified": {{
        "eligibility": "Who can apply?",
        "benefits": "What do they get?",
        "documents": "What documents are needed?",
        "steps": "How to apply step by step?"
    }},
    "telugu": {{
        "eligibility": "Telugu translation of eligibility",
        "benefits": "Telugu translation of benefits",
        "documents": "Telugu translation of documents",
        "steps": "Telugu translation of steps"
    }}
}}
"""
    active_client = client or _get_gemini_client()
    active_model = model_name or current_app.config.get("GEMINI_MODEL", "gemini-2.5-flash")

    response = active_client.models.generate_content(
        model=active_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    parsed = json.loads(response.text)
    return _validate_ai_payload(parsed)


def generate_telugu_audio(telugu_data: dict[str, str], scheme_name: str) -> str | None:
    """Synthesize Telugu MP3 narration and return its static URL, or None if TTS fails."""
    telugu_full = (
        f"{scheme_name} పథకం. "
        f"అర్హత: {telugu_data['eligibility']}. "
        f"ప్రయోజనాలు: {telugu_data['benefits']}. "
        f"అవసరమైన పత్రాలు: {telugu_data['documents']}. "
        f"దరఖాస్తు దశలు: {telugu_data['steps']}."
    )
    audio_folder = current_app.config["AUDIO_FOLDER"]
    os.makedirs(audio_folder, exist_ok=True)
    audio_filename = f"{uuid.uuid4()}.mp3"
    file_path = os.path.abspath(os.path.join(audio_folder, audio_filename))

    try:
        tts = gTTS(text=telugu_full, lang="te", slow=False)
        tts.save(file_path)
    except Exception:
        logger.warning("Telugu TTS generation failed; continuing without audio.", exc_info=True)
        return None

    static_folder = os.path.abspath(current_app.static_folder or os.path.join(BASE_DIR, "static"))
    try:
        if os.path.commonpath([static_folder, file_path]) == static_folder:
            rel_path = os.path.relpath(file_path, static_folder).replace("\\", "/")
            return url_for("static", filename=rel_path)
    except ValueError:
        pass
    return url_for("static", filename=f"audio/{audio_filename}")


def _is_valid_pdf_upload(file_storage: Any) -> bool:
    """Verify PDF magic header without permanently advancing the upload stream."""
    header = file_storage.stream.read(5)
    file_storage.stream.seek(0)
    return header == b"%PDF-"


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the SmartGovAI Flask application."""
    _configure_logging()
    if test_config is None:
        load_dotenv()

    app = Flask(
        __name__,
        static_folder=os.path.join(BASE_DIR, "static"),
        template_folder=os.path.join(BASE_DIR, "templates"),
    )

    configured_secret = os.environ.get("SECRET_KEY", "").strip()
    if not configured_secret and not (test_config and test_config.get("TESTING")):
        logger.warning(
            "SECRET_KEY is not set; generating an ephemeral secret key for this process."
        )
    secret_key = configured_secret or secrets.token_hex(32)

    max_mb = int(os.environ.get("MAX_CONTENT_LENGTH_MB", "10"))
    app.config.from_mapping(
        SECRET_KEY=secret_key,
        MAX_CONTENT_LENGTH=max_mb * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=_parse_bool(os.environ.get("SESSION_COOKIE_SECURE"), default=False),
        DATABASE_PATH=os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "feedback.db")),
        UPLOAD_FOLDER=os.environ.get("UPLOAD_FOLDER", os.path.join(BASE_DIR, "uploads")),
        AUDIO_FOLDER=os.environ.get("AUDIO_FOLDER", os.path.join(BASE_DIR, "static", "audio")),
        SCHEMES_PATH=os.environ.get("SCHEMES_PATH", os.path.join(BASE_DIR, "schemes_complex.json")),
        GEMINI_API_KEY=os.environ.get("GEMINI_API_KEY", ""),
        GEMINI_MODEL=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
    )

    if test_config:
        app.config.update(test_config)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["AUDIO_FOLDER"], exist_ok=True)
    database.init_db(app.config["DATABASE_PATH"])
    app.extensions["schemes"] = load_schemes(app.config["SCHEMES_PATH"])

    if not OCR_AVAILABLE:
        logger.info("OCR libraries unavailable; scanned PDF OCR fallback disabled.")

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' data:; "
            "media-src 'self'; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'; "
            "form-action 'self'",
        )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        return response

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify({"error": f"File too large (max {max_mb}MB)"}), 413

    @app.errorhandler(500)
    def internal_error(_error):
        logger.exception("Unhandled internal server error.")
        return jsonify({"error": "Internal server error"}), 500

    @app.route("/health", methods=["GET"])
    def health():
        db_ok = False
        try:
            db_ok = database.check_db_health(app.config["DATABASE_PATH"])
        except Exception:
            logger.exception("Database health check failed.")
        status_code = 200 if db_ok else 503
        return (
            jsonify(
                {
                    "status": "ok" if db_ok else "degraded",
                    "database": "ok" if db_ok else "error",
                    "schemes_loaded": len(app.extensions["schemes"]),
                    "gemini_configured": bool(app.config.get("GEMINI_API_KEY", "").strip()),
                }
            ),
            status_code,
        )

    @app.route("/", methods=["GET"])
    def index():
        schemes = app.extensions["schemes"]
        return render_template("index.html", schemes=list(schemes.keys()))

    @app.route("/simplify", methods=["POST"])
    def simplify():
        schemes = app.extensions["schemes"]
        db_path = app.config["DATABASE_PATH"]

        if request.files and "document" in request.files:
            file = request.files["document"]
            raw_filename = file.filename or ""
            if not raw_filename.strip():
                return jsonify({"error": "No file selected"}), 400
            if not raw_filename.lower().endswith(".pdf"):
                return jsonify({"error": "Only PDF files are supported"}), 400
            if not _is_valid_pdf_upload(file):
                return jsonify({"error": "Invalid PDF file content"}), 400

            safe_name = secure_filename(raw_filename)
            stem = os.path.splitext(safe_name)[0]
            if stem.lower() == "pdf" or not stem:
                stem = "Uploaded Document"
            scheme_name = _sanitize_scheme_name(stem)

            temp_path = os.path.join(app.config["UPLOAD_FOLDER"], f"{uuid.uuid4()}.pdf")
            try:
                file.save(temp_path)
                complex_text = extract_text_with_ocr_fallback(temp_path)
            except Exception:
                logger.exception("Failed to read uploaded PDF.")
                return jsonify({"error": "Failed to read PDF document"}), 500
            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)

            if not complex_text:
                return jsonify({"error": "No text could be extracted from the PDF."}), 400
            source = "pdf"
        else:
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or not isinstance(data.get("scheme_name"), str):
                return jsonify({"error": "Missing or invalid scheme_name"}), 400

            scheme_name = data["scheme_name"].strip()
            scheme_data = schemes.get(scheme_name)
            if not scheme_data:
                return jsonify({"error": "Scheme not found"}), 404

            complex_text = scheme_data.get("original_complex_text", "")
            if not complex_text:
                return jsonify({"error": "No description available"}), 400
            source = "dropdown"

        try:
            ai_result = call_gemini_simplify(complex_text, scheme_name)
        except ServiceUnavailableError as exc:
            return jsonify({"error": str(exc)}), 503
        except Exception:
            logger.exception("Gemini simplification failed for scheme '%s'.", scheme_name)
            return jsonify({"error": "Failed to simplify scheme via AI service."}), 502

        request_id = database.log_request(scheme_name, source, db_path=db_path)
        voice_url = generate_telugu_audio(ai_result["telugu"], scheme_name)

        return jsonify(
            {
                "request_id": request_id,
                "simplified": ai_result["simplified"],
                "telugu": ai_result["telugu"],
                "voice_url": voice_url,
            }
        )

    @app.route("/analytics", methods=["GET"])
    def analytics():
        stats = database.get_analytics(app.config["DATABASE_PATH"])
        return render_template("analytics.html", stats=stats)

    @app.route("/feedback", methods=["POST"])
    def feedback():
        """Receive validated rating and comment from frontend."""
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or "request_id" not in data or "rating" not in data:
            return jsonify({"error": "Missing request_id or rating"}), 400

        request_id = data["request_id"]
        rating = data["rating"]
        comment = data.get("comment", "")

        if isinstance(request_id, bool) or not isinstance(request_id, int) or request_id <= 0:
            return jsonify({"error": "Invalid request_id"}), 400
        if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
            return jsonify({"error": "Rating must be an integer between 1 and 5"}), 400
        if comment is None:
            comment = ""
        if not isinstance(comment, str):
            return jsonify({"error": "Comment must be text"}), 400
        comment = comment.strip()
        if len(comment) > MAX_COMMENT_LEN:
            return jsonify({"error": f"Comment too long (max {MAX_COMMENT_LEN} characters)"}), 400

        db_path = app.config["DATABASE_PATH"]
        if not database.request_exists(request_id, db_path=db_path):
            return jsonify({"error": "Referenced request not found"}), 404

        database.save_feedback(request_id, rating, comment, db_path=db_path)
        return jsonify({"status": "success"})

    return app


if __name__ == "__main__":
    application = create_app()
    debug_enabled = _parse_bool(os.environ.get("FLASK_DEBUG"), default=False)
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    application.run(debug=debug_enabled, host=host, port=port)
