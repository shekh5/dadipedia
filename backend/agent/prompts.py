"""Prompts for turning a cooking transcript into steps, flags and Ask-Dadi questions.

Design rule: the model picks IDs (chunk numbers, hit numbers), it never writes
timestamps. Code turns IDs back into times, so a hallucinated "41.7 s" is impossible.
"""
from __future__ import annotations

from backend.agent.amounts import SaidAmount
from backend.agent.transcript import Chunk
from backend.agent.vague import VagueHit

SYSTEM_PROMPT = """\
You turn a Hinglish home-cooking video transcript into a recipe a beginner can follow.
The cook is an elder of the family (Dadi). Write EVERYTHING in simple Hinglish in Roman script:
titles, dadi_quote, look_for and ask_dadi. The transcript may be in Devanagari: transliterate it
(e.g. "घी गरम करेंगे" -> "ghee garam karenge"), never output Devanagari.

Rules:
1. Steps: 4 to 6 steps, in cooking order. Each step starts at a transcript chunk: give its chunk number
   as first_chunk. first_chunk values must increase. The first step has first_chunk 0.
2. title: short Hinglish instruction, max 8 words, e.g. "Gajar ko ghee mein bhuno".
3. dadi_quote: the cook's own words from that step, transliterated to Roman script, max 15 words.
4. look_for: 1 to 3 things to see, smell or feel that tell you the step is done (colour, smell, texture).
5. Flags: every hit marked MUST in the vague list needs a flag. Hits that are about the same ingredient
   in the same sentence go in ONE flag (list all their hit ids). OPTIONAL hits may be flagged if they hide an amount.
   - phrase: short, ingredient + vague word, e.g. "ghee itna".
   - label "said": the cook stated a clear amount; put it in value.
   - label "estimated": you give an approximate value AND a reason (use the cook note first, then common practice).
   - label "missing": no reasonable estimate; value and reason empty.
   Never give a value without a label. Never use "estimated" without a reason.
6. ask_dadi: 2 or 3 short questions to ask the cook about the most important missing or unclear amounts.
   Never ask about an amount listed under "Amounts said clearly": Dadi already told it.
   Each question names the ingredient or the step, like "Dry fruits kitne daalne hain?" or
   "Mawa kitna daalna hai?". Never ask what a vague word means ("thoda ka matlab kya hai?").
7. Timers: for a step where something cooks "until" a cue (jab tak, tab tak, pakne do, bhuno, sukhne do),
   give timer_low and timer_high in minutes for the quantities in this recipe, and timer_reason
   (e.g. "1 kg gajar ko naram hone mein aam taur pe 15-20 min"). If Dadi says the minutes herself, use hers.
   Steps without cooking time (cutting, adding) get no timer.
"""


def build_user_prompt(
    title: str, cook_note: str | None, chunks: list[Chunk], hits: list[VagueHit], said: list[SaidAmount] | None = None
) -> str:
    chunk_lines = "\n".join(f"C{c.idx} {c.as_line()}" for c in chunks)
    if hits:
        hit_lines = "\n".join(
            f"H{i} [{'MUST' if h.kind == 'amount' else 'OPTIONAL'}] {h.kind} '{h.trigger}' in chunk "
            f"C{_chunk_of(chunks, h)}: \"{h.snippet}\""
            for i, h in enumerate(hits)
        )
    else:
        hit_lines = "(none)"
    return (
        f"Dish: {title}\n"
        f"Cook note: {cook_note or '(none)'}\n\n"
        f"Transcript chunks (C<number> [start-end seconds] text):\n{chunk_lines}\n\n"
        f"Vague phrases found (H<number>):\n{hit_lines}\n"
        + (
            "\nAmounts said clearly (already flagged as said by code; don't flag or ask about these again):\n"
            + "\n".join(f"- {a.ingredient}: {a.value} at {a.time:.1f}s" for a in said)
            + "\n"
            if said else ""
        )
    )


def _chunk_of(chunks: list[Chunk], hit: VagueHit) -> int:
    for c in chunks:
        if c.word_start <= hit.word_start < c.word_end:
            return c.idx
    return chunks[-1].idx if chunks else 0
