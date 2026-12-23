"""The filed monthly closes for Brain's Finance page (spec 20.9; decisions 240 and 252).

``monthly_job`` files one Markdown close per month and principal in a root-only folder. The
scheduler daemon (root) reads them for Brain here. A close is restricted finance data, so every
read opens the restricted store first, exactly as the Finance page does: the same principals, the
same file checks and the same passkey rule. Only then is the folder looked at. Nothing is written
and no model is involved.

Queue task mr1 writes the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``).
"""

from pathlib import Path
from typing import NoReturn

from aiplatform.operations.monthly_job import MONTHLY_DIR
from aiplatform.personal.restricted import RESTRICTED_PATH

CLOSE_MONTH = r"[0-9]{4}-(0[1-9]|1[0-2])"
"""A month, matched with ``re.fullmatch``."""
MAX_CLOSES = 24
MAX_CLOSE_BYTES = 262_144


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    _ = principal, settings, path, folder, stepped_up
    _not_written("mr1-read-closes")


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
    _ = principal, month, settings, path, folder, stepped_up
    _not_written("mr1-read-closes")
