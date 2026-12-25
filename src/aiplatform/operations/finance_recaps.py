"""The monthly recaps for Brain's Finance page (spec 20.9; decisions 240 and 252).

A month has a recap once ``monthly_job`` has filed its close. The scheduler daemon (root) then
works the recap out from the restricted store each time Brain asks, so a statement imported late
still counts. The same principals, file checks and passkey rule as the rest of Finance apply,
because every read goes through ``finance_closes`` and ``finance_ops``. Nothing is written and no
model is involved.
"""

import contextlib
import dataclasses
import sqlite3
from pathlib import Path
from typing import Any

from aiplatform.operations import finance_closes, finance_ops, monthly_job
from aiplatform.personal import recap
from aiplatform.personal.restricted import RESTRICTED_PATH

MAX_RECAPS = 12
"""How many months the page shows covers for."""


def _open(
    principal: str, settings: dict[str, str], path: Path, stepped_up: bool
) -> tuple[sqlite3.Connection, str] | None:
    """The store and the principal's id in it; None without either. The caller closes it."""
    conn = finance_ops._open(settings, path, stepped_up)
    if conn is None:
        return None
    pid = finance_ops.store_principal(conn, principal)
    if pid is None:
        conn.close()
        return None
    return conn, pid


def list_recaps(
    principal: str,
    settings: dict[str, str],
    *,
    path: Path = RESTRICTED_PATH,
    folder: Path = monthly_job.MONTHLY_DIR,
    stepped_up: bool = False,
) -> dict[str, list[dict[str, str | None]]]:
    """The filed months with their titles, newest first, at most :data:`MAX_RECAPS`.

    Args:
        principal: ``owner``, ``mom`` or ``dad``.
        settings: The gate's settings.
        path: The restricted store.
        folder: Where closes are filed.
        stepped_up: A view grant is live (the daemon's call).

    Returns:
        ``{"recaps": [{"month": "2026-01", "title": "quiet"}, ...]}``; ``title`` as
        ``recap.Recap.title``.

    Raises:
        FinanceRefusedError: As ``finance_closes.list_closes``.
    """  # noqa: DOC502 finance_closes raises it
    filed = finance_closes.list_closes(
        principal, settings, path=path, folder=folder, stepped_up=stepped_up
    )
    opened = _open(principal, settings, path, stepped_up) if filed["months"] else None
    if opened is None:
        return {"recaps": []}
    conn, pid = opened
    with contextlib.closing(conn):
        return {
            "recaps": [
                {"month": month, "title": recap.collect(conn, pid, month).title}
                for month in filed["months"][:MAX_RECAPS]
            ]
        }


def read_recap(  # noqa: PLR0913 -- the read, its month and its step-up
    principal: str,
    month: str,
    settings: dict[str, str],
    *,
    path: Path = RESTRICTED_PATH,
    folder: Path = monthly_job.MONTHLY_DIR,
    stepped_up: bool = False,
) -> dict[str, Any]:
    """One filed month's recap.

    Args:
        principal: ``owner``, ``mom`` or ``dad``.
        month: ``YYYY-MM``.
        settings: The gate's settings.
        path: The restricted store.
        folder: Where closes are filed.
        stepped_up: A view grant is live (the daemon's call).

    Returns:
        ``{"recap": <recap.Recap as a dict>}``, or ``{"recap": None}`` for a month that
        ``finance_closes.list_closes`` doesn't give.

    Raises:
        FinanceRefusedError: As ``finance_closes.list_closes``.
    """  # noqa: DOC502 finance_closes raises it
    filed = finance_closes.list_closes(
        principal, settings, path=path, folder=folder, stepped_up=stepped_up
    )
    opened = _open(principal, settings, path, stepped_up) if month in filed["months"] else None
    if opened is None:
        return {"recap": None}
    conn, pid = opened
    with contextlib.closing(conn):
        return {"recap": dataclasses.asdict(recap.collect(conn, pid, month))}
