"""The integrator: merges approved factory branches to ``main`` (spec v2 9.3.2, decision 259).

The integrator runs on the host as the Owner's LaunchAgent beside the queue. It opens one PR
per finished item, waits for GitHub's required ``ci`` check, re-runs ``spec_check``'s
protected-path check on the PR diff, and merges by squash through the GitHub API. Nothing
here touches the network directly; all GitHub calls go through :class:`GitHub`.

Queue tasks ig1-ig4 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is itself a protected path.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any, NoReturn

from github_client import GitHub
from merge_policy import Decision


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def load_ledger(path: str) -> dict[str, Any]:
    """Load the integrator JSON ledger from ``path``.

    The ledger has keys ``merges`` (list of :class:`MergeRecord` dicts),
    ``seeded`` (list of bools), and ``prs`` (task id -> PR number).

    Args:
        path: The file path to the ledger JSON.

    Returns:
        The ledger dict.
    """
    _not_written("ig1-ledger")


def save_ledger(path: str, ledger: dict[str, Any]) -> None:
    """Atomically save the integrator JSON ledger to ``path``.

    Writes to a temp file in the same directory, then ``os.replace``.

    Args:
        path: The file path to the ledger JSON.
        ledger: The ledger dict to save.
    """
    _not_written("ig1-ledger")


def ready(status: list[dict]) -> list[dict]:
    """Tasks from the queue's ``status.json`` that are ready to merge.

    A task is ready when its ``status`` field is ``"review"``, its ``review``
    field is ``"approve"``, and it has a ``risk`` field.

    Args:
        status: The list of task dicts from ``status.json``.

    Returns:
        The subset of tasks that are ready.
    """
    _not_written("ig2-ready")


def pr_text(task: dict) -> tuple[str, str]:
    """Build the PR title and body for a task.

    The title is ``<task id>: <title>``. The body lists the item's slice
    titles and criteria passed through the scrubber.

    Args:
        task: A task dict from the queue.

    Returns:
        (title, body) for the PR.
    """
    _not_written("ig2-pr-text")


def step(  # noqa: PLR0913,PLR0917
    task: dict,
    gh: GitHub,
    ledger: dict[str, Any],
    patterns: Sequence[str],
    today: date,
    allow_r1: bool,
) -> Decision:
    """Process one task: open/find PR, check CI, decide, merge.

    1. Open or find the PR for the task's branch.
    2. Run ``diffcheck.protected_hits`` on the PR files against ``patterns``.
    3. Check CI state via ``gh.check_state``.
    4. Call ``merge_policy.brake`` and ``merge_policy.decide``.
    5. When the decision is ``"merge"``, call ``gh.merge`` and record the
       :class:`MergeRecord` in the ledger.

    Args:
        task: The task dict from the queue.
        gh: The GitHub client.
        ledger: The integrator ledger dict.
        patterns: Protected-path patterns from ``diffcheck.load_patterns``.
        today: The current date for daily cap checks.
        allow_r1: Whether R1 auto-merge is enabled.

    Returns:
        The :class:`Decision` from ``decide``.
    """
    _not_written("ig3-step")


def main(argv: list[str] | None = None) -> None:
    """Run one integrator pass over all ready tasks.

    Loads the ledger, finds ready tasks, processes each via ``step``,
    and saves the ledger.

    Args:
        argv: Command-line arguments (for testing).
    """
    _not_written("ig4-main")
