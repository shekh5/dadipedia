"""Regex detector for vague amounts and timings in Hinglish speech.

This is a cheap, deterministic first pass. It finds *where* Dadi was vague
("itna", "thoda", "andaaz se", "jab tak") with exact timestamps. The agent then
decides the label (said / estimated / missing) and writes the final flag. Regex
gives recall and timing, the LLM gives judgement; the LLM never has to guess
timestamps.

Amazon Transcribe hi-IN usually writes Hindi in Devanagari, so each pattern has a
Roman and a Devanagari form.
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass

from backend.agent.transcript import Word

# Tokens are joined with single spaces, so "word boundary" = "not next to a non-space".
# (\b is unreliable for Devanagari: vowel signs are not \w in Python's re.)
_B = r"(?<!\S)"
_E = r"(?!\S)"
NUKTA = "\u093c"

# (kind, pattern). Longer / more specific patterns first: on overlap, the earliest,
# then longest, match wins, so "thodi der" is a duration, not an amount.
_PATTERNS: list[tuple[str, str]] = [
    # duration: "thodi der", "thoda time"
    ("duration", r"thod[aie]\s+(?:der|time|samay)|थो[डर]" + NUKTA + r"?[ाीे]\s+(?:देर|समय)"),
    # until a cue: "jab tak", "tab tak"
    ("until", r"(?:jab|tab)\s+tak|(?:जब|तब)\s+तक"),
    # amount by feel: "andaaz se", "andaze se", "अंदाज़ से"
    ("amount", r"andaa?[zj](?:a|aa|e)?(?:\s+se)?|(?:अंदा|अन्दा)ज" + NUKTA + r"?[ाे]?(?:\s+से)?"),
    ("amount", r"(?:swaa?d|swad)\s+(?:anusaa?r|ke\s+hisaa?b\s+se)|स्वाद\s+(?:अनुसार|के\s+हिसाब\s+से)"),
    ("amount", r"(?:chutki|mutthi|mutti)(?:\s+bhar)?|(?:चुटकी|मुट्ठी)(?:\s+भर)?"),
    ("amount", r"zara\s+sa|ज" + NUKTA + r"?रा\s+सा"),
    ("amount", r"itn(?:a|aa|i|e)|इतन[ाीे]"),
    ("amount", r"thod(?:a|aa|i|e)|thor(?:a|i|e)|थो[डर]" + NUKTA + r"?[ाीे]"),
]
_COMPILED = [(kind, re.compile(_B + f"(?:{p})" + _E, re.IGNORECASE)) for kind, p in _PATTERNS]


@dataclass(frozen=True)
class VagueHit:
    trigger: str      # matched text, e.g. "andaaz se"
    kind: str         # amount | until | duration
    start: float      # time of the first matched word
    end: float
    word_start: int   # index into words (inclusive)
    word_end: int     # exclusive
    snippet: str      # up to 2 words either side, same sentence


def _index(words: list[Word]) -> tuple[str, list[int]]:
    """Join words with spaces and remember each word's start offset in the string."""
    offsets, parts, pos = [], [], 0
    for w in words:
        part = w.text.lower()
        offsets.append(pos)
        parts.append(part)
        pos += len(part) + 1
    return " ".join(parts), offsets


def _word_at(offsets: list[int], char_pos: int) -> int:
    # offsets is sorted: binary search for the last word starting at or before char_pos
    return bisect.bisect_right(offsets, char_pos) - 1


def _sentence_bounds(words: list[Word], i: int) -> tuple[int, int]:
    lo = i
    while lo > 0 and not words[lo - 1].sentence_end:
        lo -= 1
    hi = i
    while hi < len(words) - 1 and not words[hi].sentence_end:
        hi += 1
    return lo, hi + 1


def detect_vague(words: list[Word], context: int = 2) -> list[VagueHit]:
    """Return non-overlapping vague phrases in time order."""
    text, offsets = _index(words)
    candidates = []
    for order, (kind, rx) in enumerate(_COMPILED):
        for m in rx.finditer(text):
            candidates.append((m.start(), -(m.end() - m.start()), order, kind, m))
    candidates.sort()

    hits: list[VagueHit] = []
    taken_until = -1
    for start_char, _, _, kind, m in candidates:
        if start_char < taken_until:
            continue  # overlaps a longer / earlier match
        taken_until = m.end()
        ws = _word_at(offsets, m.start())
        we = _word_at(offsets, m.end() - 1) + 1
        s_lo, s_hi = _sentence_bounds(words, ws)
        lo, hi = max(s_lo, ws - context), min(s_hi, we + context)
        hits.append(
            VagueHit(
                trigger=" ".join(w.text for w in words[ws:we]),
                kind=kind,
                start=words[ws].start,
                end=words[we - 1].end,
                word_start=ws,
                word_end=we,
                snippet=" ".join(w.text for w in words[lo:hi]),
            )
        )
    return hits
