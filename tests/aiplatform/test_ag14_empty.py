"""Cover empty suggestions, refused reads and a model that makes no pick."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault.client import VaultCallError
from aiplatform.jobs.suggest import Look, parse_reply, run
from aiplatform.personas import Persona, load


@pytest.fixture()
def persona() -> Persona:
    """Load the Atlas persona from the repo personas folder."""
    return load(Path("personas/po-1-atlas.md"))


@pytest.fixture()
def today() -> date:
    """Return a fixed date for tests."""
    return date(2025, 6, 2)


@pytest.fixture()
def fake_client() -> _FakeClient:
    """A fake AivaultClient for testing without a real socket."""
    return _FakeClient()


@pytest.fixture()
def fake_model() -> _FakeModel:
    """A fake model that returns an empty suggestions reply."""
    return _FakeModel()


class _FakeClient:
    """A fake AivaultClient for testing without a real socket."""

    def __init__(self) -> None:
        """Start with no behaviour set."""
        self.candidates_result: dict[str, Any] | None = None
        self.read_result: dict[str, Any] | None = None
        self.read_error: Exception | None = None
        self.suggest_items: list[dict[str, Any]] | None = None
        self.suggest_result: dict[str, Any] | None = None

    def candidates(self) -> dict[str, Any]:
        """Return candidates or None."""
        if self.candidates_result is not None:
            return self.candidates_result
        raise VaultCallError("unavailable", "The vault service isn't answering.")

    def read(self, cls: Any, rel: str) -> dict[str, Any]:
        """Return a read result or raise."""
        if self.read_error is not None:
            raise self.read_error
        if self.read_result is not None:
            return self.read_result
        raise VaultCallError("unavailable", "The vault service isn't answering.")

    def suggest(self, items: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """Record and return a suggest result."""
        self.suggest_items = list(items)
        if self.suggest_result is not None:
            return self.suggest_result
        return {"stored": 0, "left_out": 0}


class _FakeModel:
    """A fake model that can return a custom reply."""

    def __init__(self, reply: str = '{"suggestions": []}') -> None:
        """Start with an empty suggestions reply."""
        self.calls: list[tuple] = []
        self._reply = reply

    def complete(self, messages: Sequence[dict[str, str]], *, max_tokens: int) -> str:
        self.calls.append((messages, max_tokens))
        return self._reply


def _make_look(
    *,
    rule: str = "quick_note",
    cls: str = "public",
    rel: str = "notes/one.md",
    title: str = "Buy milk",
    detail: str = "Milk is running low",
) -> Look:
    """Create a Look for testing."""
    return Look(
        rule=rule,
        cls=cls,
        rel=rel,
        title=title,
        detail=detail,
        text="Need to buy milk at the store",
    )


def test_candidates_no_rows_no_reads_no_model(
    fake_client: _FakeClient,
    fake_model: _FakeModel,
    persona: Persona,
    today: date,
) -> None:
    """candidates() returning no rows means no reads and no model call."""
    fake_client.candidates_result = {"candidates": [], "watch": ""}

    result = run(fake_client, fake_model, persona, today)

    assert result == {"stored": 0, "left_out": 0, "candidates": 0}
    assert len(fake_model.calls) == 0


def test_all_reads_raise_vault_call_error_no_model(
    fake_client: _FakeClient,
    fake_model: _FakeModel,
    persona: Persona,
    today: date,
) -> None:
    """All reads raising VaultCallError means no model call."""
    fake_client.candidates_result = {
        "candidates": [
            {
                "rule": "quick_note",
                "cls": "public",
                "rel": "notes/one.md",
                "title": "A",
                "area": "",
                "detail": "A",
            },
            {
                "rule": "watch",
                "cls": "public",
                "rel": "notes/two.md",
                "title": "B",
                "area": "",
                "detail": "B",
            },
        ],
        "watch": "",
    }
    fake_client.read_error = VaultCallError("refused", "Read denied")

    result = run(fake_client, fake_model, persona, today)

    assert result == {"stored": 0, "left_out": 0, "candidates": 2}
    assert len(fake_model.calls) == 0


def test_one_readable_note_empty_reply_model_called_once(
    fake_client: _FakeClient,
    fake_model: _FakeModel,
    persona: Persona,
    today: date,
) -> None:
    """One readable note with a valid empty reply calls model once with MAX_ANSWER_TOKENS."""
    from aiplatform.jobs.suggest import MAX_ANSWER_TOKENS

    fake_client.candidates_result = {
        "candidates": [
            {
                "rule": "quick_note",
                "cls": "public",
                "rel": "notes/one.md",
                "title": "A",
                "area": "",
                "detail": "A",
            },
        ],
        "watch": "",
    }
    fake_client.read_result = {"rel": "notes/one.md", "text": "Some note text here"}

    result = run(fake_client, fake_model, persona, today)

    assert result == {"stored": 0, "left_out": 0, "candidates": 1}
    assert len(fake_model.calls) == 1
    assert fake_model.calls[0][1] == MAX_ANSWER_TOKENS


def test_zero_candidates_no_suggest_called(
    fake_client: _FakeClient,
    fake_model: _FakeModel,
    persona: Persona,
    today: date,
) -> None:
    """Zero candidates supplied means suggest is never called."""
    fake_client.candidates_result = {"candidates": [], "watch": ""}

    result = run(fake_client, fake_model, persona, today)

    assert result == {"stored": 0, "left_out": 0, "candidates": 0}
    assert len(fake_model.calls) == 0
    assert fake_client.suggest_items is None


def test_empty_suggestions_parse_reply() -> None:
    """A reply with an empty suggestions list parses to no picks."""
    looks = [_make_look()]
    reply = '{"suggestions": []}'
    result = parse_reply(reply, looks)
    assert result == []


def test_empty_suggestions_parse_reply_no_looks() -> None:
    """A reply with an empty suggestions list parses to no picks with no looks."""
    result = parse_reply('{"suggestions": []}', [])
    assert result == []
