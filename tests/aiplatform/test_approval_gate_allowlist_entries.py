"""Tests for Allowlist.entries."""

import pytest

from aiplatform.approval_gate.outbound import Allowlist, Entry
from aiplatform.approval_gate.store import open_db


@pytest.fixture
def allowlist() -> Allowlist:
    """An Allowlist over an in-memory gate.db with a fixed clock."""
    return Allowlist(open_db(":memory:"), lambda: 1_800_000_000.0)


def entry(address: str = "pat@example.org", name: str = "Pat", domain: str = "home") -> Entry:
    """An entry for the owner covering replies."""
    return Entry(address, name, domain, "owner", frozenset({"reply"}))


def test_empty_allowlist_returns_empty_list(allowlist: Allowlist) -> None:
    """Empty allowlist returns []."""
    assert allowlist.entries() == []


def test_entries_sorted_by_domain_name_address(allowlist: Allowlist) -> None:
    """Entries sorted by domain, then name, then address."""
    e1 = entry(address="alice@work.com", name="Alice", domain="work")
    e2 = entry(address="bob@work.com", name="Bob", domain="work")
    e3 = entry(address="pat@example.org", name="Pat", domain="home")
    allowlist.add(e1, "ap_1")
    allowlist.add(e2, "ap_2")
    allowlist.add(e3, "ap_3")
    result = allowlist.entries()
    assert len(result) == 3
    assert result[0] == e3
    assert result[1] == e1
    assert result[2] == e2


def test_entries_have_correct_kinds_as_frozenset(allowlist: Allowlist) -> None:
    """Each returned Entry equals the one added (kinds as a frozenset)."""
    e = Entry("carol@example.org", "Carol", "home", "owner", frozenset({"reply", "scheduling"}))
    allowlist.add(e, "ap_1")
    result = allowlist.entries()
    assert len(result) == 1
    assert result[0] == e
    assert result[0].kinds == frozenset({"reply", "scheduling"})


def test_add_same_address_twice_keeps_one(allowlist: Allowlist) -> None:
    """Add of the same address twice keeps one entry with the second entry's fields."""
    e1 = entry(address="dave@example.org", name="Dave", domain="home")
    e2 = Entry("dave@example.org", "Dave2", "work", "owner", frozenset({"reply", "scheduling"}))
    allowlist.add(e1, "ap_1")
    allowlist.add(e2, "ap_2")
    result = allowlist.entries()
    assert len(result) == 1
    assert result[0] == e2


def test_remove_goes_from_entries(allowlist: Allowlist) -> None:
    """After remove, the entry is gone from entries()."""
    e = entry(address="eve@example.org", name="Eve", domain="home")
    allowlist.add(e, "ap_1")
    assert len(allowlist.entries()) == 1
    allowlist.remove("eve@example.org")
    assert allowlist.entries() == []
