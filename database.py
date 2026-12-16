"""SQLite persistence helpers for SmartGovAI requests and user feedback."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

DEFAULT_DB_PATH = "feedback.db"


def get_db_path(db_path: str | None = None) -> str:
    """Resolve the SQLite database path from an explicit arg or environment."""
    return db_path or os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)


@contextmanager
def get_connection(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with foreign keys enabled and automatic cleanup."""
    resolved_path = get_db_path(db_path)
    if resolved_path != ":memory:":
        parent = os.path.dirname(os.path.abspath(resolved_path))
        if parent:
            os.makedirs(parent, exist_ok=True)

    conn = sqlite3.connect(resolved_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> None:
    """Create database tables if they do not exist."""
    with get_connection(db_path) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS requests
               (id INTEGER PRIMARY KEY AUTOINCREMENT,
                scheme_name TEXT NOT NULL,
                source TEXT NOT NULL,
                timestamp TEXT NOT NULL)"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS feedback
               (id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL,
                rating INTEGER NOT NULL,
                comment TEXT DEFAULT '',
                timestamp TEXT NOT NULL,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE)"""
        )


def log_request(scheme_name: str, source: str, db_path: str | None = None) -> int:
    """Insert a new simplification request and return its row ID."""
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO requests (scheme_name, source, timestamp) VALUES (?, ?, ?)",
            (scheme_name, source, now_iso),
        )
        return int(cur.lastrowid)


def request_exists(request_id: int, db_path: str | None = None) -> bool:
    """Return True if a request with the given ID exists."""
    with get_connection(db_path) as conn:
        cur = conn.execute("SELECT 1 FROM requests WHERE id = ?", (request_id,))
        return cur.fetchone() is not None


def save_feedback(
    request_id: int,
    rating: int,
    comment: str = "",
    db_path: str | None = None,
) -> int:
    """Store validated user feedback for an existing request."""
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        raise ValueError("Rating must be an integer between 1 and 5.")
    if isinstance(request_id, bool) or not isinstance(request_id, int) or request_id <= 0:
        raise ValueError("request_id must be a positive integer.")

    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO feedback (request_id, rating, comment, timestamp) VALUES (?, ?, ?, ?)",
            (request_id, rating, comment, now_iso),
        )
        return int(cur.lastrowid)


def get_analytics(db_path: str | None = None) -> list[tuple[str, int, float | None]]:
    """Aggregate feedback count and average rating per scheme."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            SELECT r.scheme_name,
                   COUNT(f.id) AS feedback_count,
                   ROUND(AVG(f.rating), 2) AS avg_rating
            FROM requests r
            LEFT JOIN feedback f ON r.id = f.request_id
            GROUP BY r.scheme_name
            ORDER BY avg_rating DESC, feedback_count DESC, r.scheme_name ASC
            """
        )
        return cur.fetchall()


def list_requests(db_path: str | None = None) -> list[tuple[int, str, str, str]]:
    """Return all logged requests ordered newest-first."""
    with get_connection(db_path) as conn:
        cur = conn.execute("SELECT id, scheme_name, source, timestamp FROM requests ORDER BY id DESC")
        return cur.fetchall()


def list_feedback(db_path: str | None = None) -> list[tuple[str, int, str | None, str]]:
    """Return all feedback entries joined with their scheme names ordered newest-first."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            SELECT r.scheme_name, f.rating, f.comment, f.timestamp
            FROM feedback f
            JOIN requests r ON f.request_id = r.id
            ORDER BY f.timestamp DESC, f.id DESC
            """
        )
        return cur.fetchall()


def check_db_health(db_path: str | None = None) -> bool:
    """Verify the SQLite database is reachable and responds to queries."""
    with get_connection(db_path) as conn:
        cur = conn.execute("SELECT 1")
        return cur.fetchone() == (1,)
