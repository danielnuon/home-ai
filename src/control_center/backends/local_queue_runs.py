"""Job timelines on the installed Brain (decision 257): reads the queue's per-attempt exports.

The queue writes ``runs/<id>/<attempt>.json`` beside ``queue.json``, scrubbed and allowlisted.
Brain treats each file as outside input, as it does the main export: the path is built from a
checked id and attempt number only, the file is opened without following a link and refused when
it is not a small regular file, and every field is checked and capped again. Restricted jobs are
never in the export; their timelines need the root daemon and a passkey (not built yet).
"""

import json
import math
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from control_center.backends.local_queue import (
    FileLocalQueue,
    _int,
    _list,
    _text,
    _when,
    read_export,
)
from control_center.contract.local_queue import (
    QueueDecision,
    QueueDecisions,
    QueueRun,
    QueueRunApproval,
    QueueRunCommand,
    QueueRunFile,
    QueueRunStep,
)

ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
MAX_ATTEMPT = 99
MAX_STEPS = 400
MAX_COMMANDS = 20
MAX_FILES = 200
REASON_CAP = 1000
COMMAND_CAP = 500
EXCERPT_CAP = 2000
MAX_JOBS = 200
"""Decisions read the latest attempt of at most this many most recently changed jobs."""
MAX_DECISIONS = 500


def run_path(folder: Path, task_id: str, attempt: int) -> Path | None:
    """``folder/runs/<id>/<attempt>.json``, or None for an id or attempt that is not plain."""
    if not ID_RE.fullmatch(task_id) or not 1 <= attempt <= MAX_ATTEMPT:
        return None
    return folder / "runs" / task_id / f"{attempt}.json"


def _maybe_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _speed(value: Any) -> float | None:
    """A finite float > 0 and at most 1000, or None."""
    if isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        return None
    if not (0 < value <= 1000):
        return None
    if math.isnan(value):
        return None
    if math.isinf(value):
        return None
    return float(value)


def _command(raw: Any) -> QueueRunCommand | None:
    if not isinstance(raw, dict):
        return None
    excerpt = raw.get("excerpt")
    return QueueRunCommand(
        command=_text(raw.get("command"), COMMAND_CAP),
        exit=_maybe_int(raw.get("exit")),
        excerpt=None if excerpt is None else _text(excerpt, EXCERPT_CAP),
    )


def _file(raw: Any) -> QueueRunFile | None:
    if not isinstance(raw, dict):
        return None
    return QueueRunFile(
        path=_text(raw.get("path")),
        added=_maybe_int(raw.get("added")),
        removed=_maybe_int(raw.get("removed")),
    )


def _approval(raw: Any) -> QueueRunApproval | None:
    if not isinstance(raw, dict):
        return None
    return QueueRunApproval(
        action=_text(raw.get("action"), 200), outcome=_text(raw.get("outcome"), 40)
    )


def _step(raw: Any) -> QueueRunStep | None:
    if not isinstance(raw, dict) or _maybe_int(raw.get("step")) is None:
        return None
    commands = [c for c in map(_command, _list(raw.get("commands"))[:MAX_COMMANDS]) if c]
    files = [f for f in map(_file, _list(raw.get("files"))[:MAX_FILES]) if f]
    approvals = [a for a in map(_approval, _list(raw.get("approvals"))[:MAX_COMMANDS]) if a]
    return QueueRunStep(
        step=_int(raw.get("step")),
        time=_when(raw.get("time")),
        final=raw.get("final") is True,
        reason=_text(raw.get("reason"), REASON_CAP),
        commands=commands,
        approvals=approvals,
        exit_status=_text(raw.get("exit_status"), 40) or None,
        files=files,
    )


def parse_run(data: Any, task_id: str, attempt: int) -> QueueRun | None:
    """One attempt's export, checked field by field; None when it is not the asked-for run."""
    if not isinstance(data, dict) or data.get("version") != 1:
        return None
    if data.get("id") != task_id or data.get("attempt") != attempt:
        return None
    steps = [s for s in map(_step, _list(data.get("steps"))[-MAX_STEPS:]) if s]
    return QueueRun(
        id=task_id,
        attempt=attempt,
        running=data.get("running") is True,
        updated=_when(data.get("updated")),
        started=_when(data.get("started")),
        step_limit=_maybe_int(data.get("step_limit")),
        route="burst" if data.get("route") == "burst" else "local",
        model=_text(data.get("model"), 120) or None,
        steps=steps,
        tokens_per_second=_speed(data.get("tokens_per_second")),
    )


