"""Run with python -m eval.run_eval from the repository root."""
import argparse
import csv
import json
import math
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter_ns

import pydantic

from backend.agent import find_moment
from eval.dataset import digest, load
from eval.metrics import aggregate, score, segmentation

HERE = Path(__file__).resolve().parent


def revision():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def evaluate(path, tolerance=3.0, model=None, limit=None):
    data, recipe, chunks, hashes = load(path)
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("boundary tolerance must be finite and nonnegative")
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    if model:
        model.prepare(data, path, hashes, max(c.end for c in chunks))
    rows = []
    for case in data.cases[:limit]:
        started = perf_counter_ns()
        response, method = find_moment.answer_question(recipe, case.question, asker=model, chunks=chunks)
        elapsed = (perf_counter_ns() - started) / 1e6
        if model:
            model.check()  # Never silently count a failed model request as a valid replay.
            if method == "keyword":
                raise ValueError(f"{case.id} invalid model output triggered fallback")
        rows.append(score(case, response, method, elapsed if not model else None, data.duration))
    metrics = aggregate(rows)
    metrics.update(segmentation(recipe.steps, data.reference_steps, tolerance))
    metadata = {
        "mode": model.mode if model else "offline",
        "utc": datetime.now(timezone.utc).isoformat(),
        "head": revision(), "python": platform.python_version(), "pydantic": pydantic.__version__,
        "dataset_version": data.version, "source": data.source, "provenance": data.provenance,
        "boundary_tolerance_s": tolerance, "cases": len(rows),
        "sha256": {**hashes, "find_moment": digest(Path(find_moment.__file__)),
                   **{p.name: digest(p) for p in sorted(HERE.glob("*.py"))}},
        "usage": model.usage if model else {"aws_requests": 0},
    }
    return {"metadata": metadata, "metrics": metrics, "predictions": rows}


def render(report):
    meta = report["metadata"]
    lines = [f"# Dadipedia {meta['mode']} evaluation", "", meta["provenance"], "",
             f"HEAD `{meta['head']}` | {meta['cases']} cases | +/-{meta['boundary_tolerance_s']} s boundary tolerance",
             "", "Scores are retrieval and refusal proxies. Human correctness and hallucinations are ungraded.",
             "Latency measures the recorded QA path; see report.json for hashes, usage and versions.", "",
             "| Metric | Hits / n or sample size | Value |", "|---|---:|---:|"]
    for key, item in report["metrics"].items():
        value = "unavailable" if item["value"] is None else f"{item['value']:.4f}"
        count = f"{item['hits']}/{item['n']}" if "hits" in item else str(item["n"])
        lines.append(f"| {key} | {count} | {value} |")
    lines.extend(["", "| Case | Language | Expected | Returned | Method | Clip (s) | Failures |",
                  "|---|---|---|---|---|---|---|"])
    for r in report["predictions"]:
        clip = f"{r['start']}–{r['end']}" if r["grounded"] else "—"
        expected = r["expected"] or ("unlabelled" if r["answerable"] else "refuse")
        lines.append(f"| {r['id']} | {r['language']} | {expected} | "
                     f"{r['predicted'] or 'refuse'} | {r['method']} | {clip} | {', '.join(r['failures'])} |")
    return "\n".join(lines) + "\n"


def write(report, directory):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False),
                                          encoding="utf-8")
    rows = report["predictions"]
    with (directory / "predictions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: " | ".join(v) if isinstance(v, list) else v for k, v in row.items()})
    (directory / "report.md").write_text(render(report), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=HERE / "halwa.json")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--tolerance", type=float, default=3)
    parser.add_argument("--limit", type=int)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--replay", type=Path, metavar="CACHE")
    modes.add_argument("--live", type=Path, metavar="CACHE")
    parser.add_argument("--approve-bedrock-spend", action="store_true")
    parser.add_argument("--max-requests", type=int, choices=range(1, 11), default=3)
    args = parser.parse_args()
    if bool(args.live) != args.approve_bedrock_spend:
        parser.error("live requires both --live CACHE and --approve-bedrock-spend")
    model = None
    try:
        if args.replay or args.live:
            from eval.live import Captures
            model = Captures(args.live or args.replay, args.max_requests if args.live else 0)
        report = evaluate(args.dataset, args.tolerance, model, args.limit)
        directory = args.out or HERE / "out" / report["metadata"]["mode"]
        write(report, directory)
        print(render(report).split("| Case")[0])
        print(f"Reports: {directory}")
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
    finally:
        if model:
            print(json.dumps(model.usage))


if __name__ == "__main__":
    main()
