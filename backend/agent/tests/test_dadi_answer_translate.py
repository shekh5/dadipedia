"""Ask-Dadi loop (Dadi answers later) and recipe translation, with fakes (no AWS)."""
import json
from pathlib import Path

import pytest

from backend.agent.dadi_answer import AmountDraft, apply_dadi_answer, regex_amount
from backend.agent.translate import RecipeText, TFlag, TStep, recipe_text, translate_recipe
from backend.app.models import FlagLabel, Recipe

ROOT = Path(__file__).resolve().parents[3]


def recipe():
    return Recipe.model_validate(json.loads((ROOT / "samples" / "recipe_demo.json").read_text(encoding="utf-8")))


@pytest.mark.parametrize("text,value", [
    ("डेढ़ कटोरी", "1.5 katori"),
    ("bas ek katori cheeni", "1 katori"),
    ("2 se 3 chammach", "2-3 chammach"),
    ("pata nahi beta", None),
])
def test_regex_amount(text, value):
    assert regex_amount(text) == value


def test_answer_turns_missing_flag_into_said_and_clears_question():
    r = recipe()
    q = next(q for q in r.ask_dadi if "heeni" in q.lower())
    before = [f for f in r.flags if "cheeni" in f.phrase][0]
    assert before.label == FlagLabel.missing
    apply_dadi_answer(r, q, "ek katori cheeni, zyada meetha ho to thodi aur")
    f = [f for f in r.flags if "cheeni" in f.phrase][0]
    assert (f.label, f.value) == (FlagLabel.said, "1 katori") and "baad mein bataya" in f.reason
    assert q not in r.ask_dadi and r.dadi_answers[-1].value == "1 katori"


def test_answer_without_number_uses_extractor_then_dadis_words():
    r = recipe()
    apply_dadi_answer(r, "Cheeni kitni?", "jitni gajar uski aadhi", extractor=lambda q, t: AmountDraft(value="gajar ka aadha"))
    assert r.dadi_answers[-1].value == "gajar ka aadha"
    r = recipe()
    apply_dadi_answer(r, "Cheeni kitni?", "swaad ke hisaab se daal dena beta", extractor=None)
    assert r.dadi_answers[-1].value == "swaad ke hisaab se daal dena beta"


def test_empty_answer_rejected():
    with pytest.raises(ValueError):
        apply_dadi_answer(recipe(), "Cheeni kitni?", "   ")


def test_translation_keeps_times_labels_and_alignment():
    r = recipe()
    src = recipe_text(r)

    def fake(system, user):
        assert "English" in system and "Gajar" in user
        return RecipeText(
            title="Grandma's Carrot Halwa",
            steps=[TStep(title=f"EN {s.title}", dadi_quote="q", look_for=[f"en {c}" for c in s.look_for]) for s in src.steps],
            flags=[TFlag(phrase=f"EN {f.phrase}", value="EN" if f.value else None) for f in src.flags],
            ask_dadi=["EN"] * len(src.ask_dadi),
        )

    t = translate_recipe(r, "en", fake)
    assert t.title == "Grandma's Carrot Halwa" and t.steps[0].title.startswith("EN ")
    assert [(s.start, s.end) for s in t.steps] == [(s.start, s.end) for s in r.steps]
    assert [f.label for f in t.flags] == [f.label for f in r.flags]
    assert all(f.value is None for f in t.flags if f.label == FlagLabel.missing)
    assert r.title != t.title  # original untouched


def test_short_translation_never_misaligns():
    r = recipe()
    t = translate_recipe(r, "ta", lambda s, u: RecipeText(title="x", steps=[TStep(title="one")]))
    assert t.steps[0].title == "one" and t.steps[1].title == r.steps[1].title


def test_unknown_language():
    with pytest.raises(ValueError):
        translate_recipe(recipe(), "xx", lambda s, u: None)


def test_answer_about_unflagged_ingredient_adds_said_flag_on_its_step():
    r = recipe()
    r.flags = [f for f in r.flags if "cheeni" not in f.phrase]
    apply_dadi_answer(r, "Kya aapne halwe mein chini ki quantity batayi?", "डेढ़ कटोरी चीनी")
    f = [f for f in r.flags if f.value == "1.5 katori"][0]
    step = next(s for s in r.steps if s.n == f.step_n)
    assert f.label == FlagLabel.said and "heeni" in step.title.lower() and f.time == step.start


def test_new_flag_uses_whole_ingredient_name_and_mutthi_unit():
    r = recipe()
    r.steps[4].title = "Dry fruits aur cheeni daalo"
    r.flags = []
    apply_dadi_answer(r, "Dry fruits kitne dalne hain?", "ek mutthi kaju badam")
    (f,) = r.flags
    assert f.phrase == "dry fruits 1 mutthi" and f.value == "1 mutthi" and f.step_n == 5


def test_evidence_for_later_answer_is_not_a_video_time():
    from backend.agent.find_moment import answer_question
    r = recipe()
    apply_dadi_answer(r, "Cheeni kitni daalni hai?", "ek katori cheeni")
    resp, method = answer_question(r, "Cheeni kitni daalni hai?", None)
    assert method == "amount" and resp.evidence.startswith("Dadi ne baad mein bataya")
