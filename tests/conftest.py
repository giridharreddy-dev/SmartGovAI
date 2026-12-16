"""Shared pytest fixtures for SmartGovAI."""

from __future__ import annotations

import pytest

from app import create_app


@pytest.fixture()
def app(tmp_path):
    """Create a Flask app instance isolated to temporary directories."""
    db_path = tmp_path / "test_feedback.db"
    upload_dir = tmp_path / "uploads"
    audio_dir = tmp_path / "audio"

    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "DATABASE_PATH": str(db_path),
            "UPLOAD_FOLDER": str(upload_dir),
            "AUDIO_FOLDER": str(audio_dir),
            "GEMINI_API_KEY": "test-gemini-key",
        }
    )
    return application


@pytest.fixture()
def client(app):
    """Return a Flask test client."""
    return app.test_client()
