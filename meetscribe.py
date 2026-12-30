#!/usr/bin/env python3
"""
meetscribe — meeting recording -> transcript.txt + summary.md

Usage:
    python meetscribe.py <path-to-recording.mp4> --type meeting [--slug acme-kickoff] [--skip-summary]

Pipeline:
    local file -> extract_audio -> transcribe -> summarize

Seams (swap by editing one function):
    - STT:     transcribe()    (contract = audio path -> text)
    - LLM:     summarize()     (contract = text, type -> markdown)

Setup:
    ffmpeg must be on PATH.
    export ELEVENLABS_API_KEY=...
    export OPENAI_API_KEY=...
"""

import argparse
import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

import requests

# ---------------------------------------------------------------- config

SCRIPT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = SCRIPT_DIR / "output"
WORK_DIR = SCRIPT_DIR / "work"          # intermediate mp4/mp3, safe to delete

ELEVENLABS_STT_URL = "https://api.elevenlabs.io/v1/speech-to-text"
ELEVENLABS_MODEL = "scribe_v2"

OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
SUMMARY_MODEL = "gpt-5.1"
SUMMARY_MAX_TOKENS = 4000

PROMPTS = {
    "meeting": (
        "You are summarizing a business meeting transcript (may be mixed Thai/English). "
        "Produce Markdown with these sections:\n"
        "## Summary (3-5 sentences)\n## Key Points\n## Decisions\n## Action Items "
        "(owner + item, bullet list)\n## Open Questions\n"
        "Be concrete. Preserve names, numbers, and dates exactly. "
        "Write in the dominant language of the transcript."
    ),
    "mentorship": (
        "You are summarizing a mentorship/advisory conversation transcript (may be mixed Thai/English). "
        "Produce Markdown with these sections:\n"
        "## Summary\n## Advice Given\n## Insights & Frameworks\n"
        "## Recommended Next Steps\n## Follow-ups / Things to Research\n"
        "Preserve specific advice verbatim where it is quotable and important. "
        "Write in the dominant language of the transcript."
    ),
    "chat": (
        "You are summarizing an informal conversation transcript (may be mixed Thai/English). "
        "Produce Markdown with these sections:\n"
        "## Summary\n## Topics Discussed\n## Notable Points\n## Follow-ups\n"
        "Keep it concise. Write in the dominant language of the transcript."
    ),
}

# ---------------------------------------------------------------- helpers


def log(msg: str) -> None:
    print(f"[meetscribe] {msg}", flush=True)


def die(msg: str) -> None:
    print(f"[meetscribe] ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_speakers(spec: str) -> dict:
    """'0=Alice,1=Bob,2=Me' -> {'speaker_0': \"Alice\", ...}."""
    out = {}
    for pair in spec.split(","):
        k, _, v = pair.partition("=")
        k, v = k.strip(), v.strip()
        if not v:
            die(f"--speakers: bad pair {pair!r} (want ID=Name)")
        out[k if k.startswith("speaker_") else f"speaker_{k}"] = v
    return out


def rename_speakers(transcript: str, names: dict) -> str:
    """Rewrite 'speaker_0: ...' line prefixes using the name map."""
    def repl(m):
        return f"{names.get(m.group(1), m.group(1))}:"
    return re.sub(r"^(speaker_\w+):", repl, transcript, flags=re.MULTILINE)


def slugify(name: str) -> str:
    s = re.sub(r"\.[a-zA-Z0-9]+$", "", name)          # drop extension
    s = re.sub(r"[^\w\u0E00-\u0E7F-]+", "-", s)        # keep word chars + Thai
    return re.sub(r"-{2,}", "-", s).strip("-").lower() or "recording"


def file_hash(path: Path) -> str:
    """SHA-256 of the contents: identifies a recording regardless of its filename."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- 1. audio


def extract_audio(video_path: Path, source_hash: str) -> Path:
    """ffmpeg: mono, 16 kHz, 64 kbps mp3 — sufficient for speech STT, small upload."""
    WORK_DIR.mkdir(exist_ok=True)
    audio_path = WORK_DIR / f"{video_path.stem}-{source_hash[:12]}.mp3"
    if audio_path.exists() and audio_path.stat().st_size > 0:
        log("Audio already extracted, skipping.")
        return audio_path
    # Write to a temp name so an interrupted run never leaves a partial mp3 in the cache.
    part_path = audio_path.with_name(audio_path.name + ".part")
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vn", "-ac", "1", "-ar", "16000", "-b:a", "64k",
        "-f", "mp3", str(part_path),
    ]
    log("Extracting audio (mono 16 kHz, 64 kbps)...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        part_path.unlink(missing_ok=True)
        die(f"ffmpeg failed:\n{result.stderr[-2000:]}")
    os.replace(part_path, audio_path)
    log(f"Audio: {audio_path} ({audio_path.stat().st_size / 1e6:.1f} MB)")
    return audio_path


# ---------------------------------------------------------------- 3. transcribe (STT seam)


def transcribe(audio_path: Path) -> str:
    """ElevenLabs Scribe. Swap this function to change STT provider."""
    api_key = os.environ.get("ELEVENLABS_API_KEY")
    if not api_key:
        die("ELEVENLABS_API_KEY not set.")
    log("Sending to ElevenLabs Scribe...")
    with open(audio_path, "rb") as f:
        resp = requests.post(
            ELEVENLABS_STT_URL,
            headers={"xi-api-key": api_key},
            data={"model_id": ELEVENLABS_MODEL, "diarize": "true"},
            files={"file": (audio_path.name, f, "audio/mpeg")},
            timeout=1800,
        )
    if resp.status_code != 200:
        die(f"ElevenLabs API {resp.status_code}: {resp.text[:2000]}")
    data = resp.json()

    # Prefer diarized, speaker-labelled output if word-level data present.
    words = data.get("words")
    if words:
        lines, cur_speaker, cur_line = [], None, []
        for w in words:
            if w.get("type") == "word":
                spk = w.get("speaker_id", "spk")
                if spk != cur_speaker:
                    if cur_line:
                        lines.append(f"{cur_speaker}: {''.join(cur_line).strip()}")
                    cur_speaker, cur_line = spk, []
                cur_line.append(w.get("text", ""))
            elif w.get("type") == "spacing":
                cur_line.append(" ")
        if cur_line:
            lines.append(f"{cur_speaker}: {''.join(cur_line).strip()}")
        return "\n".join(lines)
    return data.get("text", "")


# ---------------------------------------------------------------- 4. summarize (LLM seam)


def summarize(transcript: str, kind: str, meta: dict) -> str:
    """OpenAI chat completions via requests. Swap this function to change LLM."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        die("OPENAI_API_KEY not set.")
    log(f"Summarizing ({kind}) with {SUMMARY_MODEL}...")
    resp = requests.post(
        OPENAI_CHAT_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": SUMMARY_MODEL,
            "max_completion_tokens": SUMMARY_MAX_TOKENS,
            "messages": [
                {"role": "system", "content": PROMPTS[kind]},
                {"role": "user", "content": f"Transcript:\n\n{transcript}"},
            ],
        },
        timeout=600,
    )
    resp.raise_for_status()
    body = resp.json()["choices"][0]["message"]["content"]

    frontmatter = (
        "---\n"
        f"date: {meta['date']}\n"
        f"type: {kind}\n"
        f"source: \"{meta['source']}\"\n"
        f"transcript: \"{meta['transcript_file']}\"\n"
        "tags: [transcript-summary]\n"
        "---\n\n"
    )
    return frontmatter + f"# {meta['title']}\n\n" + body


