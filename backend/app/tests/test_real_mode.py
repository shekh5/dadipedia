"""Real-mode API flow with in-memory fake AWS and a fake model (no AWS, no Bedrock).

    python -m pytest backend/app/tests -q
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.agent.steps import DraftFlag, DraftStep, RecipeDraft
from backend.app import main, pipeline
from backend.app.ddb import item_to_recipe, recipe_to_item
from backend.app.models import Recipe

ROOT = Path(__file__).resolve().parents[3]
TRANSCRIPT = json.loads((ROOT / "samples" / "transcript_demo.json").read_text(encoding="utf-8"))

DRAFT = RecipeDraft(
    steps=[
        DraftStep(first_chunk=0, title="Gajar kaddukas karo", look_for=["moti kaddukas"]),
        DraftStep(first_chunk=1, title="Ghee garam karo", look_for=["ghee pighal jaaye"]),
        DraftStep(first_chunk=2, title="Gajar ko ghee mein bhuno", look_for=["rang gehra", "gajar naram"]),
        DraftStep(first_chunk=4, title="Doodh daal ke pakao", look_for=["doodh aadha reh jaaye"]),
        DraftStep(first_chunk=5, title="Cheeni aur khoya milao", look_for=["ghee alag dikhe"]),
        DraftStep(first_chunk=6, title="Elaichi daalo", look_for=["elaichi ki khushboo"]),
    ],
    flags=[DraftFlag(hit_ids=[3], phrase="itna doodh", label="missing")],
    ask_dadi=["Dadi, cheeni kitni?"],
)


class FakeAWS:
    """Stores recipes as DynamoDB items (through ddb.py) so float/Decimal handling is exercised too."""

    def __init__(self, job_states=("IN_PROGRESS", "COMPLETED")):
        self.items, self.jobs, self.puts = {}, {}, []
        self.job_states = list(job_states)

    def backend(self) -> pipeline.Backend:
        return pipeline.Backend(
            presigned_put=lambda key, ct: f"https://s3.fake/{key}?put&ct={ct}",
            presigned_get=lambda key: f"https://s3.fake/{key}?get",
            read_json=lambda key: TRANSCRIPT,
            start_job=self.start_job,
            job_status=self.job_status,
            put_recipe=self.put_recipe,
            get_recipe=lambda rid: item_to_recipe(self.items[rid]) if rid in self.items else None,
            list_recipes=lambda: [item_to_recipe(i) for i in self.items.values()],
        )

    def start_job(self, name, media_key):
        self.jobs[name] = media_key

    def job_status(self, name):
        state = self.job_states.pop(0) if len(self.job_states) > 1 else self.job_states[0]
        return state, (f"transcripts/{name}.json" if state == "COMPLETED" else None)

    def put_recipe(self, recipe: Recipe):
        self.items[recipe.recipe_id] = recipe_to_item(recipe)
        self.puts.append(recipe.status.value)


@pytest.fixture
def aws(monkeypatch):
    fake = FakeAWS()
    monkeypatch.setattr(main, "MOCK_MODE", False)
    monkeypatch.setattr(main, "get_backend", fake.backend)
    monkeypatch.setattr(pipeline, "POLL_SECONDS", 0)
    monkeypatch.setattr(pipeline, "DRAFTER", lambda system, user: DRAFT)
    monkeypatch.setattr(pipeline, "ASKER", None)  # keyword/amount paths only
    return fake


@pytest.fixture
def client():
    return TestClient(main.app)


def test_full_flow_upload_process_poll_ask(aws, client):
    # 1. create: record saved as uploaded, presigned PUT for the video
    r = client.post("/recipes", json={"title": "Dadi's Gajar ka Halwa", "cook_note": "chhoti katori ≈ 150 ml"})
    assert r.status_code == 200
    rid, upload_url = r.json()["recipe_id"], r.json()["upload_url"]
    assert upload_url == f"https://s3.fake/videos/{rid}.mp4?put&ct=video/mp4"
    assert client.get(f"/recipes/{rid}").json()["status"] == "uploaded"

    # 2. process: returns transcribing at once; background task polls Transcribe, runs agent, saves
    r = client.post(f"/recipes/{rid}/process")
    assert r.json() == {"recipe_id": rid, "status": "transcribing"}
    assert list(aws.jobs.values()) == [f"videos/{rid}.mp4"]
    assert aws.puts == ["uploaded", "transcribing", "analysing", "ready"]

    # 3. poll: ready recipe with steps, flags and a fresh video URL
    recipe = client.get(f"/recipes/{rid}").json()
    assert recipe["status"] == "ready"
    assert len(recipe["steps"]) == 6 and recipe["steps"][0]["start"] == 0.0
    assert recipe["video_url"] == f"https://s3.fake/videos/{rid}.mp4?get"
    assert recipe["transcript_key"].startswith("transcripts/dadipedia-")
    assert recipe["cook_note"] == "chhoti katori ≈ 150 ml"
    assert "video_url" not in aws.items[rid]  # presigned URL is never stored

    # 4. ask: the demo wow question jumps to the bhuno step's clip
    r = client.post(f"/recipes/{rid}/ask", json={"question": "Kaise pata chalega gajar ready hai?"})
    ans = r.json()
    step3 = recipe["steps"][2]
    assert ans["step_n"] == 3 and ans["evidence_time"] == 55.1
    assert step3["start"] <= ans["start"] <= 55.1 < 57.8 <= ans["end"] <= step3["end"]
    assert ans["end"] - ans["start"] <= 12


def test_process_is_idempotent(aws, client):
    rid = client.post("/recipes", json={"title": "t"}).json()["recipe_id"]
    client.post(f"/recipes/{rid}/process")
    r = client.post(f"/recipes/{rid}/process")
    assert r.json()["status"] == "ready"
    assert len(aws.jobs) == 1  # no second Transcribe job


def test_transcribe_failure_marks_recipe_failed(aws, client):
    aws.job_states = ["FAILED"]
    rid = client.post("/recipes", json={"title": "t"}).json()["recipe_id"]
    client.post(f"/recipes/{rid}/process")
    assert client.get(f"/recipes/{rid}").json()["status"] == "failed"


def test_agent_failure_marks_recipe_failed(aws, client, monkeypatch):
    def broken(system, user):
        raise RuntimeError("bedrock down")

    monkeypatch.setattr(pipeline, "DRAFTER", broken)
    rid = client.post("/recipes", json={"title": "t"}).json()["recipe_id"]
    client.post(f"/recipes/{rid}/process")
    assert aws.puts[-2:] == ["analysing", "failed"]


def test_transcribe_timeout(aws, client, monkeypatch):
    aws.job_states = ["IN_PROGRESS"]
    monkeypatch.setattr(pipeline, "POLL_SECONDS", 60)
    monkeypatch.setattr(pipeline, "TRANSCRIBE_TIMEOUT", 120)
    rid = client.post("/recipes", json={"title": "t"}).json()["recipe_id"]
    resp, job = pipeline.start_processing(aws.backend(), rid)
    slept = []
    pipeline.run_pipeline(aws.backend(), rid, job, sleep=slept.append)
    assert slept == [60, 60]
    assert client.get(f"/recipes/{rid}").json()["status"] == "failed"


def test_ask_before_ready_is_409(aws, client):
    rid = client.post("/recipes", json={"title": "t"}).json()["recipe_id"]
    r = client.post(f"/recipes/{rid}/ask", json={"question": "Doodh kab?"})
    assert r.status_code == 409 and "uploaded" in r.json()["detail"]


def test_unknown_recipe_is_404(aws, client):
    assert client.get("/recipes/nope").status_code == 404
    assert client.post("/recipes/nope/process").status_code == 404
    assert client.post("/recipes/nope/ask", json={"question": "q"}).status_code == 404


def test_voice_question_not_wired_yet(aws, client):
    r = client.post("/recipes/r1/ask", json={"audio_key": "questions/x.webm"})
    assert r.status_code == 501


def test_audio_url(aws, client):
    body = client.post("/audio-url").json()
    assert body["audio_key"].startswith("questions/") and body["upload_url"].endswith("ct=audio/webm")


def test_real_mode_without_aws_clients_is_501(monkeypatch, client):
    monkeypatch.setattr(main, "MOCK_MODE", False)
    # backend/aws/ now exists; simulate a missing client so this never calls real AWS
    def missing():
        raise ImportError("backend/aws client not importable")
    monkeypatch.setattr(pipeline, "real_backend", missing)
    r = client.post("/recipes", json={"title": "t"})
    assert r.status_code == 501 and "backend/aws" in r.json()["detail"]


def test_mock_mode_unchanged(monkeypatch, client):
    monkeypatch.setattr(main, "MOCK_MODE", True)
    assert client.get("/recipes/r_x").json()["steps"][3]["n"] == 4
    ans = client.post("/recipes/r_x/ask", json={"question": "anything"}).json()
    assert ans["step_n"] == 4


def test_voice_question_uses_transcriber(aws, client, monkeypatch):
    rid = client.post("/recipes", json={"title": "t"}).json()["recipe_id"]
    client.post(f"/recipes/{rid}/process")
    heard = []

    def backend_with_voice():
        b = aws.backend()
        b.transcribe_question = lambda key: heard.append(key) or "Doodh kab daalna hai?"
        return b

    monkeypatch.setattr(main, "get_backend", backend_with_voice)
    r = client.post(f"/recipes/{rid}/ask", json={"audio_key": "questions/q1.webm"})
    assert r.status_code == 200 and heard == ["questions/q1.webm"] and r.json()["step_n"] == 4


def _ready_recipe(client):
    rid = client.post("/recipes", json={"title": "t"}).json()["recipe_id"]
    client.post(f"/recipes/{rid}/process")
    return rid


def test_question_not_in_video_goes_to_ask_dadi(aws, client):
    rid = _ready_recipe(client)
    r = client.post(f"/recipes/{rid}/ask", json={"question": "Pizza ka base kaise banaye?"}).json()
    assert r["grounded"] is False and r["evidence"] is None
    assert "Pizza ka base kaise banaye?" in client.get(f"/recipes/{rid}").json()["ask_dadi"]
    client.post(f"/recipes/{rid}/ask", json={"question": "pizza ka base kaise banaye?"})  # no duplicate
    assert len([q for q in client.get(f"/recipes/{rid}").json()["ask_dadi"] if "izza" in q]) == 1



def test_room_chatter_is_not_added_to_ask_dadi(aws, client):
    rid = _ready_recipe(client)
    chatter = "tum log kya bana rahe ho kuch bhi poocho to bana dega apni padhai mein hi website bana raha hai"
    r = client.post(f"/recipes/{rid}/ask", json={"question": chatter}).json()
    assert r["grounded"] is False
    assert chatter not in client.get(f"/recipes/{rid}").json()["ask_dadi"]
    assert "jod diya" not in r["answer"]

def test_grounded_answer_has_evidence(aws, client):
    rid = _ready_recipe(client)
    r = client.post(f"/recipes/{rid}/ask", json={"question": "Kaise pata chalega gajar ready hai?"}).json()
    assert r["grounded"] is True and r["evidence"].startswith("Dadi ne ") and r["evidence_time"] is not None


def test_dadi_answer_text_updates_flag(aws, client, monkeypatch):
    monkeypatch.setattr(pipeline, "EXTRACTOR", None)
    rid = _ready_recipe(client)
    r = client.post(f"/recipes/{rid}/dadi-answer", json={"question": "Dadi, doodh kitna?", "text": "do litre doodh"})
    assert r.status_code == 200
    doodh = [f for f in r.json()["flags"] if "doodh" in f["phrase"]]
    assert doodh and all(f["label"] == "said" and f["value"] == "2 litre" for f in doodh)
    assert r.json()["dadi_answers"][0]["value"] == "2 litre"


def test_dadi_answer_voice_and_errors(aws, client, monkeypatch):
    monkeypatch.setattr(pipeline, "EXTRACTOR", None)
    rid = _ready_recipe(client)
    assert client.post(f"/recipes/{rid}/dadi-answer", json={"question": "q"}).status_code == 400
    assert client.post(f"/recipes/{rid}/dadi-answer", json={"question": "q", "audio_key": "k"}).status_code == 501

    def backend_with_voice():
        b = aws.backend()
        b.transcribe_question = lambda key: "दो लीटर दूध"
        return b

    monkeypatch.setattr(main, "get_backend", backend_with_voice)
    r = client.post(f"/recipes/{rid}/dadi-answer", json={"question": "Doodh kitna?", "audio_key": "audio/a.webm"})
    assert r.status_code == 200 and r.json()["dadi_answers"][-1]["value"] == "2 litre"


def test_translate_endpoint(aws, client, monkeypatch):
    from backend.agent.translate import RecipeText, TStep
    calls = []

    def fake(system, user):
        calls.append(system)
        return RecipeText(title="Carrot halwa", steps=[TStep(title="Grate carrots")])

    monkeypatch.setattr(pipeline, "TRANSLATOR", fake)
    pipeline._TRANSLATIONS.clear()
    rid = _ready_recipe(client)
    r = client.get(f"/recipes/{rid}/translate?lang=en").json()
    assert r["title"] == "Carrot halwa" and r["steps"][0]["title"] == "Grate carrots" and r["video_url"]
    client.get(f"/recipes/{rid}/translate?lang=en")
    assert len(calls) == 1  # cached
    assert client.get(f"/recipes/{rid}/translate?lang=xx").status_code == 422


def test_library_lists_ready_and_processing_newest_first(aws, client, monkeypatch):
    import itertools
    clock = itertools.count(1000)
    monkeypatch.setattr(pipeline.time, "time", lambda: next(clock))
    old = _ready_recipe(client)                                   # ready
    client.post("/recipes", json={"title": "abandoned"})          # uploaded, never processed: hidden
    aws.job_states = ["IN_PROGRESS"]
    new = client.post("/recipes", json={"title": "Til laddoo"}).json()["recipe_id"]
    pipeline.TRANSCRIBE_TIMEOUT, saved = 0, pipeline.TRANSCRIBE_TIMEOUT
    try:
        client.post(f"/recipes/{new}/process")                    # times out -> failed: hidden
    finally:
        pipeline.TRANSCRIBE_TIMEOUT = saved
    rows = client.get("/recipes").json()
    assert [r["recipe_id"] for r in rows] == [old]
    r = rows[0]
    assert r["step_count"] == 6 and r["status"] == "ready" and r["video_url"].endswith("?get")
    assert r["open_questions"] >= 1 and r["cover_time"] > 0 and r["created_at"]


def test_library_in_mock_mode(monkeypatch, client):
    monkeypatch.setattr(main, "MOCK_MODE", True)
    rows = client.get("/recipes").json()
    assert len(rows) == 1 and rows[0]["status"] == "ready"


def test_process_uses_async_runner_when_set(aws, client, monkeypatch):
    started = []
    monkeypatch.setattr(pipeline, "ASYNC_RUNNER", lambda rid, job: started.append((rid, job)))
    rid = client.post("/recipes", json={"title": "t"}).json()["recipe_id"]
    assert client.post(f"/recipes/{rid}/process").json()["status"] == "transcribing"
    assert started and started[0][0] == rid and aws.puts == ["uploaded", "transcribing"]  # not run inline
