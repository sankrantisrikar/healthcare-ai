"""The eight fields, and how a value is read from characters that are in the letter."""

import re
from datetime import date

FIELDS = {
    "claim_number": "id",
    "member_id": "id",
    "letter_date": "date",
    "service_date": "date",
    "billed_amount": "money",
    "denied_amount": "money",
    "appeal_deadline": "date",
    "denial_reason": "reason",
}
REASONS = {
    "missing_information": "Information is missing",
    "prior_authorization": "No prior authorization",
    "timely_filing": "Filed too late",
    "duplicate": "Duplicate claim",
    "not_covered": "Service is not covered by the plan",
    "coverage_inactive": "Coverage was not active",
    "other_insurance": "Another insurer pays first",
    "other": "Another reason",
}

# Characters a scanner confuses with digits. Folding keeps the length, so positions stay valid.
LOOKALIKES = str.maketrans({"o": "0", "l": "1", "i": "1", "|": "1", "s": "5", "b": "8"})
def fold(text):
    """Lower case, with digit look-alikes merged: 'Bi11ed' and 'Billed' become the same."""
    return text.lower().translate(LOOKALIKES)


MONTHS = {}
for number, name in enumerate(
    "january february march april may june july august september october november december".split(), start=1
):
    MONTHS[fold(name)] = MONTHS[fold(name[:3])] = number
MONTHS[fold("sept")] = 9


def _month_pattern():
    alike = {"0": "[oO0]", "1": "[iIlL1|]", "5": "[sS5]", "8": "[bB8]"}
    names = sorted(MONTHS, key=len, reverse=True)  # "march" before "mar"
    return "|".join("".join(alike.get(c, f"[{c}{c.upper()}]") for c in name) for name in names)


D = r"[0-9OolI|SB]"
MONTH = _month_pattern()
PATTERNS = {
    "claim_number": rf"(?<!\w)LV\s?-?\s?({D}{{4}})\s?-?\s?({D}{{4}})(?![\w#])",
    "member_id": rf"(?<!\w)M\s?({D}{{8}})(?![\w#])",
    "money": rf"(?<![\w#.,])(?:\$|USD)?\s?({D}{{1,3}}(?:,\s?{D}{{3}})+|{D}{{1,6}})\.({D}{{2}})(?![\d#])",
    "date": (
        rf"(?:(?<![\w#/-])(?P<y>{D}{{4}})-(?P<m>{D}{{2}})-(?P<d>{D}{{2}})"
        rf"|(?<![\w#/-])(?P<m2>{D}{{1,2}})[/-](?P<d2>{D}{{1,2}})[/-](?P<y2>{D}{{4}})"
        rf"|(?P<mon>{MONTH})\.?\s?(?P<d3>{D}{{1,2}})(?:st|nd|rd|th)?,?\s?(?P<y3>{D}{{4}})"
        rf"|(?<![\w#/-])(?P<d4>{D}{{1,2}})(?:st|nd|rd|th)?\s(?:of\s)?(?P<mon4>{MONTH})\.?,?\s(?P<y4>{D}{{4}})"
        rf")(?![\w#/])"
    ),
}
PATTERNS = {name: re.compile(pattern) for name, pattern in PATTERNS.items()}


def pattern_for(field):
    return PATTERNS.get(field) or PATTERNS[FIELDS[field]]


def digits(text):
    return re.sub(r"\D", "", fold(text))


def _value(field, match):
    if field == "claim_number":
        return f"LV-{digits(match[1])}-{digits(match[2])}"
    if field == "member_id":
        return "M" + digits(match[1])
    if FIELDS[field] == "money":
        return f"{int(digits(match[1]))}.{digits(match[2])}"
    part = {k.rstrip("234"): v for k, v in match.groupdict().items() if v}
    month = MONTHS.get(fold(part["mon"])) if "mon" in part else int(digits(part["m"]))
    try:
        return date(int(digits(part["y"])), month or 0, int(digits(part["d"]))).isoformat()
    except ValueError:
        return None


def find_values(field, text):
    """Every (start, end, value) in the text that has the form of this field."""
    found = []
    for match in pattern_for(field).finditer(text):
        value = _value(field, match)
        if value:
            start = match.start() + len(match[0]) - len(match[0].lstrip())
            found.append((start, match.end(), value))
    return found


def read_value(field, text):
    """The value, if the text holds exactly one. Two different values are not a value."""
    values = {value for _, _, value in find_values(field, text)}
    return values.pop() if len(values) == 1 else None
