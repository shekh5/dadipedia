"""Cook-mode question -> {answer, step_n, start, end}.

Three paths, cheapest first:
  1. amount fast path   "Ghee kitna?" + a matching flag -> answer straight from the flag.
                        No LLM call, and the said/estimated/missing label is always respected.
  2. LLM path           one small structured call: the model picks a step NUMBER (and, when the
                        transcript is available, the chunk C<n> where Dadi says it) and writes a
                        <=20-word Hinglish answer. Code turns those IDs into times.

Clip window (6-12 s, the moment, not the whole step):
  chunk picked  -> 1 s before the chunk, 6-12 s long
  amount flag   -> 1 s before the flag's time, 10 s long
  otherwise     -> match spoken evidence inside the step, then fall back to its first 12 s
  3. keyword fallback   if the LLM is off, slow or wrong: score steps by Hinglish keyword match.

Grounding (no made-up answers):
  every answer carries `evidence`: where in the video it comes from ("Dadi ne 1:23 pe bola: ...").
  If the video doesn't answer the question (model says in_video=false, or no keyword matches at
  all), the reply says so (grounded=false) instead of guessing, and pipeline.ask adds the
  question to the Ask-Dadi list. Same idea as citing sources + a refusal path in RAG.

A recipe has at most 6 steps, so the whole recipe fits in the prompt: no retrieval/vector DB
needed at this size.

    python -m backend.agent.find_moment "Kaise pata chalega gajar ready hai?"
"""
from __future__ import annotations

import logging
import re
import sys
from typing import Callable, Optional

from pydantic import BaseModel, Field

from backend.agent.hinglish import key, keys  # noqa: F401  (key re-exported for tests)
from backend.agent.transcript import Chunk
from backend.app.models import AskResponse, Flag, FlagLabel, Recipe, Step

log = logging.getLogger(__name__)
MAX_WORDS = 20
LEAD_IN = 1.0
MIN_CLIP = 6.0
MAX_CLIP = 12.0
FLAG_CLIP = 10.0
NOT_IN_VIDEO = "Ye video mein nahi hai. Dadi se poochho, maine Ask Dadi list mein jod diya."
EVIDENCE_WORDS = 14


# ---------- Hinglish normalisation ----------

_STOP = set(keys(
    "kaise kaisa kaisi kab kitna kitni kitne kya kyun hai hain ho hoga hona hua pata chalega chalta "
    "daalna daalni daalne daalun daalo dalna karna karni karne karun karo kare mein me ka ki ke ko se "
    "aur ya ab abhi toh to na nahi chahiye dadi ji kitni ready der"
))
_AMOUNT = set(keys("kitna kitni kitne"))
_DONE = set(keys("ready pata pehchan pehchane hua done"))
_DURATION = set(keys("der minute minat time samay din dino ghanta ghante hafta mahina"))
_STORAGE = set(keys("fridge store rakh rakhe rakhna chalega kharab bacha"))
_WHEN = set(keys("kab kabhi"))
_COOK_VERBS = set(keys("bhuno bhuna bhunna pakao pakana garam ubaalo ubalo sekna seko talo"))


def _match(q: str, field_keys: list[str]) -> bool:
    """Exact key match, or a shared 4-letter prefix (bhunni ~ bhuno)."""
    return any(q == f or (len(q) >= 4 and len(f) >= 4 and q[:4] == f[:4]) for f in field_keys)


def _intents(qkeys: list[str]) -> set[str]:
    out = set()
    if _AMOUNT & set(qkeys):
        out.add("amount")
    if _DONE & set(qkeys):
        out.add("done")
    if _DURATION & set(qkeys):
        out.add("duration")
    return out


def _content(qkeys: list[str]) -> list[str]:
    return [k for k in qkeys if k not in _STOP]


# ---------- path 3: keyword ranking ----------

