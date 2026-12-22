"""Self-healing for failed factory checks (spec v2 9.3.7, decision 262).

The factory merges local work without Claude, so a failed check must be diagnosed and
retried automatically before any human or model is asked. This module provides the
deterministic helpers that the queue uses to triage failures, compute evidence, and decide
the next action. Pure functions over text: no git, no files, no clock. The queue's heal
step calls them. The protected interface is pinned in ``test_factory_contracts.py``.
"""

from datetime import datetime
from typing import Any


def _not_written(task: str) -> None:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.
    """
    raise NotImplementedError(f"written by queue task {task}")


def signature(check: str, first_error: str) -> str:
    """A dedup key for a failed check.

    SHA-256 of the check name plus the first error line with numbers, /tmp paths, hex ids
    and times removed, then the first 16 hex chars of the digest.

    Args:
        check: The check's name (e.g. ``pytest`` or ``ruff``).
        first_error: The first error line from the check output.

    Returns:
        The first 16 hex characters of the SHA-256 digest.
    """
    _not_written("hl1-signature")


def evidence(  # noqa: PLR0913,PLR0917
    check: str,
    command: str,
    exit_code: int,
    output: str,
    commit: str,
    now: str,
) -> dict[str, Any]:
    """Build the evidence dict for a failed check.

    The 9.3.7 fields: check name, command, exit code, scrubbed head and tail of output
    (each capped at 4,000 characters), commit, and time.

    Args:
        check: The check's name.
        command: The command that was run.
        exit_code: The process exit code.
        output: The full check output.
        commit: The commit SHA that triggered the failure.
        now: The ISO-8601 timestamp of the failure.

    Returns:
        A dict with keys ``check``, ``command``, ``exit_code``, ``head``, ``tail``,
        ``commit``, and ``time``.
    """
    _not_written("hl2-evidence")


def triage(output: str, patterns: list[str]) -> str:
    """Classify a failure as infrastructure or real.

    Matches ``output`` against each pattern in ``patterns`` (from
    ``config/factory/infra_patterns.txt``). Returns ``"infra"`` if any pattern matches,
    ``"real"`` otherwise.

    Args:
        output: The check output to classify.
        patterns: The list of infrastructure patterns.

    Returns:
        ``"infra"`` or ``"real"``.
    """
    _not_written("hl3-triage")


def next_action(cause: str, lineage_repairs: int) -> str:
    """Decide the next action for a failed queue task.

    The 9.3.7 queue table maps causes to actions:

    - ``steps`` → ``retry_more_steps``
    - ``outside_paths`` → ``retry_with_files``
    - ``no_change`` → ``retry_with_message``
    - ``check_failed`` → ``retry_with_output``
    - ``overflow`` → ``split``
    - ``spec_error`` → ``repair_spec``
    - ``infra`` → ``backoff``

    A task lineage gets at most 2 automatic repairs or splits. After that it parks.

    Args:
        cause: The failure cause from the queue.
        lineage_repairs: How many repairs/splits this lineage has already had.

    Returns:
        The action string.
    """
    _not_written("hl4-next-action")


def limits_ok(cases: list[dict[str, Any]], signature: str, now: datetime) -> bool:
    """Check whether a new heal attempt is within limits.

    At most 3 attempts per signature in 48 hours, and at most 5 open cases total.

    Args:
        cases: The list of existing heal cases, each a dict with ``signature`` and
            ``time`` (a datetime) keys.
        signature: The signature to check.
        now: The current time.

    Returns:
        True if a new attempt is allowed.
    """
    _not_written("hl5-limits-ok")
