import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from denials import rules
from denials.confidence import Table
from denials.pipeline import as_dict, decide
from denials.store import NotFound, Outdated, Rejected, Store

from .test_reading import LETTER


@pytest.fixture
def store():
    return Store()


def readings():
    """Every field waits, because the table is empty."""
    return [as_dict(r) for r in decide({"rules": rules.read(LETTER)}, Table())]


@pytest.fixture
def letter(store):
    return store.add("test.txt", LETTER, "rules", readings())


def field(data, name):
    return next(f for f in data["fields"] if f["field"] == name)


def test_correction_keeps_who_when_before_and_after(store, letter):
    data = store.review(letter, "denied_amount", " Ana ", "correct", 1, quote="1,450.00")
    now = field(data, "denied_amount")
    assert (now["status"], now["value"], LETTER[now["start"]:now["end"]]) == ("corrected", "1450.00", "$1,450.00")
    last = data["history"][-1]
    assert (last["who"], last["action"], last["before"], last["after"]) == ("Ana", "corrected", "450.00", "1450.00")
    assert last["at"].endswith("+00:00")


def test_value_that_is_not_in_the_letter_is_rejected(store, letter):
    before = store.get(letter)
    for quote in ("$999.99", "", None, 7, "the plan pays"):
        with pytest.raises(Rejected, match="not in the letter"):
            store.review(letter, "denied_amount", "Ana", "correct", 1, quote=quote)
    assert store.get(letter) == before


def test_text_of_the_wrong_kind_is_rejected(store, letter):
    for quote in ("March 4, 2026", "Billed amount: $1,450.00\nDenied amount: $450.00"):
        with pytest.raises(Rejected, match="not one clear value"):
            store.review(letter, "denied_amount", "Ana", "correct", 1, quote=quote)


def test_reason_needs_a_listed_reason_and_a_quote(store, letter):
    quote = "This is a duplicate of a claim we already processed."
    with pytest.raises(Rejected, match="listed"):
        store.review(letter, "denial_reason", "Ana", "correct", 1, quote=quote, reason="because")
    with pytest.raises(Rejected, match="not in the letter"):
        store.review(letter, "denial_reason", "Ana", "correct", 1, quote="made up", reason="not_covered")
    data = store.review(letter, "denial_reason", "Ana", "correct", 1, quote=quote, reason="not_covered")
    assert field(data, "denial_reason")["value"] == "not_covered"


def test_name_and_action_are_required(store, letter):
    for who in ("", "  ", None):
        with pytest.raises(Rejected, match="name"):
            store.review(letter, "member_id", who, "confirm", 1)
    with pytest.raises(Rejected):
        store.review(letter, "member_id", "Ana", "delete", 1)
    with pytest.raises(NotFound):
        store.review(letter, "salary", "Ana", "confirm", 1)
    with pytest.raises(NotFound):
        store.review(99, "member_id", "Ana", "confirm", 1)


def test_decision_on_an_outdated_view_is_refused(store, letter):
    store.review(letter, "member_id", "Ana", "confirm", 1)
    with pytest.raises(Outdated):
        store.review(letter, "member_id", "Ben", "not stated", 1)
    assert store.get(letter)["history"][-1]["who"] == "Ana"


def test_only_one_of_many_simultaneous_decisions_wins(store, letter):
    def attempt(i):
        try:
            store.review(letter, "member_id", f"person {i}", "confirm", 1)
            return 1
        except Outdated:
            return 0
    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(attempt, range(24))) == 1
    assert sum(h["who"] != "automatic" for h in store.get(letter)["history"]) == 1


def test_history_refuses_changes(store, letter):
    for statement in ("UPDATE history SET who = 'x'", "DELETE FROM history"):
        with pytest.raises(sqlite3.IntegrityError, match="history cannot be"):
            store.db.execute(statement)


def test_database_refuses_an_accepted_value_without_a_place(store, letter):
    with pytest.raises(sqlite3.IntegrityError):
        store.db.execute("UPDATE fields SET status = 'accepted', start = NULL WHERE field = 'member_id'")


def test_record_is_refused_until_everything_is_decided(store, letter):
    with pytest.raises(Rejected, match="8 fields"):
        store.record(letter)
    for f in store.get(letter)["fields"]:
        store.review(letter, f["field"], "Ana", "not stated" if f["field"] == "member_id" else "confirm", 1)
    record = store.record(letter)["fields"]
    assert record["member_id"] == {"value": None, "decided": "not stated", "source": None}
    assert record["billed_amount"]["source"]["text"] == "$1,450.00"


def test_history_survives_a_restart(tmp_path):
    path = tmp_path / "desk.db"
    first = Store(path)
    number = first.add("test.txt", LETTER, "rules", readings())
    first.review(number, "member_id", "Ana", "confirm", 1)
    expected = first.get(number)
    first.db.close()
    assert Store(path).get(number) == expected
