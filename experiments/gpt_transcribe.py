#!/usr/bin/env python3
"""
Experiment: OpenAI gpt-transcribe (no diarization) vs ElevenLabs Scribe.

    python experiments/gpt_transcribe.py <audio> <label>

Writes output/<label>.transcript.txt. Reuses work/*.mp3 if the caller points at
one; gpt-transcribe has no speaker labels, so output is flat text.
"""

import os
import sys
from pathlib import Path

import requests

SCRIPT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = SCRIPT_DIR / "output"

URL = "https://api.openai.com/v1/audio/transcriptions"
MODEL = "gpt-transcribe"
MAX_BYTES = 25 * 1024 * 1024  # OpenAI upload cap


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("usage: gpt_transcribe.py <audio> <label>")
    audio_path, label = Path(sys.argv[1]).expanduser(), sys.argv[2]

    if not audio_path.is_file():
        sys.exit(f"ERROR: file not found: {audio_path}")
    size = audio_path.stat().st_size
    if size > MAX_BYTES:
        sys.exit(f"ERROR: {size / 1e6:.1f} MB exceeds OpenAI's 25 MB limit.")

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        sys.exit("ERROR: OPENAI_API_KEY not set.")

    print(f"[experiment] {MODEL} <- {audio_path.name} ({size / 1e6:.1f} MB)", flush=True)
    with open(audio_path, "rb") as f:
        resp = requests.post(
            URL,
            headers={"Authorization": f"Bearer {api_key}"},
            data={"model": MODEL, "response_format": "text"},
            files={"file": (audio_path.name, f)},
            timeout=1800,
        )
    if resp.status_code != 200:
        sys.exit(f"ERROR: OpenAI API {resp.status_code}: {resp.text[:2000]}")

    OUTPUT_DIR.mkdir(exist_ok=True)
    out = OUTPUT_DIR / f"{label}.transcript.txt"
    out.write_text(resp.text, encoding="utf-8")
    print(f"[experiment] written: {out} ({len(resp.text)} chars)")


if __name__ == "__main__":
    main()
