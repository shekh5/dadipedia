"""Tests for find_moment with the demo recipe and a fake LLM (no AWS)."""
import json
import re
from pathlib import Path

import pytest

from backend.agent.find_moment import (
    AskDraft,
    answer_question,
    build_ask_prompt,
    find_moment,
    key,
)
from backend.app.models import AskResponse, Flag, FlagLabel, Recipe

ROOT = Path(__file__).resolve().parents[3]
RECIPE = Recipe.model_validate(json.loads((ROOT / "samples" / "recipe_demo.json").read_text(encoding="utf-8")))


def load_questions():
    rows = []
    for line in (ROOT / "samples" / "test_questions.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*(\d+)\s*\|\s*(.+?)\s*\|\s*(\d+)\s*\|", line)
        if m:
            rows.append((m.group(2), int(m.group(3))))
    return rows


QUESTIONS = load_questions()


def fake_asker(step_n=3, answer="Jab rang gehra ho aur meethi khushboo aaye, gajar ready hai.", exc=None):
    calls = []

    def asker(system, user):
        calls.append(user)
        if exc:
            raise exc
        return AskDraft(step_n=step_n, answer=answer)

    asker.calls = calls
    return asker


def check_contract(resp: AskResponse):
    step = next(s for s in RECIPE.steps if s.n == resp.step_n)
    # a short clip of the moment (6-12 s), inside the recipe's times, never invented by the model
    assert 0 < resp.end - resp.start <= 12
    assert step.start - 1 <= resp.start <= step.end
    assert 0 < len(resp.answer.split()) <= 20


# ---------- normalisation ----------

@pytest.mark.parametrize("a,b", [("doodh", "dudh"), ("cheeni", "chini"), ("Elaichi", "ilaichi"),
                                 ("ghee", "ghi"), ("Gaajar", "gajar"), ("kaddukash", "kaddukas")])
def test_spelling_variants_share_a_key(a, b):
    assert key(a) == key(b)


# ---------- no-LLM paths on the demo questions ----------

def test_no_llm_accuracy_on_demo_questions():
    """Amount fast path + keyword fallback, no model. Baseline the LLM must beat."""
    assert len(QUESTIONS) == 10
    hits = 0
    for q, expected in QUESTIONS:
        resp, _ = answer_question(RECIPE, q, asker=None)
        check_contract(resp)
        hits += resp.step_n == expected
    assert hits >= 9, f"keyword baseline dropped to {hits}/10"


@pytest.mark.parametrize("q,step_n", [
    ("Kaise pata chalega gajar ready hai?", 3),   # the demo wow question
    ("Doodh kab daalna hai?", 4),
    ("Gajar kaisi kaddukas karni hai?", 1),
])
def test_scripted_demo_questions_without_llm(q, step_n):
    resp, method = answer_question(RECIPE, q, asker=None)
    assert (resp.step_n, method) == (step_n, "keyword")


# ---------- amount fast path ----------

def test_amount_question_answers_from_flag_without_llm():
    asker = fake_asker()
    resp, method = answer_question(RECIPE, "Doodh kitna daalna hai?", asker)
    assert method == "amount" and asker.calls == []          # no model call
    assert resp.step_n == 4 and "~1 litre" in resp.answer and "Andaaz" in resp.answer
    check_contract(resp)


def test_missing_amount_is_never_invented():
    resp, method = answer_question(RECIPE, "Cheeni kitni daalni hai?", fake_asker())
    assert method == "amount" and resp.step_n == 5
    assert "nahi bataya" in resp.answer and not re.search(r"\d", resp.answer)


def test_said_flag_answer():
    r = RECIPE.model_copy(deep=True)
    r.flags[0].label, r.flags[0].value, r.flags[0].reason = FlagLabel.said, "2 chammach", None
    resp, _ = answer_question(r, "Ghee kitna?", None)
    assert "Kitna: 2 chammach" in resp.answer and "Dadi ne bataya" in resp.answer
    assert resp.answer.startswith("Kab: ")  # when (the step) + how much


# ---------- LLM path ----------

def test_llm_path_uses_model_step_and_answer_but_recipe_times():
    asker = fake_asker(step_n=5, answer="Jab ghee alag dikhe, halwa ready hai.")
    resp, method = answer_question(RECIPE, "Halwa ready kaise pata chalega?", asker)
    assert method == "llm" and resp.step_n == 5 and resp.answer.startswith("Jab ghee")
    check_contract(resp)
    assert "Question: Halwa ready kaise pata chalega?" in asker.calls[0]


