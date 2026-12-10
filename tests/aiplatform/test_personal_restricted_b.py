"""Tests for the restricted schema's principal-separation and money rules (decision 232)."""

import sqlite3
from typing import Any

import pytest

from aiplatform.personal.store import Records
from tests.aiplatform.restricted_world import account, lease, txn, world


@pytest.fixture
def r() -> Records:
    """A restricted world with one account each for me and mom."""
    rec = world()
    account(rec, "me", "m1")
    account(rec, "mom", "p1")
    return rec


def unit(r: Records, principal: str) -> str:
    """Add a unit for ``principal``."""
    return r.insert("units", {"principal": principal, "name": "U", "address": "1 St"}, actor="o")


def test_lease_must_match_unit_principal(r: Records) -> None:
    """A lease for another principal than its unit's is refused."""
    u = unit(r, "mom")
    with pytest.raises(sqlite3.IntegrityError, match="principal separation"):
        r.insert("leases", {"unit_id": u, "principal": "me", "start": "2026-01-01",
                            "rent_cents": 100}, actor="o")  # fmt: skip


def test_lease_principal_cannot_change(r: Records) -> None:
    """Moving a lease to another principal is refused."""
    lid = lease(r, "mom")
    with pytest.raises(sqlite3.IntegrityError):
        r.update("leases", lid, {"principal": "me"}, actor="o")


def test_tenant_must_match_lease(r: Records) -> None:
    """A tenant of another principal than its lease is refused; a matching one is fine."""
    lid = lease(r, "mom")
    r.insert("tenants", {"lease_id": lid, "principal": "mom", "name": "T"}, actor="o")
    with pytest.raises(sqlite3.IntegrityError):
        r.insert("tenants", {"lease_id": lid, "principal": "me", "name": "T"}, actor="o")


def test_unit_with_lease_cannot_change_principal(r: Records) -> None:
    """A unit with a lease keeps its principal."""
    lid = lease(r, "mom")
    unit_id = r.get("leases", lid)["unit_id"]  # type: ignore[index]
    with pytest.raises(sqlite3.IntegrityError):
        r.update("units", unit_id, {"principal": "me"}, actor="o")


def test_account_principal_frozen_once_it_has_transactions(r: Records) -> None:
    """Other fields and a same-value principal update still work."""
    r.update("accounts", "m1", {"principal": "dad"}, actor="o")
    r.update("accounts", "m1", {"principal": "me"}, actor="o")
    txn(r, "m1", "2026-11-01", -100)
    r.update("accounts", "m1", {"institution": "Other"}, actor="o")
    r.update("accounts", "m1", {"principal": "me"}, actor="o")
    with pytest.raises(sqlite3.IntegrityError, match="already has transactions"):
        r.update("accounts", "m1", {"principal": "mom"}, actor="o")


def test_link_on_insert_refused(r: Records) -> None:
    """A link can only be set by update."""
    other = txn(r, "p1", "2026-11-01", 500)
    values: dict[str, Any] = {"account_id": "m1", "date": "2026-11-01", "amount_cents": -500,
                              "payee": "x", "source_file": "f", "source_row": 2,
                              "fingerprint": "f" * 64, "inter_principal_link": other}  # fmt: skip
    with pytest.raises(sqlite3.IntegrityError, match="by update"):
        r.insert("transactions", values, actor="o")


@pytest.mark.parametrize(
    ("acct", "cents", "missing"),
    [("m1", 500, False), ("p1", 400, False), ("p1", 500, True)],
    ids=["same-principal", "not-opposite", "missing-target"],
)
def test_bad_links_refused(r: Records, acct: str, cents: int, missing: bool) -> None:
    """Links must join two principals with exact opposite amounts, to a row that exists."""
    account(r, "me", "m2")
    out = txn(r, "m1", "2026-11-01", -500)
    target = "nope" if missing else txn(r, "m2" if acct == "m1" else acct, "2026-11-01", cents)
    with pytest.raises(sqlite3.IntegrityError):
        r.update("transactions", out, {"inter_principal_link": target}, actor="o")


def test_good_link_both_sides_then_undo(r: Records) -> None:
    """A correct pair links; undo reverts only the newest side."""
    out = txn(r, "m1", "2026-11-01", -5000)
    inn = txn(r, "p1", "2026-11-01", 5000)
    with r.transaction():
        r.update("transactions", out, {"inter_principal_link": inn}, actor="PO-9")
        r.update("transactions", inn, {"inter_principal_link": out}, actor="PO-9")
    r.undo_last()
    assert r.get("transactions", inn)["inter_principal_link"] is None  # type: ignore[index]
    assert r.get("transactions", out)["inter_principal_link"] == inn  # type: ignore[index]


@pytest.mark.parametrize(
    ("table", "values"),
    [
        ("transactions", {"amount_cents": 0}),
        ("transactions", {"date": "2026-1-5"}),
        ("leases", {"rent_cents": 0}),
        ("leases", {"due_day": 29}),
        ("leases", {"end": "2025-12-31"}),
    ],
)
def test_money_and_date_checks(r: Records, table: str, values: dict[str, Any]) -> None:
    """Zero amounts, loose dates, zero rent, day 29 and an end before the start are refused."""
    rid = txn(r, "m1", "2026-11-01", -100) if table == "transactions" else lease(r, "me")
    with pytest.raises(sqlite3.IntegrityError):
        r.update(table, rid, values, actor="o")


def test_one_import_per_file(r: Records) -> None:
    """The same file cannot be recorded twice for one account."""
    sql = ("INSERT INTO import_batches (id, account_id, source_file, source_sha256, format,"
           " rows_read, rows_added, rows_duplicate, imported, actor)"
           " VALUES (?, 'm1', 'f', ?, 'csv', 0, 0, 0, 't', 'a')")  # fmt: skip
    r.conn.execute(sql, ("b1", "a" * 64))
    with pytest.raises(sqlite3.IntegrityError):
        r.conn.execute(sql, ("b2", "a" * 64))


def test_nested_transaction_rolls_back_outer(r: Records) -> None:
    """A failure inside an inner block undoes the outer block's writes too."""
    with pytest.raises(sqlite3.IntegrityError), r.transaction():
        txn(r, "m1", "2026-11-02", -700)
        with r.transaction():
            txn(r, "m1", "2026-11-02", 0)
    count = r.conn.execute("SELECT count(*) FROM transactions").fetchone()[0]
    assert count == 0
