"""Plant bugs one at a time and check that the tests notice.

python -m scripts.mutation_check
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ["tests/test_reading.py", "tests/test_intake.py", "tests/test_store.py", "tests/test_server.py"]
BUGS = [  # file, code, bug
    ("evidence.py", "    if len(needle) < 2:", "    if False:"),
    ("evidence.py", "if not (ENDS_NUMBER", "if True or not (ENDS_NUMBER"),
    ("evidence.py", "if len({value for _, _, value in hits}) == 1 else None", "if hits else None"),
    ("model.py", '    if not spans:\n        return Problem("rejected")',
     "    if not spans:\n        spans = [(0, 9)]"),
    ("model.py", "lowest = min(lowest, probability)", "lowest = max(lowest, probability)"),
    ("model.py", "if reason in REASONS else", "if True else"),
    ("pipeline.py", '"disagree" if len(choices) > 1', '"disagree" if len(choices) > 2'),
    ("pipeline.py", "    if conflicts or not proposals:", "    if not proposals:"),
    ("pipeline.py", "self.stop is None and self", "self"),
    ("pipeline.py", '"other" if best.value == "other" else None', "None"),
    ("confidence.py", "(right + 1) / (seen + 2)", "(right + 1) / (seen + 1)"),
    ("rules.py", "    if len({p.value for p in strong}) > 1:", "    if False:"),
    ("rules.py", 'replace(p, sign="unexplained value")', "p"),
    ("fields.py", "return values.pop() if len(values) == 1 else None", "return values.pop() if values else None"),
    ("fields.py", r'"member_id": rf"(?<!\w)M\s?({D}{{8}})(?![\w#])"', r'"member_id": rf"(?<!\w)M\s?({D}{{8}})"'),
    ("intake.py", "if len(data) > MAX_BYTES:", "if False:"),
    ("intake.py", 'c not in "\\n\\t"', "False"),
    ("store.py", "        if not spans:\n            raise Rejected(",
     "        if False:\n            raise Rejected("),
    ("store.py", 'if row["version"] != version:', "if False:"),
    ("store.py", 'status, row["value"], value)', "status, value, value)"),
    ("store.py", "BEFORE DELETE ON history", "BEFORE DELETE ON letters"),
    ("server.py", 'and origin in (None, f"http://{host}")', ""),
    ("server.py", "file.parent != STATIC or", ""),
]


def tests_pass(folder):
    command = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS]
    try:
        return subprocess.run(command, cwd=folder, capture_output=True, timeout=300).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def main():
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "repo"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".venv", ".git", "docs", "__pycache__"))
        if not tests_pass(copy):
            sys.exit("The tests fail without any bug, so nothing can be concluded.")
        missed = []
        for name, code, bug in BUGS:
            path = copy / "denials" / name
            original = path.read_text()
            if original.count(code) != 1:
                sys.exit(f"{name}: {code!r} is not in the file exactly once.")
            path.write_text(original.replace(code, bug))
            caught = not tests_pass(copy)
            path.write_text(original)
            print("caught" if caught else "MISSED", name, repr(code[:60]), flush=True)
            missed += [] if caught else [name]
    print(f"{len(BUGS) - len(missed)} of {len(BUGS)} caught")
    sys.exit(bool(missed))


if __name__ == "__main__":
    main()
