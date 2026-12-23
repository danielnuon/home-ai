"""The advisory local reviewer: whom it reviews, what it said, and how it compares with us.

A local model that did not write the code reviews the mini's branches in a fresh sandbox
(``review_job.review_spec``). Its verdict is stored on the reviewed task as ``local_review`` and
nowhere else. It never approves, merges, blocks or reworks anything, and it is never stored as
``review``, the field the integrator acts on. A frontier reviewer (Claude or Codex) still reads
every branch and writes its own verdict to :data:`FRONTIER_FILE` in the queue folder. The report
puts the two side by side, so the Owner can decide from numbers whether frontier reviews may
become lighter (AGENTS.md, "Working split").

Rules that keep the numbers honest:

- The frontier verdict is written before its author reads the local one. ``confirmed`` is added
  afterwards, once the author has compared the findings.
- Both verdicts must be about the same commit.
- A local "changes" verdict counts as a catch only when ``confirmed`` says it found the real
  defect. Blocking a bad branch for a wrong reason is not a catch.
- Until a reviewer model is loaded, no review task is made. No model is qualified yet: the
  advisory run is what measures the first one.

Pure functions, apart from :func:`main`, which only reads the queue folder. Queue tasks lr1 to
lr4 write the bodies; the docstrings, signatures and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

import argparse
import json
import re
import sys
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import diffcheck
import review_job
import verdict

REVIEWERS = (("qwen3.6-27b", "mlx-community/Qwen3.6-27B-OptiQ-4bit"),)
"""Models that may review, best first: the name in ``models.lock`` and the repository."""
DEFAULT_CODER = "mlx-community/Qwen3.6-35B-A3B-OptiQ-4bit"
"""The coder of a task whose record names no model (older records)."""
MAX_OPEN = 2
"""Review tasks pending or running at once, so reviews never flood the queue."""
RECORD_VERSION = 1
MAX_ERROR = 200
"""Characters of a parse error kept in a record."""
FRONTIER_FILE = "frontier-reviews.jsonl"
"""One JSON object per line, in the queue folder; the last valid line for an id counts."""
FRONTIER_VERDICTS = ("as_is", "fix", "rejected")
FRONTIER_KEYS = ("id", "verdict", "reviewer", "time", "sha", "defect", "confirmed")
OUTCOMES = (
    "agree",
    "catch",
    "miss",
    "wrong_reason",
    "false_alarm",
    "extra_catch",
    "to_confirm",
    "unreadable",
    "other_commit",
    "no_local",
)
"""Every value :func:`compare` returns."""


def _qualifies_basic(t: Mapping[str, Any]) -> bool:
    """Check basic qualification: job, data_class, was_private, branch, state."""
    tid = t.get("id", "")
    if t.get("job") not in (None, "code"):
        return False
    if t.get("data_class") != "public":
        return False
    if t.get("was_private"):
        return False
    if t.get("branch") != "local/" + tid:
        return False
    state = t.get("state")
    if state == "review":
        return True
    return state in ("done", "cancelled", "superseded")


def _qualifies_state(t: Mapping[str, Any], frontier: Mapping[str, Mapping[str, Any]]) -> bool:
    """Check state qualification: done/cancelled/superseded need frontier record."""
    state = t.get("state")
    if state == "review":
        return True
    if state in ("done", "cancelled", "superseded"):
        tid = t.get("id", "")
        return tid in frontier
    return False


def _qualifies_local_review(t: Mapping[str, Any]) -> bool:
    """Check local_review sha does not match task sha."""
    lr = t.get("local_review")
    if lr is not None:
        task_sha = t.get("sha")
        if task_sha is None:
            return False
        if lr.get("sha") == task_sha:
            return False
    return True


def _qualifies_review_task(
    t: Mapping[str, Any],
    all_ids: set[str],
    id_to_task: dict[str, Mapping[str, Any]],
) -> bool:
    """Check no review task blocks this task.

    A review task blocks unless it has reviews==this_id, is not
    pending/running, and its review_sha differs from the task's sha
    (the task must have one).
    """
    tid = t.get("id", "")
    rid = review_job.review_id(tid)
    if rid in all_ids:
        rev_task = id_to_task[rid]
        reviews = rev_task.get("reviews")
        state = rev_task.get("state")
        task_sha = t.get("sha")
        review_sha = rev_task.get("review_sha")
        # Only blocks if reviews is set to this_id
        if reviews is not None and reviews == tid:
            if state in ("pending", "running"):
                return False
            # task must have sha and review_sha must differ
            return bool(task_sha and review_sha != task_sha)
        elif reviews is not None and reviews != tid:
            # reviews is set but not for this task -> blocks
            return False
    return True


def _task_qualifies(
    t: Mapping[str, Any],
    frontier: Mapping[str, Mapping[str, Any]],
    all_ids: set[str],
    id_to_task: dict[str, Mapping[str, Any]],
) -> bool:
    """Check whether a task qualifies for review."""
    if not _qualifies_basic(t):
        return False
    if not _qualifies_state(t, frontier):
        return False
    if not _qualifies_local_review(t):
        return False
    return _qualifies_review_task(t, all_ids, id_to_task)


def pick_reviewer(loaded: Collection[str], coder: str) -> str | None:
    """The model that reviews a task ``coder`` wrote, or None when no review can run now.

    The first of :data:`REVIEWERS` whose name is in ``loaded`` and whose repository is not
    ``coder``. A model never reviews its own work.

    Args:
        loaded: Names of the models the worker holds now (its status report's ``loaded``).
        coder: The repository of the model that wrote the task.

    Returns:
        The reviewer's name in ``models.lock``, or None.
    """
    for name, repo in REVIEWERS:
        if name in loaded and repo != coder:
            return name
    return None


def coder_of(task: Mapping[str, Any]) -> str:
    """The repository of the model that wrote the task's branch.

    The ``model`` of the newest ``history`` entry whose ``ok`` is true, when it is a non-empty
    string; otherwise :data:`DEFAULT_CODER`.

    Args:
        task: A queue task record.

    Returns:
        The model repository.
    """
    history = task.get("history") or []
    for entry in reversed(history):
        if entry.get("ok") is True:
            model = entry.get("model")
            if model:
                return str(model)
    return DEFAULT_CODER


def candidates(
    tasks: Sequence[Mapping[str, Any]], frontier: Mapping[str, Mapping[str, Any]]
) -> list[str]:
    """Ids of the tasks to review next, at most what :data:`MAX_OPEN` leaves room for.

    Room is :data:`MAX_OPEN` minus the tasks whose ``job`` is ``"review"`` and whose state is
    ``pending`` or ``running``. A task qualifies when all of these hold:

    - ``job`` is ``"code"``, or missing or None (older records);
    - ``data_class`` is exactly ``"public"`` and ``was_private`` is not true;
    - ``branch`` is ``"local/" + id``;
    - its state is ``review``, or it is ``done``, ``cancelled`` or ``superseded`` and
      ``frontier`` has its id (rejected branches count too);
    - it has no ``local_review``, or that record's ``sha`` differs from the task's own ``sha``
      when the task has one;
    - no task has ``review_job.review_id(id)`` as its id, or that task has ``reviews`` equal to
      this id, is not pending or running, and its ``review_sha`` differs from the task's own
      ``sha`` (the task has one). So one commit is reviewed once, even when the review failed.

    Order: ids whose frontier verdict is ``fix`` or ``rejected`` first, then other ids in
    ``frontier``, then the rest; within each group the newest ``updated`` first, then by id.
    Known defects come first because they are rare and the catch rate depends on them.

    Args:
        tasks: Every task record.
        frontier: The frontier verdicts by id, from :func:`frontier_records`.

    Returns:
        The ids, best first.
    """
    # Calculate room: MAX_OPEN minus review tasks that are pending or running
    open_count = sum(
        1 for t in tasks if t.get("job") == "review" and t.get("state") in ("pending", "running")
    )
    room = MAX_OPEN - open_count

    # Build a lookup: task_id -> task, and a set of all task ids
    all_ids = {t.get("id", "") for t in tasks}
    id_to_task: dict[str, Mapping[str, Any]] = {t.get("id", ""): t for t in tasks}

    qualified = [t for t in tasks if _task_qualifies(t, frontier, all_ids, id_to_task)]

    # Sort with three stable sorts: by id, then by updated desc, then by group
    # Group: fix/rejected=0, other frontier=1, rest=2
    def _group(t: Mapping[str, Any]) -> int:
        tid = t.get("id", "")
        f = frontier.get(tid)
        if f is not None:
            verdict = f.get("verdict", "")
            if verdict in ("fix", "rejected"):
                return 0
            return 1
        return 2

    qualified.sort(key=lambda t: t.get("id", ""))
    qualified.sort(key=lambda t: str(t.get("updated") or ""), reverse=True)
    qualified.sort(key=_group)

    return [t.get("id", "") for t in qualified[:room]]


def verdict_text(patch: str) -> str:
    """The text of ``review/verdict.md`` as the reviewer's patch creates it.

    Read from the patch, never from the reviewer's folder, where the path could be a link to
    another file. Uses ``diffcheck.parse_diff``. Other files in the patch are ignored: nothing
    of a review is ever committed.

    Args:
        patch: The review run's ``patch.diff``.

    Returns:
        The file's added lines joined with newlines.

    Raises:
        ValueError: No file ``review_job.VERDICT_PATH`` is created in the patch, it appears more
            than once, it has no lines, or its ``new file mode`` is not ``100644`` or
            ``100755`` (a link or a submodule).
    """
    # Build the regex pattern for the diff header
    escaped_path = re.escape(review_job.VERDICT_PATH)
    header_re = re.compile(
        r"^diff --git a/"
        + escaped_path
        + r" b/"
        + escaped_path
        + r"\nnew file mode (100644|100755)$",
        re.MULTILINE,
    )

    # Find all occurrences of the verdict file in the patch
    matches = list(header_re.finditer(patch))
    if not matches:
        raise ValueError("the review wrote no verdict file")
    if len(matches) > 1:
        raise ValueError("the review wrote no verdict file")

    # Check the mode
    mode = matches[0].group(1)
    if mode not in ("100644", "100755"):
        raise ValueError("the verdict is not a plain file")

    # Parse the diff and find the file
    file_diffs = diffcheck.parse_diff(patch)
    verdict_file = None
    for fd in file_diffs:
        if fd.path == review_job.VERDICT_PATH and fd.created:
            verdict_file = fd
            break

    if verdict_file is None:
        raise ValueError("the review wrote no verdict file")

    if not verdict_file.added:
        raise ValueError("the review wrote no verdict file")

    return "\n".join(line for _, line in verdict_file.added)


def read_review(patch: str, meta: Mapping[str, Any]) -> dict[str, Any]:
    """The ``local_review`` record for one finished review run. Never raises on a bad patch.

    Keys, always all of them: ``version`` (:data:`RECORD_VERSION`), ``verdict`` (``"approve"``,
    ``"changes"`` or ``"none"``), ``blocks`` (``verdict.blocks(parsed, 0)``, or None for
    ``"none"``), ``findings`` (dicts with ``file``, ``line``, ``severity``, ``why``, in order),
    ``probes`` (how many probe tests it wrote; they are not run yet), ``error`` (``""``, or the
    parse error cut to :data:`MAX_ERROR` characters), then ``model``, ``sha``, ``time`` and
    ``minutes`` copied from ``meta`` (None when missing). ``"none"`` means the verdict was
    missing or did not parse (``ValueError`` from :func:`verdict_text` or
    ``verdict.parse_verdict``).

    Args:
        patch: The review run's ``patch.diff``.
        meta: The reviewer's model name, the reviewed commit, the time and the minutes taken.

    Returns:
        The record.
    """
    try:
        text = verdict_text(patch)
    except ValueError as exc:
        error_text = str(exc)[:MAX_ERROR]
        return {
            "version": RECORD_VERSION,
            "verdict": "none",
            "blocks": None,
            "findings": [],
            "probes": 0,
            "error": error_text,
            "model": meta.get("model"),
            "sha": meta.get("sha"),
            "time": meta.get("time"),
            "minutes": meta.get("minutes"),
        }

    try:
        parsed = verdict.parse_verdict(text)
    except ValueError as exc:
        error_text = str(exc)[:MAX_ERROR]
        return {
            "version": RECORD_VERSION,
            "verdict": "none",
            "blocks": None,
            "findings": [],
            "probes": 0,
            "error": error_text,
            "model": meta.get("model"),
            "sha": meta.get("sha"),
            "time": meta.get("time"),
            "minutes": meta.get("minutes"),
        }

    is_blocking = verdict.blocks(parsed, 0)
    verdict_str = parsed.verdict
    if verdict_str == "approve" and is_blocking:
        verdict_str = "none"

    findings_dicts = [
        {"file": f.file, "line": f.line, "severity": f.severity, "why": f.why}
        for f in parsed.findings
    ]

    return {
        "version": RECORD_VERSION,
        "verdict": verdict_str,
        "blocks": is_blocking if verdict_str != "none" else None,
        "findings": findings_dicts,
        "probes": len(parsed.probes),
        "error": "",
        "model": meta.get("model"),
        "sha": meta.get("sha"),
        "time": meta.get("time"),
        "minutes": meta.get("minutes"),
    }


def frontier_records(text: str) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Parse :data:`FRONTIER_FILE`. Never raises.

    Blank lines are skipped. A valid line is a JSON object with keys only from
    :data:`FRONTIER_KEYS`: ``id`` (a queue id: a lowercase letter or digit, then up to 63 of
    those or ``-``) and ``verdict`` (one of :data:`FRONTIER_VERDICTS`) are required; ``sha`` is
    None or 40 lowercase hex characters; ``confirmed`` is None, true or false (not a number);
    ``reviewer``, ``time`` and ``defect`` are None or strings. ``confirmed`` is true when a
    blocking local finding names a real defect (for ``fix`` and ``rejected``, the recorded one),
    false when none does, None until someone has compared them.

    Args:
        text: The file's text.

    Returns:
        The records by id, the last valid line winning, and one ``"line <n>: <why>"`` per bad
        line (1-based; ``why`` never quotes the line).
    """
    lines = text.split("\n")
    records: dict[str, dict[str, Any]] = {}
    problems: list[str] = []

    for lineno, line in enumerate(lines, start=1):
        if line == "":
            continue
        try:
            data = json.loads(line)
        except (ValueError, RecursionError):
            problems.append(f"line {lineno}: not JSON")
            continue
        if not isinstance(data, dict):
            problems.append(f"line {lineno}: not an object")
            continue
        if not data.keys() <= set(FRONTIER_KEYS):
            problems.append(f"line {lineno}: unknown key")
            continue
        checks: dict[str, bool] = {}
        checks["id"] = bool(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", str(data.get("id", ""))))
        checks["verdict"] = data.get("verdict") in FRONTIER_VERDICTS
        sha_val = data.get("sha")
        checks["sha"] = sha_val is None or (
            isinstance(sha_val, str) and re.fullmatch(r"[0-9a-f]{40}", sha_val) is not None
        )
        conf = data.get("confirmed")
        checks["confirmed"] = conf is None or type(conf) is bool
        checks["reviewer"] = data.get("reviewer") is None or isinstance(data.get("reviewer"), str)
        checks["time"] = data.get("time") is None or isinstance(data.get("time"), str)
        checks["defect"] = data.get("defect") is None or isinstance(data.get("defect"), str)
        for field_name, valid in checks.items():
            if not valid:
                problems.append(f"line {lineno}: bad {field_name}")
                break
        else:
            records[data["id"]] = data

    return records, problems


def compare(frontier: Mapping[str, Any], local: Mapping[str, Any] | None) -> str:
    """How the local verdict on one task compares with the frontier one.

    Rules, in order:

    1. ``local`` is None or empty: ``no_local``.
    2. Both have a ``sha`` and they differ: ``other_commit``.
    3. The local verdict is not ``approve`` or ``changes``: ``unreadable``.
    4. The local review does not block (``blocks`` is not True): ``agree`` when the frontier
       verdict is ``as_is``, else ``miss``.
    5. It blocks and ``confirmed`` is None or missing: ``to_confirm``.
    6. It blocks and the frontier verdict is ``as_is``: ``extra_catch`` when ``confirmed`` is
       true (the frontier review missed it), else ``false_alarm``.
    7. It blocks and the frontier verdict is ``fix`` or ``rejected``: ``catch`` when
       ``confirmed`` is true, else ``wrong_reason``.

    Args:
        frontier: One record from :func:`frontier_records`.
        local: The task's ``local_review``, or None.

    Returns:
        One of :data:`OUTCOMES`.
    """
    if not local:
        return "no_local"
    f_sha = frontier.get("sha")
    l_sha = local.get("sha")
    if f_sha is not None and l_sha is not None and f_sha != l_sha:
        return "other_commit"
    if local.get("verdict") not in verdict.VERDICTS:
        return "unreadable"
    blocks = local.get("blocks") is True
    if not blocks:
        return "agree" if frontier.get("verdict") == "as_is" else "miss"
    confirmed = frontier.get("confirmed")
    if confirmed is None:
        return "to_confirm"
    fv = frontier.get("verdict")
    return (
        ("extra_catch", "false_alarm")[not confirmed]
        if fv == "as_is"
        else ("catch", "wrong_reason")[not confirmed]
    )


def rates(outcomes: Iterable[str]) -> dict[str, tuple[int, int]]:
    """The two numbers the Owner decides on, as (count, out of) pairs.

    ``caught``: ``catch`` out of ``catch`` + ``miss`` + ``wrong_reason``, the branches where the
    frontier review found a defect. ``false_alarms``: ``false_alarm`` out of ``agree`` +
    ``false_alarm`` + ``extra_catch``, the branches it accepted. Other outcomes are in neither.

    Args:
        outcomes: Results of :func:`compare`.

    Returns:
        ``{"caught": (n, of), "false_alarms": (n, of)}``.
    """
    outcomes_list = list(outcomes)
    caught_n = sum(1 for o in outcomes_list if o in ("catch", "miss", "wrong_reason"))
    caught_of = sum(1 for o in outcomes_list if o == "catch")
    fa_n = sum(1 for o in outcomes_list if o in ("agree", "false_alarm", "extra_catch"))
    fa_of = sum(1 for o in outcomes_list if o == "false_alarm")
    return {"caught": (caught_of, caught_n), "false_alarms": (fa_of, fa_n)}


def _share(pair: tuple[int, int]) -> str:
    """Return a share string for the Owner.

    Args:
        pair: A (count, total) tuple.

    Returns:
        ``no data yet`` when total is 0, otherwise ``<n> of <of> (<percent>%)``.
    """
    n, of = pair
    if of == 0:
        return "no data yet"
    return f"{n} of {of} ({round(100 * n / of)}%)"


def _cell(value: object) -> str:
    """Format a table cell.

    Args:
        value: The value to format.

    Returns:
        A single-line string with whitespace collapsed, ``|`` replaced by ``/``,
        truncated to 120 characters.
    """
    return " ".join(str(value or "").split()).replace("|", "/")[:120]


def report(
    tasks: Iterable[Mapping[str, Any]],
    frontier: Mapping[str, Mapping[str, Any]],
    problems: Sequence[str],
) -> str:
    """The comparison as Markdown, for the Owner to read.

    Layout, sections separated by one blank line:

    - ``# Local reviewer compared with the frontier reviews``
    - Three bullets: ``- Defects it caught: <share>``, ``- False alarms on good branches:
      <share>``, ``- Waiting for someone to compare the findings: <n>`` (``to_confirm``). A
      share is ``<n> of <total> (<percent>%)`` with the percent rounded, or ``no data yet``
      when the total is 0.
    - ``## Totals``: one bullet ``- <outcome>: <n>`` per :data:`OUTCOMES` entry that occurs, in
      that order; ``- nothing reviewed yet`` when none does.
    - ``## By task``: a table with the header ``| Task | Frontier | Local | Result | Defect |``
      and the rule ``|---|---|---|---|---|``, one row per frontier id that has a local record,
      in id order. ``Local`` is the local verdict; ``Defect`` is the frontier's. Cells are one
      line, ``|`` becomes ``/``, at most 120 characters. Without rows, only the heading and
      ``Nothing yet.``
    - Only with ``problems``: ``## Lines that could not be read``, one bullet each.

    Args:
        tasks: Every task record.
        frontier: The frontier verdicts by id.
        problems: The bad lines :func:`frontier_records` found.

    Returns:
        The Markdown, ending with one newline.
    """
    by_id = {task["id"]: task.get("local_review") for task in tasks}
    results = [(fid, compare(frontier[fid], by_id.get(fid))) for fid in sorted(frontier)]

    found = rates(result for _, result in results)

    caught = found["caught"]
    false_alarms = found["false_alarms"]
    to_confirm_count = sum(1 for _, r in results if r == "to_confirm")

    parts: list[str] = []
    parts.append("# Local reviewer compared with the frontier reviews")
    parts.append(
        f"- Defects it caught: {_share(caught)}\n"
        f"- False alarms on good branches: {_share(false_alarms)}\n"
        f"- Waiting for someone to compare the findings: {to_confirm_count}"
    )

    # Totals
    outcome_counts: dict[str, int] = {}
    for _, r in results:
        outcome_counts[r] = outcome_counts.get(r, 0) + 1

    totals_lines = []
    for outcome in OUTCOMES:
        if outcome_counts.get(outcome, 0) > 0:
            totals_lines.append(f"- {outcome}: {outcome_counts[outcome]}")

    parts.append("## Totals")
    if totals_lines:
        parts.append("\n".join(totals_lines))
    else:
        parts.append("- nothing reviewed yet")

    # By task table
    parts.append("## By task")

    rows: list[str] = []
    for fid in sorted(frontier):
        local = by_id.get(fid)
        if local:
            row = [
                fid,
                frontier[fid].get("verdict", ""),
                local.get("verdict", ""),
                compare(frontier[fid], local),
                frontier[fid].get("defect", ""),
            ]
            rows.append("| " + " | ".join(_cell(v) for v in row) + " |")

    if rows:
        header = "| Task | Frontier | Local | Result | Defect |"
        rule = "|---|---|---|---|---|"
        parts.append("\n".join([header, rule, *rows]))
    else:
        parts.append("Nothing yet.")

    # Problems
    if problems:
        parts.append("## Lines that could not be read")
        parts.extend(f"- {_cell(p)}" for p in problems)

    return "\n\n".join(parts) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Print the report for a queue folder: ``local_review.py --root ~/home-ai/queue``.

    Reads ``status.json`` (its ``tasks`` list) and :data:`FRONTIER_FILE` (a missing file counts
    as empty) and writes nothing.

    Args:
        argv: The command line without the program name; ``sys.argv`` when None.

    Returns:
        0.
    """
    parser = argparse.ArgumentParser(prog="local_review.py")
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    tasks = json.loads((args.root / "status.json").read_text())["tasks"]
    frontier_path = args.root / FRONTIER_FILE
    text = frontier_path.read_text() if frontier_path.is_file() else ""
    records, problems = frontier_records(text)
    sys.stdout.write(report(tasks, records, problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
