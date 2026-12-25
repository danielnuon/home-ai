"""The filed monthly closes for Brain's Finance page (spec 20.9; decisions 240 and 252).

``monthly_job`` files one Markdown close per month and principal in a root-only folder. The
scheduler daemon (root) reads them for Brain here. A close is restricted finance data, so every
read opens the restricted store first, exactly as the Finance page does: the same principals, the
same file checks and the same passkey rule. Only then is the folder looked at. Nothing is written
and no model is involved.

Queue task mr1 writes the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``).
"""

import contextlib
import os
import re
import stat
from pathlib import Path

from aiplatform.operations import finance_ops, monthly_job
from aiplatform.operations.monthly_job import MONTHLY_DIR
from aiplatform.personal.restricted import RESTRICTED_PATH

CLOSE_MONTH = r"[0-9]{4}-(0[1-9]|1[0-2])"
"""A month, matched with ``re.fullmatch``."""
MAX_CLOSES = 24
MAX_CLOSE_BYTES = 262_144


def _resolve_principal(
    principal: str,
    settings: dict[str, str],
    *,
    path: Path,
    stepped_up: bool,
) -> str | None:
    """The store's id of one of Brain's principals, once the store may be read.

    Args:
        principal: ``owner``, ``mom`` or ``dad``.
        settings: The gate's settings.
        path: The restricted store.
        stepped_up: A view grant is live.

    Returns:
        The id; None without a store, without this principal in it, or for an unsafe id.

    Raises:
        finance_ops.FinanceRefusedError: Not one of Brain's principals, or no passkey.
    """
    if principal not in finance_ops.BRAIN_PRINCIPALS:
        raise finance_ops.FinanceRefusedError("Unknown principal.")
    conn = finance_ops._open(settings, path, stepped_up)
    if conn is None:
        return None
    with contextlib.closing(conn):
        pid = finance_ops.store_principal(conn, principal)
    return pid if pid is not None and monthly_job.SAFE_ID.fullmatch(pid) else None


def list_closes(
    principal: str,
    settings: dict[str, str],
    *,
    path: Path = RESTRICTED_PATH,
    folder: Path = MONTHLY_DIR,
    stepped_up: bool = False,
) -> dict[str, list[str]]:
    """The months filed for one of Brain's principals, newest first, at most :data:`MAX_CLOSES`.

    An unknown principal is refused. The store is opened with ``finance_ops._open`` and closed
    again; ``finance_ops.store_principal`` gives the store's id. No store, no such principal or an
    id that ``monthly_job.SAFE_ID`` refuses gives no months. A month counts when the folder holds
    a regular file (``os.lstat``, no link followed) named exactly ``<month>-<id>.md``.

    Args:
        principal: ``owner``, ``mom`` or ``dad``.
        settings: The gate's settings.
        path: The restricted store.
        folder: Where closes are filed; missing means none.
        stepped_up: A view grant is live (the daemon's call).

    Returns:
        ``{"months": ["2026-01", ...]}``.

    Raises:
        FinanceRefusedError: As ``finance_ops.overview`` (``FinanceStepUpError`` when it needs the
            passkey).
    """  # noqa: DOC502 the queue task writing the body raises it
    pid = _resolve_principal(principal, settings, path=path, stepped_up=stepped_up)
    if pid is None:
        return {"months": []}

    try:
        entries = os.listdir(folder)
    except OSError:
        return {"months": []}
    form = re.compile(rf"({CLOSE_MONTH})-{re.escape(pid)}\.md")
    found = [match[1] for match in map(form.fullmatch, entries) if match]
    months = [month for month in found if _is_file(folder / f"{month}-{pid}.md")]
    return {"months": sorted(months, reverse=True)[:MAX_CLOSES]}


def _is_file(path: Path) -> bool:
    """Whether ``path`` itself is a regular file; a link is not."""
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def read_close(  # noqa: PLR0913 -- the read, its month and its step-up
    principal: str,
    month: str,
    settings: dict[str, str],
    *,
    path: Path = RESTRICTED_PATH,
    folder: Path = MONTHLY_DIR,
    stepped_up: bool = False,
) -> dict[str, str | None]:
    """One filed close as Markdown, after the same checks in the same order as `list_closes`.

    The file is opened with ``O_RDONLY | O_NOFOLLOW | O_NONBLOCK`` and must be a regular file with
    one name, at most :data:`MAX_CLOSE_BYTES` bytes of strict UTF-8.

    Args:
        principal: ``owner``, ``mom`` or ``dad``.
        month: ``YYYY-MM``.
        settings: The gate's settings.
        path: The restricted store.
        folder: Where closes are filed.
        stepped_up: A view grant is live (the daemon's call).

    Returns:
        ``{"text": <Markdown>}``, or ``{"text": None}`` when ``month`` is no full match of
        :data:`CLOSE_MONTH`, nothing is filed for it, or the file fails a check.

    Raises:
        FinanceRefusedError: As `list_closes`.
    """  # noqa: DOC502 the queue task writing the body raises it
    pid = _resolve_principal(principal, settings, path=path, stepped_up=stepped_up)
    if pid is None or re.fullmatch(CLOSE_MONTH, month) is None:
        return {"text": None}
    try:
        return {"text": _read_text(folder / f"{month}-{pid}.md")}
    except (OSError, ValueError):
        return {"text": None}


def _read_text(path: Path) -> str | None:
    """The text of a close; None when the opened file isn't one that ``monthly_job`` files."""
    handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        # The opened file is checked, not its name, which could be another file by now.
        facts = os.fstat(handle)
        if not stat.S_ISREG(facts.st_mode) or facts.st_nlink != 1:
            return None
        data = os.read(handle, MAX_CLOSE_BYTES + 1)
    finally:
        os.close(handle)
    return data.decode("utf-8") if len(data) <= MAX_CLOSE_BYTES else None
