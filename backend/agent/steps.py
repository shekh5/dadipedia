"""Transcript -> Recipe (steps, flags, ask_dadi) with one Bedrock call.

Pipeline:
  1. parse + chunk + regex hits            (deterministic, transcript.py / vague.py)
  2. one structured-output LLM call        (model picks chunk ids and hit ids, writes text)
  3. assemble + repair in code             (times, step numbers and labels are enforced here)

Run against Bedrock (needs AWS keys and BEDROCK_MODEL_ID in .env):
    python -m backend.agent.steps samples/transcript_demo.json
"""
from __future__ import annotations

import sys
from typing import Callable, Optional

from pydantic import BaseModel, Field

from backend.agent.amounts import SaidAmount, detect_said_amounts
from backend.agent.hinglish import keys
from backend.agent.normalize import normalize_quantity
from backend.agent.prompts import SYSTEM_PROMPT, build_user_prompt
from backend.agent.timers import SaidDuration, detect_said_durations, step_timer
from backend.agent.transcript import Chunk, Word, chunk_words, load_transcribe, parse_words
from backend.agent.vague import VagueHit, detect_vague
from backend.app.models import Flag, FlagLabel, Recipe, Status, Step

LEAD_IN = 1.0   # start a clip 1 s before Dadi starts talking about the step
TAIL = 2.0      # when the video length is unknown, end the last clip 2 s after the last word
MAX_STEPS = 6
MAX_ASK_DADI = 3


# ---- what the model returns (internal, not part of the API contract) ----

class DraftStep(BaseModel):
    first_chunk: int = Field(..., description="Chunk number (C<n>) where this step starts")
    title: str = Field(..., description="Short Hinglish instruction, max 8 words")
    dadi_quote: str = Field("", description="Cook's own words for this step, max 15 words")
    look_for: list[str] = Field(default_factory=list, description="1-3 sensory done-cues")
    timer_low: Optional[int] = Field(None, description="'Cook until' steps only: estimated minutes, lower end")
    timer_high: Optional[int] = Field(None, description="Estimated minutes, upper end")
    timer_reason: Optional[str] = Field(None, description="Why this many minutes; required with a timer")


class DraftFlag(BaseModel):
    hit_ids: list[int] = Field(..., description="Vague hit numbers (H<n>) this flag covers")
    phrase: str = Field(..., description="Ingredient + vague word, e.g. 'ghee itna'")
    label: FlagLabel
    value: Optional[str] = Field(None, description="Amount; required for said/estimated")
    reason: Optional[str] = Field(None, description="Why this value; required for estimated")


class RecipeDraft(BaseModel):
    steps: list[DraftStep]
    flags: list[DraftFlag] = Field(default_factory=list)
    ask_dadi: list[str] = Field(default_factory=list)


Drafter = Callable[[str, str], RecipeDraft]  # (system_prompt, user_prompt) -> draft


class RecipeBuildError(Exception):
    pass


def bedrock_drafter(system_prompt: str, user_prompt: str) -> RecipeDraft:
    """Default drafter: one Strands call on Bedrock with schema-constrained output."""
    from strands import Agent  # imported here so tests and mock mode don't need AWS

    from backend.agent.config import get_model

    agent = Agent(model=get_model(), system_prompt=system_prompt, callback_handler=None)
    result = agent(user_prompt, structured_output_model=RecipeDraft)
    return result.structured_output


# ---- public API ----

def build_recipe(
    transcript_json: dict,
    *,
    recipe_id: str,
    title: str,
    cook_note: Optional[str] = None,
    video_duration: Optional[float] = None,
    drafter: Optional[Drafter] = None,
    max_attempts: int = 2,
) -> Recipe:
    words = parse_words(transcript_json)
    if not words:
        raise RecipeBuildError("transcript has no words")
    chunks = chunk_words(words)
    hits = detect_vague(words)
    said = detect_said_amounts(words)
    durations = detect_said_durations(words)
    user_prompt = build_user_prompt(title, cook_note, chunks, hits, said)
    drafter = drafter or bedrock_drafter

    error: Optional[str] = None
    for _ in range(max_attempts):
        prompt = user_prompt if error is None else (
            f"{user_prompt}\nYour previous answer was rejected: {error}\nFix that and answer again."
        )
        try:
            draft = drafter(SYSTEM_PROMPT, prompt)
            if draft is None:
                raise RecipeBuildError("model returned no structured output")
            steps, flags, ask_dadi = assemble(draft, words, chunks, hits, video_duration, cook_note, said, durations)
        except Exception as e:  # validation, repair or model error: retry once with the reason
            error = str(e)[:500]
            continue
        return Recipe(
            recipe_id=recipe_id,
            title=title,
            status=Status.ready,
            cook_note=cook_note,
            steps=steps,
            flags=flags,
            ask_dadi=ask_dadi,
        )
    raise RecipeBuildError(f"could not build recipe after {max_attempts} attempts: {error}")


