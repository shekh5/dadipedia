"""Step timers: "jab tak gajar naram na ho" -> a 15-20 minute timer, labelled like amounts.

  said       Dadi gave minutes in that step ("10 से 15 मिनट", "aadha ghanta") -> regex, no LLM
  estimated  the model estimated a range for a 'cook until' step AND gave a reason
  (none)     otherwise: better no timer than an invented one

The model never writes times into the video; it only proposes minutes. Code checks the range.

    python -m backend.agent.timers samples/transcript_demo.json
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from typing import Optional

from backend.agent.amounts import _RANGE_WORDS, _clean, _fmt, _num
from backend.agent.transcript import Word
from backend.app.models import FlagLabel, Timer

# unit word -> minutes per unit
_TIME_UNITS = {
    "मिनट": 1, "मिनिट": 1, "minute": 1, "minutes": 1, "min": 1, "mins": 1, "minat": 1, "mint": 1,
    "घंटा": 60, "घंटे": 60, "ghanta": 60, "ghante": 60, "hour": 60, "hours": 60,
}
MAX_MINUTES = 180


@dataclass(frozen=True)
class SaidDuration:
    low: int
    high: int
    time: float
    snippet: str


def detect_said_durations(words: list[Word]) -> list[SaidDuration]:
    """Number (+ optional range) + minute/hour unit, e.g. '10 se 15 minute', 'aadha ghanta'."""
    out: list[SaidDuration] = []
    i = 0
    while i < len(words):
        a = _num(words[i].text)
        if a is None:
            i += 1
            continue
        j, b = i + 1, None
        if j + 1 < len(words) and _clean(words[j].text) in _RANGE_WORDS and _num(words[j + 1].text) is not None:
            b, j = _num(words[j + 1].text), j + 2
        per = _TIME_UNITS.get(_clean(words[j].text)) if j < len(words) else None
        if per is None:
            i += 1
            continue
        low, high = round(a * per), round((b if b is not None else a) * per)
        if 1 <= low <= high <= MAX_MINUTES:
            snippet = " ".join(w.text for w in words[i:j + 1])
            out.append(SaidDuration(low, high, words[i].start, snippet))
        i = j + 1
    return out


def said_label(d: SaidDuration) -> str:
    return f"{_fmt(d.low)}-{_fmt(d.high)} min" if d.high != d.low else f"{_fmt(d.low)} min"


def step_timer(start: float, end: float, said: list[SaidDuration],
               low: Optional[int], high: Optional[int], reason: Optional[str]) -> Optional[Timer]:
    """Said minutes inside the step win; else a sane model estimate with a reason; else None."""
    inside = [d for d in said if start <= d.time < end]
    if inside:
        d = max(inside, key=lambda d: d.high)  # the longest one is the cooking time, not "2 min stir"
        t = int(d.time)
        return Timer(low=d.low, high=d.high, label=FlagLabel.said,
                     reason=f'Dadi ne {t // 60}:{t % 60:02d} pe bola: "{said_label(d)}"')
    reason = (reason or "").strip()
    if low is None or not reason:
        return None
    high = high if high is not None else low
    if not (1 <= low <= high <= MAX_MINUTES) or high > 4 * low + 10:
        return None  # nonsense or a uselessly wide range
    return Timer(low=low, high=high, label=FlagLabel.estimated, reason=reason)


def main(argv: list[str]) -> None:
    from backend.agent.transcript import load_transcribe, parse_words

    path = argv[1] if len(argv) > 1 else "samples/transcript_demo.json"
    for d in detect_said_durations(parse_words(load_transcribe(path))):
        print(f"{d.time:7.2f}s  {said_label(d):<10} {d.snippet}")


if __name__ == "__main__":
    main(sys.argv)
