"""The edges of the check of an approval (ob1c): only our own fixed words, and exact digests."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import outbox  # noqa: E402

BOTH = frozenset({"version", "digest"})
DIGEST = "a" * 64


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ('{"version": ' + "1" * 5_000 + "}", "not valid JSON"),
        ("[" * 50_000, "not valid JSON"),
        ("{", "not valid JSON"),
        ('{"version": 1, "version": 1}', "repeated key"),
    ],
)
def test_only_fixed_words_come_out(text: str, words: str) -> None:
    """The error is a plain ValueError with our words and no trace of Python's own."""
    with pytest.raises(ValueError) as caught:
        outbox._checked_json(text, BOTH)
    assert type(caught.value) is ValueError
    assert str(caught.value) == words
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("digest", [f'"{DIGEST}\\n"', f'"{DIGEST}a"', "5"])
def test_other_digests_are_refused(digest: str) -> None:
    """A line break, a digit too many and a number are no digest."""
    with pytest.raises(ValueError, match=r"^wrong digest$"):
        outbox._checked_json(f'{{"version": 1, "digest": {digest}}}', BOTH)


def test_a_good_approval_is_written_again() -> None:
    """Spacing and order come from us, not from the file."""
    text = f'{{ "version" : 1,  "digest": "{DIGEST}" }}'
    assert outbox._checked_json(text, BOTH) == f'{{"digest":"{DIGEST}","version":1}}\n'
