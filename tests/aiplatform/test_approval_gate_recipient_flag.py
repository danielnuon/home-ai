"""Recipient flag tests for Allowlist.flag (spec 11.6, decision 238)."""

import pytest

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.outbound import Allowlist, Entry, OutboundError
from aiplatform.approval_gate.store import open_db


@pytest.fixture
def allowlist() -> Allowlist:
    """An Allowlist over an in-memory gate.db with a fixed clock."""
    return Allowlist(open_db(":memory:"), lambda: 1_800_000_000.0)


def entry(address: str = "pat@example.org", name: str = "Pat", domain: str = "home") -> Entry:
    """An entry for the owner covering replies."""
    return Entry(address, name, domain, "owner", frozenset({"reply"}))


def test_flag_tenant_returns_flag(allowlist: Allowlist) -> None:
    """Flag tenant then flags returns the tenant flag."""
    allowlist.add(entry(), "ap_1")
    allowlist.flag("pat@example.org", "tenant")
    assert allowlist.flags(["pat@example.org"]) == {"pat@example.org": "tenant"}


def test_flag_stores_normalized_address(allowlist: Allowlist) -> None:
    """Flag ' Pat@Example.org ' with lead stores pat@example.org."""
    allowlist.add(entry(), "ap_1")
    allowlist.flag(" Pat@Example.org ", "lead")
    assert allowlist.flags(["pat@example.org"]) == {"pat@example.org": "lead"}


def test_reflag_replaces_flag(allowlist: Allowlist) -> None:
    """Re-flagging as lead replaces tenant (one row)."""
    allowlist.add(entry(), "ap_1")
    allowlist.flag("pat@example.org", "tenant")
    allowlist.flag("pat@example.org", "lead")
    assert allowlist.flags(["pat@example.org"]) == {"pat@example.org": "lead"}


def test_unknown_flag_raises(allowlist: Allowlist) -> None:
    """Unknown flag 'vip' and 'Tenant' raise OutboundError; nothing stored."""
    allowlist.add(entry(), "ap_1")
    with pytest.raises(OutboundError, match="unknown flag"):
        allowlist.flag("pat@example.org", "vip")
    with pytest.raises(OutboundError, match="unknown flag"):
        allowlist.flag("pat@example.org", "Tenant")
    assert allowlist.flags(["pat@example.org"]) == {}


def test_bad_address_raises(allowlist: Allowlist) -> None:
    """Address 'nobody' raises OutboundError."""
    allowlist.add(entry(), "ap_1")
    with pytest.raises(OutboundError, match="cannot normalize address"):
        allowlist.flag("nobody", "tenant")


def test_flagged_address_classifies_as_t3(allowlist: Allowlist) -> None:
    """A flagged allowlisted address makes classify return T3 with tenant reason."""
    allowlist.add(entry(), "ap_1")
    allowlist.flag("pat@example.org", "tenant")
    found = ("pat@example.org",)
    args = {"principal": "owner", "kind": "reply", "to": ["pat@example.org"]}
    tier = outbound.classify("mail.send", args, allowlist.lookup(found), allowlist.flags(found))
    assert tier.tier == "T3"
    assert "pat@example.org is a registered tenant" in tier.reasons


def test_empty_flags_list(allowlist: Allowlist) -> None:
    """Flags of an empty list is {}."""
    assert allowlist.flags([]) == {}
