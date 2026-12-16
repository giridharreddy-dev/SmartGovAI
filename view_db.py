"""CLI utility to inspect logged requests and feedback in the SQLite database."""

from __future__ import annotations

import argparse
import os
import sys

import database


def display_records(db_path: str | None = None) -> None:
    """Print recent requests and feedback entries from the configured database."""
    resolved = database.get_db_path(db_path)
    if not os.path.exists(resolved):
        print(f"Database not found at '{resolved}'. Run the application first to initialize it.")
        return

    database.init_db(resolved)

    print("\n=== REQUESTS ===")
    requests_rows = database.list_requests(resolved)
    if not requests_rows:
        print("No requests recorded yet.")
    for row in requests_rows:
        print(f"ID:{row[0]} | Scheme:{row[1]} | Source:{row[2]} | Time:{row[3]}")

    print("\n=== FEEDBACK with scheme names ===")
    feedback_rows = database.list_feedback(resolved)
    if not feedback_rows:
        print("No feedback recorded yet.")
    for scheme_name, rating, comment, timestamp in feedback_rows:
        comment_preview = (comment or "")[:50]
        print(f"{scheme_name} | Rating:{rating} | Comment:{comment_preview} | {timestamp}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect SmartGovAI SQLite records.")
    parser.add_argument("--db", default=None, help="Path to SQLite database file.")
    args = parser.parse_args(argv)
    display_records(args.db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
