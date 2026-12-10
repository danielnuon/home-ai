"""Opening ``personal-restricted.db``, the store for restricted domains (spec 23.5, 20.1, 20.4).

Phase 10, decision 232. The restricted file has the internal schema plus the restricted-only
registers (``schema.RESTRICTED_MIGRATIONS``). Three guards keep it apart:

- **Who may open it.** `open_restricted` refuses unless the caller's identity has restricted
  scope, or the call is an Owner command from Brain or Discord; with ``stepup.restricted_views``
  on, an Owner command also needs a fresh step-up (23.5).
- **Which file it is.** The restricted file carries ``PRAGMA application_id`` =
  ``RESTRICTED_APPLICATION_ID``. `open_restricted` refuses a file without it (a ``personal.db``
  passed by mistake) and ``store.open_store`` refuses a file with it, so restricted rows cannot
  be migrated into, or read as, the internal store.
- **File mode.** The file must not be readable by group or others; a looser mode is refused
  rather than fixed, because it means something else touched the file.

Every write still goes through ``store.Records`` (history and undo, 20.12), built by
`restricted_records` with the restricted table list.
"""

import os
import sqlite3
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aiplatform.personal.schema import RESTRICTED_MIGRATIONS, RESTRICTED_TRACKED
from aiplatform.personal.store import (
    RESTRICTED_APPLICATION_ID,
    Records,
    WrongStoreError,
    application_id,
    connect,
    migrate,
    utc_now,
)

RESTRICTED_PATH = Path("/var/lib/aiplatform/personal/personal-restricted.db")

RESTRICTED_DOMAINS = frozenset({"health", "finance", "investing", "taxes", "rental"})
"""The restricted domains of spec 20.1 (health and benefits, personal finance, investing, taxes,
rental property). Data class follows the domain, never the principal (20.4)."""


INTERNAL_DOMAINS = frozenset({"admin", "home", "career", "business"})
"""The internal domains of spec 20.1 (calendar and personal admin, home and auto, career, side
business). A domain in neither set is unknown and refused, so a near-name such as ``Finance``
cannot route restricted records into ``personal.db`` (decision 233)."""

DOMAINS = INTERNAL_DOMAINS | RESTRICTED_DOMAINS


class RestrictedAccessError(PermissionError):
    """The caller may not open the restricted store, or the file's mode is too open."""


@dataclass(frozen=True)
class Caller:
    """Who is asking for the restricted store.

    Attributes:
        identity: The role or front-end identity, for the error message and audit.
        restricted_scope: The identity's role profile grants restricted scope (14.9).
        owner_command: The request is an Owner command from Brain or Discord.
        stepped_up: The Owner passed a step-up for this request.
    """

    identity: str
    restricted_scope: bool = False
    owner_command: bool = False
    stepped_up: bool = False


def is_restricted(domain: str) -> bool:
    """Whether ``domain`` keeps its records in the restricted store."""
    return domain in RESTRICTED_DOMAINS


def check_access(caller: Caller, *, stepup_restricted_views: bool = False) -> None:
    """Refuse a caller that may not open the restricted store (23.5).

    Args:
        caller: Who is asking.
        stepup_restricted_views: The ``stepup.restricted_views`` setting.

    Raises:
        RestrictedAccessError: No restricted scope and not an Owner command, or an Owner
            command without the step-up the setting requires.
    """
    if caller.restricted_scope:
        return
    if not caller.owner_command:
        raise RestrictedAccessError(f"{caller.identity} has no restricted scope")
    if stepup_restricted_views and not caller.stepped_up:
        raise RestrictedAccessError("restricted views need a step-up (stepup.restricted_views)")


def open_restricted(
    caller: Caller, path: Path = RESTRICTED_PATH, *, stepup_restricted_views: bool = False
) -> sqlite3.Connection:
    """Check the caller, then open (creating if needed, mode 600) and migrate the restricted file.

    Args:
        caller: Who is asking.
        path: The ``personal-restricted.db`` file.
        stepup_restricted_views: The ``stepup.restricted_views`` setting.

    Returns:
        An autocommit connection with foreign keys on.

    Raises:
        RestrictedAccessError: The caller is refused, or the file is readable by group or others.
        WrongStoreError: The file is not a restricted store (it holds the internal schema).
    """
    check_access(caller, stepup_restricted_views=stepup_restricted_views)
    if path.exists() and stat.S_IMODE(os.stat(path).st_mode) & 0o077:
        raise RestrictedAccessError(f"{path} is readable beyond its owner; refusing")
    conn = connect(path)
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    app = application_id(conn)
    if app == 0 and version == 0:
        conn.execute(f"PRAGMA application_id = {RESTRICTED_APPLICATION_ID}")
    elif app != RESTRICTED_APPLICATION_ID:
        conn.close()
        raise WrongStoreError(f"{path} is not the restricted store")
    migrate(conn, RESTRICTED_MIGRATIONS)
    return conn


def read_restricted(
    caller: Caller, path: Path = RESTRICTED_PATH, *, stepup_restricted_views: bool = True
) -> sqlite3.Connection | None:
    """Check the caller, then open the restricted file read-only, or None if it is absent.

    For readers that run as another user (the scheduler daemon runs as root): opening read-only
    never creates, migrates or chowns the file or its WAL files. ``stepup_restricted_views``
    defaults to on, so a caller that could not read the setting fails closed.

    Args:
        caller: Who is asking.
        path: The ``personal-restricted.db`` file.
        stepup_restricted_views: The ``stepup.restricted_views`` setting.

    Returns:
        A read-only connection (row factory ``sqlite3.Row``), or None before the first import.

    Raises:
        RestrictedAccessError: The caller is refused, or the file is readable by group or others.
        WrongStoreError: The file is not a restricted store, or not at the current migration.
    """
    check_access(caller, stepup_restricted_views=stepup_restricted_views)
    if not path.exists():
        return None
    if stat.S_IMODE(os.stat(path).st_mode) & 0o077:
        raise RestrictedAccessError(f"{path} is readable beyond its owner; refusing")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10.0)
    conn.row_factory = sqlite3.Row
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if application_id(conn) != RESTRICTED_APPLICATION_ID or version != len(RESTRICTED_MIGRATIONS):
        conn.close()
        raise WrongStoreError(f"{path} is not the restricted store at version {version}")
    return conn


def restricted_records(conn: sqlite3.Connection, *, clock: Callable[[], str] = utc_now) -> Records:
    """`Records` over the restricted file, allowing writes to its registers."""
    return Records(conn, clock=clock, tracked=RESTRICTED_TRACKED)