def rank_steps(recipe: Recipe, question: str) -> list[tuple[int, float]]:
    """Score each step: sum of field weights where a question keyword appears."""
    qkeys = keys(question)
    content, intents = _content(qkeys), _intents(qkeys)
    flags_by_step: dict[int, list[str]] = {}
    for f in recipe.flags:
        flags_by_step.setdefault(f.step_n, []).extend(keys(f.phrase))

    w_look = 4 if "done" in intents else 2
    w_flag = 4 if "amount" in intents else 1
    w_quote = 1 if "done" in intents else 2

    scored = []
    for s in recipe.steps:
        fields = [
            (3, keys(s.title)),
            (w_quote, keys(s.dadi_quote)),
            (w_look, [k for cue in s.look_for for k in keys(cue)]),
            (w_flag, flags_by_step.get(s.n, [])),
        ]
        score = sum(w for q in content for w, fk in fields if _match(q, fk))
        title_keys = keys(s.title)
        if intents & {"done", "duration"} and score and any(k in _COOK_VERBS for k in title_keys):
            score += 2  # "is X ready / how long" is about the step where X is cooked, not prepped
        scored.append((s.n, float(score)))
    # highest score first; ties -> earlier step
    return sorted(scored, key=lambda x: (-x[1], x[0]))


# ---------- answers ----------

def _clip(text: str, n: int = MAX_WORDS) -> str:
    words = text.split()
    return " ".join(words[:n]) if len(words) > n else text.strip()


def _step(recipe: Recipe, n: int) -> Step:
    return next(s for s in recipe.steps if s.n == n)


def _step_at(recipe: Recipe, t: float) -> int:
    for s in recipe.steps:
        if s.start <= t < s.end:
            return s.n
    return recipe.steps[-1].n if t >= recipe.steps[-1].end else recipe.steps[0].n


def mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60}:{s % 60:02d}"


def said_at(t: float, words: str) -> str:
    return f'Dadi ne {mmss(t)} pe bola: "{_clip(words.strip(), EVIDENCE_WORDS)}"'


def _response(recipe: Recipe, step_n: int, answer: str, at: Optional[float] = None,
              chunk: Optional[Chunk] = None, evidence: Optional[str] = None,
              evidence_time: Optional[float] = None, grounded: bool = True) -> AskResponse:
    """Short clip of the moment. Times always come from the recipe/transcript, never from the model."""
    if chunk is not None:
        start = max(0.0, chunk.start - LEAD_IN)
        end = min(start + MAX_CLIP, max(chunk.end, start + MIN_CLIP))
        step_n = _step_at(recipe, chunk.start)
    elif at is not None:
        start = max(0.0, at - LEAD_IN)
        end = start + FLAG_CLIP
    else:
        s = _step(recipe, step_n)
        start, end = s.start, min(s.end, s.start + MAX_CLIP)
    return AskResponse(answer=_clip(answer), step_n=step_n, start=round(start, 2), end=round(end, 2),
                       grounded=grounded, evidence=evidence,
                       evidence_time=None if evidence_time is None else round(evidence_time, 2))


def _later_answer(f: Flag) -> bool:
    return bool(f.reason and f.reason.startswith("Dadi ne baad mein bataya"))


def flag_evidence(f: Flag) -> str:
    if _later_answer(f):
        return f.reason  # answered on her Ask-Dadi page, not in the video
    if f.label == FlagLabel.said:
        return said_at(f.time, f.phrase)
    if f.label == FlagLabel.estimated:
        return f"Dadi ne {mmss(f.time)} pe '{f.phrase}' kaha; andaaz ki wajah: {f.reason}"
    return f"Dadi ne {mmss(f.time)} pe '{f.phrase}' kaha, amount nahi bataya"


def step_evidence(s: Step) -> str:
    return said_at(s.start, s.dadi_quote or s.title)


def _spoken_chunk(step: Step, question: str, chunks: Optional[list[Chunk]]) -> Optional[Chunk]:
    """Find the spoken cue within the selected step when the model supplied no timestamp."""
    if not chunks:
        return None
    q = keys(question)
    topic = set(_content(q))
    quote = set(_content(keys(step.dadi_quote)))
    cues = set(_content(keys(" ".join(step.look_for))))
    readiness = bool(_intents(q) & {"done", "duration"})
    if readiness:
        cues -= topic  # a repeated ingredient alone is not a sensory change
    best, best_score = None, 0
    for chunk in chunks:
        if not step.start <= chunk.start < step.end:
            continue
        words = set(keys(chunk.text))
        # For readiness, prefer the described change over a repeated ingredient name.
        score = len(words & quote) + (3 if readiness else 1) * len(words & cues)
        score += (1 if readiness else 3) * len(words & topic)
        if readiness and re.search(r"\b(?:(?:jab|tab)\s+tak|(?:जब|तब)\s+तक|until)\b", chunk.text, re.I):
            score += 4
        if score > best_score:
            best, best_score = chunk, score
    return best


