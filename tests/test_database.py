"""Unit tests for SQLite persistence and analytics helpers in database.py."""

from __future__ import annotations

import sqlite3

import pytest

import database


def test_init_and_log_request(tmp_path):
    db_path = str(tmp_path / "db.sqlite")
    database.init_db(db_path)

    assert database.check_db_health(db_path) is True
    req_id = database.log_request("PM Kisan Samman Nidhi", "dropdown", db_path=db_path)
    assert req_id >= 1
    assert database.request_exists(req_id, db_path=db_path) is True
    assert database.request_exists(9999, db_path=db_path) is False


def test_save_feedback_and_analytics(tmp_path):
    db_path = str(tmp_path / "db.sqlite")
    database.init_db(db_path)

    req1 = database.log_request("Scheme A", "dropdown", db_path=db_path)
    req2 = database.log_request("Scheme A", "pdf", db_path=db_path)
    database.log_request("Scheme B", "dropdown", db_path=db_path)

    database.save_feedback(req1, 5, "Very clear", db_path=db_path)
    database.save_feedback(req2, 3, "Helpful", db_path=db_path)

    stats = database.get_analytics(db_path=db_path)
    stats_map = {name: (count, avg) for name, count, avg in stats}
    assert stats_map["Scheme A"] == (2, 4.0)
    assert stats_map["Scheme B"] == (0, None)


def test_save_feedback_validation_and_foreign_key(tmp_path):
    db_path = str(tmp_path / "db.sqlite")
    database.init_db(db_path)

    with pytest.raises(ValueError):
        database.save_feedback(1, 0, "too low", db_path=db_path)
    with pytest.raises(ValueError):
        database.save_feedback(1, 6, "too high", db_path=db_path)
    with pytest.raises(ValueError):
        database.save_feedback(1, True, "bool", db_path=db_path)
    with pytest.raises(sqlite3.IntegrityError):
        database.save_feedback(999, 4, "missing request", db_path=db_path)


def test_list_requests_and_feedback(tmp_path):
    db_path = str(tmp_path / "db.sqlite")
    database.init_db(db_path)

    req_id = database.log_request("PM POSHAN", "dropdown", db_path=db_path)
    database.save_feedback(req_id, 4, "", db_path=db_path)

    reqs = database.list_requests(db_path=db_path)
    fbs = database.list_feedback(db_path=db_path)
    assert len(reqs) == 1
    assert reqs[0][1] == "PM POSHAN"
    assert len(fbs) == 1
    assert fbs[0][0] == "PM POSHAN"
    assert fbs[0][1] == 4