def build_and_save(save: Callable[[Recipe], None], transcript_json: dict, **kwargs) -> Recipe:
    """Build, then persist with the given saver (e.g. backend.aws.dynamo.put_recipe)."""
    recipe = build_recipe(transcript_json, **kwargs)
    save(recipe)
    return recipe


# ---- step 3: assemble and repair ----

def assemble(
    draft: RecipeDraft,
    words: list[Word],
    chunks: list[Chunk],
    hits: list[VagueHit],
    video_duration: Optional[float] = None,
    cook_note: Optional[str] = None,
    said: Optional[list[SaidAmount]] = None,
    durations: Optional[list[SaidDuration]] = None,
) -> tuple[list[Step], list[Flag], list[str]]:
    steps = _assemble_steps(draft.steps, words, chunks, video_duration, durations)
    flags = _assemble_flags(draft.flags, words, hits, steps, cook_note)
    flags = _add_said_flags(flags, said or [], steps)
    ask_dadi = _assemble_ask_dadi(draft.ask_dadi, flags, said or [])
    return steps, flags, ask_dadi


def _assemble_steps(
    drafts: list[DraftStep], words: list[Word], chunks: list[Chunk], video_duration: Optional[float],
    durations: Optional[list[SaidDuration]] = None,
) -> list[Step]:
    # keep steps that point at a real chunk, in chunk order, one step per chunk
    seen: set[int] = set()
    valid: list[DraftStep] = []
    for d in sorted((d for d in drafts if 0 <= d.first_chunk < len(chunks)), key=lambda d: d.first_chunk):
        if d.first_chunk not in seen:
            seen.add(d.first_chunk)
            valid.append(d)
    if not valid:
        raise RecipeBuildError("no step has a valid first_chunk")
    if len(valid) > MAX_STEPS:
        raise RecipeBuildError(f"{len(valid)} steps; give at most {MAX_STEPS} by merging small steps")

    # start = 1 s before the chunk, but never inside the previous chunk; step 1 starts at 0.
    starts = [0.0]
    for d in valid[1:]:
        c = chunks[d.first_chunk]
        prev_end = chunks[d.first_chunk - 1].end
        starts.append(round(max(c.start - LEAD_IN, prev_end), 2))
    video_end = video_duration if video_duration else words[-1].end + TAIL
    ends = starts[1:] + [round(max(video_end, starts[-1] + 0.1), 2)]  # contiguous: no gaps, no overlap

    steps = []
    for n, (d, start, end) in enumerate(zip(valid, starts, ends), start=1):
        quote = d.dadi_quote.strip() or chunks[d.first_chunk].text.rstrip(".")
        steps.append(
            Step(
                n=n,
                title=d.title.strip(),
                start=start,
                end=end,
                dadi_quote=quote,
                look_for=[c.strip() for c in d.look_for if c.strip()][:3],
                timer=step_timer(start, end, durations or [], d.timer_low, d.timer_high, d.timer_reason),
            )
        )
    return steps


def _sentence_ids(words: list[Word]) -> list[int]:
    ids, sid = [], 0
    for w in words:
        ids.append(sid)
        if w.sentence_end:
            sid += 1
    return ids


def _step_at(steps: list[Step], t: float) -> int:
    for s in steps:
        if s.start <= t < s.end:
            return s.n
    return steps[-1].n if t >= steps[-1].end else steps[0].n


def _clean_label(label: FlagLabel, value: Optional[str], reason: Optional[str]):
    value = (value or "").strip() or None
    reason = (reason or "").strip() or None
    if label == FlagLabel.said and not value:
        label = FlagLabel.missing
    if label == FlagLabel.estimated and not (value and reason):
        label = FlagLabel.missing  # an estimate without a reason is a guess: don't show it
    if label == FlagLabel.missing:
        value, reason = None, None
    return label, value, reason


