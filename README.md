# meetscribe

Local meeting recording (mp4 etc.) → `transcript.txt` + `summary.md` (Obsidian-ready).

## Setup (once)

```bash
# ffmpeg must be installed and on PATH (brew install ffmpeg / apt install ffmpeg)
# deps are managed by uv (pyproject.toml + uv.lock)
```

Keys in `.env` next to the script (gitignored):

```bash
ELEVENLABS_API_KEY=...
OPENAI_API_KEY=...
```

## Usage

```bash
uv run --env-file .env python meetscribe.py recording.mp4 --type meeting
uv run --env-file .env python meetscribe.py recording.mp4 --type mentorship --slug mentor-session
uv run --env-file .env python meetscribe.py recording.mp4 --skip-summary
```

Outputs land in `./output/`:
- `YYYY-MM-DD_<slug>.transcript.txt` — plain text, speaker-diarized (`speaker_0: ...`)
- `YYYY-MM-DD_<slug>.summary.md` — YAML frontmatter (`date`, `type`, `source`, `transcript`, `tags`), drop straight into your Obsidian vault

Extracted mp3s cached in `./work/` — reruns skip extraction. Delete freely.

## Seams (how to swap pieces)

| Piece | Function | Contract |
|---|---|---|
| STT provider | `transcribe()` | audio path → text |
| Summary LLM | `summarize()` | text + type → markdown |

## Notes

- Audio: mono 16 kHz 64 kbps mp3 upload. ElevenLabs STT accepts files up to 5 GB.
- ElevenLabs model id is `scribe_v2` in the config block; summary model in `SUMMARY_MODEL`.
- Transcript is written to disk **before** summarization; a summary failure exits with code 2 but never loses the transcript.
