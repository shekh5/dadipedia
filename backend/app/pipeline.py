"""Real-mode flow: upload -> Transcribe -> agent -> DynamoDB -> ask.

main.py calls these functions when MOCK_MODE=false. Every AWS call goes through a
`Backend` object, so this file has no boto3 code and the tests run with an
in-memory fake. The real Backend is built from backend/aws/ (AWS owner's folder).

Functions backend/aws/ must provide (names are what real_backend() imports):

    backend/aws/s3.py
        presigned_put(key: str, content_type: str) -> str       # URL the browser PUTs to
        presigned_get(key: str) -> str                           # URL the <video> tag plays
        read_json(key: str) -> dict                              # e.g. the Transcribe output
    backend/aws/transcribe.py
        start_job(job_name: str, media_key: str) -> None         # hi-IN, output to S3
        job_status(job_name: str) -> tuple[str, str | None]      # ("IN_PROGRESS"|"COMPLETED"|"FAILED", transcript S3 key)
    backend/aws/dynamo.py
        put_recipe(recipe: Recipe) -> None                       # use backend.app.ddb.recipe_to_item
        get_recipe(recipe_id: str) -> Recipe | None              # use backend.app.ddb.item_to_recipe

Status flow (contracts/api.md): uploaded -> transcribing -> analysing -> ready (or failed).
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from backend.agent import dadi_answer as da
from backend.agent import find_moment as fm
from backend.agent import translate as tr
from backend.agent.steps import build_recipe
from backend.agent.transcript import Chunk, chunk_words, parse_words
from backend.app.models import (
    AskResponse,
    AudioUrlResponse,
    RecipeSummary,
    CreateRecipeResponse,
    ProcessResponse,
    Recipe,
    Status,
)

log = logging.getLogger(__name__)

POLL_SECONDS = 5.0
TRANSCRIBE_TIMEOUT = 15 * 60  # a 5-minute video usually transcribes in 1-3 minutes

# Overridable in tests (None = real Bedrock through Strands)
DRAFTER = None
ASKER: Optional[fm.Asker] = fm.bedrock_asker
EXTRACTOR: Optional[da.Extractor] = da.bedrock_extractor
TRANSLATOR: Optional[tr.Translator] = None  # None = Bedrock
# Where the long Transcribe+agent run happens. None = FastAPI background task (local uvicorn).
# On Lambda (infra/lambda_handler.py) this is an async self-invoke, because a background task would
# keep the /process HTTP response open until the whole pipeline finished.
ASYNC_RUNNER: Optional[Callable[[str, str], None]] = None
MAX_QUESTION_WORDS = 14  # longer "questions" are background talk, kept out of Ask Dadi
MAX_ASK_DADI = 8  # model gives <= 3; questions the video couldn't answer are added on top


class NotFound(Exception):
    pass


class NotReady(Exception):
    pass


@dataclass
class Backend:
    presigned_put: Callable[[str, str], str]
    presigned_get: Callable[[str], str]
    read_json: Callable[[str], dict]
    start_job: Callable[[str, str], None]
    job_status: Callable[[str], tuple[str, Optional[str]]]
    put_recipe: Callable[[Recipe], None]
    get_recipe: Callable[[str], Optional[Recipe]]
    # voice question audio (S3 key) -> text; None = voice not available (tests, missing client)
    transcribe_question: Optional[Callable[[str], str]] = None
    list_recipes: Optional[Callable[[], list[Recipe]]] = None


def real_backend() -> Backend:
    """Wire the functions from backend/aws/. Raises ImportError until they exist."""
    from backend.aws import dynamo, s3, transcribe

    return Backend(
        presigned_put=s3.presigned_put,
        presigned_get=s3.presigned_get,
        read_json=s3.read_json,
        start_job=transcribe.start_job,
        job_status=transcribe.job_status,
        put_recipe=dynamo.put_recipe,
        get_recipe=dynamo.get_recipe,
        transcribe_question=transcribe.transcribe_question,
        list_recipes=dynamo.list_recipes,
    )


def _load(b: Backend, recipe_id: str) -> Recipe:
    recipe = b.get_recipe(recipe_id)
    if recipe is None:
        raise NotFound(recipe_id)
    return recipe


def _set_status(b: Backend, recipe: Recipe, status: Status) -> Recipe:
    recipe.status = status
    b.put_recipe(recipe)
    return recipe


# ---------- endpoints ----------

def create_recipe(b: Backend, title: str, cook_note: Optional[str]) -> CreateRecipeResponse:
    recipe_id = f"r_{uuid.uuid4().hex[:8]}"
    video_key = f"videos/{recipe_id}.mp4"
    b.put_recipe(Recipe(recipe_id=recipe_id, title=title, status=Status.uploaded,
                        video_key=video_key, cook_note=cook_note, created_at=round(time.time(), 1)))
    # the browser must send the same Content-Type header, because it is part of the signature
    return CreateRecipeResponse(recipe_id=recipe_id, upload_url=b.presigned_put(video_key, "video/mp4"))


def job_name(recipe_id: str) -> str:
    # Transcribe job names must be unique per account, so re-processing gets a new suffix
    return f"dadipedia-{recipe_id}-{int(time.time())}"


def start_processing(b: Backend, recipe_id: str) -> tuple[ProcessResponse, Optional[str]]:
    """Start Transcribe. Returns (response, job name to poll, or None if already running/done)."""
    recipe = _load(b, recipe_id)
    if recipe.status in (Status.transcribing, Status.analysing, Status.ready):
        return ProcessResponse(recipe_id=recipe_id, status=recipe.status), None  # idempotent
    name = job_name(recipe_id)
    b.start_job(name, recipe.video_key or f"videos/{recipe_id}.mp4")
    _set_status(b, recipe, Status.transcribing)
    return ProcessResponse(recipe_id=recipe_id, status=Status.transcribing), name


def run_pipeline(b: Backend, recipe_id: str, name: str, sleep: Callable[[float], None] = time.sleep) -> Recipe:
    """Background task: wait for Transcribe, run the agent, save. Never raises: failures become status=failed."""
    try:
        recipe = _load(b, recipe_id)
        waited = 0.0
        while True:
            state, transcript_key = b.job_status(name)
            if state == "COMPLETED":
                break
            if state == "FAILED":
                raise RuntimeError(f"Transcribe job {name} failed")
            if waited >= TRANSCRIBE_TIMEOUT:
                raise TimeoutError(f"Transcribe job {name} still running after {TRANSCRIBE_TIMEOUT} s")
            sleep(POLL_SECONDS)
            waited += POLL_SECONDS

        recipe.transcript_key = transcript_key
        _set_status(b, recipe, Status.analysing)

        built = build_recipe(
            b.read_json(transcript_key),
            recipe_id=recipe_id,
            title=recipe.title,
            cook_note=recipe.cook_note,
            drafter=DRAFTER,
        )
        recipe.steps, recipe.flags, recipe.ask_dadi = built.steps, built.flags, built.ask_dadi
        return _set_status(b, recipe, Status.ready)
    except Exception:
        log.exception("pipeline failed for %s", recipe_id)
        try:
            recipe = _load(b, recipe_id)
            return _set_status(b, recipe, Status.failed)
        except Exception:
            log.exception("could not mark %s as failed", recipe_id)
            raise


def get_recipe(b: Backend, recipe_id: str) -> Recipe:
    recipe = _load(b, recipe_id)
    if recipe.video_key:
        recipe.video_url = b.presigned_get(recipe.video_key)  # per request, never stored
    return recipe


LIBRARY_STATUSES = (Status.ready, Status.transcribing, Status.analysing)  # hide abandoned/failed uploads


def summary(r: Recipe, video_url: Optional[str] = None) -> RecipeSummary:
    timers = [s.timer.high for s in r.steps if s.timer]
    cover = r.steps[min(2, len(r.steps) - 1)] if r.steps else None  # a cooking step looks better than step 1
    return RecipeSummary(
        recipe_id=r.recipe_id, title=r.title, status=r.status, step_count=len(r.steps),
        cook_minutes=sum(timers) if timers else None, open_questions=len(r.ask_dadi),
        cover_time=round(min(cover.start + 5, cover.end), 1) if cover else 0,
        video_url=video_url, created_at=r.created_at,
    )


def list_recipes(b: Backend) -> list[RecipeSummary]:
    """Library: newest first (recipes from before created_at existed go last)."""
    if b.list_recipes is None:
        return []
    recipes = [r for r in b.list_recipes() if r.status in LIBRARY_STATUSES]
    recipes.sort(key=lambda r: r.created_at or 0, reverse=True)
    return [summary(r, b.presigned_get(r.video_key) if r.video_key else None) for r in recipes]


_CHUNK_CACHE: dict[str, list[Chunk]] = {}


def _chunks(b: Backend, recipe: Recipe) -> Optional[list[Chunk]]:
    """Transcript chunks so the asker can point at the exact moment (short clip). Cached per transcript:
    a transcript never changes, and re-reading S3 on every question would add ~100 ms."""
    key = recipe.transcript_key
    if not key:
        return None
    if key not in _CHUNK_CACHE:
        try:
            _CHUNK_CACHE[key] = chunk_words(parse_words(b.read_json(key)))
        except Exception:  # clips fall back to the step start; never fail a question over this
            log.exception("could not load transcript %s", key)
            return None
    return _CHUNK_CACHE[key]


def _ready(b: Backend, recipe_id: str) -> Recipe:
    recipe = _load(b, recipe_id)
    if recipe.status != Status.ready or not recipe.steps:
        raise NotReady(f"recipe is {recipe.status.value}")
    return recipe


def ask(b: Backend, recipe_id: str, question: str) -> AskResponse:
    recipe = _ready(b, recipe_id)
    resp = fm.find_moment(recipe, question, asker=ASKER, chunks=_chunks(b, recipe))
    if not resp.grounded:
        if not _add_ask_dadi(b, recipe, question):
            resp.answer = "Ye video mein nahi hai. Dadi se seedha poochho."
    return resp


def _add_ask_dadi(b: Backend, recipe: Recipe, question: str) -> bool:
    """The video didn't answer it, so Dadi should: the question joins the Ask-Dadi list."""
    q = question.strip()
    if q.lower() in {x.lower() for x in recipe.ask_dadi}:
        return True
    if not q or len(recipe.ask_dadi) >= MAX_ASK_DADI:
        return False
    if len(q.split()) > MAX_QUESTION_WORDS:
        return False  # a kitchen question is short; a long one is room chatter the mic picked up
    recipe.ask_dadi.append(q)
    try:
        b.put_recipe(recipe)
        return True
    except Exception:  # the answer matters more than the list; never fail the question over it
        log.exception("could not save ask_dadi for %s", recipe.recipe_id)
        return False