def test_llm_invalid_step_falls_back_to_keywords():
    resp, method = answer_question(RECIPE, "Doodh kab daalna hai?", fake_asker(step_n=42))
    assert (resp.step_n, method) == (4, "keyword")


def test_llm_error_falls_back_to_keywords():
    resp, method = answer_question(RECIPE, "Khoya kab daalun?", fake_asker(exc=TimeoutError("slow")))
    assert (resp.step_n, method) == (5, "keyword")


def test_llm_long_answer_is_cut_to_20_words():
    resp, _ = answer_question(RECIPE, "Khoya kab daalun?", fake_asker(step_n=5, answer="bahut " * 40))
    assert len(resp.answer.split()) == 20


def test_llm_number_not_in_recipe_is_replaced():
    resp, _ = answer_question(RECIPE, "Halwa kab ready?", fake_asker(step_n=5, answer="Bas 2 cup cheeni daalo."))
    assert "2 cup" not in resp.answer
    assert resp.answer.startswith("Cheeni aur khoya milao")


def test_llm_number_from_flag_is_kept():
    resp, _ = answer_question(RECIPE, "Halwa mein kya daalun?", fake_asker(step_n=6, answer="4-5 elaichi kut ke daalo."))
    assert resp.answer == "4-5 elaichi kut ke daalo."


def test_find_moment_returns_contract_shape():
    resp = find_moment(RECIPE, "Doodh kab daalna hai?", asker=fake_asker(step_n=4, answer="Gajar naram ho jaaye tab."))
    assert isinstance(resp, AskResponse) and resp.step_n == 4


def test_prompt_contains_steps_flags_and_labels():
    p = build_ask_prompt(RECIPE, "Q?")
    assert "3. Gajar ko ghee mein bhuno" in p
    assert "'cheeni thodi' missing -" in p
    assert "'itna doodh' estimated ~1 litre" in p


def test_recipe_without_steps_raises():
    with pytest.raises(ValueError):
        answer_question(Recipe(recipe_id="r", title="t", status="ready"), "Q?", None)


# ---------- short clips and said amounts ----------

def test_llm_chunk_gives_short_clip_at_the_moment():
    from backend.agent.transcript import Chunk
    chunks = [Chunk(0, 0.0, 9.0, 0, 5, "a"), Chunk(1, 79.0, 86.0, 5, 9, "bas ab doodh daalo")]
    def asker(system, user):
        assert "C1 [79.0-86.0] bas ab doodh daalo" in user
        return AskDraft(step_n=4, chunk=1, answer="Jab gajar naram ho, doodh daalo.")
    resp, method = answer_question(RECIPE, "Doodh kab daalna hai?", asker, chunks)
    assert method == "llm" and (resp.start, resp.end) == (78.0, 86.0) and resp.step_n == 4


def test_bad_chunk_id_falls_back_to_step_start():
    resp, _ = answer_question(RECIPE, "Doodh kab daalna hai?",
                              lambda s, u: AskDraft(step_n=4, chunk=99, answer="Doodh daalo."), chunks=[])
    step = next(s for s in RECIPE.steps if s.n == 4)
    assert resp.start == step.start and resp.end == min(step.end, step.start + 12)


def test_said_amount_beats_estimate():
    from backend.app.models import Flag
    r = RECIPE.model_copy(deep=True)
    r.flags.append(Flag(phrase="doodh 2 cup", time=80.0, step_n=4, label=FlagLabel.said, value="2 cup"))
    resp, method = answer_question(r, "Doodh kitna daalna hai?", None)
    assert method == "amount" and "2 cup" in resp.answer and resp.start == 79.0


# ---------- grounding: evidence + refusal ----------

def test_every_answer_cites_where_in_the_video():
    for q, _ in QUESTIONS:
        resp, method = answer_question(RECIPE, q, asker=None)
        assert resp.grounded and resp.evidence and resp.evidence_time is not None, (q, method)


def test_said_amount_evidence_quotes_dadi_with_time():
    r = RECIPE.model_copy(deep=True)
    r.flags.append(Flag(phrase="doodh 2 cup", time=80.0, step_n=4, label=FlagLabel.said, value="2 cup"))
    resp, _ = answer_question(r, "Doodh kitna daalna hai?", None)
    assert resp.evidence == 'Dadi ne 1:20 pe bola: "doodh 2 cup"' and resp.evidence_time == 80.0


def test_off_topic_question_is_refused_without_llm():
    resp, method = answer_question(RECIPE, "Pizza ka base kaise banaye?", None)
    assert method == "refused" and not resp.grounded and resp.evidence is None
    assert "nahi hai" in resp.answer and "Dadi" in resp.answer


