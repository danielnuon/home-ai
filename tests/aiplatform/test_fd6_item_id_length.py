"""Tests for the shortest and longest item ids a release accepts."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
release_scope = __import__("importlib").import_module("release_scope")

SHA = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def test_shortest_ids_accepted() -> None:
    """Single-character ids 'a' and '7' are accepted."""
    for item_id in ("a", "7"):
        result = release_scope.factory_items([SHA], [(SHA, item_id, "R0")], set())
        assert len(result) == 1
        assert result[0]["item"] == item_id


def test_longest_id_accepted() -> None:
    """A 64-character id is accepted."""
    item_id = "a" * 64
    result = release_scope.factory_items([SHA], [(SHA, item_id, "R0")], set())
    assert len(result) == 1
    assert result[0]["item"] == item_id


def test_empty_id_rejected() -> None:
    """An empty string raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items([SHA], [(SHA, "", "R0")], set())


def test_id_too_long_rejected() -> None:
    """A 65-character id raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items([SHA], [(SHA, "a" * 65, "R0")], set())


def test_leading_dash_rejected() -> None:
    """An id starting with '-' raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items([SHA], [(SHA, "-a", "R0")], set())


def test_uppercase_rejected() -> None:
    """An uppercase 'A' raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items([SHA], [(SHA, "A", "R0")], set())


def test_underscore_rejected() -> None:
    """An id with underscore 'a_b' raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items([SHA], [(SHA, "a_b", "R0")], set())


def test_non_string_rejected() -> None:
    """A non-string value (int 5) raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items([SHA], [(SHA, 5, "R0")], set())
