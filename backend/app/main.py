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
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.app.models import (
    AskRequest,
    AskResponse,
    AudioUrlResponse,
    CreateRecipeRequest,
    CreateRecipeResponse,
    ProcessResponse,
    Recipe,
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


def _demo_recipe() -> Recipe:
    return Recipe.model_validate(json.loads(DEMO_RECIPE_PATH.read_text(encoding="utf-8")))


@app.get("/health")
def health() -> dict:
    return {"ok": True, "mock_mode": MOCK_MODE}


@app.post("/recipes", response_model=CreateRecipeResponse)
def create_recipe(body: CreateRecipeRequest) -> CreateRecipeResponse:
    recipe_id = f"r_{uuid.uuid4().hex[:8]}"
    if MOCK_MODE:
        return CreateRecipeResponse(recipe_id=recipe_id, upload_url="https://example.com/mock-upload")
    # TODO(Member 2): backend.aws.s3.presigned_put(f"videos/{recipe_id}.mp4")
    # TODO(Member 2): backend.aws.dynamo.put_recipe(...) with status=uploaded
    raise HTTPException(501, "Real mode not implemented yet")


@app.post("/recipes/{recipe_id}/process", response_model=ProcessResponse)
def process_recipe(recipe_id: str) -> ProcessResponse:
    if MOCK_MODE:
        return ProcessResponse(recipe_id=recipe_id, status=Status.ready)
    # TODO(Member 2): start Transcribe job, set status=transcribing
    # TODO(Member 1): when transcript is ready, run backend.agent.steps.build_recipe(...)
    raise HTTPException(501, "Real mode not implemented yet")


@app.get("/recipes/{recipe_id}", response_model=Recipe)
def get_recipe(recipe_id: str) -> Recipe:
    if MOCK_MODE:
        recipe = _demo_recipe()
        recipe.recipe_id = recipe_id
        return recipe
    # TODO(Member 2): load from DynamoDB, add presigned GET video_url
    raise HTTPException(501, "Real mode not implemented yet")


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
    # TODO(Member 1): backend.agent.find_moment.find_moment(recipe, question)
    raise HTTPException(501, "Real mode not implemented yet")


@app.post("/audio-url", response_model=AudioUrlResponse)
def audio_url() -> AudioUrlResponse:
    key = f"questions/{uuid.uuid4().hex[:8]}.webm"
    if MOCK_MODE:
        return AudioUrlResponse(audio_key=key, upload_url="https://example.com/mock-upload")
    # TODO(Member 2): presigned PUT for the voice question
    raise HTTPException(501, "Real mode not implemented yet")
