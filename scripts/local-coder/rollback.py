"""Undoes the factory's own merges when they broke ``main`` (spec v2 9.3.2, stage F1).

The factory pass runs :func:`run` just before ``main_heal.watch``, behind the same switch. It acts
only after the failed jobs ran a second time and ``main`` is still red with no job running, and
only when every commit since the last green one is a merge the factory made. Then it puts the last
green commit's files back through a pull request that must pass CI, like any other change, and
marks those merges as reverted, which the quality brake counts when they were R1.

The undo holds exactly the files that passed before, so its green check means something. When a
check fails for a reason outside the repository, the undo fails too and is never merged.

``recovery_plan``, ``recovery_step`` and ``recovery_ledger`` decide; this file does what they say.
It never touches a commit somebody else made, and closing its pull request stops it. The docstrings
and constants are the contract (pinned in ``test_factory_contracts.py``). Protected path.
"""

import dataclasses
import json
import os
import tempfile
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

SWITCH = "factory.enabled"
"""The same switch file as ``factory_pass.SWITCH``."""
UNDO = "heal/undo.json"
"""The undo under way, in the queue folder: exactly the keys ``version`` (1), ``head`` (``main``
when it began), ``green`` (the last commit that passed), ``targets`` (``[commit, item]`` pairs,
newest first), ``branch``, ``commit`` (the undo), ``pr`` (its number or null), ``merged`` (its
merge commit or null) and ``since`` (ISO time of the last step)."""
LEDGER = "ledger.json"
"""The integrator's ledger, in the queue folder."""
DEADLINE = timedelta(hours=6)
"""How long an undo may stand still before the Owner is asked."""
SECOND_RUN = timedelta(seconds=30)
"""``ci`` must have ended this long after the rerun was asked for, or it is still the first run's
answer: GitHub refused the rerun."""
REASON = "Status-Unchanged: puts back the files of the last green commit"
"""The trailer that tells CI's status check why ``docs/STATUS.md`` didn't change."""


class Remote(Protocol):
    """What :func:`run` needs from ``github_client.GitHub``; its docstrings say what each does."""

    def _main_history(self) -> list[tuple[str, str, str]]:
        """``main``'s commits, newest first."""
        ...

    def tree_of(self, commit: str) -> str:
        """All files of a commit, as one id."""
        ...

    def commit_tree(self, tree: str, parent: str, message: str) -> str:
        """A new commit."""
        ...

    def ci_ended(self, sha: str) -> str:
        """When its CI ended."""
        ...

    def branch_commit(self, branch: str) -> str | None:
        """Where a branch points."""
        ...

    def undo_branch(self, branch: str, commit: str) -> None:
        """Point the undo's branch at it."""
        ...

    def open_pr(self, head: str, title: str, body: str) -> int:
        """Open or find the pull request."""
        ...

    def pr_open(self, number: int) -> bool:
        """Whether it is open."""
        ...

    def close_pr(self, number: int) -> None:
        """Close it without merging."""
        ...

    def merged_commit(self, number: int, branch: str, sha: str) -> str | None:
        """Its merge commit, if any."""
        ...

    def check_state(self, sha: str) -> str:
        """What CI says."""
        ...

    def merge(self, number: int, sha: str) -> str:
        """Merge it."""
        ...


def run(queue: Path, connect: Callable[[], Remote], now: datetime) -> list[str]:
    """One step of an undo; returns the lines to log.

    1. No regular file ``queue / SWITCH`` (a symbolic link doesn't count): ``[]``, and
       ``connect`` is not called, so the token stays unread.
    2. No :data:`UNDO` file: :func:`begin`. When it answers None, ``[]``. Otherwise save it, set
       the case's ``step`` to ``"fix"`` so that ``main_heal`` waits, and go on with 3.
    3. An undo that is merged: ``main``'s newest commit green: delete :data:`UNDO`,
       ``["undo: main is green again"]``. Red: park. Pending: wait.
       An undo that is not merged while ``main`` is green again anyway: close its pull
       request, so nobody merges it later, delete :data:`UNDO`,
       ``["undo: not needed any more"]``.
    4. Otherwise ``recovery_step.next_action``. ``propose``: make the branch and the pull request
       and save its number, ``["undo: pull request opened"]``. ``ready``: merge it, then as
       ``record``, but wait while ``main`` is pending. ``record``: mark the targets in the ledger,
       save ``merged``, ``["undo: merged"]``. ``wait``: wait. ``park`` and ``refresh`` (``main``
       moved, so the undo no longer fits): park. An undo that is merged but left other files than
       the last green commit's, because something else landed in between, marks the targets too, so
       the quality brake knows, and then parks.
    5. To wait is ``[]``, or to park when ``since`` is more than :data:`DEADLINE` ago.
    6. To park: set the case's ``step`` to ``"parked"``, which puts a card on Today, delete
       :data:`UNDO`, ``["undo: needs the Owner"]``. The pull request stays as it is.

    An ``Exception`` gives ``["undo: not checked"]``, and the next pass tries again; when nothing
    got further for longer than :data:`DEADLINE`, it parks too. An :data:`UNDO` file that is a
    link, or not as documented, parks. No line holds an item, a commit or an exception's text.

    Args:
        queue: The queue folder.
        connect: Gives the GitHub client.
        now: The time, timezone-aware.

    Returns:
        The log lines, at most one.
    """
    switch = queue / SWITCH
    if switch.is_symlink() or not switch.is_file():
        return []
    undo = None
    try:
        if os.path.lexists(queue / UNDO):
            undo = _read(queue)
            if undo is None:
                return _park(queue, now)
        github = connect()
        if undo is None:
            undo = begin(queue, github, now)
            if undo is None:
                return []
            _save(queue, undo)
        _mark_case(queue, "fix", now)
        return _go_on(queue, github, undo, now)
    except Exception:  # noqa: BLE001 (the next pass tries again)
        return _park(queue, now) if undo is not None and _overdue(undo, now) else [_FAILED]


