"""Values, evidence, rules, the model's answers and the decision."""

import json
import random

import pytest

from denials import model, rules
from denials.confidence import ACCEPT_AT, Table
from denials.evidence import locate, value_at
from denials.fields import FIELDS, read_value
from denials.pipeline import decide
from denials.rules import Problem, Proposal
from letters.make import load

LETTER = """Larkspur Vale Health Plan
Letter date: March 4, 2026
Member ID: M12345678
Claim number: LV-1234-5678
Service date: 01/15/2026
Billed amount: $1,450.00
Denied amount: $450.00
This is a duplicate of a claim we already processed.
You may appeal by June 2, 2026.
"""
TRUTH = {
    "claim_number": "LV-1234-5678", "member_id": "M12345678", "letter_date": "2026-03-04",
    "service_date": "2026-01-15", "billed_amount": "1450.00", "denied_amount": "450.00",
    "appeal_deadline": "2026-06-02", "denial_reason": "duplicate",
}


def answer(**changes):
    """A model answer that is right except for the changes."""
    quotes = {"claim_number": "LV-1234-5678", "member_id": "M12345678", "letter_date": "March 4, 2026",
              "service_date": "01/15/2026", "billed_amount": "$1,450.00", "denied_amount": "$450.00",
              "appeal_deadline": "June 2, 2026", "reason_quote": "This is a duplicate of a claim we already processed.",
              "denial_reason": "duplicate", **changes}
    return [[json.dumps(quotes), 1.0]]


def trusted():
    """A table in which every combination of signs has a perfect past."""
    class Perfect(Table):
        def look_up(self, signs):
            return 0.99, 98, 98
    return Perfect()


@pytest.mark.parametrize(("field", "text", "value"), [
    ("letter_date", "March 4, 2026", "2026-03-04"), ("letter_date", "03/04/2026", "2026-03-04"),
    ("letter_date", "4 March 2026", "2026-03-04"), ("letter_date", "2026-03-04", "2026-03-04"),
    ("letter_date", "Mar. 4,2026", "2026-03-04"), ("letter_date", "0ctober l2, 2O26", "2026-10-12"),
    ("letter_date", "02/30/2026", None), ("letter_date", "03/1#/2026", None), ("letter_date", "13/13/2026", None),
    ("billed_amount", "$1,450.00", "1450.00"), ("billed_amount", "USD 1,45O.SB", "1450.58"),
    ("billed_amount", "$1,2#4.50", None), ("billed_amount", "$#,797.01", None), ("billed_amount", "$1,450", None),
    ("claim_number", "LV-12B4-567l", "LV-1284-5671"), ("claim_number", "LV 1234\n-5678", "LV-1234-5678"),
    ("claim_number", "LV-12345-678", None), ("member_id", "M123456789", None), ("member_id", "M1234567#", None),
])
def test_values_are_parsed_or_refused(field, text, value):
    assert read_value(field, f"x {text} y") == value


def test_two_different_values_are_not_one_value():
    assert read_value("billed_amount", "$1.00 or $2.00") is None
    assert read_value("billed_amount", "$1.00 and again $1.00") == "1.00"


def test_quotes_survive_line_breaks_lost_commas_and_lookalikes():
    text = "was sent on March\n4, 2026 for $1,45O.00"
    assert text[slice(*locate("March 4, 2026", text)[0])] == "March\n4, 2026"
    assert text[slice(*locate("1450.00", text)[0])] == "1,45O.00"


def test_text_that_is_not_in_the_letter_is_not_found():
    for quote in ("LV-1234-5679", "$1,450.01", "", "  ", "x", "March 5, 2026", "duplicate claim number"):
        assert locate(quote, LETTER) == []


def test_part_of_a_longer_number_is_not_found():
    assert [LETTER[a:b] for a, b in locate("450.00", LETTER)] == ["450.00"]  # not the end of 1,450.00
    assert locate("1234-567", LETTER) == [] and locate("1,450.0", LETTER) == []


