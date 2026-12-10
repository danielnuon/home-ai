"""Rent-ledger statements, computed in code (spec 20.9 rental, 25.2; decision 232).

A lease's balance through a month is what was charged (rent ``charge`` and ``late_fee`` rows)
less what was paid (``payment`` and ``credit`` rows). Deposits (``deposit``,
``deposit_return``) are held apart and never enter the balance.
"""

import sqlite3
from dataclasses import dataclass

from aiplatform.personal.figures import Figure

CHARGED_KINDS = ("charge", "late_fee")
PAID_KINDS = ("payment", "credit")


class RentError(LookupError):
    """No such lease."""


@dataclass(frozen=True)
class RentStatement:
    """A lease's totals through a period, each a `Figure` for the lease's principal."""

    lease_id: str
    through: str
    charged: Figure
    paid: Figure
    balance: Figure


def rent_statement(conn: sqlite3.Connection, lease_id: str, through: str) -> RentStatement:
    """Totals of ``rent_ledger`` rows of ``lease_id`` with ``period <= through`` (``YYYY-MM``).

    ``charged``: sum of ``amount_cents`` of rows with kind in ``CHARGED_KINDS``, label
    ``f"Rent charged through {through}"``, formula ``f"sum of {n} charges"``. ``paid``: the same
    for ``PAID_KINDS``, label ``f"Rent paid through {through}"``, formula
    ``f"sum of {n} payments and credits"``. ``balance``: ``charged.cents - paid.cents``, label
    ``f"Rent balance through {through}"``, formula ``"charged minus paid"``, sources the sorted
    union of both. Sources are ``"rent_ledger:<id>"``. The principal of every figure is the
    lease's. A figure with no rows is zero with no sources (formula as above with ``n`` 0).

    Args:
        conn: The restricted store.
        lease_id: The lease.
        through: Last period included, ``YYYY-MM``.

    Returns:
        The statement.

    Raises:
        RentError: No lease ``lease_id``.
    """
    # Get the lease principal
    row = conn.execute("SELECT principal FROM leases WHERE id = ?", (lease_id,)).fetchone()
    if row is None:
        raise RentError(f"no lease {lease_id}")
    principal = row["principal"]

    # Get all rent_ledger rows for this lease with period <= through
    rows = conn.execute(
        "SELECT id, kind, amount_cents FROM rent_ledger "
        "WHERE lease_id = ? AND period <= ? ORDER BY id",
        (lease_id, through),
    ).fetchall()

    charged_cents = 0
    paid_cents = 0
    charged_sources: list[str] = []
    paid_sources: list[str] = []
    charged_n = 0
    paid_n = 0

    for r in rows:
        source = f"rent_ledger:{r['id']}"
        if r["kind"] in CHARGED_KINDS:
            charged_cents += r["amount_cents"]
            charged_sources.append(source)
            charged_n += 1
        elif r["kind"] in PAID_KINDS:
            paid_cents += r["amount_cents"]
            paid_sources.append(source)
            paid_n += 1

    charged_sources.sort()
    paid_sources.sort()

    charged = Figure(
        label=f"Rent charged through {through}",
        principal=principal,
        cents=charged_cents,
        formula=f"sum of {charged_n} charges",
        sources=tuple(charged_sources),
    )
    paid = Figure(
        label=f"Rent paid through {through}",
        principal=principal,
        cents=paid_cents,
        formula=f"sum of {paid_n} payments and credits",
        sources=tuple(paid_sources),
    )
    balance_cents = charged_cents - paid_cents
    all_sources = sorted(set(charged_sources) | set(paid_sources))
    balance = Figure(
        label=f"Rent balance through {through}",
        principal=principal,
        cents=balance_cents,
        formula="charged minus paid",
        sources=tuple(all_sources),
    )

    return RentStatement(
        lease_id=lease_id,
        through=through,
        charged=charged,
        paid=paid,
        balance=balance,
    )
