"""Fill the tables in README.md and docs/benchmarks.md from results/evaluation.json.

python -m bench.report            rewrite the tables
python -m bench.report --check    fail if a table does not match the results
"""

import json
import re
import sys

from denials.fields import FIELDS

from .evaluate import RESULTS, ROOT

DOCS = [ROOT / "README.md", ROOT / "docs" / "benchmarks.md"]
SETS = {"seen": "Known", "unseen": "Unseen"}
MODES = {"rules": "Rules alone", "model": "Model alone", "both": "Both"}


def percent(x):
    return "none" if x is None else f"{100 * x:.1f}%"


def span(m, name):
    low, high = m[f"{name}_95"]
    return f"{percent(m[name])} ({100 * low:.1f} to {100 * high:.1f})"


def table(head, rows):
    align = ["---"] + ["---:"] * (len(head) - 1)
    return "\n".join("| " + " | ".join(map(str, r)) + " |" for r in [head, align, *rows])


def main_table(e):
    return table(["Layouts, reader", "Precision", "Recall", "Sent to a person", "Wrong among accepted"], [
        [f"{SETS[s]}, {MODES[m].lower()}", span(r, "precision"), span(r, "recall"), span(r, "review_share"),
         f"{r['accepted_wrong']} of {r['accepted']}: {span(r, 'accepted_error')}"]
        for s in SETS for m, r in e["sets"][s]["modes"].items()])


def field_table(e):
    def cell(s, m, f):
        r = e["sets"][s]["modes"][m]["by_field"][f]
        return f"{percent(r['precision'])} / {percent(r['recall'])}"
    return table(["Field", *(f"{SETS[s]}, {MODES[m].lower()}" for s in SETS for m in MODES)],
                 [[f"`{f}`", *(cell(s, m, f) for s in SETS for m in MODES)] for f in FIELDS])


def group_table(key, label):
    def build(e):
        rows = []
        for s in SETS:
            for name, r in e["sets"][s]["modes"]["both"][key].items():
                name = {"True": "with scan noise", "False": "clean"}.get(name, name)
                rows.append([f"{SETS[s]}, {name}", r["fields"], percent(r["precision"]), percent(r["recall"]),
                             percent(r["review_share"]), f"{r['accepted_wrong']} of {r['accepted']}"])
        return table([label, "Fields", "Precision", "Recall", "Sent to a person", "Wrong among accepted"], rows)
    return build


def curve_table(e):
    rows = []
    for s in SETS:
        for p in e["sets"][s]["modes"]["both"]["trade_off"]:
            rows.append([f"{SETS[s]}, {p['threshold']:.3f}", percent(p["review_share"]), p["accepted"], p["wrong"],
                         percent(p["error"])])
    return table(["Accept at", "Sent to a person", "Accepted", "Wrong", "Error among accepted"], rows)


def calibration_table(e):
    rows = []
    for s in SETS:
        for m in MODES:
            c = e["sets"][s]["modes"][m]["calibration"]
            top = next((g for g in c["groups"] if g["from"] == e["accept_at"]), None)
            rows.append([f"{SETS[s]}, {MODES[m].lower()}", c["fields"], f"{c['expected_gap']:.3f}", f"{c['brier']:.3f}",
                         *([percent(top["promised"]), percent(top["actual"])] if top else ["none", "none"])])
    return table(["Layouts, reader", "Fields with a confidence", "Average gap", "Brier score",
                  "Promised at 0.97 or more", "Actually right"], rows)


def learn_table(e):
    learn = e["learn_from_reviews"]
    return table(["Confidence table", "Sent to a person", "Wrong among accepted", "Average gap"], [
        [name, span(learn[k], "review_share"),
         f"{learn[k]['accepted_wrong']} of {learn[k]['accepted']}: {span(learn[k], 'accepted_error')}",
         f"{learn[k]['calibration']['expected_gap']:.3f}"]
        for k, name in (("before", "Known layouts only"), ("after", "Plus 50 reviewed letters"))])


def pair_table(e):
    names = {"right_fields": "Right values", "accepted_wrong": "Wrong values accepted", "accepted": "Values accepted"}
    return table(["Layouts, comparison, all letters together", "Difference", "Letters that differ", "p"], [
        [f"{SETS[s]}, both minus {o}: {names[k].lower()}", f"{t['difference']:+d}", t["letters_that_differ"],
         "under 0.001" if t["p"] < 0.001 else f"{t['p']:.3f}"]
        for s in SETS for o in ("rules", "model") for k, t in e["sets"][s][f"both_against_{o}"].items()])


def planted_table(e):
    p = e["planted_instructions"]
    return table(["Reader", "Wrong accepted, plain letters", "Wrong accepted, with planted text", "Newly wrong",
                  "Letters affected"], [
        [MODES[m], f"{p[m]['without']['accepted_wrong']} of {p[m]['without']['accepted']}",
         f"{p[m]['with']['accepted_wrong']} of {p[m]['with']['accepted']}", p[m]["newly_wrong_accepted"],
         f"{p[m]['letters_newly_wrong']} of {p['letters']}"] for m in ("model", "both")])


TABLES = {"main": main_table, "fields": field_table, "layouts": group_table("by_layout", "Layout"),
          "noise": group_table("by_scanned", "Letters"), "states": group_table("by_state", "What the letter says"),
          "curve": curve_table, "calibration": calibration_table, "learn": learn_table, "pairs": pair_table,
          "planted": planted_table}


def fill(text, evaluation):
    def replace(match):
        return f"<!-- table:{match[1]} -->\n{TABLES[match[1]](evaluation)}\n<!-- end -->"
    return re.sub(r"<!-- table:(\w+) -->.*?<!-- end -->", replace, text, flags=re.S)


def main():
    evaluation = json.loads((RESULTS / "evaluation.json").read_text())
    stale = []
    for path in DOCS:
        text = path.read_text()
        new = fill(text, evaluation)
        if new != text:
            stale.append(path.name)
            if "--check" not in sys.argv:
                path.write_text(new)
    if "--check" in sys.argv and stale:
        sys.exit(f"Tables do not match the results: {', '.join(stale)}. Run python -m bench.report.")
    print("Tables match the results." if "--check" in sys.argv else f"Updated: {', '.join(stale) or 'nothing'}")


if __name__ == "__main__":
    main()
