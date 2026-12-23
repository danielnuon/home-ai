"""Keeps private jobs' words out of the queue's export to Brain (spec v2 §4.1, §8.4).

``task_queue.export_view`` writes ``queue.json`` for Brain's Jobs page. Brain only hid a
restricted job's title, notes and id on screen, but the file itself carried them. These helpers
let the export leave a private job's words out and replace its id, everywhere it appears (its
own entry, other tasks' dependencies and waiting reasons, events, review lists), with a stable
neutral id that cannot be guessed from the real one. A job is private when its data class is
not one Brain may show (``run_export.SHOWN_CLASSES``); an unknown class is private, so the rule
fails closed. Queue tasks xp1 and xp2 write the bodies; the docstrings, signatures and constants
are pinned in ``tests/aiplatform/test_factory_contracts.py``.
"""

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, NoReturn

PRIVATE_TITLE = "Private task"
"""The title Brain gets for a private job."""
PRIVATE_PREFIX = "private-"
"""Start of every neutral id."""
NEUTRAL_HEX = 12
"""Hex characters of the keyed hash in a neutral id."""
SALT_FILE = ".export-salt"
"""The queue folder's secret key for neutral ids: 32 random bytes, mode 600, made once."""
SALT_BYTES = 32
"""Length of the key."""
MIN_TITLE_REDACT = 8
"""Private titles shorter than this are not searched for in free text (too common to match)."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def is_private(task: Mapping[str, Any]) -> bool:
    """Whether Brain may not see this job's words.

    True when ``task.get("data_class", "public")`` is not in ``run_export.SHOWN_CLASSES``
    (compared exactly: ``"Public"`` or ``None`` is private).

    Args:
        task: A queue task record.

    Returns:
        Whether the task is private.
    """
    _ = task
    _not_written("xp1-private-ids")


def load_salt(root: Path) -> bytes:
    """The queue's neutral-id key from ``root / SALT_FILE``, made on first use.

    Reads the file with ``O_NOFOLLOW``; it must be a regular file of exactly
    :data:`SALT_BYTES` bytes. When it does not exist, creates it with
    ``O_CREAT | O_EXCL | O_NOFOLLOW`` and mode 600, writes ``secrets.token_bytes(SALT_BYTES)``
    and returns them; if another process created it first (``FileExistsError``), reads that one.

    Args:
        root: The queue folder.

    Returns:
        The key.

    Raises:
        OSError: The file is a symlink, not a regular file, the wrong size or unreadable. The
            export is then skipped, never written without the key.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root
    _not_written("xp1-private-ids")


def neutral_id(task_id: str, salt: bytes) -> str:
    """The stable neutral id for a private task.

    ``PRIVATE_PREFIX + hmac.new(salt, task_id.encode(), hashlib.sha256)
    .hexdigest()[:NEUTRAL_HEX]``.

    Args:
        task_id: The real task id.
        salt: From :func:`load_salt`.

    Returns:
        The neutral id.
    """
    _ = task_id, salt
    _not_written("xp1-private-ids")


def private_words(tasks: Iterable[Mapping[str, Any]], salt: bytes) -> dict[str, str]:
    """What to replace in exported text: each private id and long private title.

    For every private task (:func:`is_private`): its ``id`` maps to :func:`neutral_id`, and its
    ``title``, stripped, maps to :data:`PRIVATE_TITLE` when it has at least
    :data:`MIN_TITLE_REDACT` characters and is not also a public task's title.

    Args:
        tasks: Every task record.
        salt: From :func:`load_salt`.

    Returns:
        Text to find mapped to its replacement.
    """
    _ = tasks, salt
    _not_written("xp1-private-ids")


def redact(text: str, words: Mapping[str, str]) -> str:
    """``text`` with every private word replaced, longest word first.

    A word matches only where it is not next to a letter, digit, ``_`` or ``-`` on either side
    (``(?<![A-Za-z0-9_-])`` and ``(?![A-Za-z0-9_-])`` around ``re.escape(word)``), so the id
    ``fin1`` does not change ``fin10``. Matching is case-sensitive. Apply it to the raw text
    before any length cap, so a cut can never leave part of a word behind.

    Args:
        text: Any exported text.
        words: From :func:`private_words`.

    Returns:
        The redacted text.
    """
    _ = text, words
    _not_written("xp1-private-ids")
