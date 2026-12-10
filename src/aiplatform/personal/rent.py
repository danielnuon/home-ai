"""Rent-ledger statements, computed in code (spec 20.9 rental, 25.2; decision 232).

A lease's balance through a month is what was charged (rent ``charge`` and ``late_fee`` rows)
less what was paid (``payment`` and ``credit`` rows). Deposits (``deposit``,
``deposit_return``) are held apart and never enter the balance.
"""

import sqlite3
from dataclasses import dataclass
from typing import NoReturn

from aiplatform.personal.figures import Figure

CHARGED_KINDS = ("charge", "late_fee")
PAID_KINDS = ("payment", "credit")


def _not_written() -> NoReturn:
    """Stand in for a body a queued local-agent task writes (r6); delete once written.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError("written by queue task r6")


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
        The statement. Refusal: no lease ``lease_id`` raises ``RentError`` (the task adds a
        ``Raises:`` section when it writes the body).
    """
    _ = (conn, lease_id, through)
    _not_written()
