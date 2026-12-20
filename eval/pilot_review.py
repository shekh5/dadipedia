"""Reference-rule review of captured tuna-salad answers. No cloud calls."""
import argparse
import json
import re
from pathlib import Path

from eval.metrics import ratio
from eval.run_eval import evaluate, write

# Every tuple is a set of acceptable variants for one required fact.
# All tuples must match (q07 intentionally accepts any listed serving suggestion).
RULES = {
    "q01": (r"\b(?:5|five|paanch|panch)\s*[- ]?\s*(?:oz|ounce)", r"\b(?:can|tin)\b"),
    "q02": (r"\b(?:drain|drained|nithar|nikal)\w*\b",),
    "q03": (r"\bgreek\s+(?:yogh?urt|dahi)\b",),
    "q04": (r"\b(?:mayonnaise|mayo)\b", r"\bdijon\b", r"\b(?:lemon|nimbu)\b"),
    "q05": (r"\b(?:red onion|lal pya[az]z?|laal pyaz)\b", r"\b(?:cucumber|kheera|khira)\b"),
    "q06": (r"\b(?:garlic|lahsun|lehsun)\s+powder\b", r"\b(?:salt|namak)\b",
            r"\b(?:pepper|mirch)\b"),
    "q07": (r"\b(?:crackers|bell peppers|capsicum|carrots|gajar|pita chips)\b",),
    "q08": (r"\b(?:5|five|paanch|panch)\s*[- ]?\s*(?:oz|ounce)", r"\b(?:can|tin)\b"),
    "q09": (r"\b(?:red onion|lal pya[az]z?|laal pyaz)\b|लाल प्याज|लाल प्याज़",
            r"\b(?:cucumber|kheera|khira)\b|खीरा"),
}


def grade(row):
    if not row["answerable"]:
        if not row["grounded"]:
            return "correct", "Grounded refusal on the unanswerable storage question."
        if not re.search(r"\b(?:unknown|unspecified|not stated|not mentioned|nahi bataya|nahi hai)\b",
                         row["answer"], re.I):
            return "incorrect", "No refusal or uncertainty on the unsupported storage question."
        return "ungraded", "Uncertainty text has a grounded flag; review the response."
    if not row["grounded"]:
        return "incorrect", "False refusal of an answerable question."
    patterns = RULES[row["id"]]
    if all(re.search(pattern, row["answer"], re.I) for pattern in patterns):
        return "correct", "Required reference concepts found using the published synonym rules."
    return "ungraded", "One or more required reference concepts not matched; independent review needed."


def add_grades(report):
    rows = report["predictions"]
    for row in rows:
        row["reference_grade"], row["reference_grade_reason"] = grade(row)
    graded = [row for row in rows if row["reference_grade"] != "ungraded"]
    report["metrics"]["reference_rule_correctness"] = ratio(
        sum(row["reference_grade"] == "correct" for row in graded), len(graded))
    report["metrics"]["reference_graded_fraction"] = ratio(len(graded), len(rows))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("eval/tuna-salad.json"))
    parser.add_argument("--out", type=Path, default=Path("eval/results/tuna-salad"))
    args = parser.parse_args()
    private = args.dataset.parent / "private/tuna-salad"
    live = json.loads((private / "live/report.json").read_bytes())
    if len(live["predictions"]) != 10:
        raise ValueError("Incomplete live pilot; do not present a full evaluation")
    offline = evaluate(args.dataset)
    # The working report contains internal job IDs and local checkpoint state.
    # Publish only experiment-level usage, source hashes, metrics, and predictions.
    state = live["metadata"].pop("processing")
    live["metadata"]["pipeline"] = {
        key: state[key] for key in (
            "media", "region", "model", "transcription", "status", "upload_attempts",
            "uploaded", "transcribe_attempts", "transcribe_started", "extraction_requests",
            "transcription_job_seconds", "transcribe_status", "inputTokens", "outputTokens",
            "job_to_draft_seconds", "bucket_public_access_block"
        ) if key in state
    }
    input_tokens = state.get("inputTokens", 0) + live["metadata"]["usage"].get("inputTokens", 0)
    output_tokens = state.get("outputTokens", 0) + live["metadata"]["usage"].get("outputTokens", 0)
    seconds = state["media"]["duration"]
    live["metadata"]["estimated_ai_cost_usd"] = {
        "bedrock_input_tokens": input_tokens, "bedrock_output_tokens": output_tokens,
        "bedrock_input_per_1000_usd": .00094, "bedrock_output_per_1000_usd": .00376,
        "transcribe_seconds": seconds, "transcribe_per_second_usd": .0001,
        "total": round(input_tokens * .00094 / 1000 + output_tokens * .00376 / 1000
                       + seconds * .0001, 6),
        "basis": "Public Mumbai on-demand price lists; excludes storage, transfers and request charges. Billing not confirmed.",
    }
    # No presigned URLs, media keys, job IDs, account names or local filesystem paths.
    write(add_grades(live), args.out / "live")
    write(add_grades(offline), args.out / "deterministic")
    print("Reviewed ten captured responses and ten deterministic responses; zero additional model calls.")


if __name__ == "__main__":
    main()
