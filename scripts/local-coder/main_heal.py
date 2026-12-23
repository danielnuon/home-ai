"""Heals ``main`` when its CI goes red (spec v2 9.3.2 and 9.3.7, decision 262).

The factory pass runs :func:`watch` every ten minutes, behind the same switch as its merges. One
red window (the commits since the last green one) is one case, kept in :data:`CASE`. The failed
jobs run once more first, which answers a flaky check. If they fail again, factory merges are
undone by a revert pull request; anyone else's merge gets a work item that fixes forward. When
neither can work the case parks and the Owner is told (``attention.py``).

Known limit: the integrator merges nothing while ``main`` is red, so the fix of a work item waits
for a merge by hand. A revert merges by itself once its own CI is green.

Queue tasks mh1 to mh6 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import dataclasses
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, NoReturn

SWITCH = "factory.enabled"
"""The same switch file as ``factory_pass.SWITCH``."""
CASE = "heal/main.json"
"""The open case, in the queue folder: exactly the keys ``version`` (1), ``signature``, ``first``
and ``head`` (the oldest and newest red commit), ``jobs``, ``opened`` (ISO time), ``step`` (one of
:data:`STEPS`), ``revert`` (the revert's commit, or ``""``), ``tries`` (failed merges of it) and
``reverted``."""
CLOSED = "heal/closed.jsonl"
"""One line per closed case: ``version`` (1), ``signature``, ``source`` (``"ci"``), ``first``,
``opened`` and ``closed`` (ISO times), ``state`` (``"flaky"``, ``"healed"`` or ``"parked"``) and
``reverted``."""
STEPS = ("rerun", "revert", "fix", "parked")
"""How far a case is: the jobs run again, a revert waits for its CI, a work item is fixing it, or
it needs the Owner."""
MAX_TRIES = 3
"""Failed attempts to merge one revert before the case parks."""

Git = Callable[[Sequence[str]], str]
"""Runs ``git`` with the given arguments in the queue's checkout and returns stripped output;
raises ``OSError`` when git fails."""


@dataclasses.dataclass(frozen=True)
class Tools:
    """What :func:`watch` needs from GitHub and git, so tests need neither.

    ``history`` gives ``main``'s commits as ``main_watch`` reads them. ``failed_jobs``,
    ``rerun``, ``check_state``, ``open_pr`` and ``merge`` are the ``GitHub`` methods of those
    names (``rerun`` is ``rerun_failed``). ``push_revert`` is :func:`push_revert` with its git.
    """

    history: Callable[[], list[tuple[str, str, str]]]
    failed_jobs: Callable[[str], list[str]]
    rerun: Callable[[str], None]
    check_state: Callable[[str], str]
    push_revert: Callable[[Sequence[str]], str]
    open_pr: Callable[[str, str, str], int]
    merge: Callable[[int, str], str]


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def next_step(  # noqa: PLR0913,PLR0917 the case and all that is known about it
    case: Mapping[str, Any] | None,
    window: Sequence[str],
    factory: set[str],
    jobs: Sequence[str],
    allowed: bool,
    revert_state: str,
) -> str:
    """What to do about a red ``main`` now.

    The first rule that applies wins:

    1. No ``case``, or its ``first`` is not ``window[0]``: ``"rerun"``.
    2. Its ``step`` is ``"fix"`` or ``"parked"``: ``"wait"``.
    3. Its ``step`` is ``"revert"`` and its ``head`` is still ``window[-1]``: when ``tries`` is
       :data:`MAX_TRIES` or more, ``"park"``; else by ``revert_state``: ``"success"`` gives
       ``"merge"``, ``"failure"`` goes on with rule 6, anything else gives ``"wait"``.
    4. Not ``allowed``: ``"park"``.
    5. Every commit of ``window`` is in ``factory``: ``"revert"``.
    6. ``jobs`` is not empty and every job is in ``work_plan.CI_JOBS``: ``"fix"``.
    7. Otherwise ``"park"``.

    Args:
        case: The open case, or None.
        window: The red commits since the last green one, oldest first; never empty.
        factory: The commits the integrator merged.
        jobs: The CI jobs that failed on the newest red commit.
        allowed: Whether ``heal.limits_ok`` allows one more attempt.
        revert_state: ``check_state`` of the case's revert, ``""`` when there is none.

    Returns:
        ``"rerun"``, ``"revert"``, ``"merge"``, ``"fix"``, ``"park"`` or ``"wait"``.
    """
    _ = case, window, factory, jobs, allowed, revert_state
    _not_written("mh1-next-step")


def fix_item(queue: Path, first: str, jobs: Sequence[str]) -> bool:
    """Make the work item that gets the failed jobs green again.

    The folder is ``queue / "work" / "heal-<first 12 digits of first>"``. When it is a real
    folder already, nothing is written and the answer is True, so a pass that was interrupted can
    go on. When that name is anything else, or ``queue / "work"`` is a symbolic link, the answer
    is False. ``work`` is made when missing. The item is made under a temporary name that is no
    valid item id (it starts with a dot), filled, and renamed, so the queue never sees half an
    item. It holds:

    - ``work_items.REQUEST``: the text of the requirements below.
    - ``work_items.store_answer(folder, "requirements", ...)`` of this object, for the jobs in
      the order of ``work_plan.CI_JOBS``: ``title`` ``"Get main's checks green again"``;
      ``problem`` one line per job, ``"CI's <job> job fails on main since commit <first 12
      digits>."``; ``criteria`` one per job: given ``"main as it is now"``, when
      ``"<the job's command> runs"``, then ``"it passes"``; ``leaves_out``
      ``["Skipping, loosening or removing a test or a check", "Any change the failure doesn't
      need"]``.
    - ``work_items.APPROVED`` with ``version`` 1 and the ``digest`` that ``work_items.approved``
      wants. A repair of the factory's own checks needs no approval of its requirements (spec v2
      9.3.7); its merge still follows every rule.

    No text from CI's output goes in: only job names this repository defines.

    Args:
        queue: The queue folder.
        first: The oldest red commit, 40 hex digits.
        jobs: The failed jobs, each in ``work_plan.CI_JOBS``.

    Returns:
        True when the item is there now.

    Raises:
        ValueError: ``first`` is not 40 lowercase hex digits, or ``jobs`` is empty or holds
            another name.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = queue, first, jobs
    _not_written("mh2-fix-item")


def revert_name(head: str) -> str:
    """The branch that undoes the red window ending at ``head``.

    Args:
        head: The newest red commit.

    Returns:
        ``"local/revert-<first 12 digits>"``.
    """
    return f"local/revert-{head[:12]}"


def push_revert(git: Git, shas: Sequence[str]) -> str:
    """Push one commit that undoes ``shas`` and return its id.

    In order: ``fetch -q origin main``; then in a new temporary folder, never in the checkout's
    own files, ``worktree add -q --detach <folder>/tree <shas[0]>``. The rest runs with
    ``-C <folder>/tree`` in front: ``revert --no-commit <shas>``; ``commit -q -m <message>``;
    ``rev-parse HEAD``; ``push -q origin +HEAD:refs/heads/<revert_name(shas[0])>``. The message
    is ``"Revert <n> factory merge(s) that broke main"``, an empty line, one full commit id per
    line, an empty line and ``"Status-Unchanged: undoes merged work"``. The forced push only ever
    touches this one name, which nothing else uses.

    ``worktree remove --force <folder>/tree`` always runs at the end, also after a failure, and
    its own failure is ignored.

    Args:
        git: Runs git in the queue's checkout.
        shas: The commits to undo, newest first; ``shas[0]`` is ``main``'s newest commit.

    Returns:
        The full id of the pushed commit.

    Raises:
        ValueError: ``shas`` is empty or one is not 40 lowercase hex digits. Git isn't called.
        OSError: A git step failed, such as a revert that conflicts. Nothing was pushed, or the
            push itself failed.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = git, shas
    _not_written("mh3-push-revert")


def read_case(queue: Path) -> dict[str, Any] | None:
    """The open case, or None when there is none.

    Args:
        queue: The queue folder.

    Returns:
        The object in :data:`CASE`. None when the file is missing, a symbolic link, over 16,384
        bytes, not an object with exactly the documented keys and types, or its ``step`` is
        unknown.
    """
    _ = queue
    _not_written("mh4-case-file")


def save_case(queue: Path, case: Mapping[str, Any]) -> None:
    """Write :data:`CASE`: a temporary file in the same folder, then ``os.replace``.

    Args:
        queue: The queue folder. ``heal`` is made when missing.
        case: The case.

    Raises:
        OSError: ``heal`` is a symbolic link, or the write failed.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = queue, case
    _not_written("mh4-case-file")


def close_case(queue: Path, case: Mapping[str, Any], now: datetime) -> None:
    """Record a case whose ``main`` is green again, then delete :data:`CASE`.

    Appends one line to :data:`CLOSED`. ``state`` is ``"flaky"`` when the case's ``step`` is
    ``"rerun"``, ``"parked"`` when it is ``"parked"``, else ``"healed"``. The line is written
    first: a crash between the two gives a second line, never a lost case.

    Args:
        queue: The queue folder.
        case: The case.
        now: The time, timezone-aware.
    """
    _ = queue, case, now
    _not_written("mh4-case-file")


def past_cases(queue: Path) -> list[dict[str, Any]]:
    """Earlier cases in the shape ``heal.limits_ok`` reads.

    Args:
        queue: The queue folder.

    Returns:
        One ``{"signature", "time", "open"}`` per readable line among the last 200 of
        :data:`CLOSED`, with ``time`` its ``opened`` as a timezone-aware datetime and ``open``
        False. Other lines are skipped; no file, or a symbolic link, gives an empty list.
    """
    _ = queue
    _not_written("mh4-case-file")


def watch(queue: Path, tools: Tools, now: datetime) -> list[str]:
    """One look at ``main``; returns the lines to log.

    1. No regular file ``queue / SWITCH`` (a symbolic link doesn't count): ``[]``, and no tool is
       called.
    2. ``rows = tools.history()``; the window is ``main_watch.since_last_green(rows,
       rows[0][0])``. None (CI still runs, or no green commit in sight): ``[]``. Empty: close an
       open case and return ``["main: green again"]``, or ``[]`` when there is none.
    3. The jobs are ``tools.failed_jobs(rows[0][0])``, the signature is ``heal.signature("main",
       ",".join(jobs))``, ``allowed`` is ``heal.limits_ok(past_cases(queue), signature, now)``,
       and ``factory`` holds the ``sha`` of every merge in ``integrator.load_ledger(queue /
       "ledger.json")``. ``tools.check_state`` is asked only about the ``revert`` of a case that
       has one. Then :func:`next_step`.
    4. ``rerun``: save a new case first (``step`` ``"rerun"``), then ``tools.rerun(head)``. The
       line is ``"main: checks run again"``, or ``"main: rerun refused"`` after an ``Exception``;
       either way the next pass treats a red ``main`` as really broken.
    5. ``revert``: ``tools.push_revert`` with the window newest first, then ``tools.open_pr``
       with :func:`revert_name`, the title ``"Revert factory merges that broke main"`` and the
       window's commit ids, one per line, as the body. Save ``step`` ``"revert"``, ``head``,
       ``revert`` and ``tries`` 0. The line is ``"main: revert proposed"``. An ``Exception``
       (such as a conflict) does what rules 6 and 7 of :func:`next_step` say instead.
    6. ``merge``: set ``reverted`` true on the window's merges in the ledger and save it with
       ``integrator.save_ledger`` before merging, because a merge without the mark would hide a
       bad change from the quality brake. Then ``tools.open_pr`` again (it finds the open one)
       and ``tools.merge(number, revert)``; save ``reverted`` true. The line is ``"main: merges
       undone"``. An ``Exception`` adds one to ``tries`` and gives ``"main: revert not merged"``.
    7. ``fix``: :func:`fix_item`, save ``step`` ``"fix"``; ``"main: fix requested"``. When it
       answers False, or raises, park instead.
       ``park``: save ``step`` ``"parked"``; ``"main: needs the Owner"``. ``wait``: ``[]``.

    Steps 5 to 7 keep the case's ``first``, ``opened`` and ``signature`` and refresh ``jobs`` and
    ``head``. An ``Exception`` anywhere else gives ``["main: not checked"]``. No line holds a job
    name, a commit or an exception's text.

    Args:
        queue: The queue folder.
        tools: GitHub and git.
        now: The time, timezone-aware.

    Returns:
        The log lines, at most one.
    """
    _ = queue, tools, now
    _not_written("mh5-watch")
