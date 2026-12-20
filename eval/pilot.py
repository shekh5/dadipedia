"""One authorised subtitle-based pilot through the existing FastAPI/AWS pipeline.

The production app is unchanged. This launcher isolates the credential profile,
caps the actual transcription and model sends, and saves genuine captures locally.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import os
import re
import socket
import struct
import subprocess
import threading
import time
from pathlib import Path

from eval.dataset import Dataset, digest, load
from eval.metrics import aggregate, score, segmentation
from eval.run_eval import revision, write

PROFILE = "dadipedia"
MAX_SECONDS = 180
MAX_BYTES = 300 * 1024 * 1024
SOURCE = Path("eval/tuna-salad.json")
TITLE = "Tuna Salad Dip — Live Evaluation"
CREDIT = ("Get Fit Meal Prep - Tuna Salad Dip Recipe, U.S. Air Force video by "
          "Airman 1st Class Reese Page; public domain (DVIDS 1014252); Wikimedia Commons. "
          "https://www.dvidshub.net/video/1014252. Format conversion to H.264/AAC only.")
REGION = "ap-south-1"
MODEL = "apac.amazon.nova-pro-v1:0"


def save(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def inspect_media(path, duration):
    """Verify actual local MP4 metadata, duration and non-silent audio before any upload."""
    import imageio_ffmpeg

    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("missing media or size exceeds 300 MB")
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    result = subprocess.run([exe, "-hide_banner", "-nostdin", "-i", str(path),
                             "-map", "0:a:0", "-ar", "16000", "-ac", "1", "-f", "f32le", "-"],
                            capture_output=True, timeout=90)
    result.check_returncode()
    info = result.stderr.decode(errors="replace")
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    if not match or "Video: h264" not in info or "Audio: aac" not in info:
        raise ValueError("expected H.264/AAC video metadata")
    h, m, s = map(float, match.groups())
    seconds = h * 3600 + m * 60 + s
    n = len(result.stdout) // 4
    rms = math.sqrt(sum(x*x for (x,) in struct.iter_unpack("<f", result.stdout)) / n) if n else 0
    if not 0 < seconds <= MAX_SECONDS or abs(seconds - duration) > .5:
        raise ValueError("media duration outside approved bound or annotation mismatch")
    if rms < 0.0001:
        raise ValueError("audio is silent or unusable")
    return dict(duration=seconds, size=path.stat().st_size, sha256=digest(path), audio_rms=rms)


def configure():
    import boto3
    from dotenv import dotenv_values

    values = dotenv_values(".env")
    if values.get("AWS_REGION") != REGION or values.get("BEDROCK_MODEL_ID") != MODEL:
        raise ValueError("unexpected configured region or model; stop for review")
    if not values.get("S3_BUCKET") or not values.get("DDB_TABLE"):
        raise ValueError("existing storage configuration missing")
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
                "AWS_SECURITY_TOKEN", "AWS_DEFAULT_PROFILE"):
        os.environ.pop(key, None)
    for key in ("S3_BUCKET", "DDB_TABLE", "TRANSCRIBE_VOCAB", "FRONTEND_ORIGIN"):
        if values.get(key):
            os.environ[key] = values[key]
    os.environ.update(AWS_PROFILE=PROFILE, AWS_REGION=REGION, AWS_DEFAULT_REGION=REGION,
                      BEDROCK_MODEL_ID=MODEL, TRANSCRIBE_CONFIG="B", MOCK_MODE="false",
                      AWS_MAX_ATTEMPTS="1", AWS_EC2_METADATA_DISABLED="true",
                      PYTHON_DOTENV_DISABLED="1")
    boto3.setup_default_session(profile_name=PROFILE, region_name=REGION)
    return boto3.DEFAULT_SESSION


class DraftMeter:
    """Existing Strands recipe schema/prompt, with at most two physical sends total."""

    def __init__(self, session, folder, state):
        self.session = session
        self.folder = folder
        self.state = state
        self.client = None
        self.failed = False
        self.sent_this_call = False

    def before_send(self, request, **kwargs):
        if self.sent_this_call or self.state["extraction_requests"] >= 2:
            raise RuntimeError("extraction send limit reached")
        if len(request.body) > 64000:
            raise RuntimeError("extraction payload exceeds 64 KB")
        self.sent_this_call = True
        self.state["extraction_requests"] += 1
        save(self.folder / "state.json", self.state)

    def __call__(self, system, user):
        from backend.agent.steps import RecipeDraft
        from botocore.config import Config
        from strands import Agent
        from strands.models import BedrockModel

        if self.failed:
            raise RuntimeError("previous provider failure; no repeated paid attempt")
        try:
            if self.client is None:
                self.client = BedrockModel(
                    boto_session=self.session, model_id=MODEL, temperature=.2, max_tokens=1800,
                    boto_client_config=Config(retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=60),
                )
                self.client.client.meta.events.register("before-send.*.*", self.before_send)
            self.sent_this_call = False
            agent = Agent(model=self.client, system_prompt=system, callback_handler=None, retry_strategy=None)
            result = agent(user, structured_output_model=RecipeDraft)
            for field in ("inputTokens", "outputTokens"):
                self.state[field] = self.state.get(field, 0) + result.metrics.accumulated_usage.get(field, 0)
            draft = RecipeDraft.model_validate(result.structured_output)
            save(self.folder / f"draft-{self.state['extraction_requests']}.json", draft.model_dump())
            save(self.folder / "state.json", self.state)
            return draft
        except Exception as exc:
            self.failed = True
            self.state["extraction_error"] = type(exc).__name__
            save(self.folder / "state.json", self.state)
            raise


def start_http(app, port):
    import uvicorn

    sock = socket.socket()
    sock.bind(("127.0.0.1", port))
    address = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(.05)
    if not server.started:
        server.should_exit = True
        raise RuntimeError("local real API did not start")
    return server, thread, f"http://127.0.0.1:{address}"


def process_recipe(dataset, path, session, folder, state, port, resume_upload=False):
    import httpx
    import ssl
    import truststore
    from botocore.exceptions import ClientError
    from backend.app import main, pipeline
    from backend.aws import s3, transcribe, dynamo

    if main.MOCK_MODE:
        raise RuntimeError("Expected real backend")
    # A previous run that submitted processing must never submit a second paid job.
    checkpoint = folder / "state.json"
    recipe_id = state.get("recipe_id")
    existing_upload = None
    if recipe_id:
        previous = dynamo.get_recipe(recipe_id)
        if previous is None:
            raise RuntimeError("checkpoint recipe is missing")
        if previous.status.value == "ready":
            return previous
        if (not resume_upload or previous.status.value != "uploaded" or state["transcribe_attempts"]
                or state["upload_attempts"] > 1 or previous.title != TITLE
                or state["media"]["sha256"] not in (previous.cook_note or "")):
            raise RuntimeError("previous pilot exists but is not ready; do not reprocess automatically")
        try:
            uploaded_object = s3._s3.head_object(Bucket=s3.BUCKET, Key=previous.video_key)
            md5 = hashlib.md5((path.parent / dataset.video).read_bytes()).hexdigest()
            if uploaded_object["ETag"].strip('"') != md5:
                raise RuntimeError("existing object does not match approved MP4")
            state["uploaded"] = True
        except ClientError as exc:
            if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise
        existing_upload = previous
    # Reuse an exact prior pilot identified by title, source hash, and single-PUT MD5.
    marker = state["media"]["sha256"]
    for prior in ([] if existing_upload else dynamo.list_recipes()):
        if prior.title != TITLE or marker not in (prior.cook_note or ""):
            continue
        if prior.status.value != "ready":
            raise RuntimeError("matching previous recipe is not ready; review before proceeding")
        head = s3._s3.head_object(Bucket=s3.BUCKET, Key=prior.video_key)
        md5 = hashlib.md5((path.parent / dataset.video).read_bytes()).hexdigest()
        if head["ETag"].strip('"') != md5:
            raise RuntimeError("matching recipe media could not be verified")
        state.update(recipe_id=prior.recipe_id, reused=True)
        save(checkpoint, state)
        return prior
    original_start = transcribe.start_job

    def one_job(name, key):
        if state["transcribe_attempts"]:
            raise RuntimeError("transcription job limit reached")
        state.update(transcribe_attempts=1, job_name=name)
        save(checkpoint, state)
        original_start(name, key, config="B")
        state["transcribe_started"] = True
        save(checkpoint, state)

    transcribe.start_job = one_job
    pipeline.DRAFTER = DraftMeter(session, folder, state)
    # The pilot must not invoke any model from a UI request before the explicit QA pass.
    pipeline.ASKER = None
    server, thread, origin = start_http(main.app, port)
    try:
        with httpx.Client(base_url=origin, timeout=30,
                          limits=httpx.Limits(max_keepalive_connections=0)) as client:
            assert client.get("/health").json()["mock_mode"] is False
            if existing_upload:
                upload_url = s3.presigned_put(existing_upload.video_key, "video/mp4")
            else:
                note = CREDIT + " Source MP4 SHA-256: " + marker
                result = client.post("/recipes", json={"title": TITLE, "cook_note": note})
                result.raise_for_status()
                created = result.json()
                recipe_id = created["recipe_id"]
                upload_url = created["upload_url"]
                state["recipe_id"] = recipe_id
                save(checkpoint, state)
            if not state.get("uploaded"):
                state["upload_attempts"] += 1
                save(checkpoint, state)
                # Use the system trust store on Windows (e.g. managed TLS roots).
                tls = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                try:
                    with (path.parent / dataset.video).open("rb") as stream:
                        response = httpx.put(upload_url, content=stream,
                                             headers={"Content-Type": "video/mp4",
                                                      "Content-Length": str(state["media"]["size"])},
                                             verify=tls, timeout=90)
                except httpx.ConnectError as exc:
                    detail = str(exc).lower()
                    state["upload_connect_error"] = (
                        "TLS certificate verification" if "certificate" in detail else
                        "DNS resolution" if "name" in detail or "getaddrinfo" in detail else "connection error")
                    save(checkpoint, state)
                    raise RuntimeError("presigned PUT " + state["upload_connect_error"]) from None
                if not 200 <= response.status_code < 300:
                    raise RuntimeError(f"presigned video PUT failed (HTTP {response.status_code})")
                state["uploaded"] = True
                save(checkpoint, state)
            print("Real S3 upload succeeded; recipe", recipe_id, flush=True)
            started = time.monotonic()
            result = client.post(f"/recipes/{recipe_id}/process")
            result.raise_for_status()
            deadline = started + 600
            last = None
            poll_failures = 0
            while time.monotonic() < deadline:
                try:
                    result = client.get(f"/recipes/{recipe_id}")
                    poll_failures = 0
                except httpx.TransportError:
                    poll_failures += 1
                    if poll_failures >= 3:
                        raise
                    time.sleep(3)
                    continue
                result.raise_for_status()
                body = result.json()
                status = body["status"]
                if status != last:
                    print("Processing", status, flush=True)
                    last = status
                if status in ("ready", "failed"):
                    state.update(processing_seconds=round(time.monotonic() - started, 3), status=status)
                    save(checkpoint, state)
                    if status != "ready":
                        raise RuntimeError("real pipeline failed; no repeat job")
                    stored = dynamo.get_recipe(recipe_id)
                    if stored is None or stored.status.value != "ready":
                        raise RuntimeError("DynamoDB persistence failed")
                    return stored
                time.sleep(5)
            raise TimeoutError("processing still incomplete, no repeat job")
    finally:
        server.should_exit = True
        thread.join(timeout=30)
        transcribe.start_job = original_start


def evaluate_captured(path, folder, state):
    from backend.agent.find_moment import answer_question
    from eval.live import Captures

    data, recipe, chunks, hashes = load(path)
    # The MP4 was validated by inspect_media, including an actual audio decode.
    if max(c.end for c in chunks) > MAX_SECONDS:
        raise ValueError("transcript exceeds approved duration")
    captures = Captures(folder / "captures", budget=10)
    captures.inputs = hashes
    rows = []
    responses = {}
    for case in data.cases:
        before = captures.usage.copy()
        start = time.perf_counter()
        response, method = answer_question(recipe, case.question, asker=captures, chunks=chunks)
        elapsed = (time.perf_counter() - start)*1000
        row = score(case, response, method, elapsed, data.duration)
        row["model_requests"] = captures.usage["aws_requests"] - before["aws_requests"]
        row["input_tokens"] = (captures.usage.get("inputTokens", 0)-before.get("inputTokens", 0)
                               if row["model_requests"] and "inputTokens" in captures.usage else None)
        row["output_tokens"] = (captures.usage.get("outputTokens", 0)-before.get("outputTokens", 0)
                                if row["model_requests"] and "outputTokens" in captures.usage else None)
        row["provider_error"] = captures.error
        if captures.error:
            row["failures"].append("provider_error")
        rows.append(row)
        responses[case.question] = response.model_dump()
        # Persist after every case. An interrupted pilot is never repeated automatically.
        state["qa_usage"] = captures.usage
        save(folder / "state.json", state)
        save(folder / "responses.json", responses)
        metrics = aggregate(rows)
        metrics.update(segmentation(recipe.steps, data.reference_steps, 3))
        metadata = dict(mode="live", head=revision(), source=data.source, provenance=data.provenance,
                        dataset_version=data.version, boundary_tolerance_s=3, cases=len(rows), sha256=hashes,
                        usage=captures.usage, processing=state)
        write({"metadata": metadata, "metrics": metrics, "predictions": rows}, folder / "live")
        print(f"{case.id}: {method}, {elapsed:.0f} ms, requests {row['model_requests']}", flush=True)
        if captures.error:
            raise RuntimeError("QA provider error; saved partial results and stopped further paid calls")
    return rows


def run(args):
    path = args.dataset.resolve()
    data = Dataset.model_validate_json(path.read_bytes())
    if not data.video or not data.duration or len(data.cases) != 10:
        raise ValueError("pilot requires a validated ten-case local-video dataset")
    folder = (path.parent / data.video).parent
    media = inspect_media(path.parent / data.video, data.duration)
    statefile = folder / "state.json"
    state = (json.loads(statefile.read_bytes()) if statefile.exists() else
             dict(media=media, region=REGION, model=MODEL, profile=PROFILE, transcription="B (hi-IN/en-IN)",
                  head=revision(), transcribe_attempts=0, upload_attempts=0, extraction_requests=0))
    if state["media"]["sha256"] != media["sha256"]:
        raise RuntimeError("media changed since pilot checkpoint")
    if (folder / "responses.json").exists():
        raise RuntimeError("saved live responses already exist; use replay instead")
    session = configure()
    identity = session.client("sts").get_caller_identity()
    from backend.aws import s3, dynamo, transcribe
    head = s3._s3.head_bucket(Bucket=s3.BUCKET, ExpectedBucketOwner=identity["Account"])
    if head["ResponseMetadata"]["HTTPHeaders"].get("x-amz-bucket-region") != REGION:
        raise RuntimeError("configured bucket region mismatch")
    # Do not change public access or any deployment configuration.
    if dynamo._table.table_status != "ACTIVE":
        raise RuntimeError("existing table not active")
    save(statefile, state)
    recipe = process_recipe(data, path, session, folder, state, args.port, args.resume_upload)
    if recipe.status.value != "ready":
        raise RuntimeError("recipe is not ready")
    state.update(recipe_id=recipe.recipe_id, status="ready")
    if state.get("job_name"):
        job = transcribe._tx.get_transcription_job(TranscriptionJobName=state["job_name"])["TranscriptionJob"]
        state["transcribe_status"] = job["TranscriptionJobStatus"]
        state["detected_languages"] = job.get("IdentifiedLanguageCodes", [])
        if job.get("CreationTime") and job.get("CompletionTime"):
            state["transcription_job_seconds"] = (
                job["CompletionTime"] - job["CreationTime"]).total_seconds()
    save(statefile, state)
    save(path.parent / data.recipe, recipe.model_dump(mode="json", exclude={"video_url"}))
    if not (path.parent / data.transcript).exists():
        save(path.parent / data.transcript, s3.read_json(recipe.transcript_key))
    evaluate_captured(path, folder, state)


def serve_replay(args):
    """Read real persisted recipes/video, replay only already captured QA responses."""
    import uvicorn
    from fastapi import HTTPException, Request
    from fastapi.responses import JSONResponse
    from backend.app.models import AskResponse

    data = Dataset.model_validate_json(args.dataset.read_bytes())
    folder = (args.dataset.parent / data.video).parent
    state = json.loads((folder / "state.json").read_bytes())
    qa_folder = folder / "post-merge" if args.post_merge else folder
    answers = json.loads((qa_folder / "responses.json").read_bytes())
    if args.post_merge and set(answers) != {case.question for case in data.cases}:
        raise ValueError("post-merge capture is incomplete")
    configure()
    from backend.app import main, pipeline
    from eval.live import Captures

    _, _, _, hashes = load(args.dataset)
    captures = Captures(qa_folder / "captures")
    captures.inputs = hashes
    pipeline.ASKER = captures
    original_ask = pipeline.ask

    def replay_ask(backend, recipe_id, question):
        answer = answers.get(question) if recipe_id == state["recipe_id"] else None
        if answer:
            actual = original_ask(backend, recipe_id, question)
            captures.check()
            if actual.model_dump() != AskResponse.model_validate(answer).model_dump():
                raise HTTPException(409, "Captured answer differs from current recipe replay")
            return actual
        raise HTTPException(409, "Only captured pilot questions are enabled")

    pipeline.ask = replay_ask

    @main.app.middleware("http")
    async def replay_only(request: Request, call_next):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            if request.url.path.endswith("/translate"):
                return JSONResponse({"detail": "Translation disabled in captured pilot replay"}, status_code=409)
            return await call_next(request)
        if request.method == "POST" and request.url.path == f"/recipes/{state['recipe_id']}/ask":
            # Keep the actual endpoint and its CORS middleware. Reject audio
            # requests before they can reach Transcribe.
            body = await request.json()
            if body.get("question") in answers and not body.get("audio_key"):
                return await call_next(request)
        return JSONResponse({"detail": "Only captured pilot questions are enabled"}, status_code=409)

    print(f"Real persisted recipe replay ({'post-merge' if args.post_merge else 'original'}): {state['recipe_id']}", flush=True)
    uvicorn.run(main.app, host="127.0.0.1", port=args.port or 8000, access_log=False, log_level="warning")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=SOURCE)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--post-merge", action="store_true", help="Replay the completed fresh post-merge QA capture")
    parser.add_argument("--resume-upload", action="store_true",
                        help="Allow one retry on the same unprocessed recipe after a failed upload")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--approved-one-pilot", action="store_true")
    action.add_argument("--serve-replay", action="store_true")
    args = parser.parse_args()
    if args.post_merge and not args.serve_replay:
        parser.error("--post-merge requires --serve-replay")
    # SDK exceptions may contain URL/account information. Log only error class to console.
    logging.getLogger("backend.app.pipeline").setLevel(logging.CRITICAL)
    logging.getLogger("backend.agent.find_moment").setLevel(logging.CRITICAL)
    try:
        if args.serve_replay:
            serve_replay(args)
        else:
            run(args)
        return 0
    except Exception as exc:
        print(f"Pilot stopped: {type(exc).__name__}", flush=True)
        if type(exc) in (RuntimeError, ValueError, TimeoutError):
            print(str(exc), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
