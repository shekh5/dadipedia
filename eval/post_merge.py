"""One bounded, fresh QA comparison against the retained Tuna Salad pilot."""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from eval.dataset import digest, load
from eval.live import Captures, MAX_OUTPUT, MAX_SECONDS, WHEN_AMOUNT_PROMPT
from eval.metrics import aggregate, score, segmentation
from eval.pilot import MODEL, REGION, SOURCE, configure, save
from eval.pilot_review import add_grades
from eval.run_eval import revision, write

INPUT_RATE = .00094  # USD per 1,000 tokens, Mumbai standard on-demand
OUTPUT_RATE = .00376
BUDGET = .10
READ_RESERVE = .005  # existing S3/DynamoDB reads, with no video download
PRICE_SOURCE = "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/ap-south-1/index.json"
PUBLIC_RESULTS = Path("eval/results/tuna-salad")


def ai_cost(input_tokens, output_tokens):
    return (input_tokens * INPUT_RATE + output_tokens * OUTPUT_RATE) / 1000


class BoundedCaptures(Captures):
    def __init__(self, folder):
        super().__init__(folder / "captures", budget=10)
        self.checkpoint = folder / "usage.json"

    def before_send(self, request, **kwargs):
        # Reserve one token per serialized request byte plus 1,024 tokens for
        # model framing, and the entire output cap. Previous calls use actual
        # reported token counts. The reserve is a conservative estimate.
        estimate = ai_cost(len(request.body) + 1024, MAX_OUTPUT)
        spent = ai_cost(self.usage.get("inputTokens", 0), self.usage.get("outputTokens", 0))
        if spent + estimate + READ_RESERVE > BUDGET:
            raise RuntimeError("estimated budget would be exceeded")
        super().before_send(request, **kwargs)
        save(self.checkpoint, self.usage)


def verify_inputs(path):
    from backend.agent import find_moment as fm

    data, original, chunks, hashes = load(path)
    prior = json.loads((PUBLIC_RESULTS / "live/report.json").read_bytes())
    if hashes != prior["metadata"]["sha256"] or len(data.cases) != 10:
        raise ValueError("pilot input hashes or case count changed")
    if not data.duration or data.duration > MAX_SECONDS or max(c.end for c in chunks) > MAX_SECONDS:
        raise ValueError("duration outside the approved bound")
    if WHEN_AMOUNT_PROMPT not in fm.ASK_SYSTEM_PROMPT:
        raise ValueError("merged QA prompt missing")
    if [(c.id, c.question) for c in data.cases] != [(r["id"], r["question"]) for r in prior["predictions"]]:
        raise ValueError("question set changed")
    return data, original, chunks, hashes


def verify_aws(path, data, original, chunks):
    session = configure()
    from backend.agent import find_moment as fm
    from backend.agent.transcript import chunk_words, parse_words
    from backend.app import pipeline
    from backend.aws import s3

    identity = session.client("sts").get_caller_identity()
    if session.region_name != REGION or not identity.get("Account"):
        raise ValueError("AWS identity/region verification failed")
    profile = session.client("bedrock").get_inference_profile(inferenceProfileIdentifier=MODEL)
    if profile.get("status") != "ACTIVE":
        raise ValueError("existing inference profile is inactive")
    backend = pipeline.real_backend()
    recipe = pipeline._ready(backend, original.recipe_id)
    if not recipe.video_key or not recipe.transcript_key:
        raise ValueError("persisted recipe has no video or transcript")
    head = s3._s3.head_object(Bucket=s3.BUCKET, Key=recipe.video_key, ExpectedBucketOwner=identity["Account"])
    if head["ContentLength"] != (path.parent / data.video).stat().st_size:
        raise ValueError("retained S3 video size differs from the pilot")
    transcript = backend.read_json(recipe.transcript_key)
    if transcript != json.loads((path.parent / data.transcript).read_bytes()):
        raise ValueError("retained transcript differs from the pilot")
    actual_chunks = chunk_words(parse_words(transcript))
    if recipe.steps != original.steps or recipe.flags != original.flags or actual_chunks != chunks:
        raise ValueError("retained QA inputs differ from the pilot")
    if fm.build_ask_prompt(recipe, data.cases[0].question, actual_chunks) != fm.build_ask_prompt(original, data.cases[0].question, chunks):
        raise ValueError("retained QA prompt inputs differ from the pilot")
    print("Verified: authenticated profile, active model, ready DynamoDB recipe, S3 video size and identical transcript/QA inputs.", flush=True)
    return recipe, actual_chunks


def publish(report):
    """Publish a completed capture with explicit rule-match and grading denominators."""
    rows = report["predictions"]
    usage = report["metadata"]["usage"]
    if len(rows) != 10 or usage["aws_requests"] != 10 or usage["cache_hits"] != 0 or any(
            row["model_requests"] != 1 or row["provider_error"] for row in rows):
        raise ValueError("publication requires ten fresh, metered model responses")
    directory = PUBLIC_RESULTS / "post-merge"
    write(report, directory)
    matches = sum(row["reference_grade"] == "correct" for row in rows)
    ungraded = sum(row["reference_grade"] == "ungraded" for row in rows)
    cost = report["metadata"]["estimated_ai_cost_usd"]["total"]
    with (directory / "report.md").open("a", encoding="utf-8") as stream:
        stream.write(f"\n## Reference-rule review and cost\n\n{matches}/10 cases matched the unchanged reference rules; "
                     f"{ungraded}/10 cases remain ungraded. See the earlier [live pilot](../live/report.md). "
                     "The comparison is on the same stored recipe and transcript. No extraction was repeated.\n\n"
                     "| Question | Reference grade | Answer |\n|---|---|---|\n")
        for row in rows:
            answer = row["answer"].replace("|", "\\|").replace("\n", " ")
            stream.write(f"| {row['id']} | {row['reference_grade']} | {answer} |\n")
        stream.write(f"\nTen fresh Bedrock sends, zero retries and zero cache hits. "
                     f"Estimated AI cost ${cost:.6f}; with the ${READ_RESERVE:.3f} read reserve, "
                     f"the estimate is ${cost + READ_RESERVE:.6f}. No new uploads or Transcribe jobs. "
                     "Actual billing and credits remain unverified.\n")


