"""The Phase 2 acceptance check on the installed Mac (spec v2 10, Phase 2 exit criteria).

The Owner runs it at the desk or over Remote Control: ``python -m aiplatform.vault.acceptance``.
It proves three things against the running vault service, with notes it makes and removes itself:

- a note edited in any editor can be found within 10 seconds, and is gone again once deleted;
- a restricted note can't be found from an internal or a public search;
- the job runner is refused restricted reads and searches outright.

It prints one line per check and never prints a note's text. Queue tasks pa1 and pa2 write the
bodies.
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, Protocol

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import VAULT_ROOT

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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = vault, root, token, clock, sleep
    _not_written("pa1-acceptance-run")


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
    _ = argv, VAULT_ROOT
    _not_written("pa2-acceptance-main")


if __name__ == "__main__":
    sys.exit(main())
