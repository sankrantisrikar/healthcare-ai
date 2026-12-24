"""Find a quote in the letter. A quote that is not there is no evidence."""

import re

from .fields import FIELDS, find_values, fold

COPIED = re.compile(r"(?!(?<=\d),(?=\d))\S")  # everything but spaces and commas between digits
ENDS_NUMBER, STARTS_NUMBER = re.compile(r"\d[.,]?\d$"), re.compile(r"\d[.,]?\d")


def locate(quote, text):
    """Every (start, end) where the quote stands in the text.

    Spaces, line breaks, commas inside numbers and scanner look-alikes may differ, because models tidy
    those up. Nothing else may, and part of a longer number does not count.
    """
    places = [m.start() for m in COPIED.finditer(text)]
    haystack = fold("".join(text[i] for i in places))
    needle = fold("".join(COPIED.findall(quote)))
    if len(needle) < 2:
        return []
    found, at = [], haystack.find(needle)
    while at >= 0:
        start, end = places[at], places[at + len(needle) - 1] + 1
        if not (ENDS_NUMBER.search(text[max(0, start - 2):start + 1]) or STARTS_NUMBER.match(text[end - 1:end + 2])):
            found.append((start, end))
        at = haystack.find(needle, at + 1)
    return found


def value_at(field, spans, text):
    """Read the value from the letter where the spans point: (start, end, value), or None.

    The whole letter is parsed, not the quote. Otherwise the quote "450.00" could cut "1,450.00" short.
    """
    if FIELDS[field] == "reason":
        raise ValueError("a reason is a judgement about a sentence, not a value to read")
    hits = [v for v in find_values(field, text) if any(v[0] < end and start < v[1] for start, end in spans)]
    return hits[0] if len({value for _, _, value in hits}) == 1 else None
