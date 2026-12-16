"""Tests for CLI utilities view_db.py and generate_audio.py."""

from __future__ import annotations

import pytest

import database
import generate_audio
import view_db


def test_view_db_handles_missing_and_populated_db(tmp_path, capsys):
    missing_db = tmp_path / "does_not_exist.db"
    assert view_db.main(["--db", str(missing_db)]) == 0
    out = capsys.readouterr().out
    assert "Database not found" in out

    db_path = str(tmp_path / "records.db")
    database.init_db(db_path)
    req_id = database.log_request("Sukanya Samriddhi Yojana", "dropdown", db_path=db_path)
    database.save_feedback(req_id, 5, "", db_path=db_path)

    assert view_db.main(["--db", db_path]) == 0
    out = capsys.readouterr().out
    assert "Sukanya Samriddhi Yojana" in out
    assert "Rating:5" in out


def test_generate_audio_validation_and_missing_file(tmp_path):
    assert generate_audio.main(["--schemes", str(tmp_path / "missing.json")]) == 1

    with pytest.raises(KeyError):
        generate_audio.build_voice_text("Demo", {"eligibility_te": "ok"})

    with pytest.raises(ValueError):
        generate_audio.generate_audio_for_scheme("Demo", {"audio_file": "../../evil.mp3"})

    text = generate_audio.build_voice_text(
        "Demo",
        {
            "eligibility_te": "e",
            "benefits_te": "b",
            "documents_te": "d",
            "steps_te": "s",
        },
    )
    assert "Demo" in text