def _merge_with_normalizer(
    llm: tuple[FlagLabel, Optional[str], Optional[str]], text: str, cook_note: Optional[str]
) -> tuple[FlagLabel, Optional[str], Optional[str]]:
    """Code beats model for amounts: Dadi's own count+unit, then cook note, then default table.
    The model's answer is kept only when it says 'said' or the normalizer has nothing."""
    norm = normalize_quantity(text, cook_note)
    if norm.label == FlagLabel.said:
        return norm.label, norm.value, norm.reason
    if llm[0] == FlagLabel.said:
        return llm
    if norm.label == FlagLabel.estimated:
        return norm.label, norm.value, norm.reason
    return llm


def _assemble_flags(
    drafts: list[DraftFlag],
    words: list[Word],
    hits: list[VagueHit],
    steps: list[Step],
    cook_note: Optional[str] = None,
) -> list[Flag]:
    sentence = _sentence_ids(words)
    groups: list[dict] = []  # {ids: set[int], draft: DraftFlag | None}
    claimed: set[int] = set()

    for d in drafts:
        ids = {i for i in d.hit_ids if 0 <= i < len(hits)} - claimed
        if not ids:
            continue  # flag that points at no real hit: we can't time it, drop it
        claimed |= ids
        groups.append({"ids": ids, "draft": d})

    # every amount hit must be covered: join a flag in the same sentence, else a new "missing" flag
    for i, h in enumerate(hits):
        if i in claimed or h.kind != "amount":
            continue
        same = next(
            (g for g in groups if any(sentence[hits[j].word_start] == sentence[h.word_start] for j in g["ids"])),
            None,
        )
        if same:
            same["ids"].add(i)
        else:
            groups.append({"ids": {i}, "draft": None})
        claimed.add(i)

    flags = []
    for g in groups:
        first = min(g["ids"], key=lambda i: hits[i].start)
        t = hits[first].start
        d = g["draft"]
        if d is None:
            label, value, reason, phrase = FlagLabel.missing, None, None, hits[first].snippet
        else:
            label, value, reason = _clean_label(d.label, d.value, d.reason)
            phrase = d.phrase.strip() or hits[first].snippet
        label, value, reason = _merge_with_normalizer(
            (label, value, reason), f"{phrase} {hits[first].snippet}", cook_note
        )
        flags.append(
            Flag(phrase=phrase, time=t, step_n=_step_at(steps, t), label=label, value=value, reason=reason)
        )
    return sorted(flags, key=lambda f: f.time)


SAID_NEAR = 5.0  # a model flag this close to a detected clear amount already covers it


def _add_said_flags(flags: list[Flag], said: list[SaidAmount], steps: list[Step]) -> list[Flag]:
    """Amounts Dadi stated clearly become 'said' flags (code, not the model, decides these)."""
    out = list(flags)
    for a in said:
        same = set(keys(a.ingredient))
        if any(f.label == FlagLabel.said and abs(f.time - a.time) <= SAID_NEAR and same & set(keys(f.phrase))
               for f in out):
            continue  # the model already flagged this same ingredient here
        out.append(Flag(phrase=f"{a.ingredient} {a.value}", time=a.time, step_n=_step_at(steps, a.time),
                        label=FlagLabel.said, value=a.value, reason=f'Dadi ne bola: "{a.snippet}"'))
    return sorted(out, key=lambda f: f.time)


def _assemble_ask_dadi(questions: list[str], flags: list[Flag], said: Optional[list[SaidAmount]] = None) -> list[str]:
    # don't ask Dadi about an amount she already said clearly (unless it is also missing somewhere)
    said_keys = {k for a in (said or []) for k in keys(a.ingredient)}
    missing_keys = {k for f in flags if f.label == FlagLabel.missing for k in keys(f.phrase)}
    already_said = said_keys - missing_keys
    out: list[str] = []
    for q in questions:
        q = q.strip()
        if already_said & set(keys(q)):
            continue
        if q and q.lower() not in {o.lower() for o in out}:
            out.append(q)
    if not out:  # model gave none: ask about missing amounts
        out = [f"Dadi, '{f.phrase}' mein kitna daalna hai?" for f in flags if f.label == FlagLabel.missing]
    return out[:MAX_ASK_DADI]


def main(argv: list[str]) -> None:
    path = argv[1] if len(argv) > 1 else "samples/transcript_demo.json"
    recipe = build_recipe(
        load_transcribe(path),
        recipe_id="r_local_test",
        title="Dadi's Gajar ka Halwa",
        cook_note="meri chhoti steel ki katori ≈ 150 ml",
    )
    print(recipe.model_dump_json(indent=2))


if __name__ == "__main__":
    main(sys.argv)
