"""Tests for aiplatform.jobs.__main__.fetch_inputs input-class validation and read ordering.

Each test uses a small recording fake read(cls, rel) returning a dict with text.
"""

from collections.abc import Sequence
from typing import Any

import pytest

from aiplatform.aivault.client import VaultCallError
from aiplatform.jobs.__main__ import fetch_inputs
from aiplatform.tool_server.identity import DataClass


class _FakeRead:
    """A small recording fake for AivaultClient.read(cls, rel)."""

    def __init__(self) -> None:
        """Start with zero calls."""
        self.calls: list[tuple[DataClass, str]] = []

    def __call__(self, cls: DataClass, rel: str) -> dict[str, Any]:
        """Record the call and return a dict with text."""
        self.calls.append((cls, rel))
        return {"text": f"content-of-{rel}"}


class _FakeClient:
    """A minimal client whose read is replaced by *fake*."""

    def __init__(self, fake: _FakeRead) -> None:
        """Wrap the fake read."""
        self._fake = fake

    def read(self, cls: DataClass, rel: str) -> dict[str, Any]:
        """Delegate to the fake."""
        return self._fake(cls, rel)


@pytest.fixture
def fake_read() -> _FakeRead:
    """A fresh recording fake for each test."""
    return _FakeRead()


def _make_client(fake: _FakeRead) -> _FakeClient:
    """Build a fake client whose read is *fake*."""
    return _FakeClient(fake)


def test_no_inputs_returns_empty_tuple(fake_read: _FakeRead) -> None:
    """Assert no inputs returns ()."""
    client = _make_client(fake_read)
    result = fetch_inputs(client, DataClass.INTERNAL, [])
    assert result == ()
    assert fake_read.calls == []


def test_mixed_public_internal_preserves_order_and_duplicates(fake_read: _FakeRead) -> None:
    """Mixed public/internal inputs for an internal job preserve order and duplicates."""
    client = _make_client(fake_read)
    inputs: Sequence[tuple[str, str]] = [
        ("public", "notes/a.md"),
        ("internal", "notes/b.md"),
        ("public", "notes/a.md"),
        ("internal", "notes/c.md"),
    ]
    result = fetch_inputs(client, DataClass.INTERNAL, inputs)
    assert result == (
        "content-of-notes/a.md",
        "content-of-notes/b.md",
        "content-of-notes/a.md",
        "content-of-notes/c.md",
    )
    assert fake_read.calls == [
        (DataClass.PUBLIC, "notes/a.md"),
        (DataClass.INTERNAL, "notes/b.md"),
        (DataClass.PUBLIC, "notes/a.md"),
        (DataClass.INTERNAL, "notes/c.md"),
    ]


def test_vault_call_error_propagates_unchanged(fake_read: _FakeRead) -> None:
    """VaultCallError propagates unchanged."""
    fake = _FakeRead()
    expected = VaultCallError("forbidden", "access denied")

    # Second call raises VaultCallError
    def _raise(cls: DataClass, rel: str) -> dict[str, Any]:
        fake.calls.append((cls, rel))
        if len(fake.calls) == 1:
            return {"text": "first"}
        raise expected

    class _FakeClient2:
        def read(self, cls: DataClass, rel: str) -> dict[str, Any]:
            return _raise(cls, rel)

    client = _FakeClient2()
    inputs: Sequence[tuple[str, str]] = [
        ("public", "notes/a.md"),
        ("public", "notes/b.md"),
    ]
    with pytest.raises(VaultCallError) as exc_info:
        fetch_inputs(client, DataClass.INTERNAL, inputs)
    assert fake.calls == [(DataClass.PUBLIC, "notes/a.md"), (DataClass.PUBLIC, "notes/b.md")]
    err = exc_info.value
    assert err is expected
    assert err.code == "forbidden"
    assert err.message == "access denied"


def test_public_job_with_later_internal_input_raises_value_error(fake_read: _FakeRead) -> None:
    """Public job with a later internal input raises ValueError with ZERO calls."""
    client = _make_client(fake_read)
    inputs: Sequence[tuple[str, str]] = [
        ("public", "notes/a.md"),
        ("internal", "notes/b.md"),
    ]
    with pytest.raises(ValueError):
        fetch_inputs(client, DataClass.PUBLIC, inputs)
    assert fake_read.calls == []


def test_internal_job_with_later_restricted_input_raises_value_error(fake_read: _FakeRead) -> None:
    """Internal job with a later restricted input raises ValueError with ZERO calls."""
    client = _make_client(fake_read)
    inputs: Sequence[tuple[str, str]] = [
        ("internal", "notes/a.md"),
        ("restricted", "notes/b.md"),
    ]
    with pytest.raises(ValueError):
        fetch_inputs(client, DataClass.INTERNAL, inputs)
    assert fake_read.calls == []


def test_internal_job_with_later_unknown_input_raises_value_error(fake_read: _FakeRead) -> None:
    """Internal job with a later unknown input raises ValueError with ZERO calls."""
    client = _make_client(fake_read)
    inputs: Sequence[tuple[str, str]] = [
        ("internal", "notes/a.md"),
        ("unknown", "notes/b.md"),
    ]
    with pytest.raises(ValueError):
        fetch_inputs(client, DataClass.INTERNAL, inputs)
    assert fake_read.calls == []
