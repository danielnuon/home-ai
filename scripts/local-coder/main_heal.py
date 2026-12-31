"""Heals ``main`` when its CI goes red (spec v2 9.3.7, decision 262).

The factory pass runs :func:`watch` every ten minutes, behind the same switch as its merges. One
red stretch of ``main`` is one case, kept in :data:`CASE`. The failed jobs run once more first,
which answers a flaky check. If they fail again and the factory can repeat them, a work item fixes
them. Otherwise the case parks and the Owner is told (``attention.py``).

Nothing is reverted here: a check can turn red with no change at all, so an undone merge could be
an innocent one. ``rollback.py`` runs first and undoes only the factory's own merges, when nothing
else came after the last green commit; it sets the case's step to ``"fix"`` meanwhile. While
``main`` is red the integrator merges nothing, so a fix waits for a merge by hand.

Queue tasks mh1 to mh4 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import dataclasses
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

SWITCH = "factory.enabled"
"""The same switch file as ``factory_pass.SWITCH``."""
CASE = "heal/main.json"
"""The open case, in the queue folder: exactly the keys ``version`` (1), ``signature``, ``first``
and ``head`` (the oldest and newest commit of the red stretch), ``jobs``, ``opened`` (ISO time),
``step`` (one of :data:`STEPS`) and ``since`` (ISO time the step began)."""
CLOSED = "heal/closed.jsonl"
"""One line per closed case: ``version`` (1), ``signature``, ``source`` (``"ci"``), ``first``,
``opened`` and ``closed`` (ISO times) and ``state`` (one of :data:`ENDS`)."""
CHECKED = "heal/checked"
"""An empty file; its modification time is the last look that worked."""
STEPS = ("waiting", "rerun", "fix", "parked")
"""How far a case is: CI hasn't answered for the newest commit yet, the failed jobs run again, a
work item or an undo is fixing it, or it needs the Owner."""
ENDS = ("flaky", "healed", "cleared", "parked")
"""How a case ended: green after the rerun, green by the fix, green without it, or green after it
had parked."""
DEADLINE = timedelta(hours=6)
"""How long CI may stay without an answer before the case parks."""


@dataclasses.dataclass(frozen=True)
class Tools:
    """What :func:`watch` needs from GitHub, so tests need no network.

    ``history`` gives ``main``'s commits, newest first, as ``(commit, first parent, state)`` with
    ``state`` ``"green"``, ``"red"`` or ``"pending"``. ``failed_jobs`` and ``rerun`` are
    ``GitHub.failed_jobs`` and ``GitHub.rerun_failed``.
    """

    history: Callable[[], list[tuple[str, str, str]]]
    failed_jobs: Callable[[str], list[str]]
    rerun: Callable[[str], None]


def red_stretch(rows: Sequence[tuple[str, str, str]]) -> tuple[str, ...]:
    """The red commits from ``main``'s newest one back to the first that is not red.

    Args:
        rows: From ``Tools.history``, newest first.

    Returns:
        Their ids, oldest first; empty when the newest commit is not red.
    """
    red: list[str] = []
    for commit, _parent, state in rows:
        if state != "red":
            break
        red.append(commit)
    return tuple(reversed(red))


def next_step(  # noqa: PLR0913,PLR0917 the case and all that is known about it
    case: Mapping[str, Any] | None,
    state: str,
    head: str,
    first: str,
    jobs: Sequence[str],
    allowed: bool,
    overdue: bool,
) -> str:
    """What to do about ``main`` now.

    ``state`` ``"green"``: ``"close"`` with a case, else ``"wait"``.

    ``state`` ``"pending"``, the first that applies: no case, or its ``step`` is ``"waiting"``
    and its ``head`` is not ``head``: ``"watch"``. Its ``step`` is ``"fix"`` or ``"parked"``:
    ``"wait"``. ``overdue``: ``"park"``. Otherwise ``"wait"``.

    ``state`` ``"red"``, the first that applies: no case, or its ``step`` is ``"waiting"``, or its
    ``first`` is not ``first``: ``"rerun"``. Its ``step`` is ``"fix"`` or ``"parked"``: ``"wait"``.
    Not ``allowed``: ``"park"``. ``jobs`` is not empty and every job is in
    ``work_plan.CI_JOBS``: ``"fix"``. Otherwise ``"park"``.

    Args:
        case: The open case, or None.
        state: The CI state of ``main``'s newest commit.
        head: That commit.
        first: The oldest commit of the red stretch, ``""`` when the newest commit is not red.
        jobs: The CI jobs that failed on the newest commit.
        allowed: Whether ``heal.limits_ok`` allows one more fix.
        overdue: Whether the case's step began more than :data:`DEADLINE` ago.

    Returns:
        ``"close"``, ``"watch"``, ``"rerun"``, ``"fix"``, ``"park"`` or ``"wait"``.
    """
    step = None if case is None else case["step"]
    if state == "green":
        return "wait" if case is None else "close"
    if state == "pending":
        if case is None or (step == "waiting" and case["head"] != head):
            return "watch"
        return "park" if overdue and step not in ("fix", "parked") else "wait"
    if case is None or step == "waiting" or case["first"] != first:
        return "rerun"
    if step in ("fix", "parked"):
        return "wait"
    return _after_rerun(jobs, allowed)


def _after_rerun(jobs: Sequence[str], allowed: bool) -> str:
    """``"fix"`` when a work item can repeat every job that failed twice, else ``"park"``."""
    import work_plan

    known = bool(jobs) and all(job in work_plan.CI_JOBS for job in jobs)
    return "fix" if allowed and known else "park"


def fix_item(queue: Path, first: str, jobs: Sequence[str]) -> bool:
    """Make the work item that gets the failed jobs green again.

    The folder is ``queue / "work" / "heal-<first 12 digits of first>"``. When it is a real folder
    already, nothing is written; the answer is True, so a pass that was interrupted can go on,
    unless ``work_items.CANCELLED`` exists in it or its ``work_items.STATE`` says ``merged``,
    ``parked`` or ``cancelled``: that item never moves again. When that name is anything else, or
    ``queue / "work"`` is a symbolic link, the answer is False. ``work`` is made when missing. The
    item is made under a temporary name that is no valid item id (it starts with a dot), filled,
    and renamed, so the queue never sees half an item. It holds:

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
        True when the item is there now and can still go on.

    Raises:
        ValueError: ``first`` is not 40 lowercase hex digits, or ``jobs`` is empty or holds
            another name.
    """  # noqa: DOC503 the bare raise passes on what the writes raised
    import work_items
    import work_plan

    if not re.fullmatch(r"[0-9a-f]{40}", first):
        raise ValueError("first must be a full commit id")
    if not jobs or not set(jobs) <= set(work_plan.CI_JOBS):
        raise ValueError("jobs must be some that the factory can repeat")
    work = queue / "work"
    if work.is_symlink():
        return False
    folder = _item_folder(queue, first)
    if os.path.lexists(folder):
        return _can_go_on(folder)
    work.mkdir(parents=True, exist_ok=True)
    wanted = _requirements(first, [job for job in work_plan.CI_JOBS if job in jobs])
    made = Path(tempfile.mkdtemp(prefix=".heal-", dir=work))
    try:
        work_items.write_file(made / work_items.REQUEST, work_plan.requirements_text(wanted))
        work_items.store_answer(made, "requirements", wanted)
        digest = hashlib.sha256((made / work_items.SHOWN).read_bytes()).hexdigest()
        approval = json.dumps({"version": 1, "digest": digest}) + "\n"
        work_items.write_file(made / work_items.APPROVED, approval)
        made.rename(folder)
    except BaseException:
        shutil.rmtree(made, ignore_errors=True)
        raise
    return True


def _item_folder(queue: Path, first: str) -> Path:
    """The folder of the work item for the red stretch that began at ``first``."""
    return queue / "work" / f"heal-{first[:12]}"


def _can_go_on(folder: Path) -> bool:
    """Whether what has the item's name is a real folder of an item that has not ended."""
    import work_items

    if folder.is_symlink() or not folder.is_dir():
        return False
    if os.path.lexists(folder / work_items.CANCELLED):
        return False
    try:
        found = json.loads(work_items.read_file(folder / work_items.STATE) or "null")
    except (ValueError, RecursionError):
        found = None
    state = found.get("state") if isinstance(found, dict) else None
    return state not in ("merged", "parked", "cancelled")