def test_model_saying_not_in_video_is_refused():
    resp, method = answer_question(
        RECIPE, "Gajar halwa fridge mein kitne din chalega?",
        lambda s, u: AskDraft(step_n=3, answer="5 din tak chalega.", in_video=False))
    assert method == "refused" and not resp.grounded and "5 din" not in resp.answer


def test_llm_evidence_uses_chunk_time():
    from backend.agent.transcript import Chunk
    chunks = [Chunk(0, 0.0, 9.0, 0, 5, "a"), Chunk(1, 79.0, 86.0, 5, 9, "बस अब दूध डालो")]
    resp, _ = answer_question(RECIPE, "Doodh kab daalna hai?",
                              lambda s, u: AskDraft(step_n=4, chunk=1, answer="Ab doodh daalo.", evidence="bas ab doodh daalo"),
                              chunks)
    assert resp.evidence.startswith('Dadi ne 1:19 pe bola: "bas ab doodh daalo"')
    assert resp.evidence_time == 79.0
    assert "Andaaz ki wajah:" in resp.evidence and "cook note:" in resp.evidence


def test_how_many_days_is_not_an_amount_question():
    asker = fake_asker(step_n=3)
    _, method = answer_question(RECIPE, "Gajar halwa fridge mein kitne din chalega?", asker)
    assert method != "amount" and asker.calls  # goes to the model, which can refuse


# ---------- kab + kitna answers ----------

def _said(phrase, value, step_n, t):
    return Flag(phrase=phrase, time=t, step_n=step_n, label=FlagLabel.said, value=value)


def test_kitna_answer_says_when_and_how_much():
    r = RECIPE.model_copy(deep=True)
    r.flags = [_said("cheeni 1 cup", "1 cup", 5, r.steps[4].start + 2)]
    resp, method = answer_question(r, "Cheeni kitni daalni hai?", None)
    assert method == "amount"
    assert resp.answer.startswith(f"Kab: {r.steps[4].title}.")
    assert "Kitna: 1 cup cheeni, Dadi ne bataya." in resp.answer
    check_contract(resp)


def test_ingredient_added_twice_lists_both_times():
    r = RECIPE.model_copy(deep=True)
    r.flags = [_said("ghee 4 chammach", "4 chammach", 2, r.steps[1].start + 1),
               _said("ghee 2 chammach", "2 chammach", 6, r.steps[5].start + 1)]
    resp, _ = answer_question(r, "Ghee kitna daalna hai?", None)
    assert "do baar" in resp.answer and "4 chammach" in resp.answer and "2 chammach" in resp.answer
    assert resp.step_n == 2  # the clip starts at the first time
    check_contract(resp)


def test_kab_answer_from_llm_gets_amount_from_flags_not_the_model():
    r = RECIPE.model_copy(deep=True)
    r.flags = [_said("doodh 2 cup", "2 cup", 4, r.steps[3].start + 1)]
    resp, method = answer_question(r, "Doodh kab daalna hai?", fake_asker(step_n=4, answer="Gajar naram hone ke baad daalo."))
    assert method == "llm"
    assert resp.answer.startswith("Gajar naram hone ke baad daalo") and "Kitna: 2 cup doodh, Dadi ne bataya." in resp.answer
    check_contract(resp)


def test_kab_answer_is_not_padded_when_amount_already_there_or_unknown():
    r = RECIPE.model_copy(deep=True)
    r.flags = [_said("doodh 2 cup", "2 cup", 4, r.steps[3].start + 1)]
    resp, _ = answer_question(r, "Doodh kab daalna hai?", fake_asker(step_n=4, answer="Gajar naram ho to 2 cup doodh daalo."))
    assert resp.answer.count("2 cup") == 1
    resp, _ = answer_question(r, "Khoya kab daalun?", fake_asker(step_n=5, answer="Doodh sookhne ke baad khoya daalo."))
    assert "Kitna" not in resp.answer  # no flag for khoya: never invent an amount


def test_ready_question_gets_no_amount_appended():
    r = RECIPE.model_copy(deep=True)
    r.flags = [Flag(phrase="gajar thoda soft", time=r.steps[2].start + 1, step_n=3, label=FlagLabel.estimated,
                    value="10 min", reason="bhunne ka time")]
    resp, _ = answer_question(r, "Kaise pata chalega gajar ready hai?", fake_asker(step_n=3, answer="Gajar thoda soft ho jaye."))
    assert "Kitna" not in resp.answer
