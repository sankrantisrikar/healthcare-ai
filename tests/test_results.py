"""The committed files follow from each other: letters, recordings, table and results."""

import json

from bench import evaluate
from denials.confidence import TABLES, Table
from letters.make import DATA, EXTRA, SETS, load, make_set


def test_letters_can_be_made_again():
    for name in SETS:
        assert make_set(name) == load(name), name
    for name, make in EXTRA.items():
        assert make() == load(name), name


def test_answer_keys_point_at_the_right_text():
    from denials.fields import read_value
    for name in ("seen", "unseen"):
        for letter in load(name):
            for field, truth in letter["truth"].items():
                assert (truth["value"] is not None) == (truth["state"] == "stated")
                if truth["state"] == "stated" and field != "denial_reason" and not letter["scanned"]:
                    for a, b in truth["spans"]:
                        assert read_value(field, letter["text"][a:b]) == truth["value"], letter["id"]


def test_no_letter_is_in_two_sets():
    texts = [x["text"] for name in SETS for x in load(name)]
    assert len(set(texts)) == len(texts) == 450


def test_confidence_table_comes_from_the_fit_letters():
    fitted = evaluate.answers_for("fit")
    saved = json.loads(TABLES.read_text())
    for mode in evaluate.MODES:
        assert evaluate.fit(fitted, mode).counts == saved[mode]


def test_saved_results_can_be_computed_again():
    saved = json.loads((evaluate.RESULTS / "evaluation.json").read_text())
    tables = json.loads(TABLES.read_text())
    for name in ("seen", "unseen"):
        read = evaluate.answers_for(name)
        for mode in evaluate.MODES:
            result = evaluate.measure(evaluate.rows_for(read, mode, Table(tables[mode])))
            assert result.items() <= saved["sets"][name]["modes"][mode].items()


def test_every_accepted_value_is_text_of_the_letter():
    """Holds by construction, checked on every test letter: accepted value, place and letter agree."""
    from denials.fields import FIELDS, read_value
    from denials.pipeline import decide
    table = Table(json.loads(TABLES.read_text())["both"])
    for name in ("seen", "unseen", "planted"):
        for letter, answers in evaluate.answers_for(name):
            for r in decide(answers, table):
                if r.accepted and FIELDS[r.field] != "reason":
                    assert read_value(r.field, letter["text"][slice(*r.span)]) == r.value


def test_samples_are_test_letters():
    known = {x["text"] for name in [*SETS, "planted", "not_denials"] for x in load(name)}
    assert all(s["text"] in known for s in json.loads((DATA.parent / "samples.json").read_text()))
