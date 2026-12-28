"""Tests for suggest.run permission checks before any vault or model calls."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from aiplatform.jobs.suggest import run
from aiplatform.personas import Persona
from aiplatform.tool_server.identity import DataClass


@pytest.fixture()
def atlas_persona() -> Persona:
    """Load the Atlas persona from the repo personas folder."""
    from pathlib import Path

    from aiplatform.personas import load

    return load(Path("personas/po-1-atlas.md"))


class _FailingClient:
    """An inert client that raises AssertionError on any call."""

    def candidates(self) -> dict:
        """Always fail."""
        raise AssertionError("candidates was called")

    def read(self, cls: object, rel: str) -> dict:
        """Always fail."""
        raise AssertionError("read was called")

    def suggest(self, items: list) -> dict:
        """Always fail."""
        raise AssertionError("suggest was called")


class _FailingModel:
    """An inert model that raises AssertionError on any call."""

    def complete(self, messages: list, *, max_tokens: int) -> str:
        """Always fail."""
        raise AssertionError("complete was called")


def _today() -> date:
    """Return a fixed date for tests."""
    return date(2026, 1, 2)


def _make_persona(
    *,
    class_max: DataClass = DataClass.INTERNAL,
    grants: frozenset[str] | None = None,
    atlas_persona: Persona | None = None,
) -> Persona:
    """Create a Persona from the Atlas persona with optional overrides."""
    if atlas_persona is None:
        from pathlib import Path

        from aiplatform.personas import load

        atlas_persona = load(Path("personas/po-1-atlas.md"))
    if grants is None:
        grants = atlas_persona.grants
    return replace(
        atlas_persona,
        class_max=class_max,
        grants=grants,
    )


def test_internal_persona_missing_notes_read_raises_value_error(
    atlas_persona: Persona,
) -> None:
    """A valid internal persona missing notes.read raises ValueError before any call."""
    client = _FailingClient()
    model = _FailingModel()
    persona = _make_persona(
        class_max=DataClass.INTERNAL,
        grants=atlas_persona.grants - {"notes.read"},
    )
    with pytest.raises(ValueError):
        run(client, model, persona, _today())


def test_public_persona_with_notes_read_raises_value_error(
    atlas_persona: Persona,
) -> None:
    """A public-only persona with notes.read raises ValueError before any call."""
    client = _FailingClient()
    model = _FailingModel()
    persona = _make_persona(
        class_max=DataClass.PUBLIC,
        grants=atlas_persona.grants,
    )
    with pytest.raises(ValueError):
        run(client, model, persona, _today())


def test_public_persona_missing_notes_read_raises_value_error(
    atlas_persona: Persona,
) -> None:
    """A public-only persona also missing notes.read raises ValueError before any call."""
    client = _FailingClient()
    model = _FailingModel()
    persona = _make_persona(
        class_max=DataClass.PUBLIC,
        grants=atlas_persona.grants - {"notes.read"},
    )
    with pytest.raises(ValueError):
        run(client, model, persona, _today())
