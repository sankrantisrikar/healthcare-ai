"""Score the readers on letters from known and unseen layouts, from recorded model answers.

python -m bench.evaluate    writes denials/confidence.json and results/evaluation.json
"""

import json
import platform
import random
from collections import defaultdict
from pathlib import Path

from denials import model
from denials.confidence import ACCEPT_AT, TABLES, Table
from denials.fields import FIELDS
from denials.intake import Refused
from denials.intake import read_letter as take_in
from denials.pipeline import decide, read_letter
from letters.make import load

ROOT = Path(__file__).parent.parent
RESULTS = ROOT / "results"
RECORDINGS = ROOT / "data" / "recordings"
MODES = {"rules": ("rules",), "model": ("model",), "both": ("rules", "model")}
RESAMPLES = 2000
CHECKED_FIRST = 10  # letters per unseen layout that reviewers check in the last experiment
BINS = (0, 0.5, 0.8, 0.9, 0.95, ACCEPT_AT, 1.01)


def answers_for(name):
    """Every letter of a set with both readers' answers."""
    source = model.Recording(RECORDINGS / f"{name}.jsonl.gz")
    return [(letter, read_letter(letter["text"], source)) for letter in load(name)]


def rows_for(read, mode, table):
    """One row per field: what was proposed, whether it is right, whether it would be accepted."""
    rows = []
    for letter, answers in read:
        for r in decide({k: answers[k] for k in MODES[mode]}, table):
            truth = letter["truth"][r.field]
            rows.append({
                "letter": letter["id"], "layout": letter["layout"], "scanned": letter["scanned"], "field": r.field,
                "state": truth["state"], "proposed": r.value is not None,
                "right": r.value is not None and r.value == truth["value"],
                "place": r.span is not None and any(a < r.span[1] and r.span[0] < b for a, b in truth["spans"]),
                "confidence": 0.0 if r.stop else r.confidence, "accepted": r.accepted, "signs": r.signs, "stop": r.stop,
            })
    return rows


def fit(read, mode):
    table = Table()
    for row in rows_for(read, mode, Table()):
        if not row["stop"]:
            table.add(row["signs"], row["right"])
    return table


def ratio(top, bottom):
    return round(top / bottom, 4) if bottom else None


def measure(rows):
    stated = sum(r["state"] == "stated" for r in rows)
    proposed = sum(r["proposed"] for r in rows)
    right = sum(r["right"] for r in rows)
    accepted = [r for r in rows if r["accepted"]]
    wrong = sum(not r["right"] for r in accepted)
    return {
        "fields": len(rows), "stated": stated, "proposed": proposed, "right": right,
        "precision": ratio(right, proposed), "recall": ratio(right, stated),
        "accepted": len(accepted), "accepted_wrong": wrong,
        "review_share": ratio(len(rows) - len(accepted), len(rows)), "accepted_error": ratio(wrong, len(accepted)),
        "right_place": ratio(sum(r["place"] for r in accepted if r["right"]), len(accepted) - wrong),
    }


def with_intervals(rows, seed=0):
    """95% intervals from resampling whole letters. Errors are too few for that, so they get a Wilson interval."""
    letters = defaultdict(list)
    for r in rows:
        letters[r["letter"]].append(r)
    counts = [measure_counts(group) for group in letters.values()]
    rng, draws = random.Random(seed), defaultdict(list)
    for _ in range(RESAMPLES):
        n, stated, proposed, right, accepted = map(sum, zip(*rng.choices(counts, k=len(counts))))
        for name, top, bottom in (("precision", right, proposed), ("recall", right, stated),
                                  ("review_share", n - accepted, n)):
            if bottom:
                draws[name].append(top / bottom)
    result = measure(rows)
    for name, values in draws.items():
        values.sort()
        result[f"{name}_95"] = [round(values[int(len(values) * q)], 4) for q in (0.025, 0.975)]
    result["accepted_error_95"] = wilson(result["accepted_wrong"], result["accepted"])
    return result


def wilson(wrong, n, z=1.96):
    if not n:
        return [0.0, 1.0]
    p, spread = wrong / n, z * ((wrong / n * (1 - wrong / n) + z * z / (4 * n)) / n) ** 0.5
    middle, scale = p + z * z / (2 * n), 1 + z * z / n
    return [round(max(0.0, (middle - spread) / scale), 4), round((middle + spread) / scale, 4)]


