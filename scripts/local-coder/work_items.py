"""The work items on disk: what each one has, what it needs next, and what Brain may show.

One folder per item, ``queue/work/<id>/``. The Owner-side copy step of Brain's outbox creates
:data:`REQUEST`, :data:`APPROVED` and :data:`CANCELLED`, each once. The queue writes the rest. An
item's position is worked out from these files and the task records every time (:func:`facts`), so
a crash or a restart loses nothing and nothing has to be kept in step.

Only the queue's supervisor calls this module, between tasks. It reads and writes the queue folder
and touches no network, model or Git. ``work_plan.decide`` holds the rules. The docstrings,
signatures and constants are the contract (pinned in ``test_factory_contracts.py``).
"""

import hashlib
import json
import os
import re
import secrets
import stat
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any

import review_proof
import spec_check
import split_work
import work_plan

FOLDER = "work"
"""In the queue folder; one folder per item, named by its id."""
REQUEST = "request.md"
APPROVED = "approved.json"
"""``{"version": 1, "digest": "<sha256 of requirements.md>"}``."""
CANCELLED = "cancelled.json"
REQUIREMENTS = "requirements.json"
SHOWN = "requirements.md"
"""``work_plan.requirements_text`` of :data:`REQUIREMENTS`: what the Owner reads and approves."""
PLAN = "plan.json"
"""``{"version": 1, "slices": [...]}``, as ``work_plan.parse_plan`` accepted them."""
CI = "ci.json"
"""``{"version": 1, "sha", "jobs"}``: the CI jobs that failed on the branch at ``sha``, written by
the factory pass that opened its pull request."""
STATE = "state.json"
"""``{"version": 1, "state", "note", "updated"}``, for Brain."""
MAX_REQUEST = 16_000
"""Characters; a longer request parks."""
MAX_BYTES = 262_144
MAX_OPEN = 3
"""Items being planned or built at once, oldest id first; the rest wait. An item that is built and
waits for its review or its merge doesn't count: reviews run at night, so it could hold its place
for a day."""
STATES = {
    "none": "cancelled",
    "ask_requirements": "planning",
    "wait_owner": "wait_owner",
    "ask_plan": "planning",
    "queue_slices": "building",
    "wait": "building",
    "approve": "review",
    "queue_fix": "building",
    "park": "parked",
    "finish": "merged",
}
"""What Brain shows for each of ``work_plan.ACTIONS``."""


def read_file(path: Path) -> str | None:
    """The text of one file of an item, or None when it is missing or not acceptable.

    Opened without following a link; it must be a regular file of at most :data:`MAX_BYTES` bytes
    of UTF-8.

    Args:
        path: The file.

    Returns:
        Its text, or None.
    """
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        info = os.fstat(handle)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            return None
        with os.fdopen(handle, "rb", closefd=False) as src:
            raw = src.read(MAX_BYTES + 1)
    finally:
        os.close(handle)
    try:
        return raw.decode("utf-8") if len(raw) <= MAX_BYTES else None
    except UnicodeDecodeError:
        return None


