"""Dadipedia API.

Run from the repo root:
    pip install -r backend/requirements.txt
    uvicorn backend.app.main:app --reload --port 8000
Open http://localhost:8000/docs for the interactive API.

MOCK_MODE=true (default) returns samples/recipe_demo.json and makes no AWS calls,
so the frontend can build against the real API shape from day one.
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend.app import pipeline

from backend.app.models import (
    AskRequest,
    AskResponse,
    AudioUrlResponse,
    CreateRecipeRequest,
    CreateRecipeResponse,
    DadiAnswerRequest,
    ProcessResponse,
    Recipe,
    RecipeSummary,
    Status,
)

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]
DEMO_RECIPE_PATH = ROOT / "samples" / "recipe_demo.json"
MOCK_MODE = os.getenv("MOCK_MODE", "true").lower() == "true"

app = FastAPI(title="Dadipedia API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"), "*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_backend() -> pipeline.Backend:
    """AWS functions for real mode. Overridden in tests with an in-memory fake."""
    try:
        return pipeline.real_backend()
    except ImportError as e:
        raise HTTPException(501, f"AWS clients in backend/aws/ are not ready yet: {e}")


def _real(fn, *args):
    """Run a pipeline call and map its errors to HTTP codes."""
    try:
        return fn(*args)
    except pipeline.NotFound:
        raise HTTPException(404, "Recipe not found")
    except pipeline.NotReady as e:
        raise HTTPException(409, f"Recipe not ready yet ({e}); poll GET /recipes/{{id}} until status is ready")


def _demo_recipe() -> Recipe:
    return Recipe.model_validate(json.loads(DEMO_RECIPE_PATH.read_text(encoding="utf-8")))


@app.get("/health")
def health() -> dict:
    return {"ok": True, "mock_mode": MOCK_MODE}


@app.post("/recipes", response_model=CreateRecipeResponse)
def create_recipe(body: CreateRecipeRequest) -> CreateRecipeResponse:
    if MOCK_MODE:
        return CreateRecipeResponse(recipe_id=f"r_{uuid.uuid4().hex[:8]}", upload_url="https://example.com/mock-upload")
    return pipeline.create_recipe(get_backend(), body.title, body.cook_note)


@app.get("/recipes", response_model=list[RecipeSummary])
def list_recipes() -> list[RecipeSummary]:
    """Recipe library: ready and in-progress recipes, newest first."""
    if MOCK_MODE:
        return [pipeline.summary(_demo_recipe())]
    return pipeline.list_recipes(get_backend())


@app.post("/recipes/{recipe_id}/process", response_model=ProcessResponse)
def process_recipe(recipe_id: str, background: BackgroundTasks) -> ProcessResponse:
    if MOCK_MODE:
        return ProcessResponse(recipe_id=recipe_id, status=Status.ready)
    b = get_backend()
    resp, job = _real(pipeline.start_processing, b, recipe_id)
    if job:  # Transcribe + agent run after the response; the frontend polls GET /recipes/{id}
        if pipeline.ASYNC_RUNNER is not None:
            pipeline.ASYNC_RUNNER(recipe_id, job)  # Lambda: separate async invocation
        else:
            background.add_task(pipeline.run_pipeline, b, recipe_id, job)
    return resp


@app.get("/recipes/{recipe_id}", response_model=Recipe)
def get_recipe(recipe_id: str) -> Recipe:
    if MOCK_MODE:
        recipe = _demo_recipe()
        recipe.recipe_id = recipe_id
        return recipe
    return _real(pipeline.get_recipe, get_backend(), recipe_id)


@app.post("/recipes/{recipe_id}/ask", response_model=AskResponse)
def ask(recipe_id: str, body: AskRequest) -> AskResponse:
    if not body.question and not body.audio_key:
        raise HTTPException(400, "Send either question or audio_key")
    if MOCK_MODE:
        step = _demo_recipe().steps[3]  # "doodh daalo" step: the demo wow moment
        return AskResponse(
            answer="Jab gajar ka rang gehra ho aur ghee alag dikhe, tab doodh daalo.",
            step_n=step.n,
            start=step.start,
            end=step.end,
        )
    if not body.question:
        # voice: Transcribe the recorded clip (backend/aws/transcribe.py), then the typed path
        try:
            return _real(pipeline.ask_audio, get_backend(), recipe_id, body.audio_key)
        except pipeline.VoiceUnavailable:
            raise HTTPException(501, "Voice questions not wired yet; send {question} as text")
        except ValueError as e:
            raise HTTPException(422, f"{e}; try again or type the question")
    return _real(pipeline.ask, get_backend(), recipe_id, body.question)


@app.post("/audio-url", response_model=AudioUrlResponse)
def audio_url() -> AudioUrlResponse:
    if MOCK_MODE:
        key = f"questions/{uuid.uuid4().hex[:8]}.webm"
        return AudioUrlResponse(audio_key=key, upload_url="https://example.com/mock-upload")
    return pipeline.audio_url(get_backend())


@app.post("/recipes/{recipe_id}/dadi-answer", response_model=Recipe)
def dadi_answer(recipe_id: str, body: DadiAnswerRequest) -> Recipe:
    """Dadi answers an Ask-Dadi question; matching flags become 'said'. Returns the updated recipe."""
    if not body.text and not body.audio_key:
        raise HTTPException(400, "Send either text or audio_key")
    if MOCK_MODE:
        if not body.text:
            raise HTTPException(501, "Voice answers need real mode; send {text}")
        from backend.agent.dadi_answer import apply_dadi_answer

        recipe = _demo_recipe()
        recipe.recipe_id = recipe_id
        return apply_dadi_answer(recipe, body.question, body.text)
    try:
        return _real(pipeline.dadi_answer, get_backend(), recipe_id, body.question, body.text, body.audio_key)
    except pipeline.VoiceUnavailable:
        raise HTTPException(501, "Voice answers not wired; send {text}")
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/recipes/{recipe_id}/translate", response_model=Recipe)
def translate(recipe_id: str, lang: str = Query("en", description="en, hi, ta, bn, mr, gu")) -> Recipe:
    """The recipe's text in another language. Times, labels and timers are unchanged."""
    from backend.agent.translate import LANGS

    if lang not in LANGS:
        raise HTTPException(422, f"lang must be one of {', '.join(LANGS)}")
    if MOCK_MODE:
        return get_recipe(recipe_id)  # no Bedrock in mock mode: original text
    try:
        return _real(pipeline.translate, get_backend(), recipe_id, lang)
    except (pipeline.NotFound, pipeline.NotReady, HTTPException):
        raise
    except Exception as e:  # Bedrock throttled/unavailable: say so, the UI keeps Hinglish
        raise HTTPException(503, f"Translation unavailable right now: {e}")
