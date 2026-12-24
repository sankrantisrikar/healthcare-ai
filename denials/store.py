"""Letters, their fields, and a history that can only grow."""

import json
import sqlite3
import threading
from datetime import UTC, datetime

from .evidence import locate, value_at
from .fields import FIELDS, REASONS

SCHEMA = """
CREATE TABLE IF NOT EXISTS letters (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, text TEXT NOT NULL, readers TEXT NOT NULL, received TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fields (
  letter INTEGER NOT NULL REFERENCES letters, field TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('accepted', 'waiting', 'confirmed', 'corrected', 'not stated')),
  value TEXT, start INTEGER, "end" INTEGER, reading TEXT NOT NULL, version INTEGER NOT NULL,
  PRIMARY KEY (letter, field),
  CHECK (status IN ('waiting', 'not stated') OR (value IS NOT NULL AND start IS NOT NULL)));
CREATE TABLE IF NOT EXISTS history (
  id INTEGER PRIMARY KEY, letter INTEGER NOT NULL, field TEXT NOT NULL, at TEXT NOT NULL, who TEXT NOT NULL,
  action TEXT NOT NULL, before TEXT, after TEXT);
CREATE TRIGGER IF NOT EXISTS history_no_update BEFORE UPDATE ON history
  BEGIN SELECT RAISE(ABORT, 'history cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS history_no_delete BEFORE DELETE ON history
  BEGIN SELECT RAISE(ABORT, 'history cannot be deleted'); END;
"""
SYSTEM = "automatic"


class NotFound(LookupError):
    pass


class Rejected(ValueError):
    """The decision breaks a rule. The message says which one."""


class Outdated(ValueError):
    """Somebody else decided this field first."""


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


class Store:
    def __init__(self, path=":memory:"):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def add(self, name, text, readers, readings):
        """Save a letter with its readings. Accepted values are history too."""
        with self.lock, self.db:
            letter = self.db.execute("INSERT INTO letters (name, text, readers, received) VALUES (?, ?, ?, ?)",
                                     (name, text, readers, now())).lastrowid
            for r in readings:
                status = "accepted" if r["accepted"] else "waiting"
                start, end = r["span"] or (None, None)
                self.db.execute("INSERT INTO fields VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
                                (letter, r["field"], status, r["value"], start, end, json.dumps(r)))
                action = "accepted" if r["accepted"] else "sent to review"
                self.log(letter, r["field"], SYSTEM, action, None, r["value"])
        return letter

    def log(self, letter, field, who, action, before, after):
        self.db.execute("""INSERT INTO history (letter, field, at, who, action, before, after)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""", (letter, field, now(), who, action, before, after))

    def get(self, letter):
        with self.lock:
            row = self.db.execute("SELECT * FROM letters WHERE id = ?", (letter,)).fetchone()
            if not row:
                raise NotFound("There is no letter with this number.")
            fields = self.db.execute("SELECT * FROM fields WHERE letter = ?", (letter,)).fetchall()
            history = self.db.execute("SELECT * FROM history WHERE letter = ? ORDER BY id", (letter,)).fetchall()
        fields = {f["field"]: {**dict(f), "reading": json.loads(f["reading"])} for f in fields}
        return {**dict(row), "fields": [fields[name] for name in FIELDS],
                "waiting": sum(f["status"] == "waiting" for f in fields.values()),
                "history": [dict(h) for h in history]}

    def review(self, letter, field, who, action, version, quote=None, reason=None):
        """A person confirms the value, corrects it, or says the letter does not state it."""
        if not isinstance(who, str) or not who.strip():
            raise Rejected("Enter your name first. It is saved with the decision.")
        if field not in FIELDS:
            raise NotFound("There is no such field.")
        with self.lock, self.db:
            row = self.db.execute("""SELECT f.*, l.text FROM fields f JOIN letters l ON l.id = f.letter
                                     WHERE f.letter = ? AND f.field = ?""", (letter, field)).fetchone()
            if not row:
                raise NotFound("There is no letter with this number.")
            if row["version"] != version:
                raise Outdated("Someone else decided this field in the meantime. Look at the new value first.")
            status, value, start, end = self.decision(row, field, action, quote, reason)
            self.db.execute("""UPDATE fields SET status = ?, value = ?, start = ?, "end" = ?, version = version + 1
                               WHERE letter = ? AND field = ?""", (status, value, start, end, letter, field))
            self.log(letter, field, who.strip()[:80], status, row["value"], value)
        return self.get(letter)

    def decision(self, row, field, action, quote, reason):
        if action == "confirm":
            if row["value"] is None:
                raise Rejected("There is no value to confirm. Correct it, or mark it as not stated.")
            return "confirmed", row["value"], row["start"], row["end"]
        if action == "not stated":
            return "not stated", None, None, None
        if action != "correct":
            raise Rejected("Choose confirm, correct or not stated.")
        spans = locate(quote, row["text"]) if isinstance(quote, str) else []
        if not spans:
            raise Rejected("This text is not in the letter. A value must point to its place in the letter.")
        if field == "denial_reason":
            if reason not in REASONS:
                raise Rejected("Choose one of the listed reasons.")
            return "corrected", reason, *spans[0]
        found = value_at(field, spans, row["text"])
        if not found:
            raise Rejected("The letter has this text, but it is not one clear value for this field.")
        return "corrected", found[2], found[0], found[1]

    def record(self, letter):
        """The finished record. Refused while a field still waits for a person."""
        data = self.get(letter)
        if data["waiting"]:
            raise Rejected(f"{data['waiting']} fields still wait for a person.")
        return {"letter": data["name"], "fields": {
            f["field"]: {"value": f["value"], "decided": f["status"],
                         "source": f["start"] is not None and {"start": f["start"], "end": f["end"],
                                                               "text": data["text"][f["start"]:f["end"]]} or None}
            for f in data["fields"]}}