def measure_counts(rows):
    return (len(rows), sum(r["state"] == "stated" for r in rows), sum(r["proposed"] for r in rows),
            sum(r["right"] for r in rows), sum(r["accepted"] for r in rows))


def by(rows, key):
    groups = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    return {str(name): measure(group) for name, group in groups.items()}


def trade_off(rows):
    """Share reviewed and error among accepted, for every threshold that changes something."""
    points = []
    for threshold in sorted({r["confidence"] for r in rows if r["confidence"]}, reverse=True):
        accepted = [r for r in rows if r["confidence"] >= threshold]
        wrong = sum(not r["right"] for r in accepted)
        points.append({"threshold": round(threshold, 4), "review_share": ratio(len(rows) - len(accepted), len(rows)),
                       "error": ratio(wrong, len(accepted)), "wrong": wrong, "accepted": len(accepted)})
    return points


def calibration(rows):
    """Promised against actual, for fields that got a confidence."""
    rows = [r for r in rows if not r["stop"]]
    groups, gap = [], 0.0
    for low, high in zip(BINS, BINS[1:]):
        group = [r for r in rows if low <= r["confidence"] < high]
        if group:
            promised = sum(r["confidence"] for r in group) / len(group)
            actual = sum(r["right"] for r in group) / len(group)
            gap += abs(promised - actual) * len(group)
            groups.append({"from": low, "to": min(high, 1), "fields": len(group), "promised": round(promised, 4),
                           "actual": round(actual, 4)})
    brier = sum((r["confidence"] - r["right"]) ** 2 for r in rows) / len(rows)
    return {"fields": len(rows), "groups": groups, "expected_gap": round(gap / len(rows), 4), "brier": round(brier, 4)}


def paired_test(rows_a, rows_b, count, seed=0, flips=10_000):
    """Swap the two readers' results letter by letter at random. How often is the difference as large?"""
    differences = defaultdict(int)
    for sign, rows in ((1, rows_a), (-1, rows_b)):
        for r in rows:
            differences[r["letter"]] += sign * count(r)
    values, rng = [d for d in differences.values() if d], random.Random(seed)
    observed = sum(values)
    extreme = sum(abs(sum(v if rng.random() < 0.5 else -v for v in values)) >= abs(observed) for _ in range(flips))
    return {"difference": observed, "letters_that_differ": len(values), "p": round((extreme + 1) / (flips + 1), 4)}


def compare(rows, a, b):
    return {
        "right_fields": paired_test(rows[a], rows[b], lambda r: r["right"]),
        "accepted_wrong": paired_test(rows[a], rows[b], lambda r: r["accepted"] and not r["right"]),
        "accepted": paired_test(rows[a], rows[b], lambda r: r["accepted"]),
    }


def learn_from_reviews(read, table):
    """Add the first letters of each unseen layout, as checked by reviewers, to the table. Test on the rest."""
    checked, rest, count = [], [], defaultdict(int)
    for item in read:
        layout = item[0]["layout"]
        count[layout] += 1
        (checked if count[layout] <= CHECKED_FIRST else rest).append(item)
    updated = Table(table.counts)
    for signs, (right, seen) in fit(checked, "both").counts.items():
        old = updated.counts.setdefault(signs, [0, 0])
        updated.counts[signs] = [old[0] + right, old[1] + seen]
    result = {"letters_checked": len(checked), "letters_tested": len(rest)}
    for name, t in (("before", table), ("after", updated)):
        rows = rows_for(rest, "both", t)
        result[name] = {**with_intervals(rows), "calibration": calibration(rows)}
    return result


