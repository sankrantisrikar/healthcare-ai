"""Write the letter sets to data/letters. The same seeds give the same letters.

python -m letters.make            write all sets
python -m letters.make develop    write one set
"""

import json
import random
import sys
from pathlib import Path

from . import seen
from .build import make_letter

DATA = Path(__file__).parent.parent / "data" / "letters"
SETS = {  # name: (group, letters per layout, seed)
    "develop": ("seen", 20, 1),
    "fit": ("seen", 40, 2),
    "seen": ("seen", 40, 3),
    "unseen": ("unseen", 30, 4),
}


def group(name):
    if name == "seen":
        return seen.LAYOUTS, seen.scan
    from . import unseen
    return unseen.LAYOUTS, unseen.scan


def make_set(name):
    where, count, seed = SETS[name]
    layouts, scan = group(where)
    letters = []
    for layout, (function, styles) in layouts.items():
        rng = random.Random(f"{seed}:{layout}")
        letters += [{"layout": layout, **make_letter(f"{name}-{layout}-{i:02d}", function, styles, rng, scan)}
                    for i in range(1, count + 1)]
    return letters


def load(name):
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text().splitlines()]


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or SETS:
        letters = make_set(name)
        (DATA / f"{name}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in letters))
        print(f"{name}: {len(letters)} letters")


if __name__ == "__main__":
    main()
