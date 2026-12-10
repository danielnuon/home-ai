"""Shared setup for the Phase 10 restricted-store tests (decision 232).

An in-memory ``personal-restricted.db`` with three principals (``me``, ``mom``, ``dad``) and
helpers that add accounts, transactions, balances and rental rows through ``Records``.
"""

import hashlib
import sqlite3
from itertools import count

from aiplatform.personal.schema import RESTRICTED_MIGRATIONS, RESTRICTED_TRACKED
from aiplatform.personal.store import Records, migrate

_rows = count(2)


def world() -> Records:
    """A fresh restricted store with principals me (self), mom and dad (parents)."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn, RESTRICTED_MIGRATIONS)
    r = Records(conn, clock=lambda: "2026-12-10T08:00:00Z", tracked=RESTRICTED_TRACKED)
    for pid, name, rel in (
        ("me", "Me", "self"),
        ("mom", "Mom", "parent"),
        ("dad", "Dad", "parent"),
    ):
        r.insert(
            "principals", {"id": pid, "display_name": name, "relationship": rel}, actor="owner"
        )
    return r


def account(r: Records, principal: str, account_id: str, kind: str = "checking") -> str:
    """Add an account with a fixed id for ``principal``."""
    values = {"id": account_id, "domain": "finance", "principal": principal,
              "institution": "Bank", "type": kind}  # fmt: skip
    return r.insert("accounts", values, actor="owner")


def txn(  # noqa: PLR0913, PLR0917 -- a transaction's fields
    r: Records, account_id: str, date: str, cents: int, payee: str = "Shop",
    category: str | None = None,
) -> str:  # fmt: skip
    """Add a transaction with a unique source row and fingerprint; returns its id."""
    row = next(_rows)
    fingerprint = hashlib.sha256(f"{account_id}|{row}".encode()).hexdigest()
    values = {"account_id": account_id, "date": date, "amount_cents": cents, "payee": payee,
              "category": category, "source_file": "s.csv", "source_row": row,
              "fingerprint": fingerprint}  # fmt: skip
    return r.insert("transactions", values, actor="import")


def balance(r: Records, account_id: str, as_of: str, cents: int) -> str:
    """Add a balance row for ``account_id`` on ``as_of``."""
    values = {"account_id": account_id, "as_of": as_of, "balance_cents": cents,
              "source_file": "s.ofx"}  # fmt: skip
    return r.insert("balances", values, actor="import")


def lease(r: Records, principal: str, rent_cents: int = 150000) -> str:
    """Add a unit and an active lease on it for ``principal``; returns the lease id."""
    unit = r.insert("units", {"principal": principal, "name": "Unit A", "address": "1 Main St"},
                    actor="owner")  # fmt: skip
    values = {"unit_id": unit, "principal": principal, "start": "2026-01-01",
              "rent_cents": rent_cents}  # fmt: skip
    return r.insert("leases", values, actor="owner")


def ledger(r: Records, lease_id: str, period: str, kind: str, cents: int) -> str:
    """Add a rent-ledger row dated the 1st of ``period``."""
    values = {"lease_id": lease_id, "period": period, "kind": kind, "amount_cents": cents,
              "date": f"{period}-01"}  # fmt: skip
    return r.insert("rent_ledger", values, actor="owner")
