"""Close the Ask-Dadi loop: Dadi answers a question later (voice or text) and the recipe updates.

    "Cheeni kitni daalni hai?" + Dadi: "डेढ़ कटोरी"  ->  flag 'cheeni' missing -> said "1.5 katori",
                                                       question leaves the Ask-Dadi list

Amount extraction, cheapest first:
  1. regex (amounts.py): number + unit, Devanagari or Roman -> Roman value
  2. one small LLM call (optional), for replies like "jitni gajar, uski aadhi"
  3. Dadi's own words, cut short: still labelled said, because she said it
"""
from __future__ import annotations

import logging
import re
from typing import Callable, Optional

from pydantic import BaseModel, Field

from backend.agent.amounts import _UNITS, _clean, _fmt, _num, detect_said_amounts
from backend.agent.hinglish import key, keys
from backend.agent.transcript import Word
from backend.app.models import DadiAnswer, Flag, FlagLabel, Recipe, Step

log = logging.getLogger(__name__)
MAX_VALUE_WORDS = 8

_STOP = set(keys("dadi ji kitna kitni kitne daalna daalni daalne dalna hai hain ke ki ka mein me liye kya kab kaise"))


class AmountDraft(BaseModel):
    value: Optional[str] = Field(None, description="The amount in Roman script, e.g. '1.5 katori', or null")


Extractor = Callable[[str, str], AmountDraft]  # (question, answer text) -> amount

EXTRACT_PROMPT = """\
A grandmother answered a cooking question. Return only the amount she gave, short, in Roman-script
Hinglish (transliterate Devanagari), e.g. "1.5 katori", "2 chammach", "swaad anusaar". Null if none.
"""


def bedrock_extractor(question: str, text: str) -> AmountDraft:
    from strands import Agent

    from backend.agent.config import get_model

    agent = Agent(model=get_model(temperature=0.0), system_prompt=EXTRACT_PROMPT, callback_handler=None)
    return agent(f"Question: {question}\nHer answer: {text}", structured_output_model=AmountDraft).structured_output


def _words(text: str) -> list[Word]:
    return [Word(t, float(i), float(i) + 0.5, 1.0) for i, t in enumerate(text.split())]


def regex_amount(text: str) -> Optional[str]:
    said = detect_said_amounts(_words(text))
    if said:
        return said[0].value
    toks = text.split()  # no ingredient named ("dedh katori"): number (+ range) + unit is enough
    for i, t in enumerate(toks):
        a = _num(t)
        if a is None:
            continue
        j, b = i + 1, None
        if j + 1 < len(toks) and _clean(toks[j]) in {"से", "se", "to", "-", "या", "ya"} and _num(toks[j + 1]) is not None:
            b, j = _num(toks[j + 1]), j + 2
        unit = _UNITS.get(_clean(toks[j])) if j < len(toks) else None
        if unit:
            return f"{_fmt(a)}-{_fmt(b)} {unit}" if b is not None else f"{_fmt(a)} {unit}"
    return None


def extract_value(question: str, text: str, extractor: Optional[Extractor] = None) -> str:
    value = regex_amount(text)
    if value:
        return value
    if extractor is not None:
        try:
            draft = extractor(question, text)
            if draft and draft.value and draft.value.strip():
                return draft.value.strip()
        except Exception:
            log.exception("amount extractor failed; keeping Dadi's words")
    words = text.strip().rstrip(".।").split()
    return " ".join(words[:MAX_VALUE_WORDS])


def _topic(question: str) -> set[str]:
    return {k for k in keys(question) if k not in _STOP and len(k) > 1}


def matching_flags(recipe: Recipe, question: str) -> list[Flag]:
    """Missing/estimated flags about the same ingredient as the question."""
    topic = _topic(question)
    return [f for f in recipe.flags if f.label != FlagLabel.said and topic & set(keys(f.phrase))]


def step_for(recipe: Recipe, question: str) -> Optional[tuple[Step, str]]:
    """First step whose text mentions a topic word of the question ('cheeni' -> 'Cheeni daalo' step)."""
    toks = question.split()

    def hit(tok: str, step_keys: list[str]) -> bool:
        k = key(tok)
        return bool(k) and k not in _STOP and len(k) >= 3 and any(
            k == x or (len(k) >= 4 and k[:4] == x[:4]) for x in step_keys)

    for i, tok in enumerate(toks):
        for st in recipe.steps:
            sk = keys(f"{st.title} {st.dadi_quote}")
            if hit(tok, sk):
                j = i + 1
                while j < len(toks) and hit(toks[j], sk):  # "dry fruits", not just "dry"
                    j += 1
                return st, " ".join(re.sub(r"[^\w]", "", t.lower()) for t in toks[i:j])
    return None


def apply_dadi_answer(recipe: Recipe, question: str, text: str,
                      extractor: Optional[Extractor] = None) -> Recipe:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        raise ValueError("empty answer")
    value = extract_value(question, text, extractor)
    reason = f'Dadi ne baad mein bataya: "{" ".join(text.split()[:12])}"'
    flags = matching_flags(recipe, question)
    for f in flags:
        f.label, f.value, f.reason = FlagLabel.said, value, reason
    if not flags:  # she never mentioned it in the video: new 'said' flag on the step about it
        hit = step_for(recipe, question)
        if hit:
            step, word = hit
            recipe.flags.append(Flag(phrase=f"{word} {value}", time=step.start, step_n=step.n,
                                     label=FlagLabel.said, value=value, reason=reason))
            recipe.flags.sort(key=lambda f: f.time)
    recipe.ask_dadi = [q for q in recipe.ask_dadi if q.strip().lower() != question.strip().lower()]
    recipe.dadi_answers = [a for a in recipe.dadi_answers if a.question != question]
    recipe.dadi_answers.append(DadiAnswer(question=question, answer=text, value=value))
    return recipe
