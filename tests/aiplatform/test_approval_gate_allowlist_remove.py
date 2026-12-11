"""Tests for Allowlist.remove."""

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


def test_remove_added_entry_returns_true_and_lookup_is_empty(allowlist: Allowlist) -> None:
    """Remove of an added entry returns True and lookup([address]) is then {}."""
    e = entry()
    allowlist.add(e, "ap_1")
    assert allowlist.remove("pat@example.org") is True
    assert allowlist.lookup(["pat@example.org"]) == {}


def test_remove_again_returns_false(allowlist: Allowlist) -> None:
    """Removing again returns False."""
    e = entry()
    allowlist.add(e, "ap_1")
    allowlist.remove("pat@example.org")
    assert allowlist.remove("pat@example.org") is False


def test_remove_normalized_address(allowlist: Allowlist) -> None:
    """remove("  Pat@Example.ORG ") removes pat@example.org (normalized first)."""
    e = entry()
    allowlist.add(e, "ap_1")
    assert allowlist.remove("  Pat@Example.ORG ") is True
    assert allowlist.lookup(["pat@example.org"]) == {}


def test_remove_invalid_address_returns_false(allowlist: Allowlist) -> None:
    """remove("not an address") returns False and leaves other entries."""
    e = entry()
    allowlist.add(e, "ap_1")
    assert allowlist.remove("not an address") is False
    assert allowlist.lookup(["pat@example.org"]) == {e.address: e}


def test_remove_one_entry_leaves_second(allowlist: Allowlist) -> None:
    """Removing one entry leaves a second one in place."""
    e1 = entry(address="pat@example.org")
    e2 = entry(address="alice@example.org", name="Alice")
    allowlist.add(e1, "ap_1")
    allowlist.add(e2, "ap_2")
    assert allowlist.remove("pat@example.org") is True
    assert allowlist.lookup(["alice@example.org"]) == {e2.address: e2}


def test_remove_sql_injection_attempt_returns_false(allowlist: Allowlist) -> None:
    """remove("pat@example.org' OR '1'='1") returns False and every entry is still there."""
    e = entry()
    allowlist.add(e, "ap_1")
    assert allowlist.remove("pat@example.org' OR '1'='1") is False
    assert allowlist.lookup(["pat@example.org"]) == {e.address: e}
