"""Reader 1: text of the right form next to known wording. Written from the three known layouts only."""

import re
from dataclasses import dataclass, replace

from .fields import FIELDS, REASONS, find_values, fold

BEFORE = {
    "claim_number": ["claim number", "claim no", "claim"],
    "member_id": ["member id", "member number", "member"],
    "letter_date": ["letter date", "date of letter", "date of this letter", "notice date", "date"],
    "service_date": ["service date", "date of service", "services on", "services provided on", "service provided on",
                     "services you received on"],
    "billed_amount": ["billed amount", "amount billed", "total billed", "charges of", "charge of", "billed"],
    "denied_amount": ["denied amount", "amount denied", "amount not paid", "we will not pay", "not paid", "denied"],
    "appeal_deadline": ["appeal by", "appeal deadline", "appeal before", "last day to appeal", "appeal no later than",
                        "appeal must reach us by", "appeal received by"],
}
REASON_WORDS = {
    "missing_information": ["information is missing", "missing information", "did not include", "incomplete",
                            "still need"],
    "prior_authorization": ["prior authorization", "authorization number", "approved in advance", "not authorized"],
    "timely_filing": ["filing limit", "received too late", "submitted late", "after the deadline for claims",
                      "timely filing"],
    "duplicate": ["duplicate", "already processed", "same claim"],
    "not_covered": ["not covered", "not a covered", "excluded", "exclusion"],
    "coverage_inactive": ["coverage was not active", "coverage had ended", "not enrolled", "coverage ended",
                          "not active"],
    "other_insurance": ["other insurance", "another insurer", "primary insurer", "other insurer", "pays first"],
}
LABEL_DISTANCE = 45
SMALL_WORDS = re.compile(r"(?:\W|\b(?:15|was|0f|the|an|am0unt)\b)*")  # already folded: "is", "of"


@dataclass(frozen=True)
class Proposal:
    """One reader's answer for one field."""

    start: int
    end: int
    value: str
    sign: str  # rules: labelled, nearby or unexplained value. model: sure or unsure


@dataclass(frozen=True)
class Problem:
    """Why a reader has no usable answer."""

    kind: str  # missing, conflict, rejected
    proposals: tuple = ()  # the values that contradict each other


def as_pattern(phrase):
    """Match folded text, whatever happened to the spaces."""
    return re.compile(r"\s*".join(re.escape(fold(word)) for word in phrase.split()))


BEFORE = {field: [as_pattern(p) for p in phrases] for field, phrases in BEFORE.items()}
REASON_WORDS = {reason: [as_pattern(p) for p in phrases] for reason, phrases in REASON_WORDS.items()}


def read(text):
    folded = fold(text)
    answers = {}
    for kind in ("claim_number", "member_id", "date", "money"):
        fields = [f for f, k in FIELDS.items() if kind in (f, k)]
        labelled = label_values(folded, find_values(fields[0], text), fields)
        for field in fields:
            answers[field] = choose([p for f, p in labelled if f == field])
    answers["denial_reason"] = read_reason(text, folded)
    return answers


def label_values(folded, values, fields):
    """Give each value to the field whose wording ends closest before it.

    A value that no field claims may contradict one of them, so it weakens the sign of the whole kind.
    """
    labelled, previous_end = [], 0
    for start, end, value in values:
        window = folded[max(previous_end, start - LABEL_DISTANCE):start]
        best = closest_label(window, fields)
        if best:
            field, gap = best
            sign = "labelled" if SMALL_WORDS.fullmatch(gap) else "nearby"
            labelled.append((field, Proposal(start, end, value, sign)))
        previous_end = end
    explained = {p.value for _, p in labelled}
    if any(value not in explained for _, _, value in values):
        labelled = [(f, replace(p, sign="unexplained value")) for f, p in labelled]
    return labelled


def closest_label(window, fields):
    """The label that ends last. Of two that end together the longer wins: 'service date' beats 'date'."""
    matches = [(m.end(), m.end() - m.start(), field)
               for field in fields for pattern in BEFORE[field] for m in pattern.finditer(window)]
    if not matches:
        return None
    end, _, field = max(matches)
    return field, window[end:]


def choose(proposals):
    """Prefer clearly labelled values. If those disagree, there is no answer."""
    strong = [p for p in proposals if p.sign == "labelled"] or proposals
    if not strong:
        return Problem("missing")
    if len({p.value for p in strong}) > 1:
        return Problem("conflict", tuple(strong))
    return strong[0]


def sentences(text):
    """(start, end) of each sentence or separate line."""
    start = 0
    for match in re.finditer(r"(?<=[.!?])\s+(?=[A-Z])|\n\s*\n|:\s*\n|$", text):
        if text[start:match.start()].strip():
            yield start + len(text[start:]) - len(text[start:].lstrip()), match.start()
        start = match.end()


def read_reason(text, folded):
    found = {}
    for start, end in sentences(text):
        sentence = folded[start:end]
        if re.match(r"1f|y0u\s*may", sentence):  # general advice, not the decision
            continue
        for reason in REASONS:
            if any(p.search(sentence) for p in REASON_WORDS.get(reason, ())):
                found.setdefault(reason, (start, end))
    if not found:
        return Problem("missing")
    proposals = tuple(Proposal(start, end, reason, "labelled") for reason, (start, end) in found.items())
    return proposals[0] if len(proposals) == 1 else Problem("conflict", proposals)
