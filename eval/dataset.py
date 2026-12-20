"""Versioned annotation format. File references are relative to the dataset."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.agent.transcript import chunk_words, parse_words
from backend.app.models import Recipe


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True, str_min_length=1)


class Span(Record):
    start: float = Field(ge=0)
    end: float = Field(gt=0)

    @model_validator(mode="after")
    def ordered(self):
        if self.start >= self.end:
            raise ValueError("interval must have positive length")
        return self


class Case(Record):
    id: str
    question: str
    language: str
    category: str | None = None
    group: str | None = None
    answerable: bool = Field(strict=True)
    step: int | None = Field(default=None, ge=1)
    evidence: Span | None = None
    acceptable: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def labels(self):
        if not self.answerable and (self.step is not None or self.evidence):
            raise ValueError("refusals have no step or interval")
        return self


class Dataset(Record):
    version: Literal[1]
    source: Literal["fixture", "human", "subtitle"]
    provenance: str
    recipe: str
    transcript: str
    video: str | None = None
    duration: float | None = Field(default=None, gt=0)
    rights: Literal["owned", "licensed", "public-domain"] | None = None
    reference_steps: list[Span] = Field(default_factory=list)
    cases: list[Case] = Field(min_length=1)

    @model_validator(mode="after")
    def check(self):
        if self.source in ("human", "subtitle") and not (self.video and self.duration and self.rights):
            raise ValueError("video datasets need local video, duration and media rights")
        if self.source == "fixture" and self.video:
            raise ValueError("use a human dataset for video")
        if len({c.id for c in self.cases}) != len(self.cases):
            raise ValueError("duplicate case id")
        if any(a.end > b.start for a, b in zip(self.reference_steps, self.reference_steps[1:])):
            raise ValueError("overlapping or unordered reference steps")
        groups = {}
        for c in self.cases:
            if c.answerable and c.step is None and (self.source != "subtitle" or self.reference_steps):
                raise ValueError("answerable cases require a step when reference stages are labelled")
            if c.group and groups.setdefault(c.group, c.step) != c.step:
                raise ValueError("equivalent questions must have the same target")
            if c.step and self.reference_steps:
                if c.step > len(self.reference_steps):
                    raise ValueError("unknown reference step")
                s = self.reference_steps[c.step - 1]
                if c.evidence and not s.start <= c.evidence.start < c.evidence.end <= s.end:
                    raise ValueError("evidence outside reference step")
        spans = self.reference_steps + [c.evidence for c in self.cases if c.evidence]
        if self.duration and any(s.end > self.duration for s in spans):
            raise ValueError("annotation beyond media duration")
        return self


def digest(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load(path: Path):
    dataset_bytes = path.read_bytes()
    data = Dataset.model_validate_json(dataset_bytes)
    paths = {"recipe": path.parent / data.recipe, "transcript": path.parent / data.transcript}
    if data.video:
        paths["video"] = path.parent / data.video
    recipe = Recipe.model_validate_json(paths["recipe"].read_bytes())
    predicted = [Span(start=s.start, end=s.end) for s in recipe.steps]
    if not predicted or any(a.end > b.start for a, b in zip(predicted, predicted[1:])):
        raise ValueError("expected ordered, non-overlapping recipe steps")
    if [s.n for s in recipe.steps] != list(range(1, len(predicted) + 1)):
        raise ValueError("recipe steps must be numbered from 1")
    if not data.reference_steps and any(c.step and c.step > len(predicted) for c in data.cases):
        raise ValueError("unknown recipe step")
    chunks = chunk_words(parse_words(json.loads(paths["transcript"].read_bytes())))
    if not chunks:
        raise ValueError("empty transcript")
    for chunk in chunks:
        Span(start=chunk.start, end=chunk.end)
    if data.duration and any(c.end > data.duration for c in chunks):
        raise ValueError("transcript exceeds duration")
    # Git can check the same tracked annotations out with CRLF on Windows.
    # Preserve the original LF-based cache identity while hashing other inputs verbatim.
    hashes = {"dataset": hashlib.sha256(dataset_bytes.replace(b"\r\n", b"\n")).hexdigest(),
              **{name: digest(p) for name, p in paths.items()}}
    return data, recipe, chunks, hashes
