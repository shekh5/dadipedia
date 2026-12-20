"""Shared data models. These are the contract between backend and frontend.

contracts/recipe.schema.json is generated from these models:
    python -m backend.app.export_schema
Change a model here -> regenerate the schema -> PR approved by backend lead + frontend.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Status(str, Enum):
    uploaded = "uploaded"
    transcribing = "transcribing"
    analysing = "analysing"
    ready = "ready"
    failed = "failed"


class FlagLabel(str, Enum):
    said = "said"            # amount stated clearly by the cook
    estimated = "estimated"  # from cook note or default table, with a reason
    missing = "missing"      # unknown -> goes to the Ask-Dadi list


class Timer(BaseModel):
    """How long to cook a step. Same honesty rule as amounts: said (Dadi gave minutes) or
    estimated (with a reason). No timer at all when neither is possible."""
    low: int = Field(..., ge=1, le=180, description="Minutes, lower end")
    high: int = Field(..., ge=1, le=180, description="Minutes, upper end (== low for one value)")
    label: FlagLabel = Field(..., description="said or estimated, never missing")
    reason: Optional[str] = Field(None, description="Dadi's words (said) or why this estimate")


class Step(BaseModel):
    n: int = Field(..., ge=1, description="Step number, starting at 1")
    title: str = Field(..., description="Short Hinglish title, e.g. 'Gajar ko ghee mein bhuno'")
    start: float = Field(..., ge=0, description="Clip start in seconds")
    end: float = Field(..., ge=0, description="Clip end in seconds")
    dadi_quote: str = Field("", description="Cook's own words for this step")
    look_for: list[str] = Field(default_factory=list, description="Sensory cues: colour, smell, texture")
    timer: Optional[Timer] = Field(None, description="Cooking time for 'jab tak ...' steps")


class Flag(BaseModel):
    phrase: str = Field(..., description="Vague phrase as spoken, e.g. 'itna doodh'")
    time: float = Field(..., ge=0, description="Seconds into the video")
    step_n: int = Field(..., ge=1)
    label: FlagLabel
    value: Optional[str] = Field(None, description="e.g. '~1 litre'; null when missing")
    reason: Optional[str] = Field(None, description="Why this value; required when estimated")


class DadiAnswer(BaseModel):
    """Dadi's reply to an Ask-Dadi question, recorded after the video."""
    question: str
    answer: str = Field(..., description="What Dadi said or typed")
    value: Optional[str] = Field(None, description="Amount pulled out of the answer, Roman script")


class Recipe(BaseModel):
    recipe_id: str
    title: str
    status: Status
    video_key: Optional[str] = None
    transcript_key: Optional[str] = None
    video_url: Optional[str] = Field(None, description="Presigned GET URL, filled by the API")
    cook_note: Optional[str] = None
    steps: list[Step] = Field(default_factory=list)
    flags: list[Flag] = Field(default_factory=list)
    ask_dadi: list[str] = Field(default_factory=list)
    dadi_answers: list[DadiAnswer] = Field(default_factory=list)
    created_at: Optional[float] = Field(None, description="Unix seconds when the recipe was created")


# ---- API request / response bodies ----

class RecipeSummary(BaseModel):
    """One card in the recipe library (GET /recipes)."""
    recipe_id: str
    title: str
    status: Status
    step_count: int = 0
    cook_minutes: Optional[int] = Field(None, description="Sum of step timers (upper ends), if any")
    open_questions: int = Field(0, description="Ask-Dadi questions still unanswered")
    cover_time: float = Field(0, description="Seconds into the video for the card picture")
    video_url: Optional[str] = None
    created_at: Optional[float] = None

class CreateRecipeRequest(BaseModel):
    title: str
    cook_note: Optional[str] = None


class CreateRecipeResponse(BaseModel):
    recipe_id: str
    upload_url: str


class ProcessResponse(BaseModel):
    recipe_id: str
    status: Status


class AskRequest(BaseModel):
    question: Optional[str] = Field(None, description="Typed question")
    audio_key: Optional[str] = Field(None, description="S3 key of a recorded voice question")


class AskResponse(BaseModel):
    answer: str = Field(..., description="One line, at most 20 words, Hinglish")
    step_n: int
    start: float
    end: float
    grounded: bool = Field(True, description="False = not in the video; the answer says so and the question goes to Ask Dadi")
    evidence: Optional[str] = Field(None, description="Where the answer comes from, e.g. 'Dadi ne 1:23 pe bola: \"...\"'")
    evidence_time: Optional[float] = Field(None, description="Seconds into the video of the evidence")


class DadiAnswerRequest(BaseModel):
    question: str = Field(..., description="The Ask-Dadi question being answered")
    text: Optional[str] = Field(None, description="Typed answer")
    audio_key: Optional[str] = Field(None, description="S3 key of Dadi's recorded voice answer")


class AudioUrlResponse(BaseModel):
    audio_key: str
    upload_url: str
