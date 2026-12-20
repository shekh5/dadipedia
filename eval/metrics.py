"""Pure scoring functions. Treat abstentions as misses for answerable questions."""
from itertools import combinations
from math import ceil
from statistics import mean, median


def ratio(hits, total):
    return {"hits": hits, "n": total, "value": hits / total if total else None}


def segmentation(predicted, reference, tolerance):
    # Match chronological internal starts one-to-one. Skip outer media edges.
    p = [s.start for s in predicted[1:]]
    r = [s.start for s in reference[1:]]
    i = j = hits = 0
    while i < len(p) and j < len(r):
        if abs(p[i] - r[j]) <= tolerance:
            hits += 1
            i += 1
            j += 1
        elif p[i] < r[j]:
            i += 1
        else:
            j += 1
    # Compare steps by ordinal. Missing and extra steps contribute zero.
    overlaps = [max(0, min(a.end, b.end) - max(a.start, b.start)) /
                (max(a.end, b.end) - min(a.start, b.start)) for a, b in zip(predicted, reference)]
    count = max(len(reference), len(predicted)) if reference else 0
    return {
        "boundary_precision": ratio(hits, len(p) if reference else 0),
        "boundary_recall": ratio(hits, len(r)),
        "boundary_f1": ratio(2 * hits, len(p) + len(r) if reference else 0),
        "mean_step_iou": {"n": count, "value": sum(overlaps) / count if count else None},
    }


def score(case, response, method, ms, duration):
    failures = []
    step = response.step_n if response.grounded else None
    row = dict(id=case.id, language=case.language, group=case.group, category=case.category,
               answerable=case.answerable, question=case.question,
               expected=case.step, acceptable=case.acceptable, method=method, predicted=step,
               answer=response.answer, grounded=response.grounded, evidence=response.evidence,
               evidence_time=response.evidence_time, start=response.start, end=response.end,
               target_start=None, target_end=None, covered=None, overlap=None, timestamp_error_s=None,
               latency_ms=ms, failures=failures)
    if not case.answerable:
        if response.grounded:
            failures.append("unsupported_answer")
        return row
    if not response.grounded:
        failures.append("false_refusal")
    elif case.step is not None and step != case.step:
        failures.append("wrong_step")
    has_video = not response.evidence or response.evidence_time is not None
    valid_clip = (0 <= response.start < response.end and
                  (duration is None or response.end <= duration))
    if response.grounded and has_video and not valid_clip:
        failures.append("invalid_window")
    if case.evidence:
        a, b = case.evidence.start, case.evidence.end
        row.update(target_start=a, target_end=b,
                   covered=response.grounded and has_video and valid_clip and response.start <= a and response.end >= b,
                   overlap=max(0, min(response.end, b)-max(response.start, a))/(b-a)
                   if response.grounded and has_video and valid_clip else 0)
        if not row["covered"]:
            failures.append("correct_step_wrong_clip" if case.step is not None and step == case.step else "missed_interval")
        if response.grounded and response.evidence_time is not None:
            row["timestamp_error_s"] = round(abs(response.evidence_time - a), 4)
        else:
            failures.append("no_timestamp")
    return row


def aggregate(rows):
    yes = [r for r in rows if r["answerable"]]
    no = [r for r in rows if not r["answerable"]]
    labelled = [r for r in yes if r["expected"] is not None]
    timed = [r for r in yes if r["covered"] is not None]
    correct = [r for r in timed if r["expected"] is not None and r["predicted"] == r["expected"]]
    refused = [r for r in rows if not r["grounded"]]
    errors = [r["timestamp_error_s"] for r in timed if r["timestamp_error_s"] is not None]
    latency = sorted(r["latency_ms"] for r in rows if r["latency_ms"] is not None)
    pairs = [(a, b) for a, b in combinations(rows, 2)
             if a["group"] and a["group"] == b["group"] and a["language"] != b["language"]]
    true_refusals = sum(not r["grounded"] for r in no)
    return {
        "step_accuracy": ratio(sum(r["expected"] == r["predicted"] for r in labelled), len(labelled)),
        "interval_coverage": ratio(sum(r["covered"] for r in timed), len(timed)),
        "correct_step_wrong_clip": ratio(sum(not r["covered"] for r in correct), len(correct)),
        "mean_absolute_timestamp_error_s": {"n": len(errors), "value": mean(errors) if errors else None},
        "median_absolute_timestamp_error_s": {"n": len(errors), "value": median(errors) if errors else None},
        "mean_reference_interval_overlap": {"n": len(timed), "value": mean(r["overlap"] for r in timed) if timed else None},
        "unsupported_answer_rate": ratio(len(no) - true_refusals, len(no)),
        "refusal_precision": ratio(true_refusals, len(refused)),
        "refusal_recall": ratio(true_refusals, len(no)),
        "multilingual_agreement": ratio(sum(a["predicted"] == b["predicted"] for a, b in pairs), len(pairs)),
        "median_latency_ms": {"n": len(latency), "value": median(latency) if latency else None},
        "p95_latency_ms": {"n": len(latency), "value": latency[ceil(.95 * len(latency)) - 1] if latency else None},
        "human_answer_correctness": ratio(0, 0),
        "human_hallucination_rate": ratio(0, 0),
    }
