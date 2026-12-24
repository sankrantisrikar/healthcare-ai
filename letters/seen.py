"""The three known layouts. The rules and the prompt were written while looking at these."""

WHY = {
    "missing_information": ["The claim did not include the itemized bill.",
                            "We still need the referring office's details, so the claim is incomplete."],
    "prior_authorization": ["No prior authorization was on file for this service.",
                            "The service was not approved in advance, as your plan requires."],
    "timely_filing": ["We received the claim after the 180-day filing limit.",
                      "The claim was submitted late under the timely filing terms."],
    "duplicate": ["This is a duplicate of a claim we already processed.",
                  "We have already processed the same claim."],
    "not_covered": ["This service is not covered by your plan.",
                    "Your plan lists this service as an exclusion."],
    "coverage_inactive": ["Your coverage was not active on the date of service.",
                          "The member was not enrolled in the plan at that time."],
    "other_insurance": ["Our records show other insurance that pays first.",
                        "The primary insurer must process this claim before we can."],
    "other": ["The claim was sent in a currency we do not accept.",
              "The office asked us to withdraw this claim."],
}
PAYER = "Larkspur Vale Health Plan"


def header_block(v, rng):
    """A header with labels, then short paragraphs."""
    return [
        PAYER.upper(), "Claims Department", "",
        f"Letter date: {v.letter_date}",
        f"Member: {v.member_name}",
        f"Member ID: {v.member_id}",
        f"Claim number: {v.claim_number}",
        f"Service date: {v.service_date}",
        f"Billed amount: {v.billed_amount}", "",
        f"Dear {v.member_name},", "",
        f"{PAYER} has denied claim {v.claim_number}. {v.why(rng.choice(WHY[v.reason]))}", "",
        f"Denied amount: {v.denied_amount}", "",
        f"You may appeal by {v.appeal_deadline}. Send your appeal to the address on your member card."
        if v.has("appeal_deadline") else "You may appeal within 90 days of receiving this letter.", "",
        "If you believe prior authorization was obtained, include a copy with your appeal.", "",
        "Claims Department",
    ]


def narrative(v, rng):
    """Values inside sentences."""
    return [
        PAYER, f"Date: {v.letter_date}", "",
        f"Re: member {v.member_name}, member number {v.member_id}", "",
        f"We reviewed claim number {v.claim_number} for services provided on {v.service_date}.", "",
        f"The claim listed charges of {v.billed_amount}. We will not pay {v.denied_amount}. "
        f"{v.why(rng.choice(WHY[v.reason]))}", "",
        f"If you disagree, your appeal must reach us by {v.appeal_deadline}. Quote claim {v.claim_number}."
        if v.has("appeal_deadline") else f"If you disagree, write to us and quote claim {v.claim_number}.", "",
        "Sincerely,", "Member Services", "",
        f"Notice of denial. Amount not paid: {v.denied_amount}",
    ]


def notice_table(v, rng):
    """A notice with a table of dotted lines."""
    def row(label, value):
        return f"  {label} {'.' * (30 - len(label))} {value}"
    return [
        f"{PAYER}  |  NOTICE OF DENIAL", "=" * 60,
        row("Notice date", v.letter_date),
        row("Claim no.", v.claim_number),
        row("Member number", v.member_id),
        row("Date of service", v.service_date),
        row("Total billed", v.billed_amount),
        row("Amount denied", v.denied_amount),
        row("Last day to appeal", v.appeal_deadline), "=" * 60,
        f"Reason: {v.why(rng.choice(WHY[v.reason]))}", "",
        f"This notice explains why {v.denied_amount} was not paid for {v.member_name}. "
        f"To appeal, send this page with your documents. We must have your appeal by {v.appeal_deadline}.", "",
        "If other insurance paid part of this bill, send us their statement.",
    ]


LAYOUTS = {
    "header-block": (header_block, [("long", "$"), ("figures", "$")]),
    "narrative": (narrative, [("long", "$"), ("short", "$")]),
    "notice-table": (notice_table, [("figures", "$"), ("iso", "plain")]),
}
CONFUSED = {"0": "O", "1": "l", "5": "S", "8": "B", "O": "0", "l": "1", "S": "5", "B": "8", "I": "l"}


def scan(text, rng):
    """Scan-like noise: look-alike characters and lost spaces."""
    edits = []
    for c in text:
        roll = rng.random()
        if c in CONFUSED and roll < 0.04:
            c = CONFUSED[c]
        elif c == " " and roll < 0.01:
            c = ""
        edits.append(c)
    return edits
