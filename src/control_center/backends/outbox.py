"""Brain's outbox to the local queue: how the Owner's decisions reach the factory (spec v2 §9.3).

Brain runs as its own user and may not write the queue's folder, which belongs to the Owner.
So Brain leaves one small file per decision in ``OUTBOX``, a folder only Brain and the Owner can
open, and the queue checks it and copies it into ``queue/work/<id>/``
(``scripts/local-coder/outbox.py``). Nothing here reads the queue or decides what is approved.

Queue tasks ob3-ob4 write the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``). The file names and shapes must match the queue's side.
"""

import contextlib
import json
import os
import re
import secrets
import threading
from pathlib import Path

from control_center.backends.errors import ConflictError, RefusedError

OUTBOX = Path("/var/aiplatform/requests")
"""Made by install.sh as ``owner:aiportal 770``: Brain adds files, the queue removes them."""
MAX_REQUEST_CHARS = 16_000
"""The longest request the planner takes."""
ID_PATTERN = r"[a-z0-9][a-z0-9-]{0,39}"
"""A work item id: an idea session's, or ``finding-`` and 16 hex digits. Matched with
``re.fullmatch``."""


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
        self._lock = threading.Lock()

    def request(self, item: str, text: str) -> str:
        """Hand over a confirmed request as ``<item>.request.md``.

        Args:
            item: The work item id, matching :data:`ID_PATTERN`.
            text: The request, not blank, at most :data:`MAX_REQUEST_CHARS` characters, with no
                NUL character.

        Returns:
            Where the request will be, for display: ``f"queue/work/{item}/request.md"``.
        """
        self._validate_request(item, text)
        return self._drop(item, "request.md", text)

    def _validate_item(self, item: str) -> None:
        """Refuse an id that can't be part of a file name."""
        if not re.fullmatch(ID_PATTERN, item):
            raise RefusedError("invalid work item id")

    def _validate_digest(self, digest: str) -> None:
        """Refuse anything but 64 lowercase hex digits."""
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise RefusedError("invalid digest")

    def _validate_request(self, item: str, text: str) -> None:
        """Validate request arguments, raising RefusedError on bad input.

        Args:
            item: The work item id to validate.
            text: The request text to validate.

        Raises:
            RefusedError: If item or text is invalid.
        """
        self._validate_item(item)
        if not text.strip():
            raise RefusedError("request text must not be blank")
        if "\x00" in text:
            raise RefusedError("request text must not contain NUL")
        if len(text) > MAX_REQUEST_CHARS:
            raise RefusedError("request text too long")
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            raise RefusedError("request text can't be saved") from None

    def _write_file(self, tmp_path: Path, text_bytes: bytes) -> None:
        """Write bytes to tmp_path, fsync, and close.

        Args:
            tmp_path: The file path to write to.
            text_bytes: The bytes to write.
        """
        fd = os.open(
            str(tmp_path),
            os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
            0o644,
        )
        try:
            offset = 0
            while offset < len(text_bytes):
                written = os.write(fd, text_bytes[offset:])
                offset += written
            os.fchmod(fd, 0o644)
            os.fsync(fd)
        finally:
            os.close(fd)

    def _drop(self, item: str, kind: str, text: str) -> str:
        """Atomically write ``<item>.<kind>`` in the outbox folder.

        Writes to a temporary file with random hex name, sets mode 0o644,
        fsyncs, then renames to the final name. Raises ConflictError on
        any OS error or if the final name already exists.

        Args:
            item: The work item id.
            kind: The rest of the file name, e.g. ``"request.md"``.
            text: The UTF-8 text content.

        Returns:
            The display path ``f"queue/work/{item}/{kind}"``.

        Raises:
            ConflictError: If the folder is unreachable or the file already exists.
        """
        filename = f"{item}.{kind}"
        final_path = self._folder / filename

        with self._lock:
            # Check if final name already exists (not a symlink, just lexists)
            if os.path.lexists(final_path):
                raise ConflictError("That is already waiting for the queue.")

            tmp_name = f".tmp-{secrets.token_hex(8)}"
            tmp_path = self._folder / tmp_name
            text_bytes = text.encode("utf-8")

            try:
                self._write_file(tmp_path, text_bytes)
                os.rename(str(tmp_path), str(final_path))
            except OSError as exc:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)
                raise ConflictError(
                    "Brain couldn't reach the queue's folder. Try again in a minute."
                ) from exc

        return f"queue/work/{item}/{kind}"

    def approve(self, item: str, digest: str) -> None:
        """Approve the requirements the Owner was shown, as ``<item>.approved.json``.

        The file holds ``{"version": 1, "digest": digest}`` as compact JSON and a newline. The
        queue only acts on it when the digest is that of the current ``requirements.md``.

        Args:
            item: The work item id, matching :data:`ID_PATTERN`.
            digest: 64 lowercase hex digits: the SHA-256 of the exact bytes shown.
        """
        self._validate_item(item)
        self._validate_digest(digest)
        self._drop(item, "approved.json", _compact({"version": 1, "digest": digest}))

    def cancel(self, item: str) -> None:
        """Cancel a work item, as ``<item>.cancelled.json`` holding ``{"version": 1}``.

        Args:
            item: The work item id, matching :data:`ID_PATTERN`.
        """
        self._validate_item(item)
        self._drop(item, "cancelled.json", _compact({"version": 1}))


def _compact(value: dict[str, object]) -> str:
    """One line of JSON, as the queue's side expects it."""
    return json.dumps(value, separators=(",", ":")) + "\n"