def dadi_answer(b: Backend, recipe_id: str, question: str, text: Optional[str] = None,
                audio_key: Optional[str] = None) -> Recipe:
    """Dadi answers an Ask-Dadi question (typed or recorded): flags become 'said', list shrinks."""
    recipe = _ready(b, recipe_id)
    if not text and audio_key:
        if b.transcribe_question is None:
            raise VoiceUnavailable("no transcriber configured")
        text = b.transcribe_question(audio_key)
    if not text or not text.strip():
        raise ValueError("could not hear an answer in the recording")
    da.apply_dadi_answer(recipe, question, text, extractor=EXTRACTOR)
    b.put_recipe(recipe)
    _TRANSLATIONS.pop(recipe_id, None)  # cached translations are stale now
    return get_recipe(b, recipe_id)


_TRANSLATIONS: dict[str, dict[str, Recipe]] = {}


def translate(b: Backend, recipe_id: str, lang: str) -> Recipe:
    recipe = _ready(b, recipe_id)
    cache = _TRANSLATIONS.setdefault(recipe_id, {})
    if lang not in cache:
        cache[lang] = tr.translate_recipe(recipe, lang, TRANSLATOR)
    out = cache[lang].model_copy(deep=True)
    if out.video_key:
        out.video_url = b.presigned_get(out.video_key)
    return out


class VoiceUnavailable(Exception):
    pass


def ask_audio(b: Backend, recipe_id: str, audio_key: str) -> AskResponse:
    """Voice question: Transcribe the recorded clip (batch, ~10-30 s), then the same path as typed."""
    if b.transcribe_question is None:
        raise VoiceUnavailable("no transcriber configured")
    _ready(b, recipe_id)  # check before paying for a Transcribe job
    question = b.transcribe_question(audio_key)
    if not question:
        raise ValueError("could not hear a question in the recording")
    return ask(b, recipe_id, question)


def audio_url(b: Backend) -> AudioUrlResponse:
    key = f"questions/{uuid.uuid4().hex[:8]}.webm"
    return AudioUrlResponse(audio_key=key, upload_url=b.presigned_put(key, "audio/webm"))
