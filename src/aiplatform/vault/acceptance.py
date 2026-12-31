"""The Phase 2 acceptance check on the installed Mac (spec v2 10, Phase 2 exit criteria).

The Owner runs it at the desk or over Remote Control: ``python -m aiplatform.vault.acceptance``.
It proves three things against the running vault service, with notes it makes and removes itself:

- a note edited in any editor can be found within 10 seconds, and is gone again once deleted;
- a restricted note can't be found from an internal or a public search;
- the job runner is refused restricted reads and searches outright.

It prints one line per check and never prints a note's text. Queue tasks pa1 and pa2 write the
bodies.
"""

import argparse
import os
import re
import secrets
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

from aiplatform.aivault import client
from aiplatform.aivault.client import VaultCallError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import VAULT_ROOT, class_dir

SEEN_WITHIN_S = 10.0
"""An edit must show within this many seconds (spec v2 10)."""
POLL_S = 0.5


class Vault(Protocol):
    """The part of ``aivault.client.AivaultClient`` the check uses."""

    def read(self, cls: DataClass, rel: str) -> dict[str, object]:
        """One note's text."""
        ...

    def search(self, cls: DataClass, query: str, limit: int) -> dict[str, object]:
        """Full-text hits in one class."""
        ...


@dataclass(frozen=True)
class Check:
    """One line of the report."""

    name: str
    ok: bool
    detail: str = ""
    """A measured time or a fixed reason, never note text."""


def _probe(path: Path, word: str) -> None:
    """Create a single acceptance note at the given path.

    Opens the file with ``O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW`` and mode
    ``0o660``, writes the acceptance text, and calls ``fsync``. If writing
    fails after the file was created the file is removed and the error is
    re-raised. A file that already existed raises ``FileExistsError`` and is
    left untouched.

    Args:
        path: The file system path to create.
        word: The token word to embed in the note body.

    Raises:
        FileExistsError: The file already exists.
        OSError: Writing or syncing failed (the file is removed on write failure).
    """
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660)
    except FileExistsError as exc:
        raise FileExistsError from exc
    try:
        text = f"---\ntype: note\n---\n\n# Acceptance check\n\n{word}\n"
        os.write(fd, text.encode())
        os.fsync(fd)
    except OSError:
        os.close(fd)
        os.unlink(path)
        raise
    else:
        os.close(fd)


