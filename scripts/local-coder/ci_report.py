"""Tells a work item that GitHub's CI failed on its branch (spec 9.3).

The factory pass opens an item's pull request and can read its CI; the queue owns the item and
makes the fix task. This file is the one join between them: it writes :data:`CI` into the item's
folder, and ``work_items.failed_jobs`` reads it.

Known limit: a branch whose CI ran while ``main`` was red still shows that failure once ``main``
is green, so it can get fix tasks for something it didn't cause. Rerunning its CI clears it.

Queue task fw4 writes the body; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

SWITCH = "factory.enabled"
"""The same switch file as ``factory_pass.SWITCH``."""
CI = "ci.json"
"""``{"version": 1, "sha": "<reviewed head>", "jobs": ["<name>", ...]}`` in ``work/<item>/``."""
OTHER = "other"
"""The job name used when CI failed but no single job is to blame; it parks the item."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def report(
    queue: Path,
    main_green: Callable[[], bool],
    check_state: Callable[[str], str],
    failed_jobs: Callable[[str], list[str]],
) -> list[str]:
    """Record the CI result of each item's open factory pull request; returns the lines to log.

    1. No regular file ``queue / SWITCH`` (a symbolic link doesn't count), or ``main_green()`` is
       false: return ``[]`` and ask GitHub nothing more. While ``main`` is red, a branch's
       failure may not be its own.
    2. The candidates are the tasks of ``queue / "status.json"`` whose ``state`` is ``"review"``
       and ``review`` is ``"approve"``, whose ``id`` has a number in ``prs`` of
       ``integrator.load_ledger(queue / "ledger.json")`` and is not the ``item`` of a row in its
       ``merges``, whose ``sha`` is 40 lowercase hex digits, and whose ``work_item`` matches
       ``[a-z0-9][a-z0-9-]{0,39}`` in full. Others are skipped. Of several candidates with one
       ``work_item``, only the one with the highest pull request number counts: a fix has a newer
       pull request than the branch it fixes.
    3. The item's folder is ``queue / "work" / <work_item>``. Skip it unless it, and
       ``queue / "work"``, are real directories and not symbolic links.
    4. ``check_state(sha)`` ``"failure"``: the jobs are ``failed_jobs(sha)``, or ``[OTHER]`` when
       that is empty. ``"success"``: the jobs are ``[]``, written only when a :data:`CI` for
       this ``sha`` is there already (a rerun passed). Any other answer writes nothing.
    5. A file that already says the same is left alone. Otherwise write a temporary file in the
       same folder and ``os.replace`` it onto :data:`CI`, so a link there is replaced and never
       followed. The line is ``"ci: <item> failed"``, or ``"ci: <item> passed"`` for ``[]``.

    An existing :data:`CI` that is a link, unreadable or malformed counts as absent. An
    ``Exception`` while handling one item adds ``"ci: <item> not recorded"`` and the rest go on;
    one from ``main_green``, the status file or the ledger gives ``["ci: not recorded"]``. No
    line holds a job name, a commit or an exception's text.

    Args:
        queue: The queue folder.
        main_green: Whether the newest ``main`` commit passed CI.
        check_state: ``GitHub.check_state``.
        failed_jobs: ``GitHub.failed_jobs``.

    Returns:
        The log lines, in order of ``work_item``.
    """
    _ = queue, main_green, check_state, failed_jobs
    _not_written("fw4-ci-report")