_UNIT_WORDS = re.compile(r"^(g|gm|gram|kg|ml|l|litre|cup|cups|chammach|katori|tbsp|tsp|mutthi|chutki)$", re.I)


def ingredient(f: Flag) -> str:
    """'cheeni 0.5 cup' -> 'cheeni' (the amount is shown separately)."""
    words = [w for w in f.phrase.split() if not re.search(r"\d", w) and not _UNIT_WORDS.match(w)]
    return " ".join(words) or f.phrase


def kitna(f: Flag) -> str:
    """The amount, always with its label: said / estimated (+ reason) / missing."""
    if f.label == FlagLabel.said:
        return f"{f.value} {ingredient(f)}, Dadi ne bataya."
    if f.label == FlagLabel.estimated:
        full = f"Andaaz se {f.value}, kyunki {f.reason}."
        # the answer must stay short; the full reason is always in `evidence` right under it
        return full if len(full.split()) <= 12 else f"Andaaz se {f.value} (wajah neeche)."
    return "Dadi ne nahi bataya, Ask Dadi se poochho."


def flag_answer(f: Flag, recipe: Optional[Recipe] = None, also: Optional[list[Flag]] = None) -> str:
    """Kab + kitna in one short line: 'Kab: Dry fruits aur cheeni dalen. Kitna: 0.5 cup cheeni, Dadi ne bataya.'
    `also`: the same ingredient said in other steps (ghee at the start and at the end)."""
    step = next((s for s in recipe.steps if s.n == f.step_n), None) if recipe else None
    if also and step and recipe:
        parts = []
        for g in [f, *also]:
            gs = next((s for s in recipe.steps if s.n == g.step_n), None)
            parts.append(f"{gs.title if gs else 'step ' + str(g.step_n)}: {g.value}")
        return _clip(f"{ingredient(f).capitalize()} do baar: " + "; ".join(parts) + ". Dadi ne bataya.")
    when = f"Kab: {step.title}. " if step else ""
    return _clip(f"{when}Kitna: {kitna(f)}")


def step_answer(s: Step) -> str:
    if s.look_for:
        return f"{s.title}. Dhyan do: {', '.join(s.look_for[:2])}."
    return f"{s.title}. Clip dekho."


# ---------- path 1: amount fast path ----------

def amount_flag(recipe: Recipe, question: str) -> Optional[Flag]:
    qkeys = keys(question)
    if "amount" not in _intents(qkeys) or "duration" in _intents(qkeys) or _STORAGE & set(qkeys):
        return None  # "kitne din chalega" is about time/storage, not how much to add
    content = _content(qkeys)
    # what Dadi said beats an estimate, an estimate beats "missing"
    rank = {FlagLabel.said: 0, FlagLabel.estimated: 1, FlagLabel.missing: 2}
    for f in sorted(recipe.flags, key=lambda f: (rank[f.label], f.time)):
        if any(_match(q, keys(f.phrase)) for q in content):
            return f
    return None


def same_ingredient_elsewhere(recipe: Recipe, f: Flag) -> list[Flag]:
    """Other *said* amounts of the same ingredient in later/earlier steps (ghee 4-5 chammach ... ghee 2 chammach)."""
    if f.label != FlagLabel.said or _later_answer(f):
        return []
    ing = keys(ingredient(f))
    out, seen = [], {f.step_n}
    for g in sorted(recipe.flags, key=lambda g: g.time):
        if (g.label == FlagLabel.said and not _later_answer(g) and g.step_n not in seen
                and g.value != f.value and keys(ingredient(g)) == ing):
            out.append(g)
            seen.add(g.step_n)
    return out


def _timing_flag(recipe: Recipe, question: str, step_n: int) -> Optional[Flag]:
    """'Doodh kab daalna hai?' -> the model says when; add how much from the labelled flags
    (never from the model), if the question names an ingredient Dadi gave an amount for."""
    qkeys = keys(question)
    if not (_WHEN & set(qkeys)) or _intents(qkeys) & {"done", "duration"}:
        return None  # only "kab daalna hai?": not "ready kaise pata chalega" or "kitni der"
    content = _content(qkeys)
    if not content:
        return None
    flags = [f for f in recipe.flags if f.label != FlagLabel.missing and f.value and not _later_answer(f)
             and any(_match(q, keys(ingredient(f))) for q in content)]
    if not flags:
        return None
    return min(flags, key=lambda f: (f.step_n != step_n, f.label != FlagLabel.said, f.time))


