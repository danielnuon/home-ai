"""Tests for fetch_inputs: read barrier, twenty-input limit and class checks.

Uses a recording fake read returning a dict with rel and text. For DataClass.INTERNAL
20 valid inputs are accepted, and 21 raise ValueError with zero calls. A restricted job
is refused even if its only input is public. A late hidden or outside path raises before
any read. Confirms the boundary permits public on public and internal on internal.
"""

from typing import Any

import pytest

from aiplatform.jobs.__main__ import fetch_inputs
from aiplatform.tool_server.identity import DataClass


class FakeClient:
    """Records each read call and returns a dict with rel and text."""

    def __init__(self) -> None:
        """Start with no recorded calls."""
        self.calls: list[tuple[DataClass, str]] = []

    def read(self, cls: DataClass, rel: str) -> dict[str, Any]:
        """Record the call and return a fake response."""
        self.calls.append((cls, rel))
        return {"rel": rel, "text": f"text-for-{rel}"}


def _make_inputs(
    count: int, cls_name: str = "public", rel: str = "notes/a.md"
) -> list[tuple[str, str]]:
    """Build a list of ``count`` input tuples."""
    return [(cls_name, rel)] * count


class TestTwentyInputLimit:
    """Twenty inputs are accepted; twenty-one raises ValueError with zero calls."""

    def test_twenty_accepted(self) -> None:
        """Twenty valid inputs for an INTERNAL job are accepted."""
        client = FakeClient()
        inputs = _make_inputs(20, "public", "notes/a.md")
        result = fetch_inputs(client, DataClass.INTERNAL, inputs)
        assert len(client.calls) == 20
        assert isinstance(result, tuple)
        assert len(result) == 20

    def test_twenty_one_raises(self) -> None:
        """Twenty-one inputs raise ValueError with zero client calls."""
        client = FakeClient()
        inputs = _make_inputs(21, "public", "notes/a.md")
        with pytest.raises(ValueError):
            fetch_inputs(client, DataClass.INTERNAL, inputs)
        assert len(client.calls) == 0


class TestRestrictedJobRefused:
    """A restricted job is refused even if its only input is public."""

    def test_restricted_job_refused(self) -> None:
        """A restricted job refuses even with a public input."""
        client = FakeClient()
        inputs = [("public", "notes/a.md")]
        with pytest.raises(ValueError):
            fetch_inputs(client, DataClass.RESTRICTED, inputs)
        assert len(client.calls) == 0


class TestLateHiddenOrOutsidePath:
    """A late hidden or outside path raises before any read."""

    def test_hidden_path_raises(self) -> None:
        """A hidden path in a late input raises before any read."""
        client = FakeClient()
        inputs = [("public", "notes/a.md"), ("public", ".hidden")]
        with pytest.raises(ValueError):
            fetch_inputs(client, DataClass.INTERNAL, inputs)
        assert len(client.calls) == 0

    def test_outside_path_raises(self) -> None:
        """An outside-path input raises before any read."""
        client = FakeClient()
        inputs = [("public", "notes/a.md"), ("public", "forbidden/../../../etc/passwd")]
        with pytest.raises(ValueError):
            fetch_inputs(client, DataClass.INTERNAL, inputs)
        assert len(client.calls) == 0


class TestClassBoundaries:
    """Confirm the boundary permits public on public and internal on internal."""

    def test_public_on_public(self) -> None:
        """Public input is permitted for a PUBLIC job."""
        client = FakeClient()
        inputs = [("public", "notes/a.md")]
        result = fetch_inputs(client, DataClass.PUBLIC, inputs)
        assert len(client.calls) == 1
        assert isinstance(result, tuple)
        assert len(result) == 1

    def test_internal_on_internal(self) -> None:
        """Internal input is permitted for an INTERNAL job."""
        client = FakeClient()
        inputs = [("internal", "notes/a.md")]
        result = fetch_inputs(client, DataClass.INTERNAL, inputs)
        assert len(client.calls) == 1
        assert isinstance(result, tuple)
        assert len(result) == 1

    def test_internal_on_public_refused(self) -> None:
        """Internal input is refused for a PUBLIC job."""
        client = FakeClient()
        inputs = [("internal", "notes/a.md")]
        with pytest.raises(ValueError):
            fetch_inputs(client, DataClass.PUBLIC, inputs)
        assert len(client.calls) == 0


class TestOrderedTuple:
    """For accepted cases require an ordered tuple of texts."""

    def test_ordered_texts(self) -> None:
        """The result is an ordered tuple of texts matching input order."""
        client = FakeClient()
        inputs = [
            ("public", "notes/a.md"),
            ("public", "notes/b.md"),
            ("public", "notes/c.md"),
        ]
        result = fetch_inputs(client, DataClass.INTERNAL, inputs)
        assert isinstance(result, tuple)
        assert result == ("text-for-notes/a.md", "text-for-notes/b.md", "text-for-notes/c.md")