def _requirements(first: str, jobs: Sequence[str]) -> dict[str, Any]:
    """What the work item must reach: every one of ``jobs`` passes again."""
    import work_plan

    since = first[:12]
    return {
        "version": 1,
        "title": "Get main's checks green again",
        "problem": [f"CI's {job} job fails on main since commit {since}." for job in jobs],
        "criteria": [
            {
                "given": "main as it is now",
                "when": f"{work_plan.CI_JOBS[job]} runs",
                "then": "it passes",
            }
            for job in jobs
        ],
        "leaves_out": [
            "Skipping, loosening or removing a test or a check",
            "Any change the failure doesn't need",
        ],
    }


def drop_item(queue: Path, first: str) -> bool:
    """Whether the fix reached ``main``; when it did not, stop its work item.

    The fix reached ``main`` when the last id of ``work_items.chain(folder, by_id)`` has the
    ``state`` ``"done"``, with ``by_id`` from the tasks of ``queue / "status.json"``. The item's
    other tasks don't count: its planner task is done long before the fix is. Otherwise
    ``work_items.CANCELLED`` with ``{"version": 1}`` goes into the item's folder with
    ``work_items.write_file``. Someone else repaired ``main``, and an approved item that went on
    could merge a change nobody needs.

    Args:
        queue: The queue folder.
        first: The case's oldest red commit.

    Returns:
        True when the fix was merged. A missing or unreadable status file and an empty chain
        count as not merged, and so does a missing folder, where nothing is written.
    """
    import work_items

    folder = _item_folder(queue, first)
    if folder.is_symlink() or not folder.is_dir():
        return False
    by_id = _task_records(queue)
    ids = work_items.chain(folder, by_id)
    if ids and by_id.get(ids[-1], {}).get("state") == "done":
        return True
    work_items.write_file(folder / work_items.CANCELLED, json.dumps({"version": 1}) + "\n")
    return False


