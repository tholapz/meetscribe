# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Single-file CLI (`meetscribe.py`): local meeting recording (mp4 etc.) → `output/YYYY-MM-DD_<slug>.transcript.txt` + `.summary.md` (Obsidian-ready with YAML frontmatter).

Pipeline: local file → `extract_audio` (ffmpeg → mono 16 kHz mp3) → `transcribe` (ElevenLabs Scribe, diarized) → `summarize` (OpenAI).

## Run

Use `uv` for all Python execution and dependency management — never pip directly. Deps are in `pyproject.toml`/`uv.lock`.

```bash
uv run python meetscribe.py <path-to-recording.mp4> --type meeting|mentorship|chat [--slug name] [--skip-summary]
```

Requires: `ffmpeg` on PATH, env vars `ELEVENLABS_API_KEY` and `OPENAI_API_KEY` (in `.env`, gitignored). No linter configured. Cache check: `uv run python test_meetscribe.py` (no API calls).

## Architecture: the seams

Each pipeline stage is a single swappable function with a fixed contract — modify one without touching the others:

- **STT**: `transcribe()` — audio path → text (speaker-diarized `speaker_0: ...` lines when word data present)
- **LLM**: `summarize()` — transcript + type → markdown; prompt per type lives in `PROMPTS` dict

## Invariants

- Transcript is written to disk **before** summarization; summary failure exits code 2 but never loses the transcript. Preserve this ordering.
- `work/` caches extracted mp3s; filenames include a hash of the recording's contents, so same-named recordings never share a cache entry. Safe to delete.
- `output/*.source.sha256` ties each transcript to its recording; reusing a date + slug for a different recording is an error, never an overwrite.
- Config (model IDs, URLs, paths) lives in the config block at top of `meetscribe.py` — ElevenLabs model is `scribe_v2`, summary model in `SUMMARY_MODEL`.