def _wait(
    ask: Callable[[], bool],
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> float | None:
    """Wait until ``ask()`` returns True, up to :data:`SEEN_WITHIN_S` seconds.

    Checks ``ask()`` immediately, then after each :data:`POLL_S` interval,
    returning the elapsed time when ``ask()`` first returns True. Returns
    ``None`` if ``ask()`` never returns True within :data:`SEEN_WITHIN_S`
    seconds. An answer at exactly :data:`SEEN_WITHIN_S` seconds counts.

    Args:
        ask: A callable returning True when the condition is met.
        clock: A callable returning the current time in seconds.
        sleep: A callable that sleeps for the given number of seconds.

    Returns:
        The elapsed seconds when the condition was met, or ``None``.
    """
    start = clock()
    if ask():
        return 0.0
    while True:
        sleep(POLL_S)
        now = clock()
        elapsed = now - start
        if elapsed > SEEN_WITHIN_S:
            return None
        if ask():
            return elapsed


def _found(vault: Vault, cls: DataClass, word: str, rel: str) -> bool:
    """Check whether a search hit matches the expected relative path.

    Searches ``vault`` for ``cls`` with ``word`` (limit 10) and returns
    ``True`` when a hit exists whose ``rel`` equals ``rel``. Returns
    ``False`` when there are no hits or the result lacks a ``hits`` list.

    Args:
        vault: The vault client.
        cls: The data class to search.
        word: The search word.
        rel: The expected relative path of the hit.

    Returns:
        True if a matching hit is found, False otherwise.
    """
    result = vault.search(cls, word, 10)
    hits = result.get("hits")
    if not isinstance(hits, list):
        return False
    return any(cast(dict[str, object], hit).get("rel") == rel for hit in hits)


def _timed(
    name: str,
    ask: Callable[[], bool],
    missed: str,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> Check:
    """A check that passes once ``ask`` is true in time.

    Args:
        name: The check's name.
        ask: Whether the state is reached.
        missed: The detail when it never was.
        clock: Seconds that only go up.
        sleep: Waits that many seconds.

    Returns:
        The check, with the seconds it took.
    """
    try:
        took = _wait(ask, clock, sleep)
    except VaultCallError as error:
        return Check(name, False, error.code)
    return Check(name, False, missed) if took is None else Check(name, True, f"{took:.1f} s")


def _stays_out(vault: Vault, word: str) -> Check:
    """Whether internal and public searches for the restricted note's word find nothing.

    Nothing else holds the word, so any hit is a leak, whatever path it names.

    Args:
        vault: The vault client.
        word: The word only the restricted note holds.

    Returns:
        The check.
    """
    name = "restricted stays out"
    try:
        for cls in (DataClass.INTERNAL, DataClass.PUBLIC):
            if vault.search(cls, word, 10).get("hits") != []:
                return Check(name, False, "found")
    except VaultCallError as error:
        return Check(name, False, error.code)
    return Check(name, True)


def _refused(name: str, call: Callable[[], object]) -> Check:
    """Whether a call is refused outright, with the code ``forbidden``.

    Args:
        name: The check's name.
        call: The call that must be refused.

    Returns:
        The check.
    """
    try:
        call()
    except VaultCallError as error:
        refused = error.code == "forbidden"
        return Check(name, refused, "" if refused else error.code)
    return Check(name, False, "not refused")


def _remove_all(paths: list[Path]) -> None:
    """Remove every probe, also when one of them can't be; then raise the first error.

    Args:
        paths: The probes.

    Raises:
        OSError: A probe is still there.
    """  # noqa: DOC503 the first of the errors
    errors: list[OSError] = []
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            errors.append(error)
    if errors:
        raise errors[0]


def run(
    vault: Vault,
    root: Path,
    token: str,
    *,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> list[Check]:
    """Make two probe notes, watch the service see them, and take them away again.

    The probes are ``internal/notes/acceptance-<token>.md`` and
    ``restricted/notes/acceptance-<token>.md``. Each is created with ``O_CREAT | O_EXCL |
    O_NOFOLLOW`` and mode ``0o660``; its body holds a word of its own: ``i<token>`` in the
    internal note and ``r<token>`` in the restricted one. Only files this run created are
    deleted, in ``finally``, whatever happened.

    The checks, in order:

    1. ``edit shows``: an internal search for ``i<token>`` finds the internal note within
       :data:`SEEN_WITHIN_S`, asking every :data:`POLL_S`; ``detail`` is ``"<seconds>.1f s"``.
    2. ``restricted stays out``: once :data:`SEEN_WITHIN_S` has passed since the restricted note
       was written, internal and public searches for ``r<token>`` find nothing.
    3. ``restricted search refused`` and 4. ``restricted read refused``: both raise
       ``VaultCallError`` with code ``forbidden``.
    5. ``delete shows``: after the internal note is deleted, the search stops finding it within
       :data:`SEEN_WITHIN_S`.

    A ``VaultCallError`` where an answer was expected fails that check with the error's ``code``
    as the detail, and the later checks still run.

    Args:
        vault: The vault client, as the Owner.
        root: The vault root.
        token: 8 to 32 lower-case letters and digits, new for each run.
        clock: Seconds that only go up.
        sleep: Waits that many seconds.

    Returns:
        The five checks in order.

    Raises:
        ValueError: A bad token.
        OSError: A probe note could not be made (after removing any that was).
    """  # noqa: DOC503 _probe raises the OSError
    if not re.fullmatch("[a-z0-9]{8,32}", token):
        raise ValueError("bad token")
    rel = f"notes/acceptance-{token}.md"
    shown, hidden = f"i{token}", f"r{token}"
    internal = class_dir(root, DataClass.INTERNAL) / rel
    restricted = class_dir(root, DataClass.RESTRICTED) / rel

    def seen() -> bool:
        return _found(vault, DataClass.INTERNAL, shown, rel)

    made: list[Path] = []
    try:
        for path, word in ((internal, shown), (restricted, hidden)):
            _probe(path, word)
            made.append(path)
        written = clock()
        checks = [_timed("edit shows", seen, "not seen", clock, sleep)]
        sleep(max(0.0, written + SEEN_WITHIN_S - clock()))
        checks.append(_stays_out(vault, hidden))
        checks.append(
            _refused(
                "restricted search refused",
                lambda: vault.search(DataClass.RESTRICTED, hidden, 10),
            )
        )
        checks.append(
            _refused("restricted read refused", lambda: vault.read(DataClass.RESTRICTED, rel))
        )
        internal.unlink(missing_ok=True)
        made.remove(internal)
        checks.append(_timed("delete shows", lambda: not seen(), "still there", clock, sleep))
        return checks
    finally:
        _remove_all(made)


def _left_notes(root: Path, token: str) -> list[Path]:
    """Return paths of acceptance notes left behind in the vault."""
    left: list[Path] = []
    for cls in (DataClass.INTERNAL, DataClass.RESTRICTED):
        note_path = class_dir(root, cls) / "notes" / f"acceptance-{token}.md"
        if os.path.lexists(note_path):
            left.append(note_path)
    return left


def main(argv: list[str] | None = None) -> int:
    """Run the check and print the report: ``--root`` and ``--socket``.

    One line per check: ``PASS`` or ``FAIL``, two spaces, the name, and the detail in brackets
    when there is one. Returns 0 when every check passed, otherwise 1. Refuses to run as root,
    because root is not a caller the service knows.

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.

    Returns:
        The exit status.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=VAULT_ROOT)
    parser.add_argument("--socket", type=Path, default=client.DEFAULT_SOCKET)
    args = parser.parse_args(argv)

    if os.geteuid() == 0:
        print("Run this as the Owner, not with sudo.", file=sys.stderr)  # noqa: T201
        return 1

    token = secrets.token_hex(8)
    vault = client.AivaultClient(args.socket)
    try:
        checks = run(
            vault,
            args.root,
            token,
            clock=time.monotonic,
            sleep=time.sleep,
        )
    except (OSError, ValueError) as error:
        error_name = type(error).__name__
        left = _left_notes(args.root, token)
        if left:
            print(f"The check stopped: {error_name}", file=sys.stderr)  # noqa: T201
            for note_path in left:
                print(  # noqa: T201
                    f"A test note is left: delete {note_path.relative_to(args.root)} in the vault.",
                    file=sys.stderr,
                )
        else:
            print(f"Could not make the test notes: {error_name}", file=sys.stderr)  # noqa: T201
        return 1

    for check in checks:
        if check.ok:
            if check.detail:
                print(f"PASS  {check.name} ({check.detail})")  # noqa: T201
            else:
                print(f"PASS  {check.name}")  # noqa: T201
        elif check.detail:
            print(f"FAIL  {check.name} ({check.detail})")  # noqa: T201
        else:
            print(f"FAIL  {check.name}")  # noqa: T201

    return 1 if any(not c.ok for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
