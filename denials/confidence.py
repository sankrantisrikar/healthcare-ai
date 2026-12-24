"""Confidence as a count: of earlier letters with the same signs, how many values were right?"""

import json
from pathlib import Path

ACCEPT_AT = 0.97
TABLES = Path(__file__).parent / "confidence.json"


class Table:
    """signs -> [right, seen]"""

    def __init__(self, counts=None):
        self.counts = {signs: list(c) for signs, c in (counts or {}).items()}

    def add(self, signs, right):
        count = self.counts.setdefault(signs, [0, 0])
        count[0] += right
        count[1] += 1

    def look_up(self, signs):
        """(confidence, right, seen). Never-seen signs give 0.5, far below the bar."""
        right, seen = self.counts.get(signs, (0, 0))
        return (right + 1) / (seen + 2), right, seen


def load_tables():
    return {mode: Table(counts) for mode, counts in json.loads(TABLES.read_text()).items()}
