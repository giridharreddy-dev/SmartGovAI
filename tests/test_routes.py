"""Integration tests for SmartGovAI Flask routes and security hardening."""

from __future__ import annotations

import io
import json
from types import SimpleNamespace

import app as app_module
import database


def _sample_ai_json() -> str:
    return json.dumps(
        {
            "simplified": {
                "eligibility": "Small and marginal farmers.",
                "benefits": "Rs. 6,000 per year.",
                "documents": "Aadhaar and bank passbook.",
                "steps": "Apply at local agriculture office.",
            },
            "telugu": {
                "eligibility": "చిన్న మరియు సన్నకారు రైతులు.",
                "benefits": "సంవత్సరానికి రూ. 6,000.",
                "documents": "ఆధార్ మరియు బ్యాంక్ పాస్‌బుక్.",
                "steps": "స్థానిక వ్యవసాయ కార్యాలయంలో దరఖాస్తు చేయండి.",
            },
        }
    )


def test_index_and_security_headers(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"SmartGov AI" in resp.data
    assert b"PM Kisan Samman Nidhi" in resp.data

    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
    assert "script-src 'self'" in resp.headers["Content-Security-Policy"]
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
    assert payload["schemes_loaded"] > 0
    assert payload["gemini_configured"] is True


def test_simplify_dropdown_validation(client, app):
    resp = client.post("/simplify", data="{bad json", content_type="application/json")
    assert resp.status_code == 400

    resp = client.post("/simplify", json={"scheme_name": "Nonexistent Scheme"})
    assert resp.status_code == 404

    app.config["GEMINI_API_KEY"] = ""
    resp = client.post("/simplify", json={"scheme_name": "PM Kisan Samman Nidhi"})
    assert resp.status_code == 503
    assert "GEMINI_API_KEY" in resp.get_json()["error"]


def test_simplify_dropdown_success_with_mocked_ai_and_tts(client, app, monkeypatch):
    class FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text=_sample_ai_json())

    app.extensions["gemini_client"] = SimpleNamespace(models=FakeModels())

    class FakeTTS:
        def __init__(self, text, lang, slow):
            self.text = text

        def save(self, path):
            with open(path, "wb") as f:
                f.write(b"ID3fake-mp3")

    monkeypatch.setattr(app_module, "gTTS", FakeTTS)

    resp = client.post("/simplify", json={"scheme_name": "PM Kisan Samman Nidhi"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["request_id"] >= 1
    assert data["simplified"]["benefits"] == "Rs. 6,000 per year."
    assert data["telugu"]["benefits"] == "సంవత్సరానికి రూ. 6,000."
    assert data["voice_url"].startswith("/static/audio/")


def test_simplify_graceful_tts_failure(client, app, monkeypatch):
    class FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text=_sample_ai_json())

    app.extensions["gemini_client"] = SimpleNamespace(models=FakeModels())

    class BrokenTTS:
        def __init__(self, **_kwargs):
            pass

        def save(self, _path):
            raise RuntimeError("TTS offline")

    monkeypatch.setattr(app_module, "gTTS", BrokenTTS)

    resp = client.post("/simplify", json={"scheme_name": "PM Kisan Samman Nidhi"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["voice_url"] is None
    assert data["simplified"]["eligibility"] == "Small and marginal farmers."


def test_simplify_invalid_ai_payload_returns_502(client, app):
    class BadModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text='{"unexpected": true}')

    app.extensions["gemini_client"] = SimpleNamespace(models=BadModels())

    resp = client.post("/simplify", json={"scheme_name": "PM Kisan Samman Nidhi"})
    assert resp.status_code == 502
    assert "error" in resp.get_json()


def test_simplify_pdf_upload_validation_and_success(client, app, monkeypatch):
    # Empty filename
    resp = client.post(
        "/simplify",
        data={"document": (io.BytesIO(b""), "")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400

    # Non-PDF extension
    resp = client.post(
        "/simplify",
        data={"document": (io.BytesIO(b"hello"), "notes.txt")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400

    # Invalid PDF magic header
    resp = client.post(
        "/simplify",
        data={"document": (io.BytesIO(b"NOTAPDF"), "fake.pdf")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400
    assert "Invalid PDF" in resp.get_json()["error"]

    # Valid PDF header + mocked extraction, AI, and TTS
    monkeypatch.setattr(
        app_module,
        "extract_text_with_ocr_fallback",
        lambda _path: "Sample scheme text about eligibility and benefits.",
    )

    class FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text=_sample_ai_json())

    app.extensions["gemini_client"] = SimpleNamespace(models=FakeModels())
    monkeypatch.setattr(app_module, "generate_telugu_audio", lambda *_args: "/static/audio/mock.mp3")

    resp = client.post(
        "/simplify",
        data={"document": (io.BytesIO(b"%PDF-1.4\n..."), "welfare_scheme.pdf")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["voice_url"] == "/static/audio/mock.mp3"

    # Uploaded temp PDF should be cleaned up
    upload_dir = app.config["UPLOAD_FOLDER"]
    assert list(app_module.os.listdir(upload_dir)) == []


def test_feedback_validation_and_analytics_rendering(client, app):
    db_path = app.config["DATABASE_PATH"]
    req_id = database.log_request("<script>alert(1)</script>", "dropdown", db_path=db_path)

    # Missing fields
    assert client.post("/feedback", json={"request_id": req_id}).status_code == 400
    # Invalid rating
    assert client.post("/feedback", json={"request_id": req_id, "rating": 0}).status_code == 400
    assert client.post("/feedback", json={"request_id": req_id, "rating": 6}).status_code == 400
    assert client.post("/feedback", json={"request_id": req_id, "rating": True}).status_code == 400
    # Nonexistent request
    assert client.post("/feedback", json={"request_id": 99999, "rating": 5}).status_code == 404
    # Oversized comment
    assert (
        client.post(
            "/feedback",
            json={"request_id": req_id, "rating": 5, "comment": "x" * 1001},
        ).status_code
        == 400
    )

    # Valid feedback
    resp = client.post(
        "/feedback",
        json={"request_id": req_id, "rating": 5, "comment": "Great explanation"},
    )
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "success"}

    # Analytics escapes scheme name and shows rating
    analytics_resp = client.get("/analytics")
    assert analytics_resp.status_code == 200
    assert b"&lt;script&gt;alert(1)&lt;/script&gt;" in analytics_resp.data
    assert b"<script>alert(1)</script>" not in analytics_resp.data
    assert b"5.0" in analytics_resp.data
