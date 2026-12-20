"""Opt-in Bedrock QA on preprocessed text. No upload, Transcribe or DynamoDB access."""
import hashlib
import json
import math
import subprocess
from pathlib import Path

from backend.agent.find_moment import AskDraft

MODEL = "apac.amazon.nova-pro-v1:0"
REGION = "ap-south-1"
MAX_SECONDS = 180
MAX_OUTPUT = 384
# The recorded 20 December pilot predates develop's when/amount prompt addition.
# Only replay may look for the exact earlier prompt hash.
WHEN_AMOUNT_PROMPT = (
    'Answer the way Dadi would explain: KAB (when, in cooking terms, e.g. "gajar naram hone ke baad") and, if a flag\n'
    'gives it, KITNA (how much, e.g. "2 cup, Dadi ne bataya"). Do not write step numbers in the answer.\n'
)


def checked_duration(path: Path, annotated: float):
    # Only local, pre-authorised files. Probe metadata without network protocols.
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_entries",
         "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path.resolve())],
        capture_output=True, text=True, timeout=15,
    )
    if result.returncode:
        raise ValueError("cannot verify local media duration")
    seconds = float(result.stdout.strip())
    if not math.isfinite(seconds) or not 0 < seconds <= MAX_SECONDS or abs(seconds - annotated) > .5:
        raise ValueError("duration mismatch or video outside the 180 s limit")


class Captures:
    """One cache entry per exact prompt. Cache misses in replay stop the evaluation."""

    def __init__(self, folder, budget=0):
        if not 0 <= budget <= 10:
            raise ValueError("request limit exceeded")
        self.folder = folder
        self.mode = "live" if budget else "replay"
        self.usage = dict(profile="dadipedia", region=REGION, model=MODEL, temperature=0,
                          request_limit=budget, aws_requests=0, cache_hits=0, max_output_tokens=MAX_OUTPUT,
                          retries=0, transcribed_seconds=0, uploads=0)
        self.error = None
        self.model = None
        self.sent = False

    def prepare(self, data, path, hashes, transcript_end):
        self.inputs = hashes
        if self.mode == "live":
            if transcript_end > MAX_SECONDS or (data.duration and data.duration > MAX_SECONDS):
                raise ValueError("input exceeds 180 s limit")
            if data.video:
                checked_duration(path.parent / data.video, data.duration)

    def before_send(self, request, **kwargs):
        # Bound physical sends, including SDK retries or extra agent turns.
        if self.sent or self.usage["aws_requests"] >= self.usage["request_limit"]:
            raise RuntimeError("Bedrock send limit reached")
        if len(request.body) > 64000:
            raise ValueError("Bedrock request exceeds 64 KB")
        self.sent = True
        self.usage["aws_requests"] += 1

    def invoke(self, system, user):
        import boto3
        from botocore.config import Config
        from strands import Agent
        from strands.models import BedrockModel

        if self.model is None:
            session = boto3.Session(profile_name="dadipedia", region_name=REGION)
            self.model = BedrockModel(
                boto_session=session, model_id=MODEL, temperature=0.0, max_tokens=MAX_OUTPUT,
                boto_client_config=Config(retries={"total_max_attempts": 1},
                                          connect_timeout=5, read_timeout=40),
            )
            self.model.client.meta.events.register("before-send.*.*", self.before_send)
        self.sent = False
        agent = Agent(model=self.model, system_prompt=system, callback_handler=None, retry_strategy=None)
        result = agent(user, structured_output_model=AskDraft)
        for field in ("inputTokens", "outputTokens"):
            count = result.metrics.accumulated_usage.get(field)
            if count is not None:
                self.usage[field] = self.usage.get(field, 0) + count
        if not self.sent:
            raise RuntimeError("unmetered response")
        return AskDraft.model_validate(result.structured_output)

    def __call__(self, system, user):
        # answer_question catches provider exceptions. Retain failures so the runner can fail closed.
        def cache_key(prompt):
            return hashlib.sha256(json.dumps([1, MODEL, REGION, MAX_OUTPUT, self.inputs, prompt, user],
                                             sort_keys=True).encode()).hexdigest()

        key = cache_key(system)
        file = self.folder / (key + ".json")
        try:
            if not file.exists() and self.mode == "replay" and WHEN_AMOUNT_PROMPT in system:
                earlier_key = cache_key(system.replace(WHEN_AMOUNT_PROMPT, "", 1))
                earlier = self.folder / (earlier_key + ".json")
                if earlier.exists():
                    key, file = earlier_key, earlier
                    self.usage["legacy_prompt_hits"] = self.usage.get("legacy_prompt_hits", 0) + 1
            if file.exists():
                record = json.loads(file.read_bytes())
                if record["key"] != key or record["model"] != MODEL:
                    raise ValueError("capture metadata mismatch")
                draft = AskDraft.model_validate(record["draft"])
                self.usage["cache_hits"] += 1
                return draft
            if self.mode == "replay":
                raise ValueError("no matching saved model output")
            if self.usage["aws_requests"] >= self.usage["request_limit"]:
                raise ValueError("request limit reached, use a smaller --limit or resume from cache")
            self.folder.mkdir(parents=True, exist_ok=True)
            draft = self.invoke(system, user)
            with file.open("x", encoding="utf-8") as stream:
                json.dump(dict(key=key, model=MODEL, draft=draft.model_dump()), stream, ensure_ascii=False)
            return draft
        except Exception as exc:
            self.error = str(exc) if type(exc) is ValueError else f"capture failed ({type(exc).__name__})"
            return None

    def check(self):
        if self.error:
            raise RuntimeError(self.error)
