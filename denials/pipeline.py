"""Combine the readers and decide, for each field, whether a person must look."""

from dataclasses import asdict, dataclass

from . import model, rules
from .confidence import ACCEPT_AT
from .fields import FIELDS
from .rules import Problem, Proposal

STOPS = {
    "missing": "Nothing in the letter could be read as this field.",
    "conflict": "The letter gives two different values.",
    "disagree": "The rules and the model picked different values.",
    "other": "The reason is not on the list of known reasons.",
}


@dataclass
class Reading:
    field: str
    value: str | None
    span: tuple | None
    signs: str
    stop: str | None  # a case that always goes to a person
    confidence: float = 0.0
    right: int = 0
    seen: int = 0
    choices: tuple = ()  # every value a reader proposed, for the reviewer

    @property
    def accepted(self):
        return self.stop is None and self.confidence >= ACCEPT_AT


def read_letter(text, source=None):
    """Both readers' answers. Without a model source there is only one reader."""
    answers = {"rules": rules.read(text)}
    if source:
        answers["model"] = model.read(text, source)
    return answers


def decide(answers, table):
    """One Reading per field from one reader, or from both."""
    return [decide_field(f, [reader[f] for reader in answers.values()], table) for f in FIELDS]


def decide_field(field, answers, table):
    signs = "|".join([FIELDS[field]] + [getattr(a, "sign", None) or a.kind for a in answers])
    proposals = [a for a in answers if isinstance(a, Proposal)]
    conflicts = [p for a in answers if isinstance(a, Problem) for p in a.proposals]
    choices = tuple({p.value: (p.start, p.end, p.value) for p in reversed(proposals + conflicts)}.values())
    if conflicts or not proposals:
        return Reading(field, None, None, signs, "conflict" if conflicts else "missing", choices=choices)
    best = proposals[0]
    stop = "disagree" if len(choices) > 1 else "other" if best.value == "other" else None
    confidence, right, seen = table.look_up(signs)
    return Reading(field, best.value, (best.start, best.end), signs, stop, confidence, right, seen, choices)


def as_dict(reading):
    return {**asdict(reading), "accepted": reading.accepted, "stop_text": STOPS.get(reading.stop)}
