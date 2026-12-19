"""Tests for transcript -> Recipe, with a fake model (no AWS).

Demo transcript chunks:  C0 2.1-5.5 grate | C1 29.4-31.9 ghee | C2 42.0-43.0 gajar daalo
                         C3 55.1-57.8 jab tak | C4 78.6-80.5 doodh | C5 113.2-114.7 cheeni | C6 142.6-143.7 elaichi
Vague hits: H0 itna(ghee) H1 andaaz se(ghee) H2 jab tak H3 itna(doodh) H4 thodi(cheeni) H5 andaaz se(elaichi)
"""
import random
from decimal import Decimal
from pathlib import Path

import pytest

from backend.agent.prompts import SYSTEM_PROMPT, build_user_prompt
from backend.agent.steps import (
    DraftFlag,
    DraftStep,
    RecipeBuildError,
    RecipeDraft,
    build_and_save,
    build_recipe,
)
from backend.agent.transcript import chunk_words, load_transcribe, parse_words
from backend.agent.vague import detect_vague
from backend.app.ddb import item_to_recipe, recipe_to_item
from backend.app.models import FlagLabel

DEMO = load_transcribe(Path(__file__).resolve().parents[3] / "samples" / "transcript_demo.json")


def S(chunk, title="t", quote="q", look=("cue",)):
    return DraftStep(first_chunk=chunk, title=title, dadi_quote=quote, look_for=list(look))


def F(ids, phrase, label, value=None, reason=None):
    return DraftFlag(hit_ids=ids, phrase=phrase, label=label, value=value, reason=reason)


GOOD = RecipeDraft(
    steps=[S(0, "Gajar kaddukas karo"), S(1, "Ghee garam karo"), S(2, "Gajar bhuno"),
           S(4, "Doodh daalo"), S(5, "Cheeni aur khoya"), S(6, "Elaichi daalo")],
    flags=[
        F([0], "ghee itna", "estimated", "~3 tbsp", "common for 1 kg gajar"),   # H1 left out on purpose
        F([3], "itna doodh", "estimated", "~1 litre", "cook note: katori 150 ml"),
        F([4], "cheeni thodi", "missing"),
        F([5], "elaichi andaaz se", "estimated", "4-5 elaichi", None),          # no reason -> missing
    ],
    ask_dadi=["Dadi, cheeni kitni?", "dadi, CHEENI kitni?", "Doodh kitni der pakana hai?"],
)


def fake(*drafts):
    """Drafter that returns the given drafts in order and records prompts."""
    calls = []

    def drafter(system, user):
        calls.append(user)
        d = drafts[min(len(calls) - 1, len(drafts) - 1)]
        if isinstance(d, Exception):
            raise d
        return d

    drafter.calls = calls
    return drafter


def build(draft_or_drafter, **kw):
    drafter = draft_or_drafter if callable(draft_or_drafter) else fake(draft_or_drafter)
    return build_recipe(DEMO, recipe_id="r1", title="Gajar halwa", drafter=drafter, **kw)


# ---------- steps ----------

def test_step_times_come_from_chunks_not_model():
    r = build(GOOD)
    assert [(s.n, s.start, s.end) for s in r.steps] == [
        (1, 0.0, 28.4), (2, 28.4, 41.0), (3, 41.0, 77.6),
        (4, 77.6, 112.2), (5, 112.2, 141.6), (6, 141.6, 145.7),
    ]
    assert r.status == "ready" and r.recipe_id == "r1"


def test_video_duration_sets_last_end():
    assert build(GOOD, video_duration=160.0).steps[-1].end == 160.0


def test_bad_duplicate_and_unsorted_chunks_are_repaired():
    draft = RecipeDraft(steps=[S(4, "d"), S(99, "bad"), S(-1, "bad"), S(1, "b"), S(4, "dup"), S(0, "a")])
    r = build(draft)
    assert [s.title for s in r.steps] == ["a", "b", "d"]
    assert [s.n for s in r.steps] == [1, 2, 3]


def test_first_step_starts_at_zero_even_if_model_skips_chunk_0():
    r = build(RecipeDraft(steps=[S(1), S(4)]))
    assert r.steps[0].start == 0.0


def test_empty_quote_falls_back_to_chunk_text():
    r = build(RecipeDraft(steps=[S(0, quote=" "), S(1)]))
    assert r.steps[0].dadi_quote == "lal wali gajar lena moti kaddukas karna"


@pytest.mark.parametrize("seed", range(20))
def test_step_invariants_hold_for_random_drafts(seed):
    rng = random.Random(seed)
    chunks = rng.sample(range(-2, 10), rng.randint(1, 6))
    try:
        r = build(RecipeDraft(steps=[S(c) for c in chunks]), max_attempts=1)
    except RecipeBuildError:
        assert all(not 0 <= c <= 6 for c in chunks)  # only fails when no chunk id is valid
        return
    steps = r.steps
    assert steps[0].start == 0.0
    assert [s.n for s in steps] == list(range(1, len(steps) + 1))
    assert all(s.start < s.end for s in steps)
    assert all(a.end == b.start for a, b in zip(steps, steps[1:]))  # contiguous


