"""Detect amounts the cook states clearly: "4 से 5 चम्मच घी", "दो कप दूध", "500g गाजर".

vague.py finds where Dadi was vague; this finds where she was precise, so those amounts
become "said" flags with their timestamp. Without it, a question like "Ghee kitna?" has no
flag to answer from and the model guesses (it said "1-2 tbsp" when Dadi said "4 se 5 chammach").

Deterministic, no LLM: number (+ optional range) + unit + nearby ingredient.
Output is Roman script so it matches the Roman-script questions in cook mode.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from backend.agent.transcript import Word

NUKTA = "\u093c"

_NUM_WORDS = {
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8,
    "नौ": 9, "दस": 10, "आधा": 0.5, "आधी": 0.5, "डेढ़": 1.5, "डेढ": 1.5, "ढाई": 2.5,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "aadha": 0.5, "adha": 0.5,
    "dedh": 1.5, "dhai": 2.5,
}
# unit word -> Roman name used in the flag value
_UNITS = {
    "चम्मच": "chammach", "चमच": "chammach", "chammach": "chammach", "chamach": "chammach", "spoon": "chammach",
    "कप": "cup", "cup": "cup", "कटोरी": "katori", "katori": "katori", "गिलास": "glass", "glass": "glass",
    "ग्राम": "g", "gram": "g", "grams": "g", "g": "g", "gm": "g",
    "किलो": "kg", "kilo": "kg", "kg": "kg", "लीटर": "litre", "litre": "litre", "liter": "litre", "l": "litre",
    "मिली": "ml", "ml": "ml", "tbsp": "tbsp", "tsp": "tsp",
    "मुट्ठी": "mutthi", "mutthi": "mutthi", "muththi": "mutthi", "चुटकी": "chutki", "chutki": "chutki",
}
_RANGE_WORDS = {"से", "se", "to", "-", "या", "ya"}
# Devanagari / Roman ingredient -> Roman name (matches hinglish.key of questions like "ghee kitna")
_INGREDIENTS = {
    "घी": "ghee", "ghee": "ghee", "दूध": "doodh", "doodh": "doodh", "गाजर": "gajar", "gajar": "gajar",
    "चीनी": "cheeni", "cheeni": "cheeni", "शक्कर": "shakkar", "मावा": "mawa", "mawa": "mawa",
    "खोया": "khoya", "khoya": "khoya", "काजू": "kaju", "kaju": "kaju", "बादाम": "badaam", "badaam": "badaam",
    "चिनी": "cheeni", "chini": "cheeni", "किशमिश": "kishmish", "kishmish": "kishmish", "इलायची": "elaichi", "elaichi": "elaichi",
    "पानी": "pani", "pani": "pani", "मलाई": "malai", "पाउडर": "milk powder", "तेल": "tel", "मक्खन": "makhan",
    "नमक": "namak", "हल्दी": "haldi", "मेवे": "meve", "पिस्ता": "pista",
}
_GLUED = re.compile(r"^(\d+(?:\.\d+)?)([a-z]+)$")  # "500g" -> 500, g


@dataclass(frozen=True)
class SaidAmount:
    ingredient: str   # Roman, e.g. "ghee"
    value: str        # Roman, e.g. "4-5 chammach"
    time: float       # start of the number word
    snippet: str      # the words as spoken


def _clean(text: str) -> str:
    return text.lower().replace(NUKTA, "").strip(".,।?!")


def _num(tok: str):
    t = _clean(tok)
    if re.fullmatch(r"\d+(?:\.\d+)?", t):
        return float(t)
    frac = re.fullmatch(r"(\d+)/(\d+)", t)  # "1/2 cup"
    if frac and int(frac.group(2)):
        return int(frac.group(1)) / int(frac.group(2))
    return _NUM_WORDS.get(t) or _NUM_WORDS.get(tok.lower().strip(".,।?!"))


def _fmt(n: float) -> str:
    return str(int(n)) if n == int(n) else str(n)


def _ingredient(words: list[Word], lo: int, hi: int) -> str | None:
    """Nearest ingredient after the unit (Hindi: 'do cup doodh'), else before it ('gajar 500g')."""
    for j in list(range(hi, min(len(words), hi + 3))) + list(range(lo - 1, max(-1, lo - 4), -1)):
        name = _INGREDIENTS.get(_clean(words[j].text)) or _INGREDIENTS.get(words[j].text.strip(".,।?!"))
        if name:
            return name
    return None


def detect_said_amounts(words: list[Word]) -> list[SaidAmount]:
    out: list[SaidAmount] = []
    i = 0
    while i < len(words):
        tok = _clean(words[i].text)
        glued = _GLUED.match(tok)
        if glued and glued.group(2) in _UNITS:                      # "500g"
            a, unit, end = float(glued.group(1)), _UNITS[glued.group(2)], i + 1
            b = None
        else:
            a = _num(words[i].text)
            if a is None:
                i += 1
                continue
            j, b = i + 1, None
            if j + 1 < len(words) and _clean(words[j].text) in _RANGE_WORDS and _num(words[j + 1].text) is not None:
                b, j = _num(words[j + 1].text), j + 2              # "4 se 5"
            unit = _UNITS.get(_clean(words[j].text)) if j < len(words) else None
            if not unit:
                i += 1
                continue
            end = j + 1
        name = _ingredient(words, i, end)
        if name:
            value = f"{_fmt(a)}-{_fmt(b)} {unit}" if b is not None else f"{_fmt(a)} {unit}"
            snippet = " ".join(w.text for w in words[i:min(len(words), end + 1)])
            out.append(SaidAmount(ingredient=name, value=value, time=words[i].start, snippet=snippet))
        i = end
    # Dadi often repeats herself: "4 chammach ghee ... 4 se 5 chammach ghee" 5 s later.
    # Same ingredient within MERGE_SECONDS = one amount; keep the range (more precise) if there is one.
    uniq: list[SaidAmount] = []
    for s in out:
        prev = next((u for u in uniq if u.ingredient == s.ingredient and s.time - u.time < MERGE_SECONDS), None)
        if prev is None:
            uniq.append(s)
        elif "-" in s.value and "-" not in prev.value:
            uniq[uniq.index(prev)] = SaidAmount(s.ingredient, s.value, prev.time, s.snippet)
    return uniq


MERGE_SECONDS = 15.0
