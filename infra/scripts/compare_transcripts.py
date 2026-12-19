"""Print two Transcribe outputs side by side in 10 s windows, to pick the better config (A or B).

Usage (from the repo root), with S3 keys or local Transcribe JSON files:
    python infra/scripts/compare_transcripts.py transcripts/<job-A>.json transcripts/<job-B>.json
"""

import json
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.stdout.reconfigure(encoding="utf-8")

from backend.aws.transcribe import VOCAB_PHRASES, words_from_raw  # noqa: E402

WIDTH = 48
WINDOW = 10.0
VAGUE = ["इतना", "इतनी", "थोड़ा", "थोड़ी", "जब तक", "अंदाज़", "अंदाज", "मुट्ठी", "कटोरी", "चुटकी", "ऐसे",
         "itna", "thoda", "jab tak", "andaaz", "katori", "chutki"]


def load(path: str) -> list[dict]:
    raw = json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else None
    if raw is None:
        from backend.aws import s3
        raw = s3.read_json(path)
    return words_from_raw(raw)


def stats(words: list[dict]) -> str:
    text = " ".join(w["word"] for w in words)
    latin = sum(1 for w in words if w["word"].isascii())
    return (f"{len(words)} words | kitchen-vocab hits {sum(text.count(p) for p in VOCAB_PHRASES)} | "
            f"vague words {sum(text.count(v) for v in VAGUE)} | English-script words {latin}")


def window(words: list[dict], start: float) -> str:
    return " ".join(w["word"] for w in words if start <= w["start"] < start + WINDOW)


def main(a_path: str, b_path: str) -> None:
    a, b = load(a_path), load(b_path)
    print(f"A: {a_path}\n   {stats(a)}\nB: {b_path}\n   {stats(b)}\n")
    end = max([w["end"] for w in a + b] or [0])
    t = 0.0
    while t < end:
        left = textwrap.wrap(window(a, t), WIDTH) or ["-"]
        right = textwrap.wrap(window(b, t), WIDTH) or ["-"]
        print(f"--- {t:6.1f}s - {t + WINDOW:6.1f}s " + "-" * 70)
        for i in range(max(len(left), len(right))):
            print(f"{(left[i] if i < len(left) else ''):<{WIDTH}} | {right[i] if i < len(right) else ''}")
        t += WINDOW


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