# ---------- flags ----------

def test_flags_cover_every_amount_hit_with_regex_times():
    r = build(GOOD)
    got = [(f.phrase, f.time, f.step_n, f.label) for f in r.flags]
    assert got == [
        ("ghee itna", 30.0, 2, FlagLabel.estimated),       # H0 + H1 merged (same sentence)
        ("itna doodh", 80.1, 4, FlagLabel.estimated),
        ("cheeni thodi", 113.6, 5, FlagLabel.missing),
        ("elaichi andaaz se", 143.0, 6, FlagLabel.missing),  # estimated without reason -> missing
    ]
    elaichi = r.flags[-1]
    assert elaichi.value is None and elaichi.reason is None


def test_every_value_has_label_and_estimates_have_reasons():
    for f in build(GOOD).flags:
        if f.value is not None:
            assert f.label in (FlagLabel.said, FlagLabel.estimated)
        if f.label == FlagLabel.estimated:
            assert f.reason


def test_model_skipping_all_flags_still_gets_missing_flags():
    r = build(RecipeDraft(steps=[S(0), S(1), S(4)]))
    assert [(f.time, f.label) for f in r.flags] == [
        (30.0, "missing"), (80.1, "missing"), (113.6, "missing"), (143.0, "missing"),
    ]
    assert r.flags[0].phrase == "ab ghee itna daalo andaaz"  # regex snippet as fallback phrase


def test_hallucinated_hit_ids_are_dropped():
    draft = RecipeDraft(steps=[S(0), S(1)], flags=[F([42], "made up", "said", "2 cup")])
    r = build(draft)
    assert all(f.phrase != "made up" for f in r.flags)


def test_said_without_value_becomes_missing():
    draft = RecipeDraft(steps=[S(0), S(1)], flags=[F([0, 1], "ghee itna", "said", "  ")])
    assert build(draft).flags[0].label == FlagLabel.missing


def test_optional_until_hit_can_be_flagged():
    draft = RecipeDraft(steps=[S(0), S(3)], flags=[F([2], "jab tak khushboo", "estimated", "10-12 min", "usual")])
    r = build(draft)
    assert any(f.time == 55.1 and f.label == "estimated" for f in r.flags)


# ---------- ask_dadi ----------

def test_ask_dadi_dedupes_case_insensitively():
    assert build(GOOD).ask_dadi == ["Dadi, cheeni kitni?", "Doodh kitni der pakana hai?"]


def test_ask_dadi_falls_back_to_missing_flags_and_caps_at_three():
    r = build(RecipeDraft(steps=[S(0), S(1)]))  # 4 missing flags, no questions
    assert len(r.ask_dadi) == 3
    assert r.ask_dadi[0].startswith("Dadi, ")


# ---------- retries ----------

def test_retry_feeds_error_back_to_model():
    too_many = RecipeDraft(steps=[S(i) for i in range(7)])
    drafter = fake(too_many, GOOD)
    r = build(drafter)
    assert len(drafter.calls) == 2
    assert "at most 6" in drafter.calls[1]
    assert len(r.steps) == 6


def test_retry_after_model_exception():
    drafter = fake(RuntimeError("throttled"), GOOD)
    assert len(build(drafter).steps) == 6


def test_gives_up_after_max_attempts():
    with pytest.raises(RecipeBuildError, match="2 attempts"):
        build(fake(RuntimeError("down")))


def test_empty_transcript_raises():
    with pytest.raises(RecipeBuildError):
        build_recipe({}, recipe_id="r", title="t", drafter=fake(GOOD))


# ---------- prompt ----------

def test_prompt_lists_chunks_and_hits_with_priority():
    words = parse_words(DEMO)
    p = build_user_prompt("Halwa", "katori 150 ml", chunk_words(words), detect_vague(words))
    assert "C1 [29.4-31.9] ab ghee itna daalo andaaz se." in p
    assert "H0 [MUST] amount 'itna' in chunk C1" in p
    assert "H2 [OPTIONAL] until 'jab tak' in chunk C3" in p
    assert "katori 150 ml" in p
    assert "first_chunk" in SYSTEM_PROMPT


# ---------- persistence ----------

def test_build_and_save_calls_saver():
    saved = []
    r = build_and_save(saved.append, DEMO, recipe_id="r1", title="t", drafter=fake(GOOD))
    assert saved == [r]


def test_dynamodb_item_has_no_floats_and_round_trips():
    r = build(GOOD)
    r.video_url = "https://presigned.example"
    item = recipe_to_item(r)

    def floats(o):
        if isinstance(o, float):
            return True
        if isinstance(o, dict):
            return any(floats(v) for v in o.values())
        if isinstance(o, list):
            return any(floats(v) for v in o)
        return False

    assert not floats(item)
    assert item["flags"][0]["time"] == Decimal("30.0")
    assert "video_url" not in item
    back = item_to_recipe(item)
    r.video_url = None
    assert back == r
