"""Shared Hinglish text helpers (Roman script)."""
from __future__ import annotations

import re


def key(token: str) -> str:
    """Rough phonetic key so Hinglish spelling variants match:
    doodh/dudh -> dudh, cheeni/chini -> chini, elaichi/ilaichi -> ilaichi, ghee/ghi -> ghi."""
    t = re.sub(r"[^a-z]", "", token.lower())
    for a, b in (("sh", "s"), ("ph", "f"), ("z", "j"), ("w", "v"), ("q", "k"), ("e", "i")):
        t = t.replace(a, b)
    t = re.sub(r"(.)\1+", r"\1", t)          # aa -> a, ii -> i, oo -> o
    return t.replace("o", "u") if len(t) > 3 else t   # dudh/dodh; keep short words intact


def keys(text: str) -> list[str]:
    return [k for k in (key(t) for t in text.split()) if k]
