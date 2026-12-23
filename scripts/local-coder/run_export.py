"""Copies job timelines into Brain's export, scrubbed and allowlisted (decision 257).

The queue calls :func:`export_run` at most every :data:`EXPORT_EVERY_S` seconds while a job runs,
and once when it ends. Brain reads ``<export>/runs/<id>/<attempt>.json``. Every text field goes
through the secrets and personal-data scrubber first, and a match is replaced by
``[redacted <kind>]``; if anything still matches after that, the whole field is replaced. A
``restricted`` job is never exported. Copies older than :data:`KEEP_DAYS` are pruned, and so are
the queue's own timelines.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import math
import os
import re
import shutil
import sys
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

import timeline

SHOWN_CLASSES = ("public", "internal")
"""Classes whose timelines Brain reads from the export; anything else fails closed."""
EXPORT_EVERY_S = 10
KEEP_DAYS = 90
MAX_STEPS = 400
"""The most steps one export carries: the latest ones."""
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

_SCRUBBER = Path(__file__).resolve().parents[2] / "src" / "aiplatform" / "inference" / "scrubber.py"


def _load_scrubber() -> Any:
    """The scrubber module, loaded by path so the queue needs no installed package."""
    spec = importlib.util.spec_from_file_location("_queue_scrubber", _SCRUBBER)
    if spec is None or spec.loader is None:
        raise ImportError(f"no scrubber at {_SCRUBBER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up while it loads
    spec.loader.exec_module(module)
    return module


scrubber = _load_scrubber()


def plain(text: str) -> str:
    """NFKC, without control or invisible format characters (zero-width, soft hyphen).

    The scrubber reports a match it only finds after this normalization with positions in the
    normalized text, so the text is normalized first: every position then points into it.
    """
    folded = unicodedata.normalize("NFKC", CONTROL_CHARS.sub("", text))
    return "".join(ch for ch in folded if ch in "\t\n" or unicodedata.category(ch)[0] != "C")


def scrub(text: Any, limit: int) -> str:
    """``text`` capped at ``limit``, normalized, every scrubber match redacted."""
    value = plain(timeline.cap(text, limit))
    found = scrubber.scan(value).findings
    if not found:
        return value
    out, at = [], 0
    for finding in sorted(found, key=lambda f: f.start):
        if finding.start < at or finding.end > len(value):
            continue  # overlapping, or a position in the normalized text: caught by the rescan
        out.append(value[at : finding.start] + f"[redacted {finding.kind}]")
        at = finding.end
    redacted = "".join(out) + value[at:]
    left = scrubber.scan(redacted).findings
    if left:  # a match only the normalized text shows: drop the field rather than guess
        kinds = sorted({f.kind for f in [*found, *left]})
        return f"[redacted {', '.join(kinds)}]"
    return redacted


def _int(value: Any) -> int | None:
    """An int, or None for anything else (bools included)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _speed(value: Any) -> float | None:
    """A float above 0 and at most 1000, or None for anything else."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 < value <= 1000 else None
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if value == float("inf") or value == float("-inf"):
            return None
        return value if 0 < value <= 1000 else None
    return None


def export_step(line: dict[str, Any]) -> dict[str, Any] | None:
    """One timeline line as Brain sees it: an allowlist of fields, every text scrubbed."""
    step = _int(line.get("step"))
    if step is None:
        return None
    when = timeline.cap(line.get("time"), 40)
    if line.get("final"):
        files = [
            {
                "path": scrub(f.get("path"), 300),
                "added": _int(f.get("added")),
                "removed": _int(f.get("removed")),
            }
            for f in (line.get("files") or [])[: timeline.FILES_CAP]
            if isinstance(f, dict)
        ]
        status = timeline.cap(line.get("exit_status"), 64)
        return {
            "step": step,
            "time": when,
            "final": True,
            "exit_status": re.sub(r"[^A-Za-z]", "", status) or None,
            "files": files,
        }
    commands = [
        {
            "command": scrub(c.get("command"), timeline.COMMAND_CAP),
            "exit": _int(c.get("exit")),
            "excerpt": None
            if c.get("excerpt") is None
            else scrub(c.get("excerpt"), timeline.EXCERPT_CAP),
        }
        for c in (line.get("commands") or [])[:20]
        if isinstance(c, dict)
    ]
    approvals = [
        {"action": scrub(a.get("action"), 200), "outcome": scrub(a.get("outcome"), 40)}
        for a in (line.get("approvals") or [])[: timeline.APPROVALS_CAP]
        if isinstance(a, dict)
    ]
    return {
        "step": step,
        "time": when,
        "final": False,
        "reason": scrub(line.get("reason"), timeline.REASON_CAP),
        "commands": commands,
        "approvals": approvals,
    }


def run_view(
    task: dict[str, Any], attempt: int, lines: list[dict[str, Any]], running: bool
) -> dict[str, Any]:
    """The export for one attempt: the job, its limits and route, and its latest steps."""
    start = next((line for line in lines if line.get("start")), {})
    body = [line for line in lines if not line.get("start")][-MAX_STEPS:]
    steps = [s for s in (export_step(line) for line in body) if s is not None]
    route = start.get("route")
    # newest non-final line's tokens_per_second
    newest_step = None
    for line in reversed(body):
        if not line.get("final"):
            newest_step = line
            break
    speed = _speed(newest_step.get("tokens_per_second")) if newest_step else None
    return {
        "version": 1,
        "updated": timeline.now(),
        "id": task["id"],
        "attempt": attempt,
        "running": running,
        "started": timeline.cap(start.get("time"), 40) or None,
        "step_limit": _int(start.get("step_limit")),
        "route": route if route in ("local", "burst") else "local",
        "model": scrub(start.get("model"), 120) or None,
        "steps": steps,
        "tokens_per_second": speed,
    }


def run_dir(export_dir: Path, task_id: str) -> Path | None:
    """``<export>/runs/<id>``, created mode 750; None for an id that is not a plain slug."""
    if not ID_RE.fullmatch(task_id):
        return None
    runs = export_dir / "runs"
    folder = runs / task_id
    for path in (runs, folder):
        with contextlib.suppress(FileExistsError):
            path.mkdir(mode=0o750)
        if path.is_symlink() or not path.is_dir():
            return None
    return folder


def write_json(folder: Path, name: str, data: dict[str, Any]) -> None:
    """Write ``folder/name`` atomically, mode 640, never through a link."""
    tmp = folder / f".{name}.{os.getpid()}.{threading.get_ident()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o640)
    try:
        os.fchmod(fd, 0o640)
        with os.fdopen(fd, "w") as out:
            json.dump(data, out, allow_nan=False)
        tmp.replace(folder / name)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def export_run(
    export_dir: Path | None,
    task: dict[str, Any],
    attempt: int,
    source: Path,
    *,
    running: bool,
) -> bool:
    """Copy one attempt's timeline into the export; False when it is not exported."""
    if export_dir is None or not export_dir.is_dir():
        return False
    if task.get("data_class", "public") not in SHOWN_CLASSES:
        return False  # restricted (or unknown) timelines reach Brain only through the root daemon
    folder = run_dir(export_dir, str(task.get("id", "")))
    if folder is None:
        return False
    write_json(folder, f"{attempt}.json", run_view(task, attempt, timeline.read(source), running))
    return True


def prune(folder: Path, days: int = KEEP_DAYS, now: float | None = None) -> int:
    """Delete timelines under ``folder`` not changed for ``days``; returns how many went."""
    if not folder.is_dir() or folder.is_symlink():
        return 0
    cutoff = (time.time() if now is None else now) - days * 86400
    gone = 0
    for task_dir in folder.iterdir():
        if task_dir.is_symlink() or not task_dir.is_dir():
            continue
        for item in task_dir.iterdir():
            try:
                stale = item.lstat().st_mtime < cutoff
            except OSError:
                continue
            if not stale:
                continue
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)
            gone += 1
        with contextlib.suppress(OSError):
            task_dir.rmdir()  # only when empty
    return gone
