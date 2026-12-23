"""Tests for the release_scope factory_items join function."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
release_scope = __import__("importlib").import_module("release_scope")

SHA1 = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
SHA2 = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
SHA3 = "cccccccccccccccccccccccccccccccccccccccc"
SHA4 = "dddddddddddddddddddddddddddddddddddddddd"
SHA5 = "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"


def test_empty_inputs() -> None:
    """Empty commits, merges, and audits produce an empty list."""
    result = release_scope.factory_items([], [], set())
    assert result == []


def test_one_match() -> None:
    """A single commit matching a single merge returns one dict."""
    commits = [SHA1]
    merges = [(SHA1, "item-a", "R0")]
    audits: set[tuple[str, str]] = set()
    result = release_scope.factory_items(commits, merges, audits)
    assert len(result) == 1
    assert result[0] == {
        "commit": SHA1,
        "item": "item-a",
        "risk": "R0",
        "audited": False,
    }


def test_match_past_position_100() -> None:
    """A match at position 100+ is included."""
    commits = [SHA1] + [f"{'a' * 40}{i:04d}" for i in range(101)]
    # Fix: generate valid SHAs
    commits = [SHA1]
    for i in range(101):
        commits.append(f"{'a' * 36}{i:04d}")
    merges = [(commits[100], "item-x", "R1")]
    audits: set[tuple[str, str]] = set()
    result = release_scope.factory_items(commits, merges, audits)
    assert len(result) == 1
    assert result[0]["item"] == "item-x"


def test_mixed_risks() -> None:
    """Merges with R0, R1, and R2 are all preserved."""
    commits = [SHA1, SHA2, SHA3]
    merges = [
        (SHA1, "item-a", "R0"),
        (SHA2, "item-b", "R1"),
        (SHA3, "item-c", "R2"),
    ]
    audits: set[tuple[str, str]] = set()
    result = release_scope.factory_items(commits, merges, audits)
    assert len(result) == 3
    assert result[0]["risk"] == "R0"
    assert result[1]["risk"] == "R1"
    assert result[2]["risk"] == "R2"


def test_wrong_sha_same_id() -> None:
    """A merge with a different SHA but same ID does not match."""
    commits = [SHA1]
    merges = [(SHA2, "item-a", "R0")]
    audits: set[tuple[str, str]] = set()
    result = release_scope.factory_items(commits, merges, audits)
    assert result == []


def test_wrong_id_same_sha() -> None:
    """A merge with a different ID but same SHA matches by SHA."""
    commits = [SHA1]
    merges = [(SHA1, "item-b", "R0")]
    audits: set[tuple[str, str]] = set()
    result = release_scope.factory_items(commits, merges, audits)
    assert len(result) == 1
    assert result[0]["item"] == "item-b"


def test_records_outside_release_absent() -> None:
    """Merges with SHAs not in the commit span are excluded."""
    commits = [SHA1, SHA2]
    merges = [
        (SHA1, "item-a", "R0"),
        (SHA3, "item-b", "R1"),
    ]
    audits: set[tuple[str, str]] = set()
    result = release_scope.factory_items(commits, merges, audits)
    assert len(result) == 1
    assert result[0]["item"] == "item-a"


def test_audited_flag() -> None:
    """Audited is True only for exact (sha, item_id) pairs in audits."""
    commits = [SHA1, SHA2]
    merges = [
        (SHA1, "item-a", "R0"),
        (SHA2, "item-b", "R1"),
    ]
    audits = {(SHA1, "item-a")}
    result = release_scope.factory_items(commits, merges, audits)
    assert result[0]["audited"] is True
    assert result[1]["audited"] is False


def test_release_order_preserved() -> None:
    """Output follows the newest-first release order of commits."""
    commits = [SHA1, SHA2, SHA3]
    merges = [
        (SHA3, "item-c", "R0"),
        (SHA1, "item-a", "R0"),
        (SHA2, "item-b", "R0"),
    ]
    audits: set[tuple[str, str]] = set()
    result = release_scope.factory_items(commits, merges, audits)
    assert [r["item"] for r in result] == ["item-a", "item-b", "item-c"]


def test_corrupt_sha_uppercase() -> None:
    """Uppercase hex in SHA raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items(
            ["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"],
            [],
            set(),
        )


def test_corrupt_sha_wrong_length() -> None:
    """SHA with wrong length raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items(
            ["aaaa"],
            [],
            set(),
        )


def test_corrupt_id_leading_dash() -> None:
    """Item ID starting with dash raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items(
            [SHA1],
            [(SHA1, "-bad", "R0")],
            set(),
        )


def test_corrupt_risk() -> None:
    """Invalid risk class raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items(
            [SHA1],
            [(SHA1, "item-a", "R3")],
            set(),
        )


def test_duplicate_commit_sha() -> None:
    """Duplicate SHA in commits raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items(
            [SHA1, SHA1],
            [],
            set(),
        )


def test_duplicate_merge_sha() -> None:
    """Duplicate SHA in merges raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items(
            [SHA1],
            [(SHA1, "item-a", "R0"), (SHA1, "item-b", "R1")],
            set(),
        )


def test_duplicate_merge_id() -> None:
    """Duplicate item ID in merges raises ValueError."""
    with pytest.raises(ValueError):
        release_scope.factory_items(
            [SHA1, SHA2],
            [(SHA1, "item-a", "R0"), (SHA2, "item-a", "R1")],
            set(),
        )


def test_no_revert_filtering() -> None:
    """Reverted items are still included in the span."""
    commits = [SHA1, SHA2]
    merges = [
        (SHA1, "item-a", "R0"),
        (SHA2, "item-b", "R0"),
    ]
    audits: set[tuple[str, str]] = set()
    result = release_scope.factory_items(commits, merges, audits)
    assert len(result) == 2


def test_one_shot_inputs() -> None:
    """Single-element inputs work correctly."""
    commits = [SHA1]
    merges = [(SHA1, "item-a", "R0")]
    audits = {(SHA1, "item-a")}
    result = release_scope.factory_items(commits, merges, audits)
    assert len(result) == 1
    assert result[0]["audited"] is True