_FAILED = "undo: not checked"
_KEYS = {"version", "head", "green", "targets", "branch", "commit", "pr", "merged", "since"}


def begin(queue: Path, github: Remote, now: datetime) -> dict[str, Any] | None:
    """The undo to start now, or None when there is nothing the factory may undo.

    None unless ``main_heal.read_case`` has a case whose ``step`` is ``"rerun"``, ``main``'s newest
    commit is that case's ``head`` and red, its ``ci`` ended at least :data:`SECOND_RUN` after the
    case's ``since``, ``recovery_plan.proposal_span`` answers ``"propose"`` for the ledger's
    merges, and the oldest of them is the case's ``first``. Then the commit is made: the last green
    commit's files on top of ``main``, with the title of ``recovery_plan.request_text`` and
    :data:`REASON` as its message. No branch points at it yet. When an earlier undo of the same
    commit left its branch with those very files, that branch's commit is used again.

    Args:
        queue: The queue folder.
        github: GitHub.
        now: The time, timezone-aware.

    Returns:
        The content of :data:`UNDO`, or None.
    """
    import main_heal
    import recovery_plan

    case = main_heal.read_case(queue)
    if case is None or case["step"] != "rerun":
        return None
    rows = github._main_history()
    head, _parent, state = rows[0]
    if state != "red" or head != case["head"]:
        return None
    records = _records(_ledger(queue)["merges"])
    action, green, pairs = recovery_plan.proposal_span(rows, head, records)
    if action != "propose" or pairs[-1][0] != case["first"]:
        return None
    if not _ran_again(github, case):
        return None
    branch, title, _body = recovery_plan.request_text(head, [sha for sha, _item in pairs])
    commit = github.branch_commit(branch)
    if commit is None or not _same_files(github, commit, green):
        commit = github.commit_tree(github.tree_of(green), head, f"{title}\n\n{REASON}")
    return {
        "version": 1,
        "head": head,
        "green": green,
        "targets": [list(pair) for pair in pairs],
        "branch": branch,
        "commit": commit,
        "pr": None,
        "merged": None,
        "since": now.isoformat(),
    }


def _ran_again(github: Remote, case: Mapping[str, Any]) -> bool:
    """Whether ``ci`` answered a second time, after the rerun this case asked for."""
    ended = github.ci_ended(case["head"])
    asked = datetime.fromisoformat(case["since"])
    return bool(ended) and datetime.fromisoformat(ended) >= asked + SECOND_RUN


def _go_on(queue: Path, github: Remote, undo: dict[str, Any], now: datetime) -> list[str]:
    """Take the next step of a saved undo."""
    import recovery_step

    head, _parent, state = github._main_history()[0]
    if undo["merged"] is not None:
        return _finish(queue, undo, state, now)
    merged, pr_state = _pull(github, undo)
    if merged is None and state == "green":
        if pr_state == "open":
            github.close_pr(undo["pr"])
        (queue / UNDO).unlink(missing_ok=True)
        return ["undo: not needed any more"]
    check = github.check_state(undo["commit"])
    step = recovery_step.next_action(
        head_matches=head == undo["head"],
        tree_matches=_same_files(github, undo["commit"], undo["green"])
        and (merged is None or _same_files(github, merged, undo["green"])),
        pr_state=pr_state,
        check=check if check in {"success", "failure"} else "pending",
        merged_sha=merged,
    )
    if step == "propose":
        return _propose(queue, github, undo, now)
    if step == "ready" and state != "red":
        step = "wait"
    if step == "ready":
        # The client only merges a pull request it has looked up itself in this pass.
        number = github.open_pr(undo["branch"], *_text(undo))
        if number != undo["pr"]:
            return _park(queue, now)
        merged = github.merge(number, undo["commit"])
        step = "record" if _same_files(github, merged, undo["green"]) else "park"
    if merged is not None:
        lines = _record(queue, undo, merged, now)
        return lines if step == "record" else _park(queue, now)
    return _wait(queue, undo, now) if step == "wait" else _park(queue, now)


