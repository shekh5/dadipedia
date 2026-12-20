import struct
import sys
from types import SimpleNamespace

import pytest

from eval.pilot import DraftMeter, SOURCE, inspect_media, serve_replay
from eval.pilot_review import grade


def test_silent_media_is_rejected_before_upload(monkeypatch, tmp_path):
    video = tmp_path / "test.mp4"
    video.write_bytes(b"fixture")
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", SimpleNamespace(get_ffmpeg_exe=lambda: "ffmpeg"))
    info = b"Duration: 00:01:00.00\nVideo: h264\nAudio: aac\n"
    monkeypatch.setattr("eval.pilot.subprocess.run", lambda *a, **k:
        SimpleNamespace(stdout=struct.pack("<ffff", 0, 0, 0, 0),
                        stderr=info, check_returncode=lambda: None))
    with pytest.raises(ValueError, match="silent"):
        inspect_media(video, 60)
    monkeypatch.setattr("eval.pilot.subprocess.run", lambda *a, **k:
        SimpleNamespace(stdout=struct.pack("<ffff", .1, -.1, .1, -.1),
                        stderr=info, check_returncode=lambda: None))
    assert inspect_media(video, 60)["audio_rms"] > .09
    with pytest.raises(ValueError, match="duration"):
        inspect_media(video, 62)


def test_extraction_meter_caps_physical_requests(tmp_path):
    state = {"extraction_requests": 0}
    model = DraftMeter(None, tmp_path, state)
    request = SimpleNamespace(body=b"prompt")
    model.before_send(request)
    with pytest.raises(RuntimeError, match="limit"):
        model.before_send(request)
    model.sent_this_call = False
    model.before_send(request)
    model.sent_this_call = False
    with pytest.raises(RuntimeError, match="limit"):
        model.before_send(request)
    assert state["extraction_requests"] == 2


def test_incomplete_post_merge_replay_is_rejected_before_aws(monkeypatch, tmp_path):
    dataset = tmp_path / "tuna-salad.json"
    dataset.write_bytes(SOURCE.read_bytes())
    folder = tmp_path / "private/tuna-salad"
    (folder / "post-merge").mkdir(parents=True)
    (folder / "state.json").write_text("{}")
    (folder / "post-merge/responses.json").write_text("{}")
    monkeypatch.setattr("eval.pilot.configure", lambda: pytest.fail("unexpected AWS configuration"))
    with pytest.raises(ValueError, match="incomplete"):
        serve_replay(SimpleNamespace(dataset=dataset, post_merge=True))


@pytest.mark.parametrize("case,answer,grounded,answerable,expected", [
    ("q01", "Take a five ounce can of tuna", True, True, "correct"),
    ("q04", "Light mayo and lemon", True, True, "ungraded"),
    ("q09", "लाल प्याज और खीरा", True, True, "correct"),
    ("q03", "Not in the video", False, True, "incorrect"),
    ("q10", "Ask the cook", False, False, "correct"),
    ("q10", "Refrigerate for a week", True, False, "incorrect"),
])
def test_reference_grade_variants_and_ungraded_cases(case, answer, grounded, answerable, expected):
    assert grade({"id": case, "answer": answer, "grounded": grounded,
                  "answerable": answerable})[0] == expected
