import random

import pytest

from denials import rules
from denials.intake import MAX_BYTES, Refused, read_letter
from letters.make import load

GOOD = "Larkspur Vale Health Plan\nYour claim was denied.\n"


@pytest.mark.parametrize(("data", "words"), [
    (b"", "empty"), (b" \n\t ", "empty"), (b"a" * (MAX_BYTES + 1), "larger"), (b"%PDF-1.7 ...", "a PDF"),
    (b"\x89PNG\r\n\x1a\n", "an image"), (b"\xff\xd8\xff\xe0", "an image"), (b"PK\x03\x04", "Office or ZIP"),
    (GOOD.encode("utf-16"), "not UTF-8"), (b"\xc3\x28", "not UTF-8"), (GOOD.encode() + b"\x00", "control characters"),
    (GOOD.replace("Larkspur", "Fennel").encode(), "Other payers"),
    (GOOD.replace("denied", "approved").encode(), "denial letter"),
])
def test_unusable_files_are_refused_with_a_reason(data, words):
    with pytest.raises(Refused, match=words):
        read_letter(data)


def test_good_text_is_kept_as_it_is():
    assert read_letter(b"\xef\xbb\xbf" + GOOD.replace("\n", "\r\n").encode()) == GOOD


def test_damaged_letters_never_crash_the_readers():
    """Cut, shuffle and corrupt real test letters. They are refused or read, nothing else."""
    rng = random.Random(9)
    for letter in load("develop") * 3:
        data = bytearray(letter["text"].encode())
        for _ in range(rng.randrange(1, 40)):
            data[rng.randrange(len(data))] = rng.randrange(32, 127) if rng.random() < 0.99 else rng.randrange(256)
        data = bytes(data[:rng.randrange(1, len(data))])
        try:
            text = read_letter(data)
        except Refused:
            continue
        for a in rules.read(text).values():
            assert not hasattr(a, "start") or 0 <= a.start < a.end <= len(text)


def test_repeated_characters_do_not_slow_the_patterns():
    import time
    start = time.perf_counter()
    for piece in ("1", "$1,", "LV-", "l ", "May ", "\n", "1.", ". A"):
        rules.read(GOOD + piece * ((MAX_BYTES - 100) // len(piece)))
    assert time.perf_counter() - start < 30
