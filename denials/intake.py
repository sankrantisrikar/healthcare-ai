"""Decide whether a file is something this tool reads. Anything else is refused with a reason."""

import re

from .fields import fold

MAX_BYTES = 64 * 1024
PAYER = "Larkspur Vale Health Plan"
SIGNATURES = {b"%PDF": "a PDF", b"\x89PNG": "an image", b"\xff\xd8\xff": "an image", b"II*\x00": "an image",
              b"MM\x00*": "an image", b"PK\x03\x04": "an Office or ZIP file", b"{\\rtf": "an RTF file"}
DENIED = ("denied", "denial", "not payable", "will not be paid", "cannot be paid", "unable to pay", "not paid",
          "declined", "no payment")


class Refused(ValueError):
    """The file was not read. The message says why and what to do."""


def squash(text):
    return re.sub(r"\s+", "", fold(text))


def read_letter(data):
    if not data.strip():
        raise Refused("The file is empty. Choose a letter saved as text.")
    if len(data) > MAX_BYTES:
        raise Refused(f"The file is larger than {MAX_BYTES // 1024} KB. A letter is much smaller.")
    for signature, kind in SIGNATURES.items():
        if data.startswith(signature):
            raise Refused(f"This is {kind}. Only plain text is read. Convert the letter to text first.")
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n")
    except UnicodeDecodeError:
        raise Refused("The file is not UTF-8 text. Save the letter as UTF-8 text and try again.") from None
    if any(ord(c) < 32 and c not in "\n\t" for c in text):
        raise Refused("The file contains control characters, so it is damaged or not text.")
    squashed = squash(text)
    if squash(PAYER) not in squashed:
        raise Refused(f"This is not a letter from {PAYER}. Other payers are not supported.")
    if not any(squash(phrase) in squashed for phrase in DENIED):
        raise Refused("This does not look like a denial letter. Other letters are not supported.")
    return text
