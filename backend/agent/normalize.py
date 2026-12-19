"""Vague Hinglish amount -> labelled value, with no LLM.

normalize_quantity(phrase, cook_note) -> QuantityEstimate(label, value, reason)

Order of trust:
  1. Dadi's own words: a count + unit in the phrase ("2 katori doodh", "ek chutki hing").
     Household units (katori, chammach, glass...) are converted with the size from the
     cook note; if the note doesn't give one, a default size is assumed and the label
     becomes "estimated" with that assumption as the reason.
  2. Cook note: "cheeni 1 katori" in the note answers "cheeni thodi" in the video.
  3. Default table: common family-batch amounts ("elaichi andaaz se" -> 4-5 elaichi).
     Taste ingredients (cheeni, namak, mirch) have NO default: sweetness and salt are
     personal, so they stay "missing" and go to the Ask-Dadi list.
  4. Otherwise "missing".

Deterministic on purpose: same input, same output, unit-testable, zero cost.
Roman script only for now (the agent writes flag phrases in Roman).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from backend.agent.hinglish import key
from backend.app.models import FlagLabel


@dataclass(frozen=True)
class QuantityEstimate:
    label: FlagLabel
    value: Optional[str] = None
    reason: Optional[str] = None


# ---------- vocab ----------

# Standard units: amount is exact as said. canonical name, ml or g per unit, kind
_STANDARD = {
    "ml": ("ml", 1, "ml"), "mili": ("ml", 1, "ml"),
    "l": ("litre", 1000, "ml"), "litre": ("litre", 1000, "ml"), "liter": ("litre", 1000, "ml"),
    "ltr": ("litre", 1000, "ml"),
    "g": ("g", 1, "g"), "gm": ("g", 1, "g"), "gram": ("g", 1, "g"), "grams": ("g", 1, "g"),
    "kg": ("kg", 1000, "g"), "kilo": ("kg", 1000, "g"),
    "tsp": ("tsp", 5, "ml"), "tbsp": ("tbsp", 15, "ml"), "cup": ("cup", 240, "ml"),
}
# Household units: size varies by kitchen. canonical name, default size, kind
_HOUSEHOLD = {
    "katori": ("katori", 150, "ml"),
    "chammach": ("chammach", 15, "ml"), "chamach": ("chammach", 15, "ml"),
    "chamcha": ("chammach", 15, "ml"), "spoon": ("chammach", 15, "ml"),
    "glass": ("glass", 250, "ml"), "gilas": ("glass", 250, "ml"),
    "karchhi": ("karchhi", 60, "ml"), "karchi": ("karchhi", 60, "ml"), "kadchi": ("karchhi", 60, "ml"),
    "mutthi": ("mutthi", 30, "g"), "mutti": ("mutthi", 30, "g"),
    "chutki": ("chutki", 0.5, "g"),
}
_STANDARD_K = {key(k): v for k, v in _STANDARD.items()}
_HOUSEHOLD_K = {key(k): v for k, v in _HOUSEHOLD.items()}
_SIZE_WORDS = {key(w): canon for w, canon in (
    ("chhoti", "chhoti"), ("choti", "chhoti"), ("chhota", "chhoti"), ("chota", "chhoti"),
    ("badi", "badi"), ("bada", "badi"), ("medium", "medium"),
)}

_NUMBER_WORDS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10, "aadha": 0.5, "adha": 0.5, "aadhi": 0.5, "adhi": 0.5,
    "half": 0.5, "paav": 0.25, "pao": 0.25, "pauna": 0.75, "dedh": 1.5, "derh": 1.5, "dhai": 2.5,
    "dhaai": 2.5, "one": 1, "two": 2,
}
_NUMBER_WORDS_K = {key(k): v for k, v in _NUMBER_WORDS.items()}

# Common family-batch (~4 servings) amounts. None = taste ingredient: never guess.
_DEFAULTS = {
    "ghee": "2-3 tbsp", "ghi": "2-3 tbsp", "tel": "2 tbsp", "oil": "2 tbsp", "makhan": "1-2 tbsp",
    "doodh": "1 litre", "dudh": "1 litre", "pani": None,
    "elaichi": "4-5 elaichi, kuti hui", "ilaichi": "4-5 elaichi, kuti hui",
    "kaju": "8-10 kaju", "badaam": "8-10 badaam", "badam": "8-10 badaam", "kishmish": "1-2 tbsp",
    "kesar": "8-10 dhaage", "haldi": "1/2 tsp", "jeera": "1 tsp", "zeera": "1 tsp",
    "hing": "1 chutki (~1/8 tsp)", "masala": "1/2 tsp", "adrak": "1 inch tukda",
    "lehsun": "4-5 kali", "khoya": "200-250 g", "mawa": "200-250 g",
    "cheeni": None, "chini": None, "shakkar": None, "gud": None, "namak": None, "mirch": None,
}
_DEFAULTS_K = {key(k): (k, v) for k, v in _DEFAULTS.items()}

_NUM_RE = re.compile(r"^\d+(?:\.\d+)?$|^\d+/\d+$")
_NOTE_SPLIT = re.compile(r"[,;\n]|\band\b|\baur\b")


# ---------- helpers ----------

def _tokens(text: str) -> list[str]:
    # keep digits, fractions and decimals together; split "150ml" into "150 ml"
    text = re.sub(r"(\d)([a-zA-Z])", r"\1 \2", text.lower())
    return re.findall(r"\d+/\d+|\d+(?:\.\d+)?|[a-z]+", text)


def _number(tok: str) -> Optional[float]:
    if _NUM_RE.match(tok):
        if "/" in tok:
            a, b = tok.split("/")
            return int(a) / int(b) if int(b) else None
        return float(tok)
    return _NUMBER_WORDS_K.get(key(tok))


def _count_before(toks: list[str], i: int) -> Optional[float]:
    """Number right before toks[i], skipping one size word ('do chhoti katori'); 'sawa do' = 2.25."""
    j = i - 1
    if j >= 0 and key(toks[j]) in _SIZE_WORDS:
        j -= 1
    if j < 0:
        return None
    n = _number(toks[j])
    if n is None:
        return None
    if j >= 1 and key(toks[j - 1]) == key("sawa"):
        n += 0.25
    return n


def _size_word(toks: list[str], i: int) -> Optional[str]:
    if i >= 1 and key(toks[i - 1]) in _SIZE_WORDS:
        return _SIZE_WORDS[key(toks[i - 1])]
    return None


def _fmt(n: float) -> str:
    return str(int(n)) if float(n).is_integer() else f"{n:g}"


def _fmt_amount(amount: float, kind: str) -> str:
    if kind == "ml":
        if amount >= 1000:
            return f"{amount / 1000:.1f}".rstrip("0").rstrip(".") + " litre"
        return f"{_fmt(round(amount / 5) * 5 if amount >= 20 else round(amount, 1))} ml"
    if amount >= 1000:
        return f"{amount / 1000:.1f}".rstrip("0").rstrip(".") + " kg"
    return f"{_fmt(round(amount) if amount >= 5 else round(amount, 1))} g"


@dataclass(frozen=True)
class _UnitSize:
    unit: str              # canonical household unit, e.g. katori
    size_word: Optional[str]
    amount: float          # in ml or g
    kind: str
    text: str              # the note entry, for the reason


def parse_cook_note(cook_note: Optional[str]) -> tuple[list[_UnitSize], dict[str, str]]:
    """Split the note into unit sizes ('chhoti katori ≈ 150 ml') and ingredient amounts ('cheeni 1 katori')."""
    sizes: list[_UnitSize] = []
    amounts: dict[str, str] = {}  # ingredient key -> note entry
    if not cook_note:
        return sizes, amounts
    for entry in _NOTE_SPLIT.split(cook_note):
        entry = entry.strip()
        toks = _tokens(entry)
        if not toks:
            continue
        house = [i for i, t in enumerate(toks) if key(t) in _HOUSEHOLD_K]
        std = [i for i, t in enumerate(toks) if key(t) in _STANDARD_K and _count_before(toks, i) is not None]
        ingredient = next((key(t) for t in toks if key(t) in _DEFAULTS_K), None)
        if ingredient is None and house and std and house[0] < std[0]:
            hi, si = house[0], std[0]
            unit, _, kind = _HOUSEHOLD_K[key(toks[hi])]
            _, per, std_kind = _STANDARD_K[key(toks[si])]
            sw = next((_SIZE_WORDS[key(t)] for t in toks[:hi] if key(t) in _SIZE_WORDS), None)
            sizes.append(_UnitSize(unit, sw, _count_before(toks, si) * per, std_kind, entry))
        elif ingredient is not None and (house or std):
            amounts[ingredient] = entry
    return sizes, amounts


def _find_size(sizes: list[_UnitSize], unit: str, size_word: Optional[str]) -> Optional[_UnitSize]:
    same = [s for s in sizes if s.unit == unit]
    if not same:
        return None
    if size_word:
        exact = [s for s in same if s.size_word and key(s.size_word)[:3] == key(size_word)[:3]]
        if exact:
            return exact[0]
    return same[0]


def _from_units(text: str, sizes: list[_UnitSize], source: str) -> Optional[QuantityEstimate]:
    """Look for '<count> <unit>' in text. source = 'said' (Dadi's words) or 'note'."""
    toks = _tokens(text)
    for i, t in enumerate(toks):
        k = key(t)
        if k in _STANDARD_K:
            n = _count_before(toks, i)
            if n is None:
                continue
            value = f"{_fmt(n)} {_STANDARD_K[k][0]}"
            if source == "note":
                return QuantityEstimate(FlagLabel.said, value, f"cook note: {text.strip()}")
            return QuantityEstimate(FlagLabel.said, value, None)
        if k in _HOUSEHOLD_K:
            unit, default, kind = _HOUSEHOLD_K[k]
            n = _count_before(toks, i)
            n = 1.0 if n is None else n  # "katori bhar", "chutki bhar" = one
            sw = _size_word(toks, i)
            label_unit = f"{sw} {unit}" if sw else unit
            size = _find_size(sizes, unit, sw)
            if size is not None:
                value = f"{_fmt(n)} {label_unit} (~{_fmt_amount(n * size.amount, size.kind)})"
                reason = f"cook note: {size.text}"
                if source == "note":
                    reason = f"cook note: {text.strip()}; {size.text}"
                return QuantityEstimate(FlagLabel.said, value, reason)
            value = f"{_fmt(n)} {label_unit} (~{_fmt_amount(n * default, kind)})"
            reason = f"assumed 1 {unit} ≈ {_fmt_amount(default, kind)}; add your {unit} size to the cook note"
            if source == "note":
                reason = f"cook note: {text.strip()}; {reason}"
            return QuantityEstimate(FlagLabel.estimated, value, reason)
    return None


# ---------- public API ----------

def normalize_quantity(phrase: str, cook_note: Optional[str] = None) -> QuantityEstimate:
    sizes, note_amounts = parse_cook_note(cook_note)

    # 1. Dadi said a count + unit
    said = _from_units(phrase, sizes, "said")
    if said is not None:
        return said

    ingredient = next((key(t) for t in _tokens(phrase) if key(t) in _DEFAULTS_K), None)
    if ingredient is None:
        return QuantityEstimate(FlagLabel.missing)

    # 2. the cook note gives this ingredient's amount
    if ingredient in note_amounts:
        from_note = _from_units(note_amounts[ingredient], sizes, "note")
        if from_note is not None:
            return from_note

    # 3. default table (taste ingredients have none)
    name, default = _DEFAULTS_K[ingredient]
    if default is None:
        return QuantityEstimate(FlagLabel.missing)
    return QuantityEstimate(
        FlagLabel.estimated, f"~{default}", "common amount for a family batch; Dadi didn't say, check her clip"
    )
