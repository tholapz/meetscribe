"""Cache checks: same-named recordings must never mix. Needs ffmpeg; makes no API calls."""
import subprocess
import sys
import tempfile
from pathlib import Path

import meetscribe as m


def tone(path: Path, freq: int) -> None:
    path.parent.mkdir(exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration=1", str(path)],
        check=True, capture_output=True,
    )


def run(source: Path, slug: str) -> int:
    sys.argv = ["meetscribe.py", str(source), "--slug", slug, "--date", "2026-01-01", "--skip-summary"]
    try:
        m.main()
    except SystemExit as e:
        return e.code
    return 0


with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    m.OUTPUT_DIR, m.WORK_DIR = tmp / "output", tmp / "work"
    calls = []

    def fake_transcribe(audio: Path) -> str:
        calls.append(audio)
        return f"transcript {len(calls)}"

    m.transcribe = fake_transcribe
    a, b = tmp / "a" / "recording.wav", tmp / "b" / "recording.wav"
    tone(a, 440)
    tone(b, 880)

    assert run(a, "one") == 0
    assert run(b, "two") == 0
    assert calls[0].read_bytes() != calls[1].read_bytes(), "same-named recordings shared cached audio"

    assert run(a, "one") == 0
    assert len(calls) == 2, "rerun of the same recording should reuse its transcript"

    assert run(b, "one") == 1, "a different recording must not reuse the transcript"
    assert (m.OUTPUT_DIR / "2026-01-01_one.transcript.txt").read_text() == "transcript 1"

    bad = tmp / "bad.wav"
    bad.write_text("not audio")
    assert run(bad, "bad") == 1
    assert len(list(m.WORK_DIR.iterdir())) == 2, "failed extraction left a file in the cache"

print("ALL PASS")
