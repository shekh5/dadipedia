"""Amazon Transcribe: custom vocabulary, batch jobs, and voice questions.

Setup and testing from the repo root:
    python -m backend.aws.transcribe vocab                  # create/update the custom vocabulary
    python -m backend.aws.transcribe vocab-status           # PENDING -> READY takes a few minutes
    python -m backend.aws.transcribe run videos/x.mp4 A     # run config A (or B), wait, print the text
"""

from __future__ import annotations

import sys
import time
import uuid

import boto3

from backend.aws import s3
from backend.aws.config import REGION, TRANSCRIBE_CONFIG, VOCAB_NAME

_tx = boto3.client("transcribe", region_name=REGION)

# Devanagari, because hi-IN output is written in Devanagari script.
# No nukta (़): Transcribe's hi-IN vocabulary charset rejects it, so कढ़ाई is written कढाई.
VOCAB_PHRASES = [
    "गाजर", "खोया", "मावा", "भूनो", "कटोरी", "इलायची",
    "घी", "कढाई", "मुट्ठी", "चुटकी", "चीनी", "दूध",
]

TRANSCRIPT_PREFIX = "transcripts/"
_FORMATS = {"mp4", "m4a", "mp3", "wav", "webm", "ogg", "flac", "amr"}


# ---------- custom vocabulary ----------

def create_vocabulary() -> str:
    """Create the vocabulary, or update it if it exists. Becomes READY after a few minutes."""
    try:
        _tx.create_vocabulary(VocabularyName=VOCAB_NAME, LanguageCode="hi-IN", Phrases=VOCAB_PHRASES)
    except _tx.exceptions.ConflictException:
        _tx.update_vocabulary(VocabularyName=VOCAB_NAME, LanguageCode="hi-IN", Phrases=VOCAB_PHRASES)
    return vocabulary_status()


def vocabulary_status() -> str:
    """PENDING, READY, FAILED, or MISSING."""
    try:
        return _tx.get_vocabulary(VocabularyName=VOCAB_NAME)["VocabularyState"]
    except (_tx.exceptions.NotFoundException, _tx.exceptions.BadRequestException):
        return "MISSING"


# ---------- batch jobs (interface used by backend/app/pipeline.py) ----------

def start_job(job_name: str, media_key: str, config: str | None = None) -> None:
    """Start a batch job on an S3 object; output JSON goes to transcripts/<job_name>.json.
    config A: hi-IN + custom vocabulary. B: identify hi-IN / en-IN per segment (keeps English words English)."""
    config = (config or TRANSCRIBE_CONFIG).upper()
    params = {
        "TranscriptionJobName": job_name,
        "Media": {"MediaFileUri": s3.s3_uri(media_key)},
        "OutputBucketName": s3.BUCKET,
        "OutputKey": f"{TRANSCRIPT_PREFIX}{job_name}.json",
    }
    ext = media_key.rsplit(".", 1)[-1].lower()
    if ext in _FORMATS:
        params["MediaFormat"] = ext
    vocab_ready = vocabulary_status() == "READY"

    if config == "B":
        params["IdentifyMultipleLanguages"] = True
        params["LanguageOptions"] = ["hi-IN", "en-IN"]
        if vocab_ready:
            params["LanguageIdSettings"] = {"hi-IN": {"VocabularyName": VOCAB_NAME}}
    else:
        params["LanguageCode"] = "hi-IN"
        if vocab_ready:
            params["Settings"] = {"VocabularyName": VOCAB_NAME}

    _tx.start_transcription_job(**params)


def job_status(job_name: str) -> tuple[str, str | None]:
    """("QUEUED" | "IN_PROGRESS" | "COMPLETED" | "FAILED", S3 key of the transcript JSON when COMPLETED)."""
    job = _tx.get_transcription_job(TranscriptionJobName=job_name)["TranscriptionJob"]
    state = job["TranscriptionJobStatus"]
    return state, (f"{TRANSCRIPT_PREFIX}{job_name}.json" if state == "COMPLETED" else None)


def failure_reason(job_name: str) -> str | None:
    return _tx.get_transcription_job(TranscriptionJobName=job_name)["TranscriptionJob"].get("FailureReason")


def wait_for_job(job_name: str, timeout: float = 600, every: float = 3) -> str:
    """Block until done; returns the transcript key. For scripts and voice questions."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        state, key = job_status(job_name)
        if state == "COMPLETED":
            return key
        if state == "FAILED":
            raise RuntimeError(f"Transcribe job {job_name} failed: {failure_reason(job_name)}")
        time.sleep(every)
    raise TimeoutError(f"Transcribe job {job_name} still running after {timeout}s")


# ---------- output ----------

def words_from_raw(raw: dict) -> list[dict]:
    """Transcribe JSON -> [{"word", "start", "end"}], punctuation dropped."""
    return [
        {"word": it["alternatives"][0]["content"], "start": float(it["start_time"]), "end": float(it["end_time"])}
        for it in raw["results"]["items"]
        if it.get("type") == "pronunciation"
    ]


def transcript_text(raw: dict) -> str:
    return raw["results"]["transcripts"][0]["transcript"]


def transcribe_question(audio_key: str, timeout: float = 90) -> str:
    """Voice question (browser MediaRecorder webm in S3) -> text. Batch job, ~10-30 s.
    Uses config B so English words like 'ready' stay in Latin script."""
    name = f"dadipedia-q-{uuid.uuid4().hex[:10]}"
    start_job(name, audio_key, config="B")
    return transcript_text(s3.read_json(wait_for_job(name, timeout=timeout, every=1.5))).strip()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "vocab":
        print("Vocabulary state:", create_vocabulary())
    elif cmd == "vocab-status":
        print("Vocabulary state:", vocabulary_status())
    elif cmd == "run" and len(sys.argv) >= 3:
        key, cfg = sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "A").upper()
        stem = key.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        name = f"dadipedia-test-{stem}-{cfg}-{int(time.time())}"
        start_job(name, key, cfg)
        print(f"Started {name}, waiting ...")
        out = wait_for_job(name)
        print(f"Transcript: s3://{s3.BUCKET}/{out}")
        print(transcript_text(s3.read_json(out))[:400])
    else:
        print(__doc__)