def _finish(queue: Path, undo: Mapping[str, Any], state: str, now: datetime) -> list[str]:
    """Whether ``main`` is green now that the undo is on it."""
    if state == "green":
        (queue / UNDO).unlink(missing_ok=True)
        return ["undo: main is green again"]
    return _park(queue, now) if state == "red" else _wait(queue, undo, now)


def _pull(github: Remote, undo: Mapping[str, Any]) -> tuple[str | None, str]:
    """The undo's merge commit, if any, and the state of its pull request."""
    if undo["pr"] is None:
        return None, "missing"
    merged = github.merged_commit(undo["pr"], undo["branch"], undo["commit"])
    if merged is not None:
        return merged, "merged"
    return None, "open" if github.pr_open(undo["pr"]) else "closed"


def _text(undo: Mapping[str, Any]) -> tuple[str, str]:
    """The pull request's title and body."""
    import recovery_plan

    shas = [sha for sha, _item in undo["targets"]]
    _branch, title, body = recovery_plan.request_text(undo["head"], shas)
    return title, body


def _propose(queue: Path, github: Remote, undo: dict[str, Any], now: datetime) -> list[str]:
    """Point the branch at the commit and open the pull request; both are safe to repeat."""
    github.undo_branch(undo["branch"], undo["commit"])
    number = github.open_pr(undo["branch"], *_text(undo))
    _save(queue, {**undo, "pr": number, "since": now.isoformat()})
    return ["undo: pull request opened"]


def _record(queue: Path, undo: dict[str, Any], merged: str, now: datetime) -> list[str]:
    """Mark the undone merges in the ledger, then remember that the undo is on ``main``."""
    import integrator
    import recovery_ledger

    ledger = _ledger(queue)
    targets = [(sha, item) for sha, item in undo["targets"]]
    after = recovery_ledger.marked(_records(ledger["merges"]), targets)
    for row, record in zip(ledger["merges"], after, strict=True):
        row["reverted"] = record.reverted
    integrator.save_ledger(str(queue / LEDGER), ledger)
    _save(queue, {**undo, "merged": merged, "since": now.isoformat()})
    return ["undo: merged"]


def _same_files(github: Remote, one: str, other: str) -> bool:
    """Whether two commits hold exactly the same files."""
    return github.tree_of(one) == github.tree_of(other)


def _ledger(queue: Path) -> dict[str, Any]:
    """The integrator's ledger."""
    import integrator

    return integrator.load_ledger(str(queue / LEDGER))


def _records(merges: Sequence[Mapping[str, Any]]) -> list[Any]:
    """The ledger's merges as ``merge_policy.MergeRecord``, in the same order."""
    import merge_policy

    names = [field.name for field in dataclasses.fields(merge_policy.MergeRecord)]
    return [merge_policy.MergeRecord(**{name: row[name] for name in names}) for row in merges]


def _overdue(undo: Mapping[str, Any], now: datetime) -> bool:
    """Whether the undo has stood still for longer than :data:`DEADLINE`."""
    return now - datetime.fromisoformat(undo["since"]) > DEADLINE


def _wait(queue: Path, undo: Mapping[str, Any], now: datetime) -> list[str]:
    """Nothing to do yet, unless it has taken too long."""
    return _park(queue, now) if _overdue(undo, now) else []


def _park(queue: Path, now: datetime) -> list[str]:
    """Hand the red ``main`` to the Owner and forget the undo."""
    _mark_case(queue, "parked", now)
    (queue / UNDO).unlink(missing_ok=True)
    return ["undo: needs the Owner"]


def _mark_case(queue: Path, step: str, now: datetime) -> None:
    """Set the open case's ``step``, so ``main_heal`` waits and Today says what is going on."""
    import main_heal

    case = main_heal.read_case(queue)
    if case is not None and case["step"] != step:
        main_heal.save_case(queue, {**case, "step": step, "since": now.isoformat()})


def _read(queue: Path) -> dict[str, Any] | None:
    """The saved undo, or None when the file is a link or not as documented."""
    path = queue / UNDO
    if path.is_symlink() or not path.is_file():
        return None
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        good = (
            set(found) == _KEYS
            and found["version"] == 1
            and all(isinstance(found[k], str) for k in ("head", "green", "branch", "commit"))
            and (found["pr"] is None or type(found["pr"]) is int)
            and (found["merged"] is None or isinstance(found["merged"], str))
            and bool(found["targets"])
            and all(isinstance(text, str) for pair in found["targets"] for text in pair)
            and all(len(pair) == 2 for pair in found["targets"])
            and datetime.fromisoformat(found["since"]).tzinfo is not None
        )
    except (OSError, ValueError, TypeError, RecursionError):
        return None
    return found if good else None


def _save(queue: Path, undo: Mapping[str, Any]) -> None:
    """Write :data:`UNDO`: a temporary file in the same folder, then ``os.replace``."""
    folder = (queue / UNDO).parent
    if folder.is_symlink():
        raise OSError("heal is a symbolic link")
    folder.mkdir(exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=".undo-", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(json.dumps(dict(undo), indent=2) + "\n")
        os.replace(name, queue / UNDO)
    finally:
        Path(name).unlink(missing_ok=True)
