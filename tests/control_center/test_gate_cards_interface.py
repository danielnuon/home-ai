"""Pins on the gate-cards interface Claude wrote (decision 247); queue tasks write bodies only."""

import hashlib
import inspect
from datetime import UTC, datetime

import pytest

from control_center.backends.gate import cards

SOURCE_PINS = {"when": "e49878e24e038ddb"}
"""sha256 prefix of the source Claude wrote."""

DOC_PINS = {
    "card": "68ddb7b6606d2ddc",
    "batch_card": "9f68038f2579e554",
    "cards": "6066aa75047bffb9",
}
"""sha256 prefix of each builder's docstring: the contract the queue's bodies meet."""


def _prefix(text: str) -> str:
    """A 16-character sha256 prefix."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@pytest.mark.parametrize("name", sorted(SOURCE_PINS))
def test_the_checked_code_is_unchanged(name: str) -> None:
    """A queue task must not rewrite what Claude wrote."""
    assert _prefix(inspect.getsource(getattr(cards, name))) == SOURCE_PINS[name]


@pytest.mark.parametrize("name", sorted(DOC_PINS))
def test_the_contracts_are_unchanged(name: str) -> None:
    """Each builder's docstring is the spec its body is written to."""
    doc = inspect.getdoc(getattr(cards, name))
    assert doc is not None and _prefix(doc) == DOC_PINS[name]


def test_the_module_doc_and_constants_are_unchanged() -> None:
    """Titles, departments and names are part of the interface."""
    assert cards.__doc__ is not None and _prefix(cards.__doc__) == "db13067a352f9397"
    assert cards.TITLES == {
        "mail.send": "Send an email",
        "calendar.invite": "Send a calendar invite",
        "messages.send": "Send a text message",
    }
    families = ("mail", "calendar", "messages", "contacts")
    assert dict.fromkeys(families, "personal") == cards.DEPARTMENTS
    assert cards.FALLBACK_EMPLOYEE == "Assistant"
    assert cards.BATCH_TITLE.format(count=3) == "Send 3 messages"


def test_when_reads_gate_seconds_as_utc() -> None:
    """None stays None; seconds become an aware UTC time."""
    assert cards.when(None) is None
    assert cards.when(0.0) == datetime(1970, 1, 1, tzinfo=UTC)
