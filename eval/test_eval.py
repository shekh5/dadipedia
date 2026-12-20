import csv
import json
import re

import pytest
from pydantic import ValidationError

from eval.dataset import Dataset, Span, load
from eval.metrics import segmentation
from eval.run_eval import HERE, evaluate, render, write

DEMO = HERE / "halwa.json"


def test_original_questions_and_evidence():
    data, _, chunks, _ = load(DEMO)
    table = (HERE.parent / "samples/test_questions.md").read_text(encoding="utf-8")
    rows = re.findall(r"\| \d+ \| (.*?) \| (\d+) \|", table)
    assert [(c.question, str(c.step)) for c in data.cases[:10]] == rows
    for case in data.cases:
        if case.evidence:
            assert any(c.start <= case.evidence.start < case.evidence.end <= c.end for c in chunks)


def test_dataset_hash_survives_windows_checkout(tmp_path):
    original = json.loads(DEMO.read_bytes())
    for field in ("recipe", "transcript"):
        original[field] = str((DEMO.parent / original[field]).resolve())
    path = tmp_path / "dataset.json"
    lf = json.dumps(original, indent=2).encode()
    path.write_bytes(lf)
    old = load(path)[3]
    path.write_bytes(lf.replace(b"\n", b"\r\n"))
    assert load(path)[3] == old
    original["cases"][0]["question"] += "?"
    path.write_bytes(json.dumps(original, indent=2).encode())
    assert load(path)[3]["dataset"] != old["dataset"]


@pytest.mark.parametrize("change", [
    {"version": 2}, {"cases": []}, {"duration": 1}, {"source": "human"},
    {"reference_steps": [{"start": 1, "end": 1}]},
])
def test_invalid_dataset(change):
    with pytest.raises(ValidationError):
        Dataset.model_validate({**json.loads(DEMO.read_bytes()), **change})


def test_duplicate_or_contradictory_labels():
    data = json.loads(DEMO.read_bytes())
    data["cases"].append(data["cases"][0])
    with pytest.raises(ValidationError, match="duplicate"):
        Dataset.model_validate(data)
    data["cases"].pop()
    data["cases"][0]["answerable"] = False
    with pytest.raises(ValidationError, match="refusals"):
        Dataset.model_validate(data)


def test_one_to_one_tolerance_and_missing_step_penalty():
    pred = [Span(start=a, end=b) for a, b in [(0, 9), (9, 11), (11, 20)]]
    ref = [Span(start=0, end=10), Span(start=10, end=20)]
    metrics = segmentation(pred, ref, 1)
    assert metrics["boundary_precision"]["value"] == .5
    assert metrics["boundary_recall"]["value"] == 1
    assert metrics["boundary_f1"]["value"] == pytest.approx(2 / 3)
    assert metrics["mean_step_iou"]["value"] == pytest.approx((.9 + 1 / 11) / 3)
    assert segmentation(pred, ref, .99)["boundary_f1"]["value"] == 0
    assert segmentation(pred, [], 3)["boundary_f1"]["value"] is None


def test_offline_reports_and_denominators(tmp_path, monkeypatch):
    # A live model must never be necessary to score fixtures.
    monkeypatch.setattr("backend.agent.find_moment.bedrock_asker", lambda *_: pytest.fail("unexpected AWS"))
    result = evaluate(DEMO)
    write(result, tmp_path)
    assert json.loads((tmp_path / "report.json").read_bytes()) == result
    with (tmp_path / "predictions.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
        expected = [{k: "" if v is None else " | ".join(v) if isinstance(v, list) else str(v)
                     for k, v in row.items()} for row in result["predictions"]]
        assert rows == expected
    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert markdown == render(result)
    assert "unavailable" in markdown
    m = result["metrics"]
    assert m["step_accuracy"]["n"] == 19
    assert m["interval_coverage"]["n"] == 18
    assert m["refusal_recall"]["n"] == 5
    assert m["multilingual_agreement"]["n"] == 12
    assert m["human_hallucination_rate"]["value"] is None
    assert m["p95_latency_ms"]["value"] >= m["median_latency_ms"]["value"] >= 0
    assert m["boundary_f1"]["value"] is None
    assert result["metadata"]["usage"]["aws_requests"] == 0


def test_demo_regression_floor_and_wrong_clip_detection():
    from backend.app.models import AskResponse
    from eval.metrics import score

    data, _, _, _ = load(DEMO)
    old = AskResponse(step_n=3, answer="old window", start=41, end=53, evidence_time=41)
    row = score(data.cases[0], old, "keyword", None, None)
    assert row["failures"] == ["correct_step_wrong_clip"]
    assert row["timestamp_error_s"] == 14.1
    metrics = evaluate(DEMO)["metrics"]
    assert metrics["step_accuracy"]["hits"] >= 13
    assert metrics["interval_coverage"]["hits"] >= 13
    assert metrics["correct_step_wrong_clip"]["hits"] == 0
    assert metrics["mean_absolute_timestamp_error_s"]["value"] <= 1


@pytest.mark.parametrize("name", ["gajar-halwa", "masala-chai", "poha"])
def test_annotation_templates_require_real_labels(name):
    data = json.loads((HERE / "templates" / (name + ".json")).read_bytes())
    with pytest.raises(ValidationError):
        Dataset.model_validate(data)
    data.update(provenance="Validation-only synthetic labels", rights="owned", duration=60,
                reference_steps=[{"start": 0, "end": 60}])
    data["cases"][0].update(answerable=True, step=1, evidence={"start": 5, "end": 10},
                            acceptable=["Synthetic answer"])
    assert Dataset.model_validate(data).cases[0].step == 1


def test_nonplayable_evidence_does_not_count_as_covered():
    from backend.app.models import AskResponse
    from eval.metrics import score

    case = load(DEMO)[0].cases[0]
    later = AskResponse(step_n=3, answer="later", start=54, end=60,
                        evidence="Later reply", evidence_time=None)
    assert score(case, later, "amount", None, 160)["covered"] is False
    outside = AskResponse(step_n=3, answer="answer", start=54, end=170, evidence_time=55)
    result = score(case, outside, "keyword", None, 160)
    assert result["covered"] is False and "invalid_window" in result["failures"]


@pytest.mark.parametrize("name", ["fruit-salad", "tuna-salad"])
def test_subtitle_annotations_without_model_step_ids(name):
    from backend.app.models import AskResponse
    from eval.metrics import aggregate, score

    dataset = Dataset.model_validate_json((HERE / (name + ".json")).read_bytes())
    assert dataset.source == "subtitle" and len(dataset.cases) == 10
    assert sum(c.answerable for c in dataset.cases) == 9
    assert all(c.step is None for c in dataset.cases)
    target = dataset.cases[0].evidence
    response = AskResponse(step_n=2, answer="test", start=target.start,
                           end=(target.start + target.end) / 2, evidence_time=target.start)
    row = score(dataset.cases[0], response, "llm", 100, dataset.duration)
    assert row["answerable"] and not row["covered"]
    assert row["overlap"] == pytest.approx(.5)
    assert row["failures"] == ["missed_interval"]
    refusal = AskResponse(step_n=1, answer="Unknown", start=0, end=0, grounded=False)
    r2 = score(dataset.cases[-1], refusal, "refused", 100, dataset.duration)
    metrics = aggregate([row, r2])
    assert metrics["step_accuracy"]["value"] is None
    assert metrics["interval_coverage"]["n"] == 1
    assert metrics["refusal_recall"]["value"] == 1
