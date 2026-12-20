"""Clear amounts in Hindi/Hinglish speech become said flags."""
from backend.agent.amounts import detect_said_amounts
from backend.agent.transcript import Word


def words(text: str, step: float = 1.0):
    return [Word(w, i * step, i * step + 0.5, 1.0) for i, w in enumerate(text.split())]


def test_devanagari_amounts_with_ingredients():
    got = {(a.ingredient, a.value) for a in detect_said_amounts(words(
        "पान में 4 चम्मच घी गरम करेंगे 500g गाजर के लिए दो कप दूध डालें"))}
    assert got == {("ghee", "4 chammach"), ("gajar", "500 g"), ("doodh", "2 cup")}


def test_range_and_repeat_merge_keeps_the_range():
    got = detect_said_amounts(words("4 चम्मच घी गरम करो यहाँ 4 से 5 चम्मच घी डालें"))
    assert [(a.ingredient, a.value, a.time) for a in got] == [("ghee", "4-5 chammach", 0.0)]


def test_roman_and_no_false_positives():
    assert [(a.ingredient, a.value) for a in detect_said_amounts(words("ek katori cheeni daalo"))] == [("cheeni", "1 katori")]
    assert detect_said_amounts(words("10 मिनट तक भूनो")) == []        # time, not an amount
    assert detect_said_amounts(words("थोड़ा घी डालो")) == []          # vague: vague.py's job


def test_said_flag_not_dropped_for_a_different_ingredient_nearby():
    from backend.agent.amounts import SaidAmount
    from backend.agent.steps import _add_said_flags
    from backend.app.models import Flag, FlagLabel, Step
    steps = [Step(n=1, title="t", start=0, end=100)]
    model = [Flag(phrase="gajar 500 g", time=61.4, step_n=1, label=FlagLabel.said, value="500 g")]
    said = [SaidAmount("gajar", "500 g", 61.4, "500g गाजर"), SaidAmount("doodh", "2 cup", 62.7, "दो कप दूध")]
    out = _add_said_flags(model, said, steps)
    assert [f.phrase for f in out] == ["gajar 500 g", "doodh 2 cup"]


def test_fraction_amount():
    from backend.agent.transcript import Word
    words = [Word(t, float(i), i + 0.5, 1.0) for i, t in enumerate("1/2 कप चीनी डालें".split())]
    (a,) = detect_said_amounts(words)
    assert (a.ingredient, a.value) == ("cheeni", "0.5 cup")
