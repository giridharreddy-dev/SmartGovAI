"""Batch utility to pre-generate Telugu MP3 audio files from a localized schemes JSON."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

from gtts import gTTS
from gtts.tts import gTTSError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SCHEMES_PATH = os.path.join(BASE_DIR, "schemes.json")
AUDIO_DIR = os.path.join(BASE_DIR, "static", "audio")

MAX_RETRIES = 4
RETRY_BACKOFF_SECONDS = 2

REQUIRED_TELUGU_KEYS = ("audio_file", "eligibility_te", "benefits_te", "documents_te", "steps_te")


def load_schemes(schemes_path: str = DEFAULT_SCHEMES_PATH) -> dict:
    """Load localized schemes JSON from disk."""
    with open(schemes_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("Schemes JSON must be an object mapping scheme names to details.")
    return data


def build_voice_text(name: str, data: dict) -> str:
    """Build the Telugu narration script for a scheme."""
    missing = [k for k in REQUIRED_TELUGU_KEYS[1:] if k not in data]
    if missing:
        raise KeyError(f"Scheme '{name}' is missing required Telugu fields: {', '.join(missing)}")
    return (
        f"{name} పథకానికి సంబంధించిన వివరాలు. "
        f"ఈ పథకం అర్హతలు: {data['eligibility_te']}. "
        f"ప్రధాన ప్రయోజనాలు: {data['benefits_te']}. "
        f"అవసరమైన పత్రాలు: {data['documents_te']}. "
        f"దరఖాస్తు చేయాల్సిన దశలు: {data['steps_te']}."
    )


def _resolve_safe_audio_path(audio_path_rel: str) -> str:
    """Resolve audio_file relative to BASE_DIR and prevent path traversal."""
    candidate = os.path.abspath(os.path.join(BASE_DIR, audio_path_rel))
    if os.path.commonpath([BASE_DIR, candidate]) != BASE_DIR:
        raise ValueError(f"Unsafe audio_file path outside project directory: {audio_path_rel}")
    return candidate


def generate_audio_for_scheme(name: str, data: dict) -> bool:
    """Generate and save a Telugu MP3 file for a scheme. Returns True if created, False if skipped."""
    if "audio_file" not in data:
        raise KeyError(f"Scheme '{name}' is missing 'audio_file'.")

    audio_path_rel = data["audio_file"]
    audio_path_abs = _resolve_safe_audio_path(audio_path_rel)

    if os.path.exists(audio_path_abs) and os.path.getsize(audio_path_abs) > 0:
        print(f"Skipping (already exists): {audio_path_rel}")
        return False

    voice_text = build_voice_text(name, data)

    last_err: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            tts = gTTS(text=voice_text, lang="te", slow=False)
            os.makedirs(os.path.dirname(audio_path_abs), exist_ok=True)
            tts.save(audio_path_abs)
            print(f"Generated: {audio_path_rel}")
            return True
        except (gTTSError, OSError) as exc:
            last_err = exc
            wait = RETRY_BACKOFF_SECONDS * attempt
            print(f"Failed generating {name} (attempt {attempt}/{MAX_RETRIES}): {exc}")
            if attempt < MAX_RETRIES:
                time.sleep(wait)

    raise RuntimeError(
        f"Failed to generate audio for '{name}' after {MAX_RETRIES} attempts: {last_err}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pre-generate Telugu MP3 audio for schemes.")
    parser.add_argument(
        "--schemes",
        default=DEFAULT_SCHEMES_PATH,
        help="Path to localized schemes JSON containing *_te fields.",
    )
    args = parser.parse_args(argv)

    if not os.path.exists(args.schemes):
        print(
            f"Schemes file not found: {args.schemes}. "
            "Provide a localized schemes JSON with eligibility_te/benefits_te/documents_te/steps_te."
        )
        return 1

    schemes = load_schemes(args.schemes)
    os.makedirs(AUDIO_DIR, exist_ok=True)

    ok = 0
    failed = 0
    for name, data in schemes.items():
        try:
            generate_audio_for_scheme(name, data)
            ok += 1
        except Exception as exc:
            failed += 1
            print(f"Giving up on '{name}': {exc}")

    print(f"Done. Success: {ok}, Failed: {failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