def write_file(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` in one step: a temporary file beside it, then a rename.

    Args:
        path: The file.
        text: Its new text.
    """
    folder = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _write_beside(folder, path.name, text)
    finally:
        os.close(folder)


def _write_beside(folder: int, name: str, text: str) -> None:
    """Create a private file exclusively and rename it within the same pinned directory."""
    tmp = ".work-" + secrets.token_hex(16)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(tmp, flags, 0o600, dir_fd=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
            original = os.fstat(fd)
        current = os.stat(tmp, dir_fd=folder, follow_symlinks=False)
        if current.st_nlink != 1 or not os.path.samestat(current, original):
            raise OSError("work file changed")
        os.replace(tmp, name, src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        with suppress(FileNotFoundError):
            os.unlink(tmp, dir_fd=folder)
        raise


def items(root: Path) -> list[Path]:
    """The folders of the work items, sorted by id.

    Args:
        root: The queue folder.

    Returns:
        Every real folder (no link) in ``<root>/work`` whose name matches ``work_plan.ITEM_ID``;
        an empty list when there is no such folder.
    """
    base = root / FOLDER
    if base.is_symlink() or not base.is_dir():
        return []
    return sorted(
        p
        for p in base.iterdir()
        if re.fullmatch(work_plan.ITEM_ID, p.name) and p.is_dir() and not p.is_symlink()
    )


def approved(folder: Path) -> bool:
    """Whether the Owner approved the requirements as they are stored now.

    True only when :data:`APPROVED` is a ``work_plan.read_object`` with exactly ``version`` and
    ``digest``, and ``digest`` is the lowercase hex sha256 of the bytes of :data:`SHOWN`. An
    approval of an earlier text does not count.

    Args:
        folder: The item's folder.

    Returns:
        True when it is approved.
    """
    shown, given = read_file(folder / SHOWN), read_file(folder / APPROVED)
    if shown is None or given is None:
        return False
    try:
        digest = work_plan.read_object(given, ("version", "digest"))["digest"]
    except ValueError:
        return False
    return bool(digest == hashlib.sha256(shown.encode()).hexdigest())


def slices(folder: Path) -> list[dict[str, Any]]:
    """The accepted slices in :data:`PLAN`.

    Args:
        folder: The item's folder.

    Returns:
        The slices; an empty list when there is no readable plan.
    """
    try:
        found = work_plan.read_object(read_file(folder / PLAN) or "", ("version", "slices"))
        work_plan.slice_specs(folder.name, "-", found["slices"])
        work_plan.fix_spec(folder.name, 1, "-", found["slices"], [], [])
    except (ValueError, KeyError, TypeError, AttributeError):
        return []  # a plan that gives no specs would stop every item, not only its own
    return list(found["slices"])


def chain(folder: Path, by_id: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """The ids of the item's build tasks in order: the planned ones, then its fixes.

    The planned ids come from ``work_plan.slice_specs`` over :func:`slices` and the text of
    :data:`SHOWN`. ``<item>-fix1``, ``<item>-fix2`` and so on follow while ``by_id`` has them.

    Args:
        folder: The item's folder.
        by_id: Every task record by id.

    Returns:
        The ids; an empty list without a plan.
    """
    plan, shown = slices(folder), read_file(folder / SHOWN)
    if not plan or not shown:
        return []
    ids = [task_id for task_id, _ in work_plan.slice_specs(folder.name, shown, plan)]
    number = 1
    while f"{folder.name}-fix{number}" in by_id:
        ids.append(f"{folder.name}-fix{number}")
        number += 1
    return ids


def task_states(ids: Sequence[str], by_id: Mapping[str, Mapping[str, Any]]) -> tuple[str, ...]:
    """The state of each task, a superseded one replaced by its replacements' states.

    Replacements are followed through ``replaced_by``, each id once. A superseded task without a
    known replacement counts as ``blocked``.

    Args:
        ids: Task ids in chain order.
        by_id: Every task record by id.

    Returns:
        The states in order; an empty tuple when any id of ``ids`` is unknown.
    """
    if any(i not in by_id for i in ids):
        return ()
    out: list[str] = []
    seen: set[str] = set()
    todo = list(ids)
    while todo:
        current = todo.pop(0)
        if current in seen:
            continue
        seen.add(current)
        task = by_id.get(current)
        if task is None or (task["state"] == "superseded" and not task.get("replaced_by")):
            out.append("blocked")
        elif task["state"] == "superseded":
            todo = [*task["replaced_by"], *todo]
        else:
            out.append(str(task["state"]))
    return tuple(out)


def failed_jobs(folder: Path, sha: object) -> list[str]:
    """The CI jobs that failed on the item's branch at ``sha``.

    Read from :data:`CI`, a ``work_plan.read_object`` with exactly ``version``, ``sha`` and
    ``jobs``.

    Args:
        folder: The item's folder.
        sha: The commit of the item's last branch.

    Returns:
        The job names; an empty list when the file is missing, unreadable, about another commit,
        or its ``jobs`` is not a list of strings.
    """
    try:
        found = work_plan.read_object(read_file(folder / CI) or "", ("version", "sha", "jobs"))
    except ValueError:
        return []
    jobs = found["jobs"]
    if not sha or found["sha"] != sha or not isinstance(jobs, list):
        return []
    return jobs if all(isinstance(j, str) for j in jobs) else []


def _local_verdict(review: object, sha: object) -> str:
    """Only count a review on the current head, with any requested probes accounted for."""
    if not isinstance(review, dict) or not isinstance(sha, str) or not sha:
        return ""
    if review.get("sha") != sha:
        return ""
    verdict = str(review.get("verdict") or "none")
    if verdict != "approve":
        return verdict
    if review.get("blocks") is not False:
        return "changes"
    if review.keys() & {"version", "probes", "probe_result"} and not review_proof.approved(
        review, sha
    ):
        return "none"
    return verdict


def facts(folder: Path, by_id: Mapping[str, Mapping[str, Any]], act: bool) -> work_plan.Facts:
    """What is true of one item now, for ``work_plan.decide``.

    ``cancelled`` is whether :data:`CANCELLED` exists in any form. ``requirements`` needs both
    :data:`REQUIREMENTS` and :data:`SHOWN`. The planner tasks are ``<item>-req`` and
    ``<item>-plan``. ``tasks`` are :func:`task_states` of :func:`chain`. ``verdict`` is the
    ``verdict`` of the last chain task's ``local_review``, but only when that record's ``sha``
    is the task's own ``sha`` and is not empty; an ``approve`` whose ``blocks`` is not False
    counts as ``changes``. ``ci`` comes from :func:`failed_jobs` of that task's ``sha``.

    Args:
        folder: The item's folder.
        by_id: Every task record by id.
        act: Whether local reviews may decide.

    Returns:
        The facts.
    """
    name = folder.name
    ids = chain(folder, by_id)
    review = (by_id.get(ids[-1]) or {}).get("local_review") if ids else None
    jobs = failed_jobs(folder, by_id[ids[-1]].get("sha")) if ids and ids[-1] in by_id else []
    ci = "" if not jobs else "fixable" if set(jobs) <= set(work_plan.CI_JOBS) else "other"
    verdict = _local_verdict(review, by_id[ids[-1]].get("sha")) if ids and ids[-1] in by_id else ""
    return work_plan.Facts(
        cancelled=os.path.lexists(folder / CANCELLED),
        requirements=all(read_file(folder / f) is not None for f in (REQUIREMENTS, SHOWN)),
        approved=approved(folder),
        plan=bool(slices(folder)),
        requirements_job=str((by_id.get(f"{name}-req") or {}).get("state", "")),
        plan_job=str((by_id.get(f"{name}-plan") or {}).get("state", "")),
        tasks=task_states(ids, by_id),
        verdict=verdict,
        ci=ci,
        fixes=sum(i.startswith(f"{name}-fix") for i in ids),
        act=act,
    )


def store_answer(folder: Path, step: str, answer: Mapping[str, Any]) -> None:
    """Store what a planner task wrote, once it passed the parser.

    ``"requirements"``: :data:`SHOWN` first, then :data:`REQUIREMENTS`. ``"plan"``: :data:`PLAN`.
    JSON with ``indent=2`` and ``ensure_ascii=False``, ending with one newline.

    Args:
        folder: The item's folder.
        step: ``"requirements"`` or ``"plan"``.
        answer: The requirements (``work_plan.parse_requirements``), or
            ``{"version": 1, "slices": [...]}``.

    Raises:
        ValueError: Another ``step``.
    """
    if step not in ("requirements", "plan"):
        raise ValueError("not a planner step")
    text = json.dumps(answer, indent=2, ensure_ascii=False) + "\n"
    if step == "requirements":
        write_file(folder / SHOWN, work_plan.requirements_text(answer))
        write_file(folder / REQUIREMENTS, text)
    else:
        write_file(folder / PLAN, text)


def next_specs(
    folder: Path, action: str, by_id: Mapping[str, Mapping[str, Any]]
) -> list[tuple[str, str]]:
    """The queue specs ``action`` asks for, as ``(task id, spec)`` pairs.

    - ``ask_requirements``: ``work_plan.planner_spec(item, "requirements", [("The request",
      <request>)])``.
    - ``ask_plan``: ``work_plan.planner_spec(item, "plan", [("The approved requirements",
      <text of SHOWN>)])``. The request itself never reaches this step.
    - ``queue_slices``: ``work_plan.slice_specs`` for the ids ``by_id`` does not have yet.
    - ``queue_fix``: ``work_plan.fix_spec`` after the last task of :func:`chain`, numbered one
      more than its fixes, with the findings of that task's ``local_review`` and the
      :func:`failed_jobs` of its ``sha``.
    - Any other action: an empty list.

    Args:
        folder: The item's folder.
        action: From ``work_plan.decide``.
        by_id: Every task record by id.

    Returns:
        The specs, in order.

    Raises:
        ValueError: The request is missing, blank or longer than :data:`MAX_REQUEST`.
    """
    name = folder.name
    shown = read_file(folder / SHOWN) or ""
    if action == "ask_requirements":
        request = read_file(folder / REQUEST) or ""
        if not request.strip() or len(request) > MAX_REQUEST:
            raise ValueError("the request is missing, empty or too long")
        inputs = [("The request", request)]
        return [(f"{name}-req", work_plan.planner_spec(name, "requirements", inputs))]
    if action == "ask_plan":
        inputs = [("The approved requirements", shown)]
        return [(f"{name}-plan", work_plan.planner_spec(name, "plan", inputs))]
    plan = slices(folder)
    if action == "queue_slices":
        specs = work_plan.slice_specs(name, shown, plan)  # raises ValueError on bad plan
        if any(s.get("kind") == "code" for s in plan):
            spec_check._check_generated_split(name, plan, specs)
        return [s for s in specs if s[0] not in by_id]
    if action == "queue_fix":
        ids = chain(folder, by_id)
        number = 1 + sum(i.startswith(f"{name}-fix") for i in ids)
        last = by_id[ids[-1]]
        jobs = failed_jobs(folder, last.get("sha"))
        found = last["local_review"]["findings"]
        return [work_plan.fix_spec(name, number, ids[-1], plan, found, jobs)]
    return []


def record_state(folder: Path, action: str, note: str, now: str) -> bool:
    """Write :data:`STATE` when the state or the note changed.

    Args:
        folder: The item's folder.
        action: From ``work_plan.decide``; :data:`STATES` gives the state. ``wait`` shows
            ``planning`` while there is no plan, and ``review`` when the note starts with
            ``"built"``.
        note: The reason.
        now: The time to record.

    Returns:
        True when the file was written.
    """
    state = STATES[action]
    if action == "wait" and not slices(folder):
        state = "planning"
    elif action == "wait" and note.startswith("built"):
        state = "review"
    try:
        old = json.loads(read_file(folder / STATE) or "{}")
    except ValueError:
        old = {}
    if isinstance(old, dict) and (old.get("state"), old.get("note")) == (state, note):
        return False
    body = {"version": 1, "state": state, "note": note, "updated": now}
    write_file(folder / STATE, json.dumps(body, indent=2) + "\n")
    return True


def view(root: Path) -> list[dict[str, Any]]:
    """What Brain may show of the work items, newest id last.

    One object per item that has a readable :data:`STATE`: ``id``, ``state``, ``note``,
    ``updated``, ``requirements`` (the text of :data:`SHOWN`, or ``""``) and ``digest`` (its
    sha256 in hex, or ``""``), which Brain sends back in the approval. At most the last 50 items.

    Args:
        root: The queue folder.

    Returns:
        The objects.
    """
    out = []
    for folder in items(root)[-50:]:
        try:
            state = json.loads(read_file(folder / STATE) or "")
            row = {k: str(state[k]) for k in ("state", "note", "updated")}
        except (ValueError, KeyError, TypeError):
            continue
        shown = read_file(folder / SHOWN) or ""
        digest = hashlib.sha256(shown.encode()).hexdigest() if shown else ""
        out.append({"id": folder.name, **row, "requirements": shown, "digest": digest})
    return out


def advance(
    root: Path,
    by_id: Mapping[str, Mapping[str, Any]],
    act: bool,
    now: str,
    add: Callable[[str, str, str], None],
) -> list[str]:
    """Take every item one step further and return the ids of the branches to approve.

    For each of :func:`items` in order: ``action, note = work_plan.decide(facts(...))``, then
    ``add(item, task id, spec)`` for each of :func:`next_specs`, then :func:`record_state`. A
    ``ValueError`` from :func:`next_specs` parks the item with its message. At most
    :data:`MAX_OPEN` items may be open (their action is not ``none``, ``wait_owner``, ``park``,
    ``approve`` or ``finish``, and they are not built and waiting for a review); a later one that
    would be open gets no specs and the note "waits for its turn", unless its planner has begun.
    For ``approve`` the last id of :func:`chain` goes in the result. An item whose folder fails
    with ``OSError`` is skipped; the others go on.

    Args:
        root: The queue folder.
        by_id: Every task record by id.
        act: Whether local reviews may decide.
        now: The time to record.
        add: Puts one spec in the queue.

    Returns:
        The task ids whose review passed, for the integrator.
    """
    passed = []
    room = MAX_OPEN
    for folder in items(root):
        try:
            action, note = work_plan.decide(facts(folder, by_id, act))
            if (action, note) == ("park", "a task is stuck"):
                action, note = _split(folder, by_id, add)
            opened = STATES[action] in ("planning", "building") and not note.startswith("built")
            if opened and room < 1 and f"{folder.name}-req" not in by_id:
                record_state(folder, action, "waits for its turn", now)
                continue
            action, note = _add_specs(folder, action, note, by_id, add)
            room -= opened and action != "park"
            record_state(folder, action, note, now)
        except OSError:
            continue
        if action == "approve":
            passed.append(chain(folder, by_id)[-1])
    return passed


def _split(
    folder: Path,
    by_id: Mapping[str, Mapping[str, Any]],
    add: Callable[[str, str, str], None],
) -> tuple[str, str]:
    """Let the planner split the slice of a stuck task; an item that can't be split parks."""
    plan = slices(folder)
    found = split_work.stuck(folder.name, plan, by_id)
    if found is None:
        return "park", "a task is stuck"
    switch = folder.parents[1] / split_work.SWITCH
    if switch.is_symlink() or not switch.is_file():
        return "park", "a task is stuck; splitting it is switched off"
    job = by_id.get(f"{found[0]}-split")
    if job is not None and job["state"] in ("blocked", "cancelled"):
        return "park", "a task is stuck and could not be split"
    if job is None:
        shown = read_file(folder / SHOWN) or ""
        task_id, spec = split_work.split_spec(folder.name, plan, *found, shown)
        add(folder.name, task_id, spec)
    return "wait", "splitting a stuck task"


def _add_specs(
    folder: Path,
    action: str,
    note: str,
    by_id: Mapping[str, Mapping[str, Any]],
    add: Callable[[str, str, str], None],
) -> tuple[str, str]:
    """Queue what the action asks for; an unusable request parks the item."""
    try:
        for task_id, spec in next_specs(folder, action, by_id):
            add(folder.name, task_id, spec)
    except ValueError as err:
        return "park", str(err)
    return action, note


def not_reviewed_alone(root: Path, by_id: Mapping[str, Mapping[str, Any]]) -> set[str]:
    """The tasks no local review should be made for: the inner branches of an item.

    An item is reviewed once, on its last branch, which holds all of it. So for each item: every
    id of :func:`chain`, except the last one when all its :func:`task_states` are ``review`` or
    ``done``.

    Args:
        root: The queue folder.
        by_id: Every task record by id.

    Returns:
        The ids.
    """
    out: set[str] = set()
    for folder in items(root):
        ids = chain(folder, by_id)
        states = task_states(ids, by_id)
        built = bool(states) and all(s in ("review", "done") for s in states)
        out |= set(ids[:-1] if built else ids)
    return out


def review_brief(folder: Path) -> str:
    """What the reviewer of an item's last branch checks the change against.

    The text of :data:`SHOWN`, then per slice ``## Slice <n>: <title>``, the file and, for a
    ``code`` slice, the test file as ``- <path>`` lines, and the interface in a ``python`` code
    block when there is one. Sections are separated by one blank line.

    Args:
        folder: The item's folder.

    Returns:
        The Markdown, ending with one newline.
    """
    parts = [(read_file(folder / SHOWN) or "").rstrip("\n")]
    for number, one in enumerate(slices(folder), start=1):
        files = "\n".join(f"- {p}" for p in (one["file"], one["test_file"]) if p)
        parts.append(f"## Slice {number}: {one['title']}\n\n{files}")
        if one["interface"]:
            parts.append(f"```python\n{one['interface']}\n```")
    return "\n\n".join(parts) + "\n"


def to_cancel(root: Path, by_id: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """The tasks of cancelled items that still wait, are stuck or could be merged.

    For each item with :data:`CANCELLED`: ``<item>-req``, ``<item>-plan`` and the ids of
    :func:`chain` whose state is ``pending``, ``blocked`` or ``review``. A running task is left
    alone and shows up here once it ends.

    Args:
        root: The queue folder.
        by_id: Every task record by id.

    Returns:
        The ids, in item and chain order.
    """
    out = []
    for folder in items(root):
        if os.path.lexists(folder / CANCELLED):
            ids = [f"{folder.name}-req", f"{folder.name}-plan", *chain(folder, by_id)]
            ids += [f"{s}-split" for s in split_work.stems(folder.name, slices(folder))]
            out += [
                i for i in ids if by_id.get(i, {}).get("state") in ("pending", "blocked", "review")
            ]
    return out


def merged_with(
    root: Path, merged: Sequence[str], by_id: Mapping[str, Mapping[str, Any]]
) -> list[str]:
    """The tasks that are done because the branch of a task in ``merged`` is on ``main``.

    Each id of ``merged`` in state ``review``; and when it is the last of an item's
    :func:`chain`, every other id of that chain in state ``review``, because the last branch holds
    them all.

    Args:
        root: The queue folder.
        merged: Task ids the integrator merged.
        by_id: Every task record by id.

    Returns:
        The ids, each once.
    """
    ids = [i for i in merged if i in by_id]
    for folder in items(root):
        line = chain(folder, by_id)
        if line and line[-1] in merged:
            ids += line
    return [i for i in dict.fromkeys(ids) if by_id.get(i, {}).get("state") == "review"]
