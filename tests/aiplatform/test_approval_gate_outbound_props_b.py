"""Property tests for classify and entry_from_args in outbound module."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.outbound import Entry, OutboundError

ADDRESSES = st.sampled_from(["a@example.org", "b@example.org", "c@example.net", "+14155550100"])
KINDS = st.sampled_from(outbound.KINDS)
PRINCIPALS = st.sampled_from(["owner", "mom", "dad"])


def entry(address: str, principal: str, kinds: frozenset[str]) -> Entry:
    """An allowlist entry."""
    return Entry(address, "Name", "home", principal, kinds)


# 1. Oracle: classify is T2 exactly when kind is allowlistable, every recipient
#    has an entry with the same principal whose kinds include the kind, and no
#    recipient is flagged.
ALLOWLISTABLE = frozenset({"reply", "scheduling", "quote_request", "invitation"})  # literal oracle


@given(
    kind=KINDS,
    principal=PRINCIPALS,
    to=st.lists(ADDRESSES, min_size=1, max_size=3, unique=True),
    entries_dict=st.dictionaries(
        ADDRESSES,
        st.tuples(PRINCIPALS, KINDS.map(frozenset)),
    ),
    flags_dict=st.dictionaries(ADDRESSES, st.sampled_from(["tenant", "lead"])),
)
@settings(max_examples=300)
def test_classify_oracle(
    kind: str,
    principal: str,
    to: list[str],
    entries_dict: dict[str, tuple[str, frozenset[str]]],
    flags_dict: dict[str, str],
) -> None:
    """Classify is T2 exactly when the oracle conditions hold."""
    entries: dict[str, Entry] = {}
    for addr, (ent_principal, ent_kinds) in entries_dict.items():
        entries[addr] = Entry(addr, "Name", "home", ent_principal, ent_kinds)
    flags: dict[str, str] = flags_dict

    args = {"kind": kind, "principal": principal, "to": to}
    tier = outbound.classify("mail.send", args, entries, flags)

    # Oracle conditions
    kind_is_allowlistable = kind in ALLOWLISTABLE
    all_recipients_covered = all(
        addr in entries and entries[addr].principal == principal and kind in entries[addr].kinds
        for addr in to
    )
    no_recipient_flagged = all(addr not in flags for addr in to)

    expected_t2 = kind_is_allowlistable and all_recipients_covered and no_recipient_flagged

    if expected_t2:
        assert tier.tier == "T2"
    else:
        assert tier.tier == "T3"


# 2. T2 always pairs with class R and no reasons; T3 with class C and at least one reason.
@given(
    kind=KINDS,
    principal=PRINCIPALS,
    to=st.lists(ADDRESSES, min_size=1, max_size=3, unique=True),
    entries_dict=st.dictionaries(
        ADDRESSES,
        st.tuples(PRINCIPALS, KINDS.map(frozenset)),
    ),
    flags_dict=st.dictionaries(ADDRESSES, st.sampled_from(["tenant", "lead"])),
)
@settings(max_examples=300)
def test_t2_t3_class_and_reasons(
    kind: str,
    principal: str,
    to: list[str],
    entries_dict: dict[str, tuple[str, frozenset[str]]],
    flags_dict: dict[str, str],
) -> None:
    """T2 pairs with class R and empty reasons; T3 with class C and non-empty reasons."""
    entries: dict[str, Entry] = {}
    for addr, (ent_principal, ent_kinds) in entries_dict.items():
        entries[addr] = Entry(addr, "Name", "home", ent_principal, ent_kinds)
    flags: dict[str, str] = flags_dict

    args = {"kind": kind, "principal": principal, "to": to}
    tier = outbound.classify("mail.send", args, entries, flags)

    if tier.tier == "T2":
        assert tier.approval_class == "R"
        assert tier.reasons == ()
    else:
        assert tier.tier == "T3"
        assert tier.approval_class == "C"
        assert len(tier.reasons) >= 1


# 3. Adding a recipient never lowers the tier (T3 stays T3).
@given(
    kind=KINDS,
    principal=PRINCIPALS,
    to=st.lists(ADDRESSES, min_size=1, max_size=2, unique=True),
    entries_dict=st.dictionaries(
        ADDRESSES,
        st.tuples(PRINCIPALS, KINDS.map(frozenset)),
    ),
    flags_dict=st.dictionaries(ADDRESSES, st.sampled_from(["tenant", "lead"])),
)
@settings(max_examples=300)
def test_adding_recipient_never_lowers_tier(
    kind: str,
    principal: str,
    to: list[str],
    entries_dict: dict[str, tuple[str, frozenset[str]]],
    flags_dict: dict[str, str],
) -> None:
    """Adding a recipient never lowers the tier."""
    entries: dict[str, Entry] = {}
    for addr, (ent_principal, ent_kinds) in entries_dict.items():
        entries[addr] = Entry(addr, "Name", "home", ent_principal, ent_kinds)
    flags: dict[str, str] = flags_dict

    args = {"kind": kind, "principal": principal, "to": to}
    tier_before = outbound.classify("mail.send", args, entries, flags)

    # Add a new recipient
    all_addrs = ["a@example.org", "b@example.org", "c@example.net", "+14155550100"]
    for extra_addr in all_addrs:
        if extra_addr not in to:
            to_with_extra = [*to, extra_addr]
            break
    else:
        return  # all addresses already in to

    args2 = {"kind": kind, "principal": principal, "to": to_with_extra}
    tier_after = outbound.classify("mail.send", args2, entries, flags)

    # T3 should stay T3 (tier never goes down)
    if tier_before.tier == "T3":
        assert tier_after.tier == "T3"


# 4. Moving a recipient from to to bcc never changes the tier.
@given(
    kind=KINDS,
    principal=PRINCIPALS,
    to=st.lists(ADDRESSES, min_size=1, max_size=2, unique=True),
    entries_dict=st.dictionaries(
        ADDRESSES,
        st.tuples(PRINCIPALS, KINDS.map(frozenset)),
    ),
    flags_dict=st.dictionaries(ADDRESSES, st.sampled_from(["tenant", "lead"])),
)
@settings(max_examples=300)
def test_moving_to_bcc_never_changes_tier(
    kind: str,
    principal: str,
    to: list[str],
    entries_dict: dict[str, tuple[str, frozenset[str]]],
    flags_dict: dict[str, str],
) -> None:
    """Moving a recipient from to to bcc never changes the tier."""
    entries: dict[str, Entry] = {}
    for addr, (ent_principal, ent_kinds) in entries_dict.items():
        entries[addr] = Entry(addr, "Name", "home", ent_principal, ent_kinds)
    flags: dict[str, str] = flags_dict

    args = {"kind": kind, "principal": principal, "to": to}
    tier_before = outbound.classify("mail.send", args, entries, flags)

    # Move first recipient to bcc
    if to:
        to_without_first = to[1:]
        bcc_with_first = [to[0]]
        args2 = {
            "kind": kind,
            "principal": principal,
            "to": to_without_first,
            "bcc": bcc_with_first,
        }
        tier_after = outbound.classify("mail.send", args2, entries, flags)
        # Moving a recipient from to to bcc should not change the tier
        assert tier_after.tier == tier_before.tier


# 5. notice and outreach are T3 for any entries, even with every kind in every entry.
@given(
    principal=PRINCIPALS,
    to=st.lists(ADDRESSES, min_size=1, max_size=3, unique=True),
    entries_dict=st.dictionaries(
        ADDRESSES,
        st.tuples(PRINCIPALS, KINDS.map(frozenset)),
    ),
    flags_dict=st.dictionaries(ADDRESSES, st.sampled_from(["tenant", "lead"])),
)
@settings(max_examples=300)
def test_notice_outreach_always_t3(
    principal: str,
    to: list[str],
    entries_dict: dict[str, tuple[str, frozenset[str]]],
    flags_dict: dict[str, str],
) -> None:
    """Notice and outreach are always T3 regardless of entries."""
    entries: dict[str, Entry] = {}
    for addr, (ent_principal, ent_kinds) in entries_dict.items():
        entries[addr] = Entry(addr, "Name", "home", ent_principal, ent_kinds)
    flags: dict[str, str] = flags_dict

    for kind in ("notice", "outreach"):
        args = {"kind": kind, "principal": principal, "to": to}
        tier = outbound.classify("mail.send", args, entries, flags)
        assert tier.tier == "T3"


# 6. entry_from_args refuses any kinds list containing notice, outreach or other.
@given(
    address=ADDRESSES,
    principal=PRINCIPALS,
    kinds=st.lists(st.sampled_from(outbound.KINDS), min_size=1, max_size=3, unique=True),
)
@settings(max_examples=300)
def test_entry_from_args_refuses_forbidden_kinds(
    address: str, principal: str, kinds: list[str]
) -> None:
    """entry_from_args refuses kinds lists containing notice, outreach or other."""
    forbidden = {"notice", "outreach", "other"}
    if any(k in forbidden for k in kinds):
        args = {
            "address": address,
            "name": "Name",
            "domain": "home",
            "principal": principal,
            "kinds": kinds,
        }
        with pytest.raises(OutboundError):
            outbound.entry_from_args(args)
