"""The integrator: merges reviewed factory branches to ``main`` (spec v2 9.3.2, decision 259).

It runs on the host as the Owner's LaunchAgent beside the queue, one pass at a time. For each
ready task it opens or finds the PR, refuses a head that moved after review, finds protected
paths from the PR's own file list, reads GitHub's required ``ci`` run, and asks
``merge_policy`` what to do. Only a ``merge`` decision calls GitHub's merge, at the reviewed
head. It never pushes, rebases or reverts by itself: :func:`red_main` only says what to revert.

Queue tasks ig3-ig6 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import argparse
import dataclasses
import json
import os
import re
import tempfile
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import diffcheck
import directed
import local_review
import merge_policy
import review_proof
import seeded_review
import work_items
from github_client import GitHub
from merge_policy import Decision

LEDGER_VERSION = 1
"""``version`` field of the ledger file; any other value is refused."""
TITLE_MAX = 72
"""PR titles are cut to this many characters."""
READY_FIELDS = ("id", "title", "branch", "sha", "risk")
"""Fields a ready task must carry, all non-empty strings."""


@dataclasses.dataclass(frozen=True)
class Task:
    """A reviewed task from the queue's ``status.json``, ready for the integrator.

    ``sha`` is the branch head the reviewer approved and the queue's checks passed on; ``risk``
    is the queue's class (the integrator still finds protected paths itself).
    """

    id: str
    title: str
    branch: str
    sha: str
    risk: str


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous JSON before the decoder can discard a review or risk value."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate integration field")
        result[key] = value
    return result


def load_ledger(path: str) -> dict[str, Any]:
    """The ledger at ``path``, or an empty one when the file does not exist.

    The ledger is JSON: ``{"version": 1, "merges": [...], "seeded": [...], "prs": {...}}``.
    Each merge is the :class:`merge_policy.MergeRecord` fields plus ``"date"``
    (``YYYY-MM-DD``); ``seeded`` is the reviewer's seeded-defect results (bools, oldest
    first); ``prs`` maps task id to PR number. An empty ledger is that shape with empty
    containers.

    Args:
        path: The ledger file.

    Returns:
        The ledger.

    Raises:
        ValueError: The file is not a JSON object, or its ``version`` is not
            :data:`LEDGER_VERSION`.
    """
    try:
        with Path(path).open(encoding="utf-8") as f:
            data = json.load(f, object_pairs_hook=_unique_fields)
    except FileNotFoundError:
        if Path(path).is_symlink():
            raise ValueError("dangling ledger link") from None
        return {"version": LEDGER_VERSION, "merges": [], "seeded": [], "prs": {}}

    if not isinstance(data, dict):
        raise ValueError("ledger file is not a JSON object")
    if type(data.get("version")) is not int or data["version"] != LEDGER_VERSION:
        raise ValueError("unknown ledger version")
    if (
        not isinstance(data.get("merges"), list)
        or not isinstance(data.get("seeded"), list)
        or not isinstance(data.get("prs"), dict)
        or any(not isinstance(m, dict) for m in data["merges"])
        or any(not isinstance(s, bool) for s in data["seeded"])
        or any(type(n) is not int or n < 1 for n in data["prs"].values())
    ):
        raise ValueError("invalid ledger fields")
    return data


def save_ledger(path: str, ledger: dict[str, Any]) -> None:
    """Write ``ledger`` to ``path`` atomically: a temp file in the same folder, then replace.

    Args:
        path: The ledger file.
        ledger: The ledger.
    """
    target = Path(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, delete=False
        ) as f:
            tmp = Path(f.name)
            json.dump(ledger, f, indent=2, allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def ready(status: Sequence[dict[str, Any]] | dict[str, Any]) -> list[Task]:
    """The tasks in the queue's ``status.json`` list that the integrator should handle, in order.

    A task is ready when its ``state`` is ``"review"``, its ``review`` is ``"approve"`` and
    every :data:`READY_FIELDS` field is a non-empty string. Others are skipped silently.

    Args:
        status: The queue's task list.

    Returns:
        The ready tasks.
    """
    if isinstance(status, dict):
        if "tasks" not in status:
            raise ValueError("status envelope missing 'tasks' key")
        tasks = status["tasks"]
        if not isinstance(tasks, list):
            raise ValueError("'tasks' must be a list")
    else:
        tasks = status

    result: list[Task] = []
    for task_dict in tasks:
        if not isinstance(task_dict, dict):
            raise ValueError("each task must be a dict")
        if task_dict.get("state") != "review":
            continue
        if task_dict.get("review") != "approve":
            continue
        if not all(
            isinstance(task_dict.get(f), str) and task_dict[f].strip() for f in READY_FIELDS
        ):
            continue
        result.append(
            Task(
                id=task_dict["id"],
                title=task_dict["title"],
                branch=task_dict["branch"],
                sha=task_dict["sha"],
                risk=task_dict["risk"],
            )
        )
    return result


def pr_text(task: Task) -> tuple[str, str]:
    """Format a historical summary after merge for an already public task.

    This includes the original title. Never submit this summary as a proposal. The
    queue does not attest that a request's text is safe for a public repository.

    Title: ``"<id>: <title>"`` cut to :data:`TITLE_MAX` characters. Body, one item per line:
    ``"Factory task <id>, risk <risk>."``, ``"Reviewed head: <sha>."`` and
    ``"Merged by the integrator after the required ci check."``. Nothing else: no logs, no
    model output (the repository is public).

    Args:
        task: The task.

    Returns:
        (title, body).
    """
    title = f"{task.id}: {task.title}"[:TITLE_MAX]
    body = (
        f"Factory task {task.id}, risk {task.risk}."
        f"\nReviewed head: {task.sha}."
        f"\nMerged by the integrator after the required ci check."
    )
    return (title, body)


def step(  # noqa: PLR0913,PLR0917
    task: Task,
    gh: GitHub,
    ledger: dict[str, Any],
    patterns: Sequence[str],
    today: date,
    allow_r1: bool,
) -> Decision:
    """Handle one ready task and return what was decided.

    1. Hold an already merged id. Validate the approval before any remote operation.
       Open or find the PR with just its id, risk and reviewed SHA. Record its number
       in ``ledger["prs"]``. Never publish the request title or assert a future merge.
    2. When ``gh.pr_head`` is not ``task.sha``: ``Decision("hold", "branch changed after
       review")``, nothing else.
    3. ``protected`` is whether ``diffcheck.protected_hits(gh.pr_files(n), patterns)`` is
       non-empty; ``ci_green`` is ``gh.check_state(task.sha) == "success"``.
    4. ``braked`` from ``merge_policy.brake`` over the ledger's merges and seeded results;
       ``merges_today`` counts ledger merges whose ``date`` is ``today``.
    5. ``merge_policy.decide(Item(task.risk, protected, True, ci_green), braked,
       merges_today, allow_r1)``.
    6. Only on ``"merge"``: ``gh.merge(n, task.sha)``, then append a merge record (the merge
       sha, ``task.id``, ``task.risk``, not owner-tapped, not reverted, no escape,
       ``today``).

    Args:
        task: The ready task.
        gh: The GitHub client.
        ledger: The ledger, updated in place.
        patterns: Protected-path patterns (``diffcheck.load_patterns``).
        today: Today's date, for the daily cap.
        allow_r1: The stage setting for R1 auto-merge.

    Returns:
        The decision.

    Raises:
        ValueError: Invalid approval metadata, including an unknown risk.
    """
    # Early check: if task.id is already in ledger["merges"], hold immediately.
    if any(m["item"] == task.id for m in ledger["merges"]):
        return Decision("hold", "task already merged")

    _check_review(task)
    known = ledger["prs"].get(task.id)
    if known is not None:
        commit = gh.merged_commit(known, task.branch, task.sha)
        if commit is not None:
            _record_merge(ledger, task, commit, today)
            return Decision("hold", "task already merged")
    title = f"Factory {task.id}"
    body = f"Factory task {task.id}, risk {task.risk}.\nReviewed head: {task.sha}."
    n = gh.open_pr(task.branch, title, body)
    ledger["prs"][task.id] = n

    if gh.pr_head(n) != task.sha:
        return Decision("hold", "branch changed after review")

    protected = bool(diffcheck.protected_hits(gh.pr_files(n), patterns))
    ci_green = gh.check_state(task.sha) == "success"

    merge_records = [
        merge_policy.MergeRecord(
            sha=m["sha"],
            item=m["item"],
            risk=m["risk"],
            owner_tapped=m["owner_tapped"],
            reverted=m["reverted"],
            escape=m["escape"],
        )
        for m in ledger["merges"]
    ]
    braked, _ = merge_policy.brake(merge_records, ledger["seeded"])
    merges_today = sum(1 for m in ledger["merges"] if m.get("date") == today.isoformat())

    decision = merge_policy.decide(
        merge_policy.Item(task.risk, protected, True, ci_green),
        braked,
        merges_today,
        allow_r1,
    )

    if decision.action == "merge":
        merge_sha = gh.merge(n, task.sha)
        _record_merge(ledger, task, merge_sha, today)

    return decision


def red_main(
    gh: GitHub, ledger: dict[str, Any], since_green: Sequence[str]
) -> tuple[list[str], bool]:
    """When ``main``'s ``ci`` failed, which merges to revert and whether to alert.

    ``gh.check_state(gh.main_sha())`` not ``"failure"``: ``([], False)``. Otherwise
    ``merge_policy.revert_plan(since_green, <shas of the ledger's merges>)``. Executing a
    revert is not this function's job.

    Args:
        gh: The GitHub client.
        ledger: The ledger.
        since_green: Merge shas on ``main`` after the last green commit, oldest first.

    Returns:
        (shas to revert newest first, alert).
    """
    if gh.check_state(gh.main_sha()) != "failure":
        return ([], False)
    factory_shas = {m["sha"] for m in ledger["merges"]}
    return merge_policy.revert_plan(since_green, factory_shas)


def _check_review(task: Task) -> None:
    """Bind one local approval to its queue id, branch, classification and exact Git head."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", task.id):
        raise ValueError("invalid approved task id")
    if not task.title.isprintable():
        raise ValueError("invalid approved title")
    if not re.fullmatch(r"[0-9a-f]{40}", task.sha):
        raise ValueError("invalid approved sha")
    if task.branch != f"local/{task.id}":
        raise ValueError("branch does not match approved task")
    if task.risk not in merge_policy.RISKS:
        raise ValueError("invalid approved risk")


def _record_merge(ledger: dict[str, Any], task: Task, sha: str, today: date) -> None:
    """Append a merge record to the ledger."""
    ledger["merges"].append(
        {
            "sha": sha,
            "item": task.id,
            "risk": task.risk,
            "owner_tapped": False,
            "reverted": False,
            "escape": False,
            "date": today.isoformat(),
        }
    )


def _task_id(value: object) -> bool:
    """Validate ancestor names before looking up their origin."""
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", value) is not None


def _origins(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Include inactive tasks and split predecessors in the approval boundary."""
    by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = row.get("id")
        if not isinstance(key, str) or not _task_id(key):
            raise ValueError("invalid origin id")
        if key in by_id:
            raise ValueError(f"ambiguous reviews for {key}")
        for field in ("depends_on", "replaced_by"):
            links = row.get(field)
            if links is not None and (not isinstance(links, list) or not all(map(_task_id, links))):
                raise ValueError("invalid task ancestry")
        origin = row.get("from_atlas")
        if origin is not None and not isinstance(origin, bool):
            raise ValueError("invalid task origin")
        work = row.get("work_item")
        if work is not None and (not isinstance(work, str) or not work or work.strip() != work):
            raise ValueError("invalid work item")
        by_id[key] = row
    return by_id


def _review_snapshot(path: Path) -> list[Task]:
    """Check the whole snapshot before a single approved row can cause a remote action."""
    status = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    rows = status.get("tasks") if isinstance(status, dict) else status
    if not isinstance(rows, list):
        raise ValueError("expected a list of tasks")
    tasks = ready(rows)
    _check_approvals(rows, tasks)
    for task in tasks:
        _check_review(task)
    by_id = _origins(rows)
    verdicts = local_review._trusted_frontier(path.parent)
    return [t for t in tasks if not directed.missing_check(by_id[t.id], by_id, verdicts)]


def _check_approvals(rows: list[dict[str, Any]], tasks: list[Task]) -> None:
    """An exported mark alone is never sufficient evidence for an automated work item."""
    approved = [r for r in rows if r.get("state") == "review" and r.get("review") == "approve"]
    if len(tasks) != len(approved):
        raise ValueError("incomplete approved task")
    for row in approved:
        if "work_item" in row and not review_proof.approved(row.get("local_review"), row["sha"]):
            raise ValueError("work item lacks a current passing review")


def _check_history(merges: list[dict[str, Any]]) -> None:
    """Protect the daily cap and quality brake from malformed or repeated merge records."""
    seen: set[str] = set()
    for row in merges:
        item = row.get("item")
        if not isinstance(item, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", item):
            raise ValueError("invalid merge item")
        if item in seen:
            raise ValueError("duplicate merge item")
        seen.add(item)
        sha = row.get("sha")
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("invalid merge sha")
        if row.get("risk") not in merge_policy.RISKS:
            raise ValueError("invalid merge risk")
        if any(type(row.get(k)) is not bool for k in ("owner_tapped", "reverted", "escape")):
            raise ValueError("invalid merge flags")
        day = row.get("date")
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise ValueError("invalid merge date")


def _seeded(path: Path) -> list[bool]:
    """How the local reviewer did on the known bugs, oldest first; empty when it can't be told.

    One line that can't be read empties the list: it may hold a miss, and without figures the
    brake stays on.
    """
    # The browsing report keeps the last valid retry. At the merge boundary we
    # must see all of them before any conflicting evidence can be discarded.
    observations: dict[tuple[str, str, str], dict[str, Any]] = {}
    text = work_items.read_file(path) or ""
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        row, problem = seeded_review._validate_line(line, number)
        if problem or row is None:
            return []
        key = (row["day"], row["seed"], row["model"])
        first = observations.setdefault(key, row)
        if first["caught"] != row["caught"] or first["sha"] != row["sha"]:
            return []
    return seeded_review.brake_results(sorted(observations.values(), key=lambda r: r["day"]))


def main(argv: Sequence[str] | None = None) -> int:
    """One integrator pass: ``--repo``, ``--status``, ``--ledger``, ``--patterns``, ``--allow-r1``.

    Loads the ledger, puts the figures of ``seeded_review.RESULTS_FILE`` beside it in its
    ``seeded`` (none when that file is missing, a link, over ``work_items.MAX_BYTES`` or has a bad
    line, so the brake stays on), loads the status list, builds :class:`GitHub` with
    ``github_client.token_from_keychain()`` and ``github_client.urllib_transport``, runs
    :func:`step` on each :func:`ready` task (a :class:`github_client.GitHubError` on one task
    is printed as ``"<id>: <message>"`` and the pass goes on), saves the ledger and prints one
    line per task: ``"<id>: <action> (<reason>)"``.

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.

    Returns:
        0, or 1 when any task raised.
    """
    import github_client

    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--status", required=True)
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--patterns", required=True)
    parser.add_argument("--allow-r1", action="store_true")
    parser.add_argument(
        "--watch-main",
        action="store_true",
        help="stop after a merge or uncertain reply until the supervisor checks main again",
    )
    args = parser.parse_args(argv)

    ledger = load_ledger(args.ledger)
    ledger["seeded"] = _seeded(Path(args.ledger).with_name(seeded_review.RESULTS_FILE))
    tasks = _review_snapshot(Path(args.status))
    patterns = diffcheck.load_patterns(Path(args.patterns).read_text(encoding="utf-8"))
    if not tasks:
        return 0
    if not patterns:
        raise ValueError("empty protected patterns")
    _check_history(ledger["merges"])
    today = date.today()

    gh = GitHub(
        args.repo,
        github_client.token_from_keychain(),
        github_client.urllib_transport,
    )

    raised = False
    for task in tasks:
        previous = len(ledger["merges"])
        uncertain = False
        try:
            decision = step(task, gh, ledger, patterns, today, args.allow_r1)
            print(f"{task.id}: {decision.action} ({decision.reason})")  # noqa
        except (github_client.GitHubError, OSError) as exc:
            message = "I/O error" if args.watch_main and isinstance(exc, OSError) else str(exc)
            print(f"{task.id}: {message}")  # noqa
            raised = True
            # 405 and 409 say for certain that nothing was merged, so the next task may try.
            refused = isinstance(exc, github_client.GitHubError) and exc.status in {405, 409}
            uncertain = task.id in ledger["prs"] and not refused
        save_ledger(args.ledger, ledger)
        if args.watch_main and (uncertain or len(ledger["merges"]) != previous):
            break

    return 1 if raised else 0