def _task_records(queue: Path) -> dict[str, dict[str, Any]]:
    """The queue's tasks by id; empty when the status file is missing or unreadable."""
    try:
        found = json.loads((queue / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    tasks = found.get("tasks") if isinstance(found, dict) else None
    if not isinstance(tasks, list):
        return {}
    return {t["id"]: t for t in tasks if isinstance(t, dict) and isinstance(t.get("id"), str)}


def read_case(queue: Path) -> dict[str, Any] | None:
    """The open case, or None when there is none.

    Args:
        queue: The queue folder.

    Returns:
        The object in :data:`CASE`. None when the file is missing, a symbolic link, over 16,384
        bytes, not an object with exactly the documented keys and types, or its ``step`` is
        unknown.
    """
    raw = _read_regular(queue / CASE, _MAX_CASE)
    try:
        found = json.loads(raw or b"null")
    except (ValueError, RecursionError):
        return None
    return found if _is_case(found) else None


_MAX_CASE = 16_384
_KEPT_LINES = 200


def _read_regular(path: Path, most: int | None = None) -> bytes | None:
    """A regular file's bytes; None when it is missing, a link, another kind or too large."""
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            return None
        with os.fdopen(handle, "rb", closefd=False) as src:
            raw = src.read() if most is None else src.read(most + 1)
    finally:
        os.close(handle)
    return None if most is not None and len(raw) > most else raw


def _time(value: object) -> datetime | None:
    """An ISO time with a zone, or None for anything else."""
    try:
        found = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return found if found is not None and found.tzinfo is not None else None


def _is_case(found: object) -> bool:
    """Whether ``found`` has exactly the keys and types that :data:`CASE` documents."""
    keys = {"version", "signature", "first", "head", "jobs", "opened", "step", "since"}
    if not isinstance(found, dict) or set(found) != keys:
        return False
    texts = [found["signature"], found["first"], found["head"], found["step"]]
    jobs = found["jobs"]
    if not isinstance(jobs, list) or not all(isinstance(t, str) for t in [*texts, *jobs]):
        return False
    if type(found["version"]) is not int or found["version"] != 1 or found["step"] not in STEPS:
        return False
    return _time(found["opened"]) is not None and _time(found["since"]) is not None


def _heal_folder(queue: Path) -> Path:
    """The queue's ``heal`` folder, made when missing.

    Args:
        queue: The queue folder.

    Returns:
        The folder.

    Raises:
        OSError: It is a symbolic link.
    """
    folder = (queue / CASE).parent
    if folder.is_symlink():
        raise OSError("heal is a symbolic link")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_case(queue: Path, case: Mapping[str, Any]) -> None:
    """Write :data:`CASE`: a temporary file in the same folder, then ``os.replace``.

    Args:
        queue: The queue folder. ``heal`` is made when missing.
        case: The case.

    Raises:
        OSError: ``heal`` is a symbolic link, or the write failed.
    """  # noqa: DOC502, DOC503 _heal_folder and the writes raise it
    folder = _heal_folder(queue)
    handle, name = tempfile.mkstemp(prefix=".main-", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(json.dumps(dict(case), indent=2) + "\n")
        os.replace(name, queue / CASE)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def close_case(queue: Path, case: Mapping[str, Any], now: datetime) -> None:
    """Record a case whose ``main`` is green again, then delete :data:`CASE`.

    A case whose ``step`` is ``"waiting"`` is only deleted: nothing had failed. Otherwise one
    line goes to :data:`CLOSED`, with ``state`` ``"flaky"`` for ``"rerun"``, ``"parked"`` for
    ``"parked"``, and for ``"fix"`` ``"healed"`` when :func:`drop_item` says it was merged, else
    ``"cleared"``. The line is written before the file is deleted: a crash between the two gives a
    second line, never a lost case.

    Args:
        queue: The queue folder.
        case: The case.
        now: The time, timezone-aware.
    """
    if case["step"] != "waiting":
        ends = {"rerun": "flaky", "parked": "parked"}
        state = ends.get(case["step"])
        if state is None:
            state = "healed" if drop_item(queue, case["first"]) else "cleared"
        line = {
            "version": 1,
            "signature": case["signature"],
            "source": "ci",
            "first": case["first"],
            "opened": case["opened"],
            "closed": now.isoformat(),
            "state": state,
        }
        _heal_folder(queue)
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW
        with os.fdopen(os.open(queue / CLOSED, flags, 0o600), "a", encoding="utf-8") as out:
            out.write(json.dumps(line) + "\n")
    (queue / CASE).unlink(missing_ok=True)


def past_cases(queue: Path) -> list[dict[str, Any]]:
    """Earlier cases in the shape ``heal.limits_ok`` reads.

    Args:
        queue: The queue folder.

    Returns:
        One ``{"signature", "time", "open"}`` per readable line among the last 200 of
        :data:`CLOSED`, with ``time`` its ``opened`` as a timezone-aware datetime and ``open``
        False. Lines whose ``state`` is ``"flaky"`` are left out, because the limit counts fixes.
        Other lines are skipped; no file, or a symbolic link, gives an empty list.
    """
    raw = _read_regular(queue / CLOSED) or b""
    out: list[dict[str, Any]] = []
    for line in raw.splitlines()[-_KEPT_LINES:]:
        try:
            found = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(found, dict) or found.get("state") not in ("healed", "cleared", "parked"):
            continue
        opened = _time(found.get("opened"))
        if opened is not None and isinstance(found.get("signature"), str):
            out.append({"signature": found["signature"], "time": opened, "open": False})
    return out


def watch(queue: Path, tools: Tools, now: datetime) -> list[str]:
    """One look at ``main``; returns the lines to log.

    1. No regular file ``queue / SWITCH`` (a symbolic link doesn't count): ``[]``, and no tool is
       called.
    2. ``rows = tools.history()``: the head is ``rows[0][0]``, its state ``rows[0][2]``, and
       ``first`` the first of :func:`red_stretch`. A case that isn't ``"waiting"`` keeps its own
       ``first`` while no row from the head back to that commit, that commit included, is green
       (no row at all when the commit has left the history): a pending commit in between, or a
       long history, starts no new case. Only for a red head: the jobs are
       ``tools.failed_jobs(head)``, the signature is ``heal.signature("main", ",".join(jobs))``
       and ``allowed`` is ``heal.limits_ok(past_cases(queue), signature, now)``. Then
       :func:`next_step`.
    3. ``watch``: save a new case with ``step`` ``"waiting"``, ``first`` and ``head`` the head, no
       jobs and signature ``""``; ``[]``.
    4. ``rerun``: :func:`close_case` an open case first, because it is about an older failure, so
       its work item stops too. Save a new case with ``step`` ``"rerun"``, then
       ``tools.rerun(head)``. The line is ``"main: checks run again"``, or ``"main: rerun
       refused"`` after an ``Exception``; either way a ``main`` that is still red at the next look
       counts as really broken.
    5. ``fix``: :func:`fix_item`, then save ``step`` ``"fix"``; ``"main: fix requested"``. When it
       answers False, or raises, park instead.
    6. ``park``: save ``step`` ``"parked"``; ``"main: needs the Owner"``.
    7. ``close``: :func:`close_case`; ``"main: green again"``, or ``[]`` for a case that was only
       waiting. ``wait``: ``[]``.
    8. After any of these, make :data:`CHECKED` or set its time to now.

    A new case has ``opened`` and ``since`` ``now``. Steps 5 and 6 keep the case's ``first``,
    ``opened`` and, for a head that is not red, its ``signature`` and ``jobs``; they set ``head``
    and ``since``. An ``Exception`` not named above gives ``["main: not checked"]`` and leaves
    :data:`CHECKED` alone, so ``attention.py`` can tell the Owner when no look works any more. No
    line holds a job name, a commit or an exception's text.

    Args:
        queue: The queue folder.
        tools: GitHub.
        now: The time, timezone-aware.

    Returns:
        The log lines, at most one.
    """
    switch = queue / SWITCH
    if switch.is_symlink() or not switch.is_file():
        return []
    try:
        line = _look(queue, tools, now)
        _mark_checked(queue, now)
    except Exception:  # noqa: BLE001 (attention.py tells the Owner when no look works any more)
        return ["main: not checked"]
    return [line] if line else []


def _mark_checked(queue: Path, now: datetime) -> None:
    """Set the time of :data:`CHECKED` to ``now``."""
    _heal_folder(queue)
    flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW
    handle = os.open(queue / CHECKED, flags, 0o600)
    try:
        os.utime(handle, (now.timestamp(), now.timestamp()))
    finally:
        os.close(handle)


def _look(queue: Path, tools: Tools, now: datetime) -> str:
    """Read ``main``, choose the next step and take it; the line to log, or nothing."""
    import heal

    rows = tools.history()
    head, _parent, state = rows[0]
    case = read_case(queue)
    red = state == "red"
    jobs = tools.failed_jobs(head) if red else []
    signature = heal.signature("main", ",".join(jobs)) if red else ""
    first = _first(rows, case) if red else ""
    allowed = heal.limits_ok(past_cases(queue), signature, now)
    since = _time(case["since"]) if case else None
    overdue = since is not None and now - since > DEADLINE
    step = next_step(case, state, head, first, jobs, allowed, overdue)
    facts = {"signature": signature, "head": head, "jobs": list(jobs)}
    if step == "wait":
        return ""
    if step in ("watch", "rerun"):
        return _open(queue, tools, now, case, {"first": first or head, **facts})
    if case is None:
        raise ValueError("no case to act on")
    if step == "close":
        close_case(queue, case, now)
        return "" if case["step"] == "waiting" else "main: green again"
    changed = {**case, **(facts if red else {"head": head}), "since": now.isoformat()}
    if step == "fix" and _fix_requested(queue, case["first"], jobs):
        save_case(queue, {**changed, "step": "fix"})
        return "main: fix requested"
    save_case(queue, {**changed, "step": "parked"})
    return "main: needs the Owner"


def _first(rows: Sequence[tuple[str, str, str]], case: Mapping[str, Any] | None) -> str:
    """The oldest commit of the red stretch, or the case's own while nothing since was green."""
    if case is not None and case["step"] != "waiting":
        for commit, _parent, state in rows:
            if state == "green":
                break
            if commit == case["first"]:
                return commit
        else:
            return str(case["first"])
    return red_stretch(rows)[0]


def _open(
    queue: Path,
    tools: Tools,
    now: datetime,
    case: Mapping[str, Any] | None,
    facts: Mapping[str, Any],
) -> str:
    """Open a new case: a red one closes the old case and runs the failed jobs again."""
    red = bool(facts["signature"])
    if red and case is not None:
        close_case(queue, case, now)
    times = {"opened": now.isoformat(), "since": now.isoformat()}
    save_case(queue, {"version": 1, **facts, **times, "step": "rerun" if red else "waiting"})
    if not red:
        return ""
    try:
        tools.rerun(facts["head"])
    except Exception:  # noqa: BLE001 (a main that is still red at the next look is really broken)
        return "main: rerun refused"
    return "main: checks run again"


def _fix_requested(queue: Path, first: str, jobs: Sequence[str]) -> bool:
    """Whether the work item is there; any failure to make it means the Owner is needed."""
    try:
        return fix_item(queue, first, jobs)
    except Exception:  # noqa: BLE001 (the case parks instead)
        return False
