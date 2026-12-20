import json
from pathlib import Path

import pytest

from backend.agent.dadi_answer import apply_dadi_answer
from backend.agent.find_moment import AskDraft, answer_question
from backend.agent.transcript import Chunk, chunk_words, load_transcribe, parse_words
from backend.app.models import Recipe, Step

SAMPLES = Path(__file__).resolve().parents[3] / "samples"


@pytest.fixture
def recipe():
    return Recipe.model_validate(json.loads((SAMPLES / "recipe_demo.json").read_bytes()))


@pytest.mark.parametrize("question", ["Kaise pata chalega gajar ready hai?", "Gajar kitni der bhunni hai?"])
def test_fallback_shows_the_spoken_cue(recipe, question):
    chunks = chunk_words(parse_words(load_transcribe(SAMPLES / "transcript_demo.json")))
    answer, method = answer_question(recipe, question, chunks=chunks)
    assert method == "keyword" and answer.step_n == 3
    assert answer.start == 54.1 and answer.end >= 57.8
    assert answer.evidence_time == 55.1 and "khushboo" in answer.evidence


def test_quote_alignment_stays_within_step_and_works_without_model_chunk(recipe):
    recipe.steps = [Step(n=1, title="Chai ubaalo", start=0, end=40, dadi_quote="rang badalne tak pakao"),
                    Step(n=2, title="Chaan lo", start=40, end=60)]
    chunks = [Chunk(0, 1, 3, 0, 2, "chai ubaalo"), Chunk(1, 23, 26, 2, 5, "rang badalne tak"),
              Chunk(2, 44, 47, 5, 9, "rang badalne tak pakao")]
    for asker in (None, lambda *_: AskDraft(step_n=1, answer="Rang badalne tak pakao")):
        response, _ = answer_question(recipe, "Chai ready?", asker, chunks)
        assert response.evidence_time == 23 and response.start == 22 and response.step_n == 1
    response, _ = answer_question(recipe, "Chai ready?", chunks=chunks[2:])
    assert response.start == 0


def test_later_answer_has_no_video_citation(recipe):
    apply_dadi_answer(recipe, "Cheeni kitni?", "ek katori cheeni")
    response, method = answer_question(recipe, "Cheeni kitni?")
    assert method == "amount" and response.grounded
    assert "baad mein" in response.evidence
    assert response.evidence_time is None
    assert "Kitna" in response.answer and "1 katori" in response.answer


def test_timing_answer_does_not_cite_later_quantity_as_video(recipe):
    apply_dadi_answer(recipe, "Cheeni kitni?", "ek katori cheeni")
    response, method = answer_question(
        recipe, "Cheeni kab daalni hai?",
        lambda *_: AskDraft(step_n=5, answer="Cheeni aur khoya milao.")
    )
    assert method == "llm" and "Kitna" not in response.answer
