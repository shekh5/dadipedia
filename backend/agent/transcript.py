"""Parse Amazon Transcribe batch output into timed words and ~10 s chunks.

Why chunks: the agent needs timestamps to cut steps, but sending every word with
its own time wastes tokens. A line like "[29.4-31.9] ab ghee itna daalo andaaz se."
keeps time resolution good enough for clip boundaries (~1 s) at a fraction of the size.

    python -m backend.agent.transcript samples/transcript_demo.json
"""
from __future__ import annotations

import json
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

SENTENCE_END = {".", "?", "!", "।", "॥"}


@dataclass(frozen=True)
class Word:
    text: str           # NFC-normalised, as spoken (Roman or Devanagari)
    start: float        # seconds
    end: float
    confidence: float
    sentence_end: bool = False  # a "." / "?" / "।" followed this word


@dataclass(frozen=True)
class Chunk:
    idx: int
    start: float
    end: float
    word_start: int     # index into the words list (inclusive)
    word_end: int       # exclusive
    text: str

    def as_line(self) -> str:
        return f"[{self.start:.1f}-{self.end:.1f}] {self.text}"


def normalise(text: str) -> str:
    """NFC so 'ड़' typed as one code point and as 'ड' + nukta compare equal."""
    return unicodedata.normalize("NFC", text).strip()


def load_transcribe(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_words(transcribe_json: dict) -> list[Word]:
    """Turn results.items into Word objects.

    Transcribe gives two item types: 'pronunciation' (has start_time/end_time,
    strings) and 'punctuation' (no times). Punctuation is folded into the previous
    word as a sentence_end flag instead of being its own token.
    """
    items = transcribe_json.get("results", {}).get("items", [])
    words: list[Word] = []
    for item in items:
        alts = item.get("alternatives") or []
        if not alts:
            continue
        content = normalise(alts[0].get("content", ""))
        if not content:
            continue
        if item.get("type") == "punctuation":
            if words and content in SENTENCE_END and not words[-1].sentence_end:
                last = words[-1]
                words[-1] = Word(last.text, last.start, last.end, last.confidence, True)
            continue
        if "start_time" not in item or "end_time" not in item:
            continue  # malformed pronunciation item: skip rather than invent a time
        words.append(
            Word(
                text=content,
                start=float(item["start_time"]),
                end=float(item["end_time"]),
                confidence=float(alts[0].get("confidence", 0) or 0),
            )
        )
    return words


def chunk_words(
    words: list[Word],
    max_seconds: float = 10.0,
    max_gap: float = 4.0,
    min_seconds: float = 4.0,
) -> list[Chunk]:
    """Group words into chunks of at most ~max_seconds.

    A new chunk starts when:
      - the silence before a word is longer than max_gap (Dadi stopped talking), or
      - adding the word would stretch the chunk past max_seconds, or
      - the previous word ended a sentence and the chunk is already >= min_seconds.
    One pass, O(n).
    """
    chunks: list[Chunk] = []
    if not words:
        return chunks

    def flush(lo: int, hi: int) -> None:
        part = words[lo:hi]
        text = " ".join(w.text + ("." if w.sentence_end else "") for w in part)
        chunks.append(Chunk(len(chunks), part[0].start, part[-1].end, lo, hi, text))

    lo = 0
    for i in range(1, len(words)):
        prev, cur = words[i - 1], words[i]
        span_if_added = cur.end - words[lo].start
        span_now = prev.end - words[lo].start
        if (
            cur.start - prev.end > max_gap
            or span_if_added > max_seconds
            or (prev.sentence_end and span_now >= min_seconds)
        ):
            flush(lo, i)
            lo = i
    flush(lo, len(words))
    return chunks


def chunks_to_prompt(chunks: list[Chunk]) -> str:
    return "\n".join(c.as_line() for c in chunks)


def main(argv: list[str]) -> None:
    from backend.agent.vague import detect_vague

    path = argv[1] if len(argv) > 1 else "samples/transcript_demo.json"
    words = parse_words(load_transcribe(path))
    chunks = chunk_words(words)
    print(f"{len(words)} words, {len(chunks)} chunks\n")
    print(chunks_to_prompt(chunks))
    print("\nVague phrases:")
    for hit in detect_vague(words):
        print(f"  {hit.start:7.2f}s  {hit.kind:<8} {hit.trigger!r:<14} ...{hit.snippet}...")


if __name__ == "__main__":
    main(sys.argv)
