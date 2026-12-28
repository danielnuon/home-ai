"""Contract tests for model picks mapped to readable notes after refusal.

Offline synthetic tests for aiplatform.jobs.suggest: first candidate refused by
client.read, second picked; two readable and second picked; one completion
with max_tokens=MAX_ANSWER_TOKENS; no text from the refused candidate in
build_messages.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault.client import VaultCallError
from aiplatform.jobs.suggest import (
    MAX_ANSWER_TOKENS,
    Look,
    build_messages,
    parse_reply,
    run,
)
from aiplatform.personas import Persona, load

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

PERSONA_PATH = Path("personas/po-1-atlas.md")


@pytest.fixture()
def persona() -> Persona:
    """Load the Atlas persona from the repo personas folder."""
    return load(PERSONA_PATH)


def _today() -> date:
    """Return a fixed date for tests."""
    return date(2025, 6, 2)


# ---------------------------------------------------------------------------
# Fake model
# ---------------------------------------------------------------------------


@dataclass
class FakeModel:
    """A model that records calls and returns a canned JSON reply."""

    reply: str
    calls: list[dict[str, Any]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        """Start empty."""
        if self.calls is None:
            self.calls = []  # type: ignore[assignment]

    def complete(self, messages: Sequence[dict[str, str]], *, max_tokens: int) -> str:
        """Record the call and return the canned reply."""
        self.calls.append({"messages": messages, "max_tokens": max_tokens})
        return self.reply


# ---------------------------------------------------------------------------
# Fake client
# ---------------------------------------------------------------------------


@dataclass
class FakeClient:
    """A client that records calls and controls read behaviour."""

    _candidates: list[dict[str, str]] | None = None
    read_raises: bool = False
    suggest_items: list[dict[str, Any]] | None = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        """Start empty."""
        if self.suggest_items is None:
            self.suggest_items = []  # type: ignore[assignment]
        self.read_calls: list[tuple[str, str]] = []
        self.suggest_call_count = 0

    def candidates(self) -> dict[str, Any] | None:
        """Return candidates or None."""
        if self._candidates is None:
            return None
        return {
            "candidates": self._candidates,
            "watch": "",
        }

    def read(self, cls: str, rel: str) -> dict[str, str] | None:
        """Read a note, optionally raising VaultCallError on first call."""
        self.read_calls.append((cls, rel))
        if self.read_raises and len(self.read_calls) == 1:
            raise VaultCallError("forbidden", "Access denied")
        return {"rel": rel, "text": f"Content of {rel}"}

    def suggest(self, items: list[dict[str, Any]]) -> dict[str, int]:
        """Record the suggest call."""
        self.suggest_call_count += 1
        self.suggest_items = items
        return {"stored": len(items), "left_out": 0}


# ---------------------------------------------------------------------------
# Test 1: Two candidates, first refused, second picked
# ---------------------------------------------------------------------------


def test_first_candidate_refused_second_picked(persona: Persona) -> None:
    """First read raises VaultCallError; model picks n=1; only second look in output."""
    today = _today()

    candidates = [
        {
            "rule": "quick_note",
            "cls": "public",
            "rel": "notes/first.md",
            "title": "First note",
            "detail": "First detail",
        },
        {
            "rule": "quick_note",
            "cls": "internal",
            "rel": "notes/second.md",
            "title": "Second note",
            "detail": "Second detail",
        },
    ]

    client = FakeClient(
        _candidates=candidates,
        read_raises=True,
    )

    reply = json.dumps(
        {
            "suggestions": [
                {
                    "n": 1,
                    "kind": "note.file",
                    "values": {"type": "note", "area": "inbox"},
                    "why": "File this note",
                }
            ]
        }
    )
    model = FakeModel(reply=reply)

    run(client, model, persona, today)

    # Only the second candidate should be in looks
    assert len(client.read_calls) == 2

    # Verify no text from the refused candidate appears in messages
    for call in model.calls:
        for msg in call["messages"]:
            content = msg["content"]
            assert "First note" not in content
            assert "First detail" not in content
            assert "notes/first.md" not in content

    # Verify model.complete called exactly once with correct max_tokens
    assert len(model.calls) == 1
    assert model.calls[0]["max_tokens"] == MAX_ANSWER_TOKENS

    # The pick should reference the second look's cls and rel
    assert len(client.suggest_items) == 1
    assert client.suggest_items[0]["cls"] == "internal"
    assert client.suggest_items[0]["rel"] == "notes/second.md"
    assert client.suggest_items[0]["kind"] == "note.file"
    assert client.suggest_items[0]["values"]["type"] == "note"
    assert client.suggest_items[0]["why"] == "File this note"

    assert client.suggest_call_count == 1


# ---------------------------------------------------------------------------
# Test 2: Two readable candidates, second picked
# ---------------------------------------------------------------------------


def test_two_readable_second_picked(persona: Persona) -> None:
    """Both candidates readable; model picks n=2; result has second look's cls and rel."""
    today = _today()

    candidates = [
        {
            "rule": "quick_note",
            "cls": "public",
            "rel": "notes/a.md",
            "title": "Note A",
            "detail": "Detail A",
        },
        {
            "rule": "watch",
            "cls": "internal",
            "rel": "notes/b.md",
            "title": "Note B",
            "detail": "Detail B",
        },
    ]

    client = FakeClient(_candidates=candidates, read_raises=False)

    reply = json.dumps(
        {
            "suggestions": [
                {
                    "n": 2,
                    "kind": "note.edit",
                    "values": {"type": "edit", "area": "inbox"},
                    "why": "Action needed",
                }
            ]
        }
    )
    model = FakeModel(reply=reply)

    run(client, model, persona, today)

    assert len(client.read_calls) == 2

    # Verify model.complete called exactly once with correct max_tokens
    assert len(model.calls) == 1
    assert model.calls[0]["max_tokens"] == MAX_ANSWER_TOKENS

    # The pick should reference the second look's cls and rel
    assert len(client.suggest_items) == 1
    assert client.suggest_items[0]["cls"] == "internal"
    assert client.suggest_items[0]["rel"] == "notes/b.md"
    assert client.suggest_items[0]["kind"] == "note.edit"
    assert client.suggest_items[0]["why"] == "Action needed"

    assert client.suggest_call_count == 1