def with_amount(answer: str, recipe: Recipe, question: str, step_n: int) -> str:
    f = _timing_flag(recipe, question, step_n)
    if f is None:
        return answer
    if f.value and f.value in answer:
        return answer
    extra = f"Kitna: {kitna(f)}"
    room = max(6, MAX_WORDS - len(extra.split()))
    return f"{_clip(answer.rstrip('. '), room)}. {extra}"


# ---------- path 2: LLM ----------

class AskDraft(BaseModel):
    step_n: int = Field(..., description="Number of the step whose video clip best answers the question")
    chunk: Optional[int] = Field(None, description="Transcript chunk number C<n> where Dadi says or shows the answer")
    answer: str = Field(..., description="One line, at most 20 words, simple Hinglish (Roman script)")
    in_video: bool = Field(True, description="False if the recipe and transcript do not answer this question")
    evidence: Optional[str] = Field(None, description="Dadi's own words that answer it, Roman script, max 12 words")


Asker = Callable[[str, str], AskDraft]  # (system_prompt, user_prompt) -> draft

ASK_SYSTEM_PROMPT = """\
You help someone cook while they watch their Dadi's recipe video. They ask a question; you pick the
step whose video clip shows the answer and reply in ONE line of simple Hinglish (Roman script), at most 20 words.
Answer the way Dadi would explain: KAB (when, in cooking terms, e.g. "gajar naram hone ke baad") and, if a flag
gives it, KITNA (how much, e.g. "2 cup, Dadi ne bataya"). Do not write step numbers in the answer.
Use only facts from the recipe below. Never state an amount that is not in the flags; if a flag is
"missing", say Dadi did not tell the amount. For "kaise pata chalega / ready" questions, use the look_for cues.
If transcript chunks are given, also set chunk to the C<n> where Dadi says or shows the answer, and set
evidence to Dadi's own words from that chunk, transliterated to Roman script, max 12 words.
If the recipe and transcript do NOT answer the question (other dish, other topic, or a detail Dadi never
mentions), set in_video to false. Do not guess from general cooking knowledge.
"""


def build_ask_prompt(recipe: Recipe, question: str, chunks: Optional[list[Chunk]] = None) -> str:
    lines = [f"Dish: {recipe.title}", "Steps:"]
    for s in recipe.steps:
        lines.append(f"{s.n}. {s.title} | Dadi: \"{s.dadi_quote}\" | look for: {', '.join(s.look_for) or '-'}")
    if recipe.flags:
        lines.append("Amount flags:")
        for f in recipe.flags:
            val = f.value or "-"
            lines.append(f"- step {f.step_n}: '{f.phrase}' {f.label.value} {val}" + (f" ({f.reason})" if f.reason else ""))
    if chunks:
        lines.append("Transcript chunks (C<number> [start-end seconds] text):")
        lines.extend(f"C{c.idx} {c.as_line()}" for c in chunks)
    lines.append(f"\nQuestion: {question}")
    return "\n".join(lines)


def bedrock_asker(system_prompt: str, user_prompt: str) -> AskDraft:
    from strands import Agent  # lazy: tests and mock mode don't need AWS

    from backend.agent.config import get_model

    agent = Agent(model=get_model(temperature=0.0), system_prompt=system_prompt, callback_handler=None)
    return agent(user_prompt, structured_output_model=AskDraft).structured_output


def _unlabelled_number(answer: str, recipe: Recipe) -> bool:
    """True if the answer contains a number we can't trace to a flag value or step text."""
    nums = re.findall(r"\d+(?:\.\d+)?", answer)
    if not nums:
        return False
    allowed = " ".join(
        [f.value or "" for f in recipe.flags if f.label != FlagLabel.missing]
        + [s.title + " " + s.dadi_quote + " " + " ".join(s.look_for) for s in recipe.steps]
    )
    return any(n not in allowed for n in nums)


# ---------- public API ----------

