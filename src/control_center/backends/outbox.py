"""Brain's outbox to the local queue: how the Owner's decisions reach the factory (spec v2 §9.3).

Brain runs as its own user and may not write the queue's folder, which belongs to the Owner.
So Brain leaves one small file per decision in ``OUTBOX``, a folder only Brain and the Owner can
open, and the queue checks it and copies it into ``queue/work/<id>/``
(``scripts/local-coder/outbox.py``). Nothing here reads the queue or decides what is approved.

Queue tasks ob3-ob4 write the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``). The file names and shapes must match the queue's side.
"""

from pathlib import Path
from typing import NoReturn

OUTBOX = Path("/var/aiplatform/requests")
"""Made by install.sh as ``owner:aiportal 770``: Brain adds files, the queue removes them."""
MAX_REQUEST_CHARS = 16_000
"""The longest request the planner takes."""
ID_PATTERN = r"[a-z0-9][a-z0-9-]{0,39}"
"""A work item id: an idea session's, or ``finding-`` and 16 hex digits. Matched with
``re.fullmatch``."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


class Outbox:
    """Writes the Owner's decisions as files the queue picks up.

    Every method checks its arguments first and raises ``RefusedError`` (from
    ``control_center.backends.errors``) for a bad one, without repeating the value. It then writes
    ``<folder>/<item>.<kind>`` whole or not at all: the UTF-8 bytes go to a new file in the same
    folder named ``.tmp-<16 random hex>`` (``os.open`` with ``O_CREAT | O_EXCL | O_WRONLY |
    O_NOFOLLOW``, mode 0o644 set with ``os.fchmod``, then ``os.fsync``) and ``os.rename`` gives it
    its final name. A final name that already exists (``os.path.lexists``) raises
    ``ConflictError("That is already waiting for the queue.")``; one lock per ``Outbox`` covers
    the check and the write, and Brain is the only writer. ``os.link`` is not used, because the
    queue refuses a file with two names. A leftover temporary file is always removed. Any
    ``OSError`` becomes ``ConflictError("Brain couldn't reach the queue's folder. Try again
    in a minute.")``. The queue's reader ignores names that start with a dot.
    """

    def __init__(self, folder: Path = OUTBOX) -> None:
        """Write into ``folder``, which must exist.

        Args:
            folder: The outbox folder.
        """
        self._folder = folder

    def request(self, item: str, text: str) -> str:
        """Hand over a confirmed request as ``<item>.request.md``.

        Args:
            item: The work item id, matching :data:`ID_PATTERN`.
            text: The request, not blank, at most :data:`MAX_REQUEST_CHARS` characters, with no
                NUL character.

        Returns:
            Where the request will be, for display: ``f"queue/work/{item}/request.md"``.
        """
        _ = item, text
        _not_written("ob3-brain-outbox")

    def approve(self, item: str, digest: str) -> None:
        """Approve the requirements the Owner was shown, as ``<item>.approved.json``.

        The file holds ``{"version": 1, "digest": digest}`` as compact JSON and a newline. The
        queue only acts on it when the digest is that of the current ``requirements.md``.

        Args:
            item: The work item id, matching :data:`ID_PATTERN`.
            digest: 64 lowercase hex digits: the SHA-256 of the exact bytes shown.
        """
        _ = item, digest
        _not_written("ob4-brain-decisions")

    def cancel(self, item: str) -> None:
        """Cancel a work item, as ``<item>.cancelled.json`` holding ``{"version": 1}``.

        Args:
            item: The work item id, matching :data:`ID_PATTERN`.
        """
        _ = item
        _not_written("ob4-brain-decisions")
