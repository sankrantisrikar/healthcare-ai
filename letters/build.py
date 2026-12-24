"""Shared machinery for invented letters. Layouts are in seen.py and unseen.py.

A layout is a function `layout(v, rng) -> list[str]`: paragraphs, or single lines of a header.
Inside it, `v.claim_number` and the other fields give text that remembers which field it is.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

OPEN, CLOSE, GONE = "\ue000", "\ue001", "\ue002"
SENTENCE_BREAK = re.compile(f"(?:(?<=[.!?])|(?<=[.!?]{CLOSE}))\\s+(?=[A-Z{OPEN}])")
FIELDS = ("claim_number", "member_id", "letter_date", "service_date", "billed_amount", "denied_amount",
          "appeal_deadline")
CAN_BE_MISSING = ("member_id", "service_date", "billed_amount", "denied_amount", "appeal_deadline")
REASONS = ("missing_information", "prior_authorization", "timely_filing", "duplicate", "not_covered",
           "coverage_inactive", "other_insurance", "other")
FIRST = "Avery Blake Casey Devon Ellis Frankie Harper Indigo Jules Kendall Marlow Noor Oakley Priya Quinn Rowan".split()
LAST = "Ashgrove Bellweather Corrigan Dunmore Eastlake Fernsby Glasswell Hollin Ivory Kestrel Lindqvist".split()
MONTHS = "January February March April May June July August September October November December".split()


@dataclass
class Values:
    """What a layout may print. `style` says how dates and amounts are written."""

    facts: dict
    reason: str
    member_name: str
    date_style: str = "long"
    money_style: str = "$"
    missing: str = ""
    conflict: str = ""
    other_value: object = None
    uses: dict = field(default_factory=dict)

    def __getattr__(self, name):
        if name not in FIELDS:
            raise AttributeError(name)
        self.uses[name] = self.uses.get(name, 0) + 1
        if name == self.missing:
            return GONE
        # A contradictory letter prints another value the second time.
        value = self.other_value if name == self.conflict and self.uses[name] == 2 else self.facts[name]
        return f"{OPEN}{name}|{self.write(value)}{CLOSE}"

    def has(self, name):
        return name != self.missing

    def why(self, sentence):
        """Mark the sentence that gives the reason."""
        return f"{OPEN}denial_reason|{sentence}{CLOSE}"

    def write(self, value):
        if isinstance(value, date):
            return write_date(value, self.date_style)
        if isinstance(value, int):  # cents
            amount = f"{value // 100:,}.{value % 100:02d}"
            return {"$": f"${amount}", "USD": f"USD {amount}", "plain": amount}[self.money_style]
        return value


def write_date(d, style):
    return {
        "long": f"{MONTHS[d.month - 1]} {d.day}, {d.year}",
        "short": f"{MONTHS[d.month - 1][:3]} {d.day}, {d.year}",
        "day-first-word": f"{d.day} {MONTHS[d.month - 1]} {d.year}",
        "figures": f"{d.month:02d}/{d.day:02d}/{d.year}",
        "iso": d.isoformat(),
    }[style]


def draw_fact(name, rng, facts=None):
    if name == "claim_number":
        return f"LV-{rng.randrange(10**4):04d}-{rng.randrange(10**4):04d}"
    if name == "member_id":
        return f"M{rng.randrange(10**8):08d}"
    if name == "letter_date":
        return date(2026, 1, 1) + timedelta(days=rng.randrange(330))
    if name == "service_date":
        return facts["letter_date"] - timedelta(days=rng.randrange(20, 200))
    if name == "appeal_deadline":
        return facts["letter_date"] + timedelta(days=rng.randrange(60, 181))
    if name == "billed_amount":
        return rng.randrange(8_000, 900_000)
    return facts["billed_amount"] if rng.random() < 0.4 else rng.randrange(4_000, facts["billed_amount"])


def make_letter(name, layout, styles, rng, scan):
    """One letter with its answer key. Faults are drawn at random and do not depend on the layout."""
    facts = {}
    for f in FIELDS:
        facts[f] = draw_fact(f, rng, facts)
    date_style, money_style = rng.choice(styles)
    values = Values(facts, rng.choice(REASONS), f"{rng.choice(FIRST)} {rng.choice(LAST)}", date_style, money_style)
    layout_seed = rng.random()
    text_rng = type(rng)(layout_seed)
    layout(values, text_rng)  # a trial run, to learn which fields the layout prints twice
    repeated = [f for f in FIELDS if values.uses.get(f, 0) >= 2]

    fault = rng.random()
    if fault < 0.15:
        values.missing = rng.choice(CAN_BE_MISSING)
    elif fault < 0.30 and repeated:
        values.conflict = rng.choice(repeated)
        while values.other_value in (None, facts[values.conflict]):
            values.other_value = draw_fact(values.conflict, rng, facts)
    values.uses.clear()
    paragraphs = [p for p in layout(values, type(rng)(layout_seed)) if p is not None]
    text, spans = assemble(paragraphs)

    unreadable = ""
    noisy = rng.random() < 0.5
    if noisy:
        if rng.random() < 0.3:
            unreadable = rng.choice([f for f in FIELDS if f not in (values.missing, values.conflict) and spans.get(f)])
            text = smudge(text, spans[unreadable], rng)
        text, spans = apply_edits(text, spans, scan(text, rng))
    return {"id": name, "text": text, "scanned": noisy, "truth": answer_key(values, spans, unreadable)}


def answer_key(values, spans, unreadable):
    key = {}
    for f in FIELDS:
        fact = values.facts[f]
        value = f"{fact // 100}.{fact % 100:02d}" if isinstance(fact, int) else str(fact)
        state = "stated"
        if not spans.get(f):
            state = "missing"
        elif f == values.conflict:
            state = "contradictory"
        elif f == unreadable:
            state = "unreadable"
        key[f] = {"state": state, "value": value if state == "stated" else None, "spans": spans.get(f, [])}
    key["denial_reason"] = {"state": "stated", "value": values.reason, "spans": spans["denial_reason"]}
    return key


def assemble(paragraphs, width=78):
    """Join paragraphs, drop sentences that need a missing value, take out the marks, wrap the lines."""
    text, spans, opened = "", {}, []
    for paragraph in paragraphs:
        if GONE in paragraph:
            kept = [s for s in SENTENCE_BREAK.split(paragraph) if GONE not in s]
            paragraph = " ".join(kept)
            if not kept:
                continue
        for piece in re.split(f"({OPEN}\\w+\\||{CLOSE})", paragraph):
            if piece.startswith(OPEN):
                opened.append((piece[1:-1], len(text)))
            elif piece == CLOSE:
                name, start = opened.pop()
                spans.setdefault(name, []).append([start, len(text)])
            else:
                text += piece
        text += "\n"
    return wrap(text, width), spans


def wrap(text, width):
    """Turn some spaces into line breaks. The length stays the same, so positions stay valid."""
    chars, line_start, last_space = list(text), 0, None
    for i, c in enumerate(text):
        if c == "\n":
            line_start, last_space = i + 1, None
        elif c == " " and "  " not in text[i - 1:i + 2]:
            last_space = i
        if i - line_start >= width and last_space:
            chars[last_space] = "\n"
            line_start, last_space = last_space + 1, None
    return "".join(chars)


def smudge(text, spans, rng):
    """Make one digit unreadable everywhere the value is printed."""
    count = sum(c.isdigit() for c in text[spans[0][0]:spans[0][1]])
    nth = rng.randrange(count)
    chars = list(text)
    for start, end in spans:
        places = [i for i in range(start, end) if text[i].isdigit()]
        chars[places[min(nth, len(places) - 1)]] = "#"
    return "".join(chars)


def apply_edits(text, spans, edits):
    """`edits` is one replacement string per character. Moves the spans with the text."""
    starts, out = [], ""
    for piece in edits:
        starts.append(len(out))
        out += piece
    starts.append(len(out))
    return out, {f: [[starts[a], starts[b]] for a, b in places] for f, places in spans.items()}
