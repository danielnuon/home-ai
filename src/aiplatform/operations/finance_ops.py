"""The Finance page's figures for Brain, read by the scheduler daemon (7.2, 23.5; decision 237).

Brain (``aiportal``) cannot open ``personal-restricted.db``: it is mode 600 and owned by the tool
server's user. The scheduler daemon runs as root, so it reads the file for Brain, read-only,
through ``restricted.read_restricted`` and answers with figures in cents. Only Brain and root can
call the daemon's socket, and Brain only lets the signed-in Owner reach the Finance page, so a
call here is an Owner command from Brain.

``stepup.restricted_views`` is honoured fail-closed: unless the gate's settings say ``off``,
the read is refused, because Brain has no step-up for opening a page yet. The answer then says
so instead of showing anything.

Brain's principals are ``owner``, ``mom`` and ``dad``. ``owner`` is the store's single principal
with relationship ``self``; ``mom`` and ``dad`` are the principals with those ids. A principal
the store does not have yet gets an empty page, never someone else's.
"""

import contextlib
import dataclasses
import datetime as dt
import sqlite3
from pathlib import Path
from typing import Any

from aiplatform.personal import finance_view
from aiplatform.personal.restricted import (
    RESTRICTED_PATH,
    Caller,
    RestrictedAccessError,
    read_restricted,
)
from aiplatform.personal.store import WrongStoreError

BRAIN_PRINCIPALS = frozenset({"owner", "mom", "dad"})
CALLER = Caller("brain", owner_command=True)
"""Brain asking for the Owner. Not stepped up: Brain has no page step-up yet."""


class FinanceRefusedError(Exception):
    """The read is refused; the message says why in words for the Finance page."""


def store_principal(conn: sqlite3.Connection, principal: str) -> str | None:
    """The store's principal id for Brain's ``principal``, or None if the store has none.

    Args:
        conn: The restricted store.
        principal: ``owner``, ``mom`` or ``dad``.

    Returns:
        The id, or None (also when more than one principal says ``self``).
    """
    if principal == "owner":
        rows = conn.execute("SELECT id FROM principals WHERE relationship = 'self'").fetchall()
        return str(rows[0]["id"]) if len(rows) == 1 else None
    row = conn.execute("SELECT id FROM principals WHERE id = ?", (principal,)).fetchone()
    return None if row is None else str(row["id"])


def _open(settings: dict[str, str], path: Path) -> sqlite3.Connection | None:
    try:
        return read_restricted(
            CALLER, path, stepup_restricted_views=settings.get("stepup.restricted_views") != "off"
        )
    except RestrictedAccessError as exc:
        if "step-up" in str(exc):
            msg = (
                "Finance needs a passkey step-up (stepup.restricted_views is on), and Brain "
                "can't ask for one when opening a page yet. Turn the setting off to view it."
            )
            raise FinanceRefusedError(msg) from exc
        msg = "The finance store's file permissions are too open, so Brain won't read it."
        raise FinanceRefusedError(msg) from exc
    except WrongStoreError as exc:
        msg = "The finance store isn't at the version this Brain reads. Install the update."
        raise FinanceRefusedError(msg) from exc


def overview(
    principal: str, settings: dict[str, str], *, path: Path = RESTRICTED_PATH, today: dt.date
) -> dict[str, Any]:
    """The page for one of Brain's principals.

    Args:
        principal: ``owner``, ``mom`` or ``dad``.
        settings: The gate's settings.
        path: The restricted file.
        today: The page's day (the daemon's local date).

    Returns:
        ``{"view": <FinanceView as a dict> | None}``; None before the first import or when the
        store has no such principal.

    Raises:
        FinanceRefusedError: Unknown principal, or the read is refused.
    """
    if principal not in BRAIN_PRINCIPALS:
        raise FinanceRefusedError("Unknown principal.")
    conn = _open(settings, path)
    if conn is None:
        return {"view": None}
    with contextlib.closing(conn):
        pid = store_principal(conn, principal)
        if pid is None:
            return {"view": None}
        return {"view": dataclasses.asdict(finance_view.view(conn, pid, today))}


def sources(
    principal: str,
    figure_id: str,
    settings: dict[str, str],
    *,
    path: Path = RESTRICTED_PATH,
    today: dt.date,
) -> dict[str, Any]:
    """One figure's rows for one of Brain's principals.

    Args:
        principal: ``owner``, ``mom`` or ``dad``.
        figure_id: As ``finance_view`` names figures.
        settings: The gate's settings.
        path: The restricted file.
        today: The page's day.

    Returns:
        ``{"figure": <FigureRows as a dict> | None}``; None for an unknown figure.

    Raises:
        FinanceRefusedError: Unknown principal, or the read is refused.
    """
    if principal not in BRAIN_PRINCIPALS:
        raise FinanceRefusedError("Unknown principal.")
    conn = _open(settings, path)
    if conn is None:
        return {"figure": None}
    with contextlib.closing(conn):
        pid = store_principal(conn, principal)
        found = None if pid is None else finance_view.figure_rows(conn, pid, figure_id, today)
        return {"figure": None if found is None else dataclasses.asdict(found)}
