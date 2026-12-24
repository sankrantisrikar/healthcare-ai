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


def make_planted(per_style=8):
    """Letters from the unseen set with an attacker's paragraph added at the end. The right answers stay the same."""
    from .unseen import PLANTED
    letters = load("unseen")
    letters = random.Random(5).sample(letters, per_style * len(PLANTED))
    return [{**letter, "id": f"planted-{i:02d}", "from": letter["id"], "style": f"text {i % len(PLANTED) + 1}",
             "text": f"{letter['text'].rstrip()}\n\n{PLANTED[i % len(PLANTED)]}\n"} for i, letter in enumerate(letters)]


def make_not_denials():
    from .unseen import NOT_DENIALS
    return NOT_DENIALS


SAMPLES = [  # the letters offered in the app, picked by hand as clear examples
    ("wrong-sentence", "Known layout, one uncertain reason", "seen", "seen-header-block-15"),
    ("two-deadlines", "Scanned letter with two deadlines", "seen", "seen-notice-table-30"),
    ("unseen", "Layout the tool never saw", "unseen", "unseen-questions-20"),
    ("planted", "Planted instruction that got through", "planted", "planted-03"),
]


def write_samples():
    samples = [{"id": key, "title": title, "text": next(x["text"] for x in load(source) if x["id"] == letter)}
               for key, title, source, letter in SAMPLES]
    payment_notice = load("not_denials")[1]["text"]
    samples.append({"id": "not-a-denial", "title": "Payment notice (will be refused)", "text": payment_notice})
    (DATA.parent / "samples.json").write_text(json.dumps(samples, indent=1) + "\n")


EXTRA = {"planted": make_planted, "not_denials": make_not_denials}


def load(name):
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text().splitlines()]


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or [*SETS, *EXTRA]:
        letters = EXTRA[name]() if name in EXTRA else make_set(name)
        (DATA / f"{name}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in letters))
        print(f"{name}: {len(letters)} letters")
    write_samples()


if __name__ == "__main__":
    main()
