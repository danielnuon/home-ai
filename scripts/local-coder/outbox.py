"""Collects the Owner's decisions from Brain's outbox into the queue's work items (spec v2 9.3).

Brain can't write the queue's folder, so it leaves files in :data:`OUTBOX`
(``src/control_center/backends/outbox.py``). This runs as the Owner inside the queue supervisor.
Brain is reachable from the network and the queue is not, so every file is treated as outside
input: its name, type, size and content are checked, JSON is written again from the checked
values, and an existing file in a work item is never changed. Standard library only.

Queue tasks ob1-ob2 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

from pathlib import Path
from typing import NoReturn

OUTBOX = "/var/aiplatform/requests"
"""Brain's outbox, made by install.sh as ``owner:aiportal 770``."""
KINDS = ("request.md", "approved.json", "cancelled.json")
"""What Brain may send; the part of the file name after the item id and a dot."""
ITEM_ID = r"[a-z0-9][a-z0-9-]{0,39}"
"""A work item id, matched with ``re.fullmatch``."""
MAX_REQUEST_CHARS = 16_000
"""The longest request."""
MAX_BYTES = 65_536
"""The most bytes read from one file: 16,000 characters of UTF-8 always fit."""
MAX_FILES = 50
"""The most files handled in one pass; the rest wait for the next."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def read_checked(path: Path, kind: str) -> str:
    """One outbox file's content, checked and in the form to store.

    Opens with ``O_RDONLY | O_NOFOLLOW | O_NONBLOCK`` and checks the open file with ``os.fstat``:
    a regular file with one link (a second name could be someone else's file) and at most
    :data:`MAX_BYTES` bytes. Reads at most
    ``MAX_BYTES + 1`` bytes from that descriptor, so a file that grows is caught too, and decodes
    strict UTF-8.

    - ``request.md``: not blank, at most :data:`MAX_REQUEST_CHARS` characters, no NUL. Returned
      unchanged.
    - ``approved.json``: an object with exactly ``version`` (the integer 1, not ``True``) and
      ``digest`` (64 lowercase hex digits). Returned as compact JSON with sorted keys and a
      newline.
    - ``cancelled.json``: an object with exactly ``version``, as above.

    A repeated JSON key is refused.

    Args:
        path: The file.
        kind: One of :data:`KINDS`.

    Returns:
        The text to store.

    Raises:
        ValueError: Any check failed, or ``kind`` is unknown. The message says which check in a
            few fixed words and never holds the content.
        OSError: The file can't be opened or read (a symbolic link is an ``OSError``).
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = path, kind
    _not_written("ob1-read-checked")


def collect(outbox: Path, work: Path) -> list[str]:
    """Move the waiting decisions into ``work/<item>/`` and say what happened, one line each.

    Takes the names in ``outbox`` in sorted order, skips those starting with ``.``, and handles at
    most :data:`MAX_FILES`. A name is ``<item>.<kind>``, split at its first dot. For each:

    1. A bad item id or unknown kind: ``"refused: unknown file name"`` (the name itself is not
       repeated).
    2. :func:`read_checked`; a ``ValueError`` gives ``f"{item}: refused {kind} ({message})"`` and
       an ``OSError`` gives ``f"{item}: refused {kind} (unreadable)"``.
    3. ``work/<item>`` that is a symbolic link or not a folder:
       ``f"{item}: refused {kind} (bad work folder)"``.
    4. A request: when ``work/<item>`` exists, ``f"{item}: ignored {kind} (already there)"``.
       Otherwise it is written into a new folder ``work/.new-<item>`` and that folder is renamed
       to ``work/<item>``, so a work item never exists without its request. A leftover
       ``.new-<item>`` from a crash is removed first.
    5. Another kind: no ``work/<item>`` gives ``f"{item}: refused {kind} (no such work item)"``;
       an existing ``work/<item>/<kind>`` gives ``f"{item}: ignored {kind} (already there)"``;
       otherwise the text is written to a temporary name in that folder and linked to its final
       name with ``os.link``.
    6. Stored: ``f"{item}: took {kind}"``.

    The outbox file is removed after every outcome above, so a bad one can't be read for ever.
    When storing fails with an ``OSError`` the file stays for the next pass and the line is
    ``f"{item}: failed {kind}, will try again"``. A missing ``outbox`` folder gives ``[]``.
    ``work`` is created when missing.

    Args:
        outbox: Brain's outbox folder.
        work: The queue's ``work`` folder.

    Returns:
        One line per file handled, for the queue's log.
    """
    _ = outbox, work
    _not_written("ob2-collect")
