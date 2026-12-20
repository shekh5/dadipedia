"""Tests for normalize_quantity: cook note first, default table second, no LLM."""
import pytest

from backend.agent.normalize import QuantityEstimate, normalize_quantity, parse_cook_note
from backend.app.models import FlagLabel

SAID, EST, MISSING = FlagLabel.said, FlagLabel.estimated, FlagLabel.missing
DEMO_NOTE = "meri chhoti steel ki katori ≈ 150 ml"


# ---------- cook note parsing ----------

def test_parses_unit_size_with_symbols_and_glued_units():
    sizes, amounts = parse_cook_note("chhoti katori 150 ml, badi katori = 250ml; cheeni 1 badi katori")
    assert [(s.unit, s.size_word, s.amount) for s in sizes] == [("katori", "chhoti", 150), ("katori", "badi", 250)]
    assert list(amounts) == ["chini"]


def test_size_word_found_even_when_not_next_to_unit():
    sizes, _ = parse_cook_note(DEMO_NOTE)
    assert (sizes[0].size_word, sizes[0].amount) == ("chhoti", 150)


def test_empty_note():
    assert parse_cook_note(None) == ([], {})
    assert parse_cook_note("  ") == ([], {})


# ---------- 1. Dadi said count + unit ----------

@pytest.mark.parametrize("phrase,value", [
    ("aadha kilo gajar", "0.5 kg"),
    ("1/2 cup cheeni", "0.5 cup"),
    ("2 tbsp ghee", "2 tbsp"),
    ("500ml doodh", "500 ml"),
])
def test_standard_units_are_said_exactly(phrase, value):
    assert normalize_quantity(phrase) == QuantityEstimate(SAID, value, None)


def test_household_unit_with_cook_note_is_said_and_converted():
    q = normalize_quantity("do katori doodh", DEMO_NOTE)
    assert q == QuantityEstimate(SAID, "2 katori (~300 ml)", f"cook note: {DEMO_NOTE}")


def test_household_unit_without_note_is_estimated_with_assumption():
    q = normalize_quantity("2 katori doodh")
    assert (q.label, q.value) == (EST, "2 katori (~300 ml)")
    assert "assumed 1 katori ≈ 150 ml" in q.reason and "cook note" in q.reason


@pytest.mark.parametrize("phrase,value", [
    ("sawa do katori doodh", "2.25 katori (~340 ml)"),
    ("dedh katori doodh", "1.5 katori (~225 ml)"),
    ("katori bhar doodh", "1 katori (~150 ml)"),          # no count = one
    ("7 katori doodh", "7 katori (~1.1 litre)"),
])
def test_hindi_counts(phrase, value):
    assert normalize_quantity(phrase, DEMO_NOTE).value == value


def test_size_word_picks_matching_note_entry():
    note = "chhoti katori 150 ml, badi katori 250 ml"
    assert normalize_quantity("do badi katori doodh", note).value == "2 badi katori (~500 ml)"
    assert normalize_quantity("do choti katori doodh", note).value == "2 chhoti katori (~300 ml)"


def test_chutki_and_mutthi_defaults():
    assert normalize_quantity("ek chutki hing").value == "1 chutki (~0.5 g)"
    assert normalize_quantity("mutthi bhar kishmish").value == "1 mutthi (~30 g)"


# ---------- 2. cook note gives the ingredient ----------

def test_cook_note_ingredient_amount_beats_table():
    q = normalize_quantity("cheeni thodi", "cheeni 1 badi katori, badi katori = 250 ml")
    assert (q.label, q.value) == (SAID, "1 badi katori (~250 ml)")
    assert q.reason == "cook note: cheeni 1 badi katori; badi katori = 250 ml"


def test_cook_note_standard_amount():
    assert normalize_quantity("doodh itna", "doodh 1 litre") == QuantityEstimate(SAID, "1 litre", "cook note: doodh 1 litre")


# ---------- 3. default table ----------

@pytest.mark.parametrize("phrase,value", [
    ("ghee itna", "~2-3 tbsp"),
    ("itna doodh", "~1 litre"),
    ("elaichi andaaz se", "~4-5 elaichi, kuti hui"),
    ("ilaichi andaz se", "~4-5 elaichi, kuti hui"),     # spelling variant
    ("garam masala thoda", "~1/2 tsp"),
])
def test_default_table_is_estimated_with_reason(phrase, value):
    q = normalize_quantity(phrase, DEMO_NOTE)
    assert (q.label, q.value) == (EST, value)
    assert "Dadi didn't say" in q.reason


def test_heating_is_not_garam_masala():
    assert normalize_quantity("ghee garam karo").value == "~2-3 tbsp"


# ---------- 4. missing ----------

@pytest.mark.parametrize("phrase", ["cheeni thodi", "namak swaad anusaar", "mirch thodi", "itna", "pani andaaz se"])
def test_taste_and_unknown_stay_missing(phrase):
    assert normalize_quantity(phrase, DEMO_NOTE) == QuantityEstimate(MISSING)


# ---------- contract rule ----------

@pytest.mark.parametrize("phrase,note", [
    ("ghee itna", None), ("2 katori doodh", None), ("do katori doodh", DEMO_NOTE),
    ("cheeni thodi", None), ("aadha kilo gajar", None), ("cheeni thodi", "cheeni 1 katori"),
])
def test_never_a_value_without_label_and_estimates_have_reasons(phrase, note):
    q = normalize_quantity(phrase, note)
    if q.label == MISSING:
        assert q.value is None and q.reason is None
    else:
        assert q.value
    if q.label == EST:
        assert q.reason