# ---------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description="Google Meet recording -> transcript + summary")
    ap.add_argument("source", help="Path to the recording file (mp4 etc.)")
    ap.add_argument("--type", choices=PROMPTS.keys(), default="meeting")
    ap.add_argument("--slug", help="Filename slug (default: derived from filename)")
    ap.add_argument("--skip-summary", action="store_true")
    ap.add_argument("--speakers", help="Rename diarized speakers, e.g. \"0=Alice,1=Bob,2=Me\"")
    ap.add_argument("--date", help="Recording date YYYY-MM-DD (default: today)")
    args = ap.parse_args()
    names = parse_speakers(args.speakers) if args.speakers else {}

    OUTPUT_DIR.mkdir(exist_ok=True)
    try:
        date_str = dt.date.fromisoformat(args.date).isoformat() if args.date else dt.date.today().isoformat()
    except ValueError:
        die(f"--date: expected YYYY-MM-DD, got {args.date!r}")

    video_path = Path(args.source).expanduser()
    if not video_path.is_file():
        die(f"File not found: {video_path}")
    original_name = video_path.name
    slug = args.slug or slugify(original_name)

    transcript_file = OUTPUT_DIR / f"{date_str}_{slug}.transcript.txt"
    summary_file = OUTPUT_DIR / f"{date_str}_{slug}.summary.md"
    hash_file = OUTPUT_DIR / f"{date_str}_{slug}.source.sha256"
    source_hash = file_hash(video_path)

    if transcript_file.exists() and transcript_file.stat().st_size > 0:
        if not hash_file.exists():
            log("WARNING: transcript has no source hash; can't confirm it is from this recording.")
        elif hash_file.read_text(encoding="utf-8").strip() != source_hash:
            die(f"{transcript_file} belongs to a different recording. Use another --slug or --date.")
        log(f"Transcript exists, skipping STT: {transcript_file}")
        transcript = transcript_file.read_text(encoding="utf-8")
    else:
        audio_path = extract_audio(video_path, source_hash)
        transcript = transcribe(audio_path)
        hash_file.write_text(source_hash + "\n", encoding="utf-8")   # first, so a transcript always has one
        transcript_file.write_text(transcript, encoding="utf-8")
        log(f"Transcript written: {transcript_file}")   # written BEFORE summary — never lost

    if names:
        transcript = rename_speakers(transcript, names)
        transcript_file.write_text(transcript, encoding="utf-8")
        log(f"Speakers renamed: {', '.join(names.values())}")

    if args.skip_summary:
        log("Summary skipped.")
        return

    meta = {
        "date": date_str,
        "source": original_name,
        "transcript_file": transcript_file.name,
        "title": slug.replace("-", " ").title(),
    }
    try:
        summary = summarize(transcript, args.type, meta)
        summary_file.write_text(summary, encoding="utf-8")
        log(f"Summary written: {summary_file}")
    except Exception as e:  # summary failure must not kill the run
        log(f"Summary FAILED (transcript is safe): {e}")
        sys.exit(2)


if __name__ == "__main__":
    main()