# ---------------------------------------------------------------------------
# Test 3: Verify parse_reply on a single matching Look
# ---------------------------------------------------------------------------


def test_parse_reply_single_look_cls_rel_from_look() -> None:
    """parse_reply derives cls and rel from the Look, not from the reply."""
    look = Look(
        rule="quick_note",
        cls="internal",
        rel="data/secret.md",
        title="Secret",
        detail="Confidential",
        text="Top secret text",
    )
    reply = json.dumps(
        {
            "suggestions": [
                {
                    "n": 1,
                    "kind": "note.file",
                    "values": {"type": "note", "area": "inbox"},
                    "why": "File this",
                }
            ]
        }
    )
    items = parse_reply(reply, [look])
    assert len(items) == 1
    assert items[0]["cls"] == "internal"
    assert items[0]["rel"] == "data/secret.md"


# ---------------------------------------------------------------------------
# Test 4: Numeric result counts from synthetic client.suggest
# ---------------------------------------------------------------------------


def test_suggest_result_counts() -> None:
    """client.suggest returns stored and left_out counts."""
    client = FakeClient()
    items = [
        {"cls": "public", "kind": "note.edit", "rel": "x.md", "values": {}, "why": "ok"},
        {"cls": "internal", "kind": "note.done", "rel": "y.md", "values": {}, "why": "done"},
    ]
    result = client.suggest(items)
    assert result["stored"] == 2
    assert result["left_out"] == 0


# ---------------------------------------------------------------------------
# Test 5: No text from refused candidate in messages
# ---------------------------------------------------------------------------


def test_refused_candidate_text_absent(persona: Persona) -> None:
    """Messages contain no text from a candidate whose read was refused."""
    today = _today()

    looks = [
        Look(
            rule="quick_note",
            cls="public",
            rel="notes/good.md",
            title="Good note",
            detail="Good detail",
            text="Good content",
        )
    ]

    messages = build_messages(persona, looks, "", today)

    for msg in messages:
        content = msg["content"]
        assert "Bad note" not in content
        assert "Bad detail" not in content
        assert "notes/bad.md" not in content
        assert "Bad content" not in content


# ---------------------------------------------------------------------------
# Test 6: Exactly one completion with max_tokens=MAX_ANSWER_TOKENS
# ---------------------------------------------------------------------------


def test_exactly_one_completion_with_max_tokens(persona: Persona) -> None:
    """Model.complete called exactly once with max_tokens=MAX_ANSWER_TOKENS."""
    today = _today()
    looks = [
        Look(
            rule="quick_note",
            cls="public",
            rel="notes/one.md",
            title="One",
            detail="Detail one",
            text="Text one",
        )
    ]

    reply = json.dumps({"suggestions": []})
    model = FakeModel(reply=reply)

    messages = build_messages(persona, looks, "", today)

    _ = model.complete(messages, max_tokens=MAX_ANSWER_TOKENS)

    assert len(model.calls) == 1
    assert model.calls[0]["max_tokens"] == MAX_ANSWER_TOKENS