def test_random_quotes_are_found_only_where_they_stand():
    rng = random.Random(5)
    for letter in load("develop")[:20]:
        text = letter["text"]
        for _ in range(20):
            start = rng.randrange(len(text) - 30)
            for a, b in locate(text[start:start + 25], text):
                assert locate(text[a:b], text)
        assert locate("LV-0000-0000", text) == []


def test_value_is_read_from_the_whole_letter():
    start = LETTER.index("50.00")
    assert value_at("billed_amount", [(start, start + 5)], LETTER)[2] == "1450.00"


def test_both_readers_agree_on_a_plain_letter():
    by_rules, by_model = rules.read(LETTER), model.interpret(answer(), LETTER)
    assert {f: a.value for f, a in by_rules.items()} == TRUTH == {f: a.value for f, a in by_model.items()}
    readings = decide({"rules": by_rules, "model": by_model}, trusted())
    assert all(r.accepted for r in readings) and [r.field for r in readings] == list(FIELDS)


def test_invented_values_are_rejected():
    """The central rule. The model names values that are not in the letter: none becomes a proposal."""
    invented = answer(claim_number="LV-9999-0000", member_id="M00000000", letter_date="March 5, 2026",
                      service_date="2026-01-15", billed_amount="$9.99", denied_amount="$450.01",
                      appeal_deadline="in 90 days", reason_quote="The model made this up.")
    assert set(model.interpret(invented, LETTER).values()) == {Problem("rejected")}


@pytest.mark.parametrize("content", ["", "no JSON", "[]", '"text"', "{", '{"claim_number": 5}',
                                     '{"denial_reason": "approve", "reason_quote": "You may appeal"}'])
def test_broken_model_answers_give_no_values(content):
    assert all(isinstance(a, Problem) for a in model.interpret([[content, 1.0]], LETTER).values())


def test_low_token_probability_is_a_weaker_sign():
    tokens = [['{"claim_number": "', 1.0], ["LV-1234", 0.99], ["-5678", 0.6], ['", "member_id": "', 0.2],
              ["M12345678", 0.95], ['"}', 1.0]]
    answers = model.interpret(tokens, LETTER)
    assert (answers["claim_number"].sign, answers["member_id"].sign) == ("unsure", "sure")


def one(field, *answers, table=None):
    others = {f: Problem("missing") for f in FIELDS}
    readings = decide({str(i): {**others, field: a} for i, a in enumerate(answers)}, table or trusted())
    return next(r for r in readings if r.field == field)


def test_some_cases_always_go_to_a_person():
    a, b = Proposal(1, 2, "1.00", "labelled"), Proposal(5, 6, "2.00", "sure")
    assert one("billed_amount", a, b).stop == "disagree"
    assert one("billed_amount", Problem("conflict", (a, b)), b).stop == "conflict"
    assert one("billed_amount", Problem("conflict", (a, b)), b).value is None
    assert one("billed_amount", Problem("missing"), Problem("rejected")).stop == "missing"
    assert one("denial_reason", Proposal(1, 9, "other", "labelled")).stop == "other"
    assert not any(one("billed_amount", *x).accepted for x in [(a, b), (Problem("missing"),)])


def test_signs_seen_too_rarely_go_to_a_person():
    a = Proposal(1, 2, "1.00", "labelled")
    assert not one("billed_amount", a, table=Table()).accepted
    assert not one("billed_amount", a, table=Table({"money|labelled": [31, 31]})).accepted
    assert one("billed_amount", a, table=Table({"money|labelled": [32, 32]})).accepted
    assert not one("billed_amount", a, table=Table({"money|labelled": [90, 93]})).accepted
    assert ACCEPT_AT == 0.97


def test_contradiction_in_the_letter_is_seen():
    text = LETTER + "Denied amount: $0.00\n"
    assert rules.read(text)["denied_amount"].kind == "conflict"


def test_an_unexplained_amount_weakens_the_others():
    text = LETTER + "Something about $77.10 here.\n"
    assert rules.read(text)["billed_amount"].sign == "unexplained value"


def test_general_advice_is_not_the_reason():
    text = LETTER + "If prior authorization was obtained, send a copy.\n"
    assert rules.read(text)["denial_reason"].value == "duplicate"