def answer_question(recipe: Recipe, question: str, asker: Optional[Asker] = None,
                    chunks: Optional[list[Chunk]] = None) -> tuple[AskResponse, str]:
    """Returns (response, method) where method is amount | llm | keyword | refused. Used by eval."""
    if not recipe.steps:
        raise ValueError("recipe has no steps")
    question = question.strip()

    f = amount_flag(recipe, question)
    if f is not None:
        answer = flag_answer(f, recipe, same_ingredient_elsewhere(recipe, f))
        return _response(recipe, f.step_n, answer, at=f.time,
                         evidence=flag_evidence(f), evidence_time=None if _later_answer(f) else f.time), "amount"

    ranked = rank_steps(recipe, question)
    best_n = ranked[0][0]

    if asker is not None:
        try:
            draft = asker(ASK_SYSTEM_PROMPT, build_ask_prompt(recipe, question, chunks))
            valid = {s.n for s in recipe.steps}
            if draft is not None and not draft.in_video:
                return not_in_video(recipe, best_n), "refused"
            if draft is not None and draft.step_n in valid:
                answer = draft.answer.strip()
                if not answer or _unlabelled_number(answer, recipe):
                    answer = step_answer(_step(recipe, draft.step_n))
                chunk = chunks[draft.chunk] if chunks and draft.chunk is not None and 0 <= draft.chunk < len(chunks) else None
                if chunk is not None:
                    ev = said_at(chunk.start, (draft.evidence or "").strip() or chunk.text)
                    ev_t = chunk.start
                else:
                    step = _step(recipe, draft.step_n)
                    chunk = _spoken_chunk(step, question, chunks)
                    ev = said_at(chunk.start, chunk.text) if chunk else step_evidence(step)
                    ev_t = chunk.start if chunk else step.start
                final_n = _step_at(recipe, chunk.start) if chunk is not None else draft.step_n
                amount = _timing_flag(recipe, question, final_n)
                answer = with_amount(answer, recipe, question, final_n)
                if amount and amount.label == FlagLabel.estimated and amount.reason:
                    ev += f"; Andaaz ki wajah: {amount.reason}"
                return _response(recipe, draft.step_n, answer, chunk=chunk, evidence=ev, evidence_time=ev_t), "llm"
            log.warning("asker returned invalid step %s; using keyword fallback", getattr(draft, "step_n", None))
        except Exception:  # cook mode must always answer: fall back, don't retry (latency)
            log.exception("asker failed; using keyword fallback")

    if ranked[0][1] <= 0 and not _on_topic(recipe, question):
        return not_in_video(recipe, best_n), "refused"  # nothing in the question is in this recipe: don't guess
    s = _step(recipe, best_n)
    chunk = _spoken_chunk(s, question, chunks)
    return _response(recipe, best_n, step_answer(s), chunk=chunk,
                     evidence=said_at(chunk.start, chunk.text) if chunk else step_evidence(s),
                     evidence_time=chunk.start if chunk else s.start), "keyword"


def _on_topic(recipe: Recipe, question: str) -> bool:
    """Any content word of the question anywhere in the recipe (dish name included)?
    Only used when no step matched: refusing a real recipe question is worse than a weak clip."""
    text = " ".join([recipe.title] + [f"{s.title} {s.dadi_quote} {' '.join(s.look_for)}" for s in recipe.steps]
                    + [f.phrase for f in recipe.flags])
    rk = keys(text)
    return any(_match(q, rk) for q in _content(keys(question)))


def not_in_video(recipe: Recipe, step_n: int) -> AskResponse:
    return _response(recipe, step_n, NOT_IN_VIDEO, grounded=False)


def find_moment(recipe: Recipe, question: str, asker: Optional[Asker] = bedrock_asker,
                chunks: Optional[list[Chunk]] = None) -> AskResponse:
    return answer_question(recipe, question, asker, chunks)[0]


def main(argv: list[str]) -> None:
    import json
    from pathlib import Path

    question = " ".join(argv[1:]) or "Kaise pata chalega gajar ready hai?"
    demo = Path(__file__).resolve().parents[2] / "samples" / "recipe_demo.json"
    recipe = Recipe.model_validate(json.loads(demo.read_text(encoding="utf-8")))
    resp, method = answer_question(recipe, question, bedrock_asker)
    print(method, resp.model_dump_json())


if __name__ == "__main__":
    main(sys.argv)