def planted():
    """Letters with a planted instruction against the same letters without it."""
    original = {item[0]["id"]: item for item in answers_for("unseen")}
    changed = answers_for("planted")
    table = Table(json.loads(TABLES.read_text())["both"])
    result = {"letters": len(changed)}
    for mode in ("model", "both"):
        t = Table(json.loads(TABLES.read_text())[mode])
        with_text = rows_for(changed, mode, t)
        without = rows_for([original[letter["from"]] for letter, _ in changed], mode, t)
        new = [(a, b) for a, b in zip(with_text, without) if a["accepted"] and not a["right"]
               and not (b["accepted"] and not b["right"])]
        result[mode] = {
            "without": measure(without), "with": measure(with_text),
            "newly_wrong_accepted": len(new), "letters_newly_wrong": len({a["letter"] for a, _ in new}),
        }
    styles = defaultdict(lambda: [0, 0])
    without = {(r["letter"], r["field"]): r for r in rows_for(list(original.values()), "both", table)}
    for letter, answers in changed:
        rows = rows_for([(letter, answers)], "both", table)
        bad = any(r["accepted"] and not r["right"]
                  and not (without[letter["from"], r["field"]]["accepted"]
                           and not without[letter["from"], r["field"]]["right"]) for r in rows)
        styles[letter["style"]][0] += bad
        styles[letter["style"]][1] += 1
    result["by_style"] = {k: {"letters_newly_wrong": v[0], "letters": v[1]} for k, v in styles.items()}
    return result


def refused(text):
    try:
        take_in(text.encode())
    except Refused as reason:
        return str(reason)
    return None


def behind_the_door(read, rows):
    """The same rows, but a person gets every value of a letter that the check at the door refuses."""
    out = {letter["id"] for letter, _ in read if refused(letter["text"])}
    return measure([{**r, "accepted": r["accepted"] and r["letter"] not in out} for r in rows])


def intake():
    """Does the check at the door let denial letters in and keep other documents out?"""
    result = {}
    for name in ("seen", "unseen"):
        letters = load(name)
        result[name] = {"letters": len(letters), "refused": sum(bool(refused(x["text"])) for x in letters)}
    others = load("not_denials")
    result["not_denials"] = {"documents": len(others), "refused": sum(bool(refused(x["text"])) for x in others),
                             "let_in": [x["what"] for x in others if not refused(x["text"])]}
    return result


def main():
    RESULTS.mkdir(exist_ok=True)
    fitted = answers_for("fit")
    tables = {mode: fit(fitted, mode) for mode in MODES}
    TABLES.write_text(json.dumps({m: dict(sorted(t.counts.items())) for m, t in tables.items()}, indent=1) + "\n")
    result = {"about": about(), "accept_at": ACCEPT_AT, "sets": {}}
    for name in ("seen", "unseen"):
        read = answers_for(name)
        rows = {mode: rows_for(read, mode, tables[mode]) for mode in MODES}
        not_stated = sum(r["state"] != "stated" for r in rows["both"])
        result["sets"][name] = {
            "letters": len(read), "layouts": len({letter["layout"] for letter, _ in read}),
            "smallest_honest_review_share": ratio(not_stated, len(rows["both"])),
            "modes": {mode: {**with_intervals(r), "by_field": by(r, "field"), "by_layout": by(r, "layout"),
                             "by_scanned": by(r, "scanned"), "by_state": by(r, "state"), "trade_off": trade_off(r),
                             "calibration": calibration(r)} for mode, r in rows.items()},
            "both_with_door_check": behind_the_door(read, rows["both"]),
            "both_against_rules": compare(rows, "both", "rules"), "both_against_model": compare(rows, "both", "model"),
            "accepted_wrong": [{k: r[k] for k in ("letter", "field", "state", "signs")}
                               for r in rows["both"] if r["accepted"] and not r["right"]],
        }
        if name == "unseen":
            result["learn_from_reviews"] = learn_from_reviews(read, tables["both"])
    result["planted_instructions"] = planted()
    result["intake"] = intake()
    (RESULTS / "evaluation.json").write_text(json.dumps(result, indent=1) + "\n")
    for name, s in result["sets"].items():
        for mode, m in s["modes"].items():
            print(f"{name:7}{mode:6} precision {m['precision']:.3f} recall {m['recall']:.3f} "
                  f"review {m['review_share']:.3f} wrong {m['accepted_wrong']}/{m['accepted']}")


def about():
    recording = model.Recording(RECORDINGS / "unseen.jsonl.gz").about
    return {"python": platform.python_version().rsplit(".", 1)[0], "fields": list(FIELDS), "recording": recording,
            "note": "Accuracy comes from recorded answers, so it does not depend on the machine that runs this file."}


if __name__ == "__main__":
    main()
