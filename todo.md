# meetscribe — remaining tasks

Context: local CLI, local file in (no Drive API — download recordings manually) → ffmpeg → ElevenLabs Scribe → transcript.txt + summary.md.

## Setup & verification
- [x] `.gitignore` complete
- [x] Deps pinned via uv (`pyproject.toml` + `uv.lock`)
- [x] ~~Google Drive API~~ — cut; manual download instead
- [x] `ELEVENLABS_API_KEY`, `OPENAI_API_KEY` in `.env` (Anthropic → OpenAI for summaries)
- [x] End-to-end test with one real Meet recording — passed 2026-07-18

## Verified against docs (2026-07-18)
- [x] ElevenLabs model → bumped to `scribe_v2`
- [x] Response schema matches `transcribe()` parsing (`words[]`, `speaker_id`, `type`)
- [x] mp3 accepted; file limit 5 GB → no chunking needed

## Ergonomics
- [x] `Tools/meetscribe.md` note in Obsidian vault

## Polish (optional, only if friction appears)
- [ ] `--lang` hint flag if Thai/English auto-detect misfires
- [ ] Retry/backoff on ElevenLabs 5xx
- [ ] `--output-dir` flag pointing straight into Obsidian vault folder

## Explicitly not doing (decided)
- GUI, hosting, Docker, provider plugin framework, auto-Obsidian sync, Drive/Zoom/Teams fetchers
