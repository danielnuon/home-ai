"""Tests for inter-principal transfer pairing and labeling (spec 20.4, decision 232)."""

import sqlite3

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.store import Records
from aiplatform.personal.transfers import find_pairs, label_transfers, link_pair
from tests.aiplatform.restricted_world import account, txn, world


def accounts(r: Records) -> None:
    """The Owner has two accounts; each parent has one."""
    account(r, "me", "m1")
    account(r, "me", "m2")
    account(r, "mom", "p1")
    account(r, "dad", "d1")


def link_of(r: Records, tid: str) -> str | None:
    """A transaction's inter-principal link."""
    return r.get("transactions", tid)["inter_principal_link"]  # type: ignore[index]


@pytest.fixture
def r() -> Records:
    """A restricted world with four accounts."""
    rec = world()
    accounts(rec)
    return rec


def test_owner_pays_parent_links_both_sides(r: Records) -> None:
    """A payment out of the Owner's account and into Mom's is one pair, linked both ways."""
    out = txn(r, "m1", "2026-11-03", -5000)
    inn = txn(r, "p1", "2026-11-04", 5000)
    assert label_transfers(r, actor="PO-9") == [(out, inn)]
    assert link_of(r, out) == inn
    assert link_of(r, inn) == out
    assert len(r.history("transactions", out)) == 2
    assert len(r.history("transactions", inn)) == 2


@pytest.mark.parametrize(
    ("in_account", "in_cents", "in_date", "paired"),
    [
        ("m2", 5000, "2026-11-03", False),  # same principal
        ("p1", 5001, "2026-11-03", False),  # one cent off
        ("p1", 5000, "2026-11-07", False),  # four days apart
        ("p1", 5000, "2026-11-06", True),  # three days apart
        ("p1", 5000, "2026-10-31", True),  # three days before
    ],
)
def test_pair_rules(r: Records, in_account: str, in_cents: int, in_date: str, paired: bool) -> None:
    """Different principals, exact opposite amounts, at most window_days apart."""
    out = txn(r, "m1", "2026-11-03", -5000)
    inn = txn(r, in_account, in_date, in_cents)
    assert find_pairs(r.conn, window_days=3) == ([(out, inn)] if paired else [])


def test_closest_date_then_smaller_id(r: Records) -> None:
    """The closer incoming row wins; on equal distance the smaller id wins."""
    out = txn(r, "m1", "2026-11-10", -5000)
    txn(r, "p1", "2026-11-13", 5000)
    near = txn(r, "d1", "2026-11-11", 5000)
    assert find_pairs(r.conn) == [(out, near)]
    r2 = world()
    accounts(r2)
    out2 = txn(r2, "m1", "2026-11-10", -5000)
    a = txn(r2, "p1", "2026-11-11", 5000)
    b = txn(r2, "d1", "2026-11-09", 5000)
    assert find_pairs(r2.conn) == [(out2, min(a, b))]


def test_each_transaction_in_one_pair(r: Records) -> None:
    """Two payments out and one in give one pair, for the earlier payment."""
    first = txn(r, "m1", "2026-11-01", -5000)
    txn(r, "m1", "2026-11-02", -5000)
    inn = txn(r, "p1", "2026-11-02", 5000)
    assert find_pairs(r.conn) == [(first, inn)]


def test_second_run_links_nothing(r: Records) -> None:
    """Linked rows are no longer candidates."""
    txn(r, "m1", "2026-11-03", -5000)
    txn(r, "p1", "2026-11-03", 5000)
    assert len(label_transfers(r, actor="PO-9")) == 1
    assert label_transfers(r, actor="PO-9") == []


def test_bad_pair_rolls_back_both_sides(r: Records) -> None:
    """A same-principal link is refused and neither row stays linked."""
    out = txn(r, "m1", "2026-11-03", -5000)
    inn = txn(r, "m2", "2026-11-03", 5000)
    with pytest.raises(sqlite3.IntegrityError):
        link_pair(r, out, inn, actor="PO-9")
    assert link_of(r, out) is None
    assert link_of(r, inn) is None


def test_no_transactions(r: Records) -> None:
    """An empty register has no pairs."""
    assert find_pairs(r.conn) == []


@settings(max_examples=100, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["m1", "p1", "d1"]),
            st.integers(1, 20),
            st.sampled_from([-5000, 5000, -1200, 1200]),
        ),
        max_size=20,
    )
)
def test_links_are_symmetric_and_separate(rows: list[tuple[str, int, int]]) -> None:
    """Every link points back, joins two principals and opposite amounts, once per row."""
    r = world()
    accounts(r)
    for acct, day, cents in rows:
        txn(r, acct, f"2026-11-{day:02d}", cents)
    pairs = label_transfers(r, actor="PO-9")
    ids = [t for pair in pairs for t in pair]
    assert len(ids) == len(set(ids))
    principal = {"m1": "me", "p1": "mom", "d1": "dad"}
    for out_id, in_id in pairs:
        a, b = r.get("transactions", out_id), r.get("transactions", in_id)
        assert a is not None
        assert b is not None
        assert a["inter_principal_link"] == in_id
        assert b["inter_principal_link"] == out_id
        assert a["amount_cents"] == -b["amount_cents"] < 0
        assert principal[a["account_id"]] != principal[b["account_id"]]
