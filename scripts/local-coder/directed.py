"""Rules for work the Owner sent through Atlas (spec v2 section 19.4, decision 269).

Claude and Codex come first. Work directed through Atlas uses one worker at most, starts behind
their ready work, and merges only after one of them approved exactly the commit to be merged. A
local review or a green CI is not enough, and while both are at their usage limits it waits.

Where work came from is read from its id: Brain gives every request sent from Atlas's chat an id
that starts with :data:`PREFIX`, and ``work_plan`` builds every task id from it. A split, a fix or
a task built on such a branch is directed too, whatever its own id says. The queue also notes the
answer on each task it starts (``from_atlas``), because a branch keeps the commits it was built on
even after the task they came from was replaced or merged in another version.

Pure functions, standard library only. Queue tasks ad9a and ad9b write the bodies; the docstrings
and constants are the contract (pinned in ``test_factory_contracts.py``). This file is a protected
path.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Any

PREFIX = "atlas-"
REVIEWERS = ("claude", "codex")
"""Whose verdict counts: the exact ``reviewer`` in ``queue/frontier-reviews.jsonl``."""
APPROVES = "as_is"
SHARE_FROM = 3
"""The number of workers from which one may go to Atlas's work while other work is ready."""
WAITS = "waits for Claude or Codex to check it"

Task = dict[str, Any]


def _unmerged(task_id: str, by_id: Mapping[str, Task]) -> list[str]:
    """The tasks whose commits are part of a branch built on ``task_id``.

    Args:
        task_id: A dependency.
        by_id: Every task record by id.

    Returns:
        Nothing for a done task, the replacements' own answers for a split one, else the task.
    """
    found: list[str] = []
    todo, seen = [task_id], set[str]()
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        task = by_id.get(current, {})
        if task.get("state") == "done":
            continue
        replacements = task.get("replaced_by") or []
        if task.get("state") == "superseded" and replacements:
            todo += replacements
        else:
            found.append(current)
    return found


def directed(task_id: str, by_id: Mapping[str, Task]) -> bool:
    """Whether a task is, or contains, work directed through Atlas.

    True when any task reached from ``task_id`` has an id or a ``work_item`` that starts with
    :data:`PREFIX`, or a true ``from_atlas``: the queue's note, made anew each time it starts the
    task, that its branch was built on such work. ``task_id`` itself is reached; from a reached
    task, so are:

    - every id in its ``depends_on``, unless that task's ``state`` is ``done``: until it is
      merged, its commits are part of this branch. For a ``superseded`` one with a
      ``replaced_by``, the tasks listed there count in its place;
    - every task whose ``replaced_by`` lists it: a split keeps its origin.

    An id that ``by_id`` lacks is judged by the id alone. Each id is followed once, so a cycle
    ends. A ``depends_on`` or ``replaced_by`` that is missing or None counts as empty.

    Args:
        task_id: The task.
        by_id: Every task record by id.

    Returns:
        True when the rules of this file apply to it.
    """
    todo, seen = [task_id], set[str]()
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        task = by_id.get(current, {})
        origins = (current, str(task.get("work_item") or ""))
        if task.get("from_atlas") or any(origin.startswith(PREFIX) for origin in origins):
            return True
        for needed in task.get("depends_on") or []:
            todo += _unmerged(needed, by_id)
        todo += [key for key, other in by_id.items() if current in (other.get("replaced_by") or [])]
    return False


def missing_check(
    task: Task, by_id: Mapping[str, Task], verdicts: Mapping[str, Mapping[str, Any]]
) -> str:
    """Why a finished task may not merge yet, or ``""``.

    ``""`` when the task is not :func:`directed`. Otherwise ``""`` only when ``verdicts`` has a
    record for its id whose ``verdict`` is :data:`APPROVES`, whose ``reviewer`` is one of
    :data:`REVIEWERS` and whose ``sha`` is a non-empty string equal to the task's own ``sha``. In
    every other case, a malformed value included, :data:`WAITS`.

    Args:
        task: The task record.
        by_id: Every task record by id.
        verdicts: ``local_review.frontier_records`` of the queue's verdict file.

    Returns:
        The reason, or an empty string.
    """
    if not directed(task["id"], by_id):
        return ""
    record = verdicts.get(task["id"])
    if not isinstance(record, Mapping):
        return WAITS
    sha = record.get("sha")
    approved = record.get("verdict") == APPROVES and record.get("reviewer") in REVIEWERS
    same_commit = isinstance(sha, str) and sha != "" and sha == task.get("sha")
    return "" if approved and same_commit else WAITS


def pick(  # noqa: PLR0913,PLR0917 (what the supervisor knows at this moment)
    ready: Sequence[Task],
    running: Sequence[Task],
    free: int,
    workers: int,
    by_id: Mapping[str, Task],
    choose: Callable[[list[Task], list[Task], int], list[Task]],
) -> list[Task]:
    """The tasks to start now, with Atlas's behind the others and on one worker at most.

    1. With ``free`` below 1: an empty list.
    2. ``chosen`` is ``choose(<ready without the directed ones>, <running>, free)``.
    3. The candidate is the first :func:`directed` task of ``ready``. There is none while a
       directed task is in ``running``.
    4. With a candidate: it is added at the end while ``chosen`` is shorter than ``free``. When
       ``chosen`` is full it takes the last place if ``workers`` is at least
       :data:`SHARE_FROM`; with fewer workers it waits.

    So work directed through Atlas moves on a busy queue but never slows it by more than one
    worker, and on a small queue it runs only when nothing else can.

    Args:
        ready: The tasks that can start, best first.
        running: The tasks running now.
        free: Workers without a task.
        workers: All workers.
        by_id: Every task record by id.
        choose: ``task_queue.choose``.

    Returns:
        The tasks to start, at most ``free``.
    """
    if free < 1:
        return []

    non_directed = [t for t in ready if not directed(t["id"], by_id)]
    running_list = list(running)
    chosen = choose(non_directed, running_list, free)

    # Find the first directed task in ready; none if a directed task is running
    if any(directed(t["id"], by_id) for t in running):
        return chosen

    candidate = None
    for t in ready:
        if directed(t["id"], by_id):
            candidate = t
            break

    if candidate is None:
        return chosen

    if len(chosen) < free:
        chosen.append(candidate)
        return chosen

    # chosen is full; candidate takes the last place if workers >= SHARE_FROM
    if workers >= SHARE_FROM:
        chosen[-1] = candidate

    return chosen
