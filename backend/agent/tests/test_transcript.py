"""python -m pytest backend/agent/tests -q"""
from pathlib import Path

from backend.agent.transcript import Word, chunk_words, load_transcribe, parse_words
from backend.agent.vague import detect_vague

DEMO = Path(__file__).resolve().parents[3] / "samples" / "transcript_demo.json"


def _words(*specs):
    """specs: (text, start, end[, sentence_end])"""
    return [Word(s[0], s[1], s[2], 0.9, len(s) > 3 and s[3]) for s in specs]


def _transcribe(tokens):
    """Build Transcribe-shaped JSON from (text, start, end) / '.' tokens."""
    items = []
    for t in tokens:
        if t == ".":
            items.append({"type": "punctuation", "alternatives": [{"content": ".", "confidence": "0.0"}]})
        else:
            items.append({"type": "pronunciation", "start_time": str(t[1]), "end_time": str(t[2]),
                          "alternatives": [{"content": t[0], "confidence": "0.9"}]})
    return {"results": {"items": items}}


# ---------- parser ----------

def test_demo_parses_all_pronunciations():
    data = load_transcribe(DEMO)
    words = parse_words(data)
    expected = sum(1 for i in data["results"]["items"] if i["type"] == "pronunciation")
    assert len(words) == expected
    assert words[0].text == "lal" and words[0].start == 2.10
    assert all(w.end >= w.start for w in words)
    assert [w.start for w in words] == sorted(w.start for w in words)


def test_punctuation_becomes_sentence_end():
    words = parse_words(load_transcribe(DEMO))
    ends = [w.text for w in words if w.sentence_end]
    assert ends == ["karna", "se", "raho", "itna", "khoya", "se"]


def test_skips_items_without_alternatives_or_times():
    data = {"results": {"items": [
        {"type": "pronunciation", "alternatives": []},
        {"type": "pronunciation", "alternatives": [{"content": "ghee"}]},  # no times
        {"type": "punctuation", "alternatives": [{"content": "."}]},       # nothing before it
        {"type": "pronunciation", "start_time": "1.0", "end_time": "1.5",
         "alternatives": [{"content": "doodh", "confidence": "0.9"}]},
    ]}}
    words = parse_words(data)
    assert [w.text for w in words] == ["doodh"]


def test_empty_transcript():
    assert parse_words({}) == []
    assert chunk_words([]) == []


# ---------- chunker ----------

def test_demo_chunks_follow_pauses():
    chunks = chunk_words(parse_words(load_transcribe(DEMO)))
    assert len(chunks) == 7
    assert chunks[1].as_line() == "[29.4-31.9] ab ghee itna daalo andaaz se."
    assert all(c.end - c.start <= 10.0 for c in chunks)


def test_long_continuous_speech_splits_at_max_seconds():
    words = _words(*[(f"w{i}", i * 0.5, i * 0.5 + 0.4) for i in range(60)])  # 30 s, no pauses
    chunks = chunk_words(words, max_seconds=10.0)
    assert len(chunks) == 3
    assert all(c.end - c.start <= 10.0 for c in chunks)
    # every word lands in exactly one chunk, in order
    assert [i for c in chunks for i in range(c.word_start, c.word_end)] == list(range(60))


def test_sentence_end_splits_once_chunk_is_long_enough():
    words = _words(("a", 0, 1), ("b", 1, 2), ("c", 2, 3), ("d", 3, 4.5, True), ("e", 4.6, 5), ("f", 5, 6))
    assert [c.text for c in chunk_words(words, min_seconds=4.0)] == ["a b c d.", "e f"]
    assert [c.text for c in chunk_words(words, min_seconds=5.0)] == ["a b c d. e f"]


# ---------- vague detector ----------

def test_demo_vague_hits():
    hits = detect_vague(parse_words(load_transcribe(DEMO)))
    got = [(h.trigger, h.kind, h.start) for h in hits]
    assert got == [
        ("itna", "amount", 30.0),
        ("andaaz se", "amount", 31.2),
        ("jab tak", "until", 55.1),
        ("itna", "amount", 80.1),
        ("thodi", "amount", 113.6),
        ("andaaz se", "amount", 143.0),
    ]
    assert hits[1].end == 31.9  # multi-word match ends at its last word


def test_snippet_stays_inside_sentence():
    hits = detect_vague(parse_words(load_transcribe(DEMO)))
    elaichi = hits[-1]
    assert elaichi.snippet == "elaichi andaaz se"  # does not borrow words from "cheeni thodi aur khoya."


def test_devanagari_and_nukta_variants():
    # "थोड़ी" written as ड + nukta (decomposed) must still match after NFC.
    tokens = [("घी", 0, 0.5), ("इतना", 0.5, 1), ("डालो", 1, 1.5), ".",
              ("थोड\u093cी", 2, 2.5), ("चीनी", 2.5, 3), ".",
              ("जब", 4, 4.3), ("तक", 4.3, 4.6), ("ख़ुशबू", 4.6, 5), ("न", 5, 5.2), ("आए", 5.2, 5.5), ".",
              ("अंदाज़", 6, 6.5), ("से", 6.5, 6.7)]
    hits = detect_vague(parse_words(_transcribe(tokens)))
    assert [(h.kind, h.start) for h in hits] == [("amount", 0.5), ("amount", 2.0), ("until", 4.0), ("amount", 6.0)]
    assert hits[-1].trigger == "अंदाज़ से"


def test_thodi_der_is_duration_not_amount():
    hits = detect_vague(_words(("thodi", 0, 0.5), ("der", 0.5, 1), ("pakao", 1, 1.5)))
    assert [(h.trigger, h.kind) for h in hits] == [("thodi der", "duration")]


def test_no_false_positives_on_lookalikes():
    words = _words(("andar", 0, 1), ("rakho", 1, 2), ("tak", 2, 3), ("thodna", 3, 4), ("itnaaaa", 4, 5))
    assert detect_vague(words) == []


def test_case_insensitive():
    hits = detect_vague(_words(("Thoda", 0, 1), ("ITNA", 1, 2)))
    assert [h.kind for h in hits] == ["amount", "amount"]