def read_run(folder: Path, task_id: str, attempt: int) -> QueueRun | None:
    """The run's timeline, or None when it is not exported or cannot be read safely."""
    path = run_path(folder, task_id, attempt)
    if path is None:
        return None
    try:
        data = json.loads(read_export(path))
        return parse_run(data, task_id, attempt)
    except (OSError, ValueError, ValidationError, RecursionError):
        return None


def runs_fingerprint(folder: Path) -> str:
    """Changes when any attempt's export does, so open timelines refresh while a job runs."""
    runs = folder / "runs"
    try:
        if runs.is_symlink():
            return ""
        stamps = sorted(f"{entry.name}:{entry.lstat().st_mtime_ns}" for entry in runs.iterdir())
    except OSError:
        return ""
    return "|".join(stamps[-200:])


def _latest_attempt(job_dir: Path) -> int | None:
    """The highest plain attempt number exported for a job, or None."""
    attempts = [
        int(entry.name[:-5])
        for entry in job_dir.iterdir()
        if entry.name.endswith(".json") and entry.name[:-5].isdigit()
    ]
    found = [a for a in attempts if 1 <= a <= MAX_ATTEMPT]
    return max(found) if found else None


def _recent_jobs(folder: Path) -> list[tuple[str, int]]:
    """(id, latest attempt) for the most recently changed jobs, at most `MAX_JOBS`."""
    runs = folder / "runs"
    try:
        if runs.is_symlink():
            return []
        dirs = [
            (entry.lstat().st_mtime_ns, entry)
            for entry in runs.iterdir()
            if ID_RE.fullmatch(entry.name) and not entry.is_symlink() and entry.is_dir()
        ]
    except OSError:
        return []
    jobs: list[tuple[str, int]] = []
    for _, entry in sorted(dirs, key=lambda d: d[0], reverse=True)[:MAX_JOBS]:
        try:
            attempt = _latest_attempt(entry)
        except OSError:
            continue
        if attempt is not None:
            jobs.append((entry.name, attempt))
    return jobs


def decisions_from(runs: list[QueueRun], jobs_read: int) -> QueueDecisions:
    """The runs' stated reasons, newest first, at most `MAX_DECISIONS`.

    The closing line of a run (``final``) is not a decision and steps with no reason are left
    out. Steps with no time sort last.
    """
    found = [
        QueueDecision(
            id=run.id,
            attempt=run.attempt,
            step=step.step,
            time=step.time,
            reason=step.reason,
            route=run.route,
            model=run.model,
        )
        for run in runs
        for step in run.steps
        if not step.final and step.reason.strip()
    ]
    found.sort(key=lambda d: (d.time is not None, d.time.timestamp() if d.time else 0.0, d.step))
    return QueueDecisions(decisions=found[::-1][:MAX_DECISIONS], jobs_read=jobs_read)


def read_decisions(folder: Path) -> QueueDecisions:
    """Every stated reason in the latest attempt of each recent job (see `decisions_from`)."""
    jobs = _recent_jobs(folder)
    runs = (read_run(folder, task_id, attempt) for task_id, attempt in jobs)
    return decisions_from([run for run in runs if run is not None], len(jobs))


class FileJobs(FileLocalQueue):
    """The queue's export plus each attempt's timeline beside it (decision 257)."""

    def fingerprint(self) -> str:
        """Changes when the export or any attempt's timeline does."""
        return f"{super().fingerprint()}|{runs_fingerprint(self._path.parent)}"

    def run(self, task_id: str, attempt: int) -> QueueRun | None:
        """One attempt's timeline as last exported, or None when there is none to show."""
        return read_run(self._path.parent, task_id, attempt)

    def decisions(self) -> QueueDecisions:
        """The newest stated reasons across recent jobs (decision 258)."""
        return read_decisions(self._path.parent)
