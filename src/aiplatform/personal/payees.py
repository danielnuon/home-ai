"""A statement's payee as a name that people can read (spec 20.9)."""

import re
import unicodedata

_PROCESSOR = re.compile(r"(?:dd|ic|paypal|pp|py|sp|sq|tst)\s*\*\s*", re.IGNORECASE)
_STORE_NUMBER = re.compile(r"#\w+|\d{3,}")
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_VOWEL = re.compile(r"[AEIOUY]")
NO_NAME = "Unnamed"
"""Shown for a payee without a readable character."""


def one_line(text: str) -> str:
    """A payee without control and direction characters, on one line; `NO_NAME` if empty.

    Args:
        text: The payee as the statement has it.

    Returns:
        The text to show.
    """
    kept = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in text)
    return " ".join(kept.split()) or NO_NAME


def _quieter(word: str) -> str:
    """A shouted word with one capital; initials (``CVS``, ``AT&T``) and codes stay."""
    initials = len(word) <= 3 and not _VOWEL.search(unicodedata.normalize("NFD", word))
    return word.capitalize() if _WORD.fullmatch(word) and not initials else word


def place_name(payee: str) -> str:
    """The name to show and to count visits by, from a statement's payee.

    A card processor's prefix (``SQ *``) and a reference after ``*`` go, and so do store numbers
    after the first word. Shouted names get capitals only at the start of words.

    Args:
        payee: The payee as the statement has it.

    Returns:
        The name; the whole payee when nothing else would be left; `NO_NAME` for an empty one.
    """
    text = one_line(payee)
    bare = _PROCESSOR.sub("", text, count=1) if _PROCESSOR.match(text) else text
    first, *rest = bare.split("*")[0].split() or [text]
    name = " ".join([first, *(word for word in rest if not _STORE_NUMBER.fullmatch(word))])
    return " ".join(map(_quieter, name.split())) if name.isupper() else name
