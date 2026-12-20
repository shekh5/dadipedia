"""Tests use only injected responses or an intercepted, unsigned client. No AWS calls."""
import json
from types import SimpleNamespace

import pytest

from backend.agent.find_moment import AskDraft
from eval.dataset import load
from eval.live import Captures, checked_duration
from eval.run_eval import HERE, evaluate, main

DEMO = HERE / "halwa.json"


def test_live_needs_two_flags(monkeypatch, tmp_path):
    monkeypatch.setattr("sys.argv", ["eval", "--live", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


def test_replay_fails_closed_and_reuses_capture(monkeypatch, tmp_path):
    with pytest.raises(RuntimeError, match="no matching"):
        evaluate(DEMO, model=Captures(tmp_path), limit=1)

    def simulated(self, system, user):
        self.before_send(SimpleNamespace(body=b"local"))
        return AskDraft(step_n=3, chunk=3, answer="test output")

    monkeypatch.setattr(Captures, "invoke", simulated)
    with pytest.raises(RuntimeError, match="request limit"):
        evaluate(DEMO, model=Captures(tmp_path, 1), limit=2)
    monkeypatch.setattr(Captures, "invoke", lambda *_: pytest.fail("cache miss"))
    result = evaluate(DEMO, model=Captures(tmp_path), limit=1)
    assert result["metadata"]["usage"]["aws_requests"] == 0
    assert result["metadata"]["usage"]["cache_hits"] == 1
    assert result["metrics"]["median_latency_ms"]["value"] is None
    assert result["predictions"][0]["answer"] == "test output"


def test_replay_preserves_pre_merge_prompt_capture(monkeypatch, tmp_path):
    from backend.agent.find_moment import ASK_SYSTEM_PROMPT
    from eval.live import WHEN_AMOUNT_PROMPT

    assert WHEN_AMOUNT_PROMPT in ASK_SYSTEM_PROMPT
    old_prompt = ASK_SYSTEM_PROMPT.replace(WHEN_AMOUNT_PROMPT, "", 1)
    monkeypatch.setattr(Captures, "invoke", lambda *_: AskDraft(step_n=3, answer="saved"))
    saved = Captures(tmp_path, 1)
    saved.inputs = {"fixture": "same"}
    assert saved(old_prompt, "question").answer == "saved"
    monkeypatch.setattr(Captures, "invoke", lambda *_: pytest.fail("unexpected model request"))
    replay = Captures(tmp_path)
    replay.inputs = saved.inputs
    assert replay(ASK_SYSTEM_PROMPT, "question").answer == "saved"
    assert replay.usage["legacy_prompt_hits"] == 1
    assert replay.usage["aws_requests"] == 0
    assert replay(ASK_SYSTEM_PROMPT, "different question") is None
    with pytest.raises(RuntimeError, match="no matching"):
        replay.check()


def test_request_and_retry_caps(tmp_path):
    model = Captures(tmp_path, 2)
    request = SimpleNamespace(body=b"local")
    with pytest.raises(ValueError):
        model.before_send(SimpleNamespace(body=bytes(64001)))
    model.before_send(request)
    with pytest.raises(RuntimeError):
        model.before_send(request)
    assert model.usage["aws_requests"] == 1
    with pytest.raises(ValueError):
        Captures(tmp_path, 11)
    with pytest.raises(ValueError, match="180"):
        model.prepare(load(DEMO)[0], DEMO, {}, 181)


def test_post_merge_budget_includes_previous_usage_and_next_send(tmp_path):
    from eval.post_merge import BoundedCaptures

    model = BoundedCaptures(tmp_path)
    request = SimpleNamespace(body=b"local")
    model.before_send(request)
    assert json.loads((tmp_path / "usage.json").read_bytes())["aws_requests"] == 1
    model.sent = False
    model.usage.update(inputTokens=100000, outputTokens=384)
    with pytest.raises(RuntimeError, match="budget"):
        model.before_send(request)
    assert model.usage["aws_requests"] == 1


def test_botocore_send_event_cannot_retry(tmp_path):
    from botocore.hooks import HierarchicalEmitter

    model = Captures(tmp_path, 2)
    events = HierarchicalEmitter()
    events.register("before-send.*.*", model.before_send)
    request = SimpleNamespace(body=b"{}")
    events.emit("before-send.bedrock-runtime.ConverseStream", request=request)
    assert model.usage["aws_requests"] == 1
    with pytest.raises(RuntimeError):
        events.emit("before-send.bedrock-runtime.Converse", request=request)


def test_local_media_and_duration_guard(tmp_path, monkeypatch):
    data = json.loads(DEMO.read_bytes())
    data.update(source="human", rights="owned", duration=160, video="local.mp4",
                transcript=str(HERE.parent / "samples/transcript_demo.json"),
                recipe=str(HERE.parent / "samples/recipe_demo.json"))
    path = tmp_path / "labels.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        load(path)
    video = tmp_path / "local.mp4"
    video.write_bytes(b"test input")
    assert "video" in load(path)[3]
    monkeypatch.setattr("eval.live.subprocess.run", lambda *_a, **_kw: SimpleNamespace(returncode=0, stdout="181"))
    with pytest.raises(ValueError, match="duration"):
        checked_duration(video, 160)