def run(path):
    from backend.agent import find_moment as fm

    data, original, chunks, hashes = verify_inputs(path)
    folder = (path.parent / data.video).parent / "post-merge"
    if folder.exists():
        raise ValueError("post-merge run already attempted; inspect saved results before any new paid run")
    recipe, chunks = verify_aws(path, data, original, chunks)
    folder.mkdir()
    captures = BoundedCaptures(folder)
    captures.inputs = hashes
    rows, responses = [], {}
    metadata = dict(mode="live", experiment="post_merge_qa", utc=datetime.now(timezone.utc).isoformat(),
                    head=revision(), merge_head=subprocess.check_output(["git", "rev-parse", "MERGE_HEAD"], text=True).strip(),
                    source=data.source, provenance=data.provenance, dataset_version=data.version,
                    boundary_tolerance_s=3, sha256=hashes,
                    find_moment_sha256=digest(Path(fm.__file__)),
                    system_prompt_sha256=hashlib.sha256(fm.ASK_SYSTEM_PROMPT.encode()).hexdigest(),
                    runner_sha256=digest(Path(__file__)),
                    reused_recipe_and_transcript=True, extraction_requests=0,
                    price_source=PRICE_SOURCE, usage=captures.usage)
    for case in data.cases:
        before = captures.usage.copy()
        start = time.perf_counter()
        response, method = fm.answer_question(recipe, case.question, asker=captures, chunks=chunks)
        elapsed = (time.perf_counter() - start) * 1000
        row = score(case, response, method, elapsed, data.duration)
        row.update(model_requests=captures.usage["aws_requests"] - before["aws_requests"],
                   input_tokens=captures.usage.get("inputTokens", 0) - before.get("inputTokens", 0),
                   output_tokens=captures.usage.get("outputTokens", 0) - before.get("outputTokens", 0),
                   provider_error=captures.error)
        if captures.error or row["model_requests"] != 1 or method == "keyword" or not row["input_tokens"]:
            save(folder / "failed-case.json", {"case": case.id, "usage": captures.usage, "error": captures.error})
            raise RuntimeError("fresh inference or metering failed; stopped further paid requests")
        rows.append(row)
        responses[case.question] = response.model_dump()
        save(folder / "usage.json", captures.usage)
        save(folder / "responses.json", responses)
        metrics = aggregate(rows)
        metrics.update(segmentation(recipe.steps, data.reference_steps, 3))
        metadata["cases"] = len(rows)
        cost = ai_cost(captures.usage["inputTokens"], captures.usage["outputTokens"])
        metadata["estimated_ai_cost_usd"] = dict(
            bedrock_input_per_1000_usd=INPUT_RATE, bedrock_output_per_1000_usd=OUTPUT_RATE,
            total=round(cost, 6), read_reserve_usd=READ_RESERVE,
            approved_budget_usd=BUDGET, transcribe_seconds=0,
            basis="Mumbai on-demand Nova Pro token rates; actual invoice and credits unverified.")
        report = add_grades(dict(metadata=metadata, metrics=metrics, predictions=rows))
        write(report, folder / "live")
        print(f"{case.id}: {method}, {elapsed:.0f} ms, estimated AI total ${cost:.6f}", flush=True)
        if cost + READ_RESERVE > BUDGET:
            raise RuntimeError("estimated budget reached; stopped further requests")
    # The report contains public-reference questions/answers and aggregate usage only.
    publish(report)
    print("Fresh evaluation completed: 10 model sends, 0 uploads, 0 transcriptions, 0 extraction calls.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--approve-10-qa-under-10-cents", action="store_true")
    action.add_argument("--publish-saved", action="store_true", help="Publish the completed local capture without AWS")
    args = parser.parse_args()
    logging.getLogger("backend.agent.find_moment").setLevel(logging.CRITICAL)
    logging.getLogger("backend.app.pipeline").setLevel(logging.CRITICAL)
    try:
        if args.publish_saved:
            data, _, _, hashes = verify_inputs(SOURCE)
            report_path = (SOURCE.parent / data.video).parent / "post-merge/live/report.json"
            report = json.loads(report_path.read_bytes())
            if report["metadata"]["sha256"] != hashes:
                raise ValueError("saved run inputs differ from the original pilot")
            publish(report)
            print("Published completed post-merge results; zero AWS calls.")
        else:
            run(SOURCE)
        return 0
    except Exception as exc:
        print(f"Post-merge evaluation stopped: {type(exc).__name__}", flush=True)
        if type(exc) in (ValueError, RuntimeError):
            print(str(exc), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
