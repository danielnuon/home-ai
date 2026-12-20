"""Post-install validator: does the installed release match ``main`` and show what merged?

Spec v2 9.3.1 step 10 and 9.3.7 (decisions 259, 262). After an install it checks that the
installed commit is ``main``'s, and that every Brain page a merged item names is not
``not_built`` in the page states Brain exports. Each failure is written as heal evidence in
``queue/heal/<signature>.json`` (9.3.7), and the pass result in ``queue/validation.json``.
Standard library only, no network: ``main``'s sha comes from the caller and the page states
from Brain's export file.

The docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import argparse
import datetime as dt
import hashlib
import json
import re
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

COMMIT_FILE = "/opt/aiplatform/current/COMMIT"
"""The installed release's commit (written by the release applier)."""
BUILD_EXPORT = "/var/aiplatform/brain/build.json"
"""Brain's page states, ``{"areas": [{"path": ..., "status": ...}, ...]}``, written at start."""
CHECK_NAME = "validator"
"""The check name heal evidence carries."""
MAX_OUTPUT = 4000
"""Heal evidence keeps at most this many characters of output."""


def failures(
    installed: str, main_sha: str, areas: Sequence[dict[str, Any]], pages: Sequence[str]
) -> list[str]:
    """What is wrong after an install, one plain line each, in this order.

    ``installed`` empty: ``"installed commit unknown"``. Otherwise, when it is not
    ``main_sha``: ``"installed <installed[:12]> is not main <main_sha[:12]>"``. Then for each
    page in ``pages`` (in order, each once): absent from ``areas``: ``"page <p> is not in
    Brain"``; status ``"not_built"``: ``"page <p> shows as not built"``.

    Args:
        installed: The installed commit, or "" when unknown.
        main_sha: ``main``'s commit.
        areas: Brain's exported areas (``path`` and ``status``).
        pages: The Brain paths the merged items name (their ``pages`` field).

    Returns:
        The failures; empty when the install is good.
    """
    problems = []
    if not installed:
        problems.append("installed commit unknown")
    elif installed != main_sha:
        problems.append(f"installed {installed[:12]} is not main {main_sha[:12]}")

    # Reject ambiguous duplicate entries even when the first one looks healthy.
    statuses: dict[str, str] = {}
    for area in areas:
        path = area["path"]
        statuses[path] = "not_built" if path in statuses else area["status"]
    for path in dict.fromkeys(pages):
        if path not in statuses:
            problems.append(f"page {path} is not in Brain")
        elif statuses[path] not in ("built", "partial"):
            problems.append(f"page {path} shows as not built")
    return problems


def signature(line: str) -> str:
    """The heal signature of one failure line (spec v2 9.3.7).

    The first 16 hex characters of ``sha256(CHECK_NAME + ":" + normalized)``, where
    ``normalized`` is ``line`` with every hex run of 7 or more characters replaced by
    ``"<hex>"``.

    Args:
        line: One line from :func:`failures`.

    Returns:
        The signature.
    """
    normalized = re.sub(r"[0-9a-fA-F]{7,}", "<hex>", line)
    return hashlib.sha256((CHECK_NAME + ":" + normalized).encode()).hexdigest()[:16]


def evidence(line: str, commit: str, now: str) -> dict[str, Any]:
    """The heal evidence for one failure (spec v2 9.3.7).

    ``{"check": CHECK_NAME, "command": "validator", "exit_code": 1, "output": line cut to
    MAX_OUTPUT, "first_error": line, "commit": commit, "time": now, "signature":
    signature(line)}``.

    Args:
        line: One line from :func:`failures`.
        commit: The installed commit.
        now: The time, ISO 8601.

    Returns:
        The evidence object.
    """
    return {
        "check": CHECK_NAME,
        "command": "validator",
        "exit_code": 1,
        "output": line[:MAX_OUTPUT],
        "first_error": line,
        "commit": commit,
        "time": now,
        "signature": signature(line),
    }


def _commit() -> str:
    """Only a full installed Git object id can be compared or saved as evidence."""
    try:
        with Path(COMMIT_FILE).open("rb") as stream:
            data = stream.read(43)
    except OSError:
        return ""
    return data.strip().decode("ascii") if re.fullmatch(rb"[0-9a-f]{40}\r?\n?", data) else ""


def _areas(installed: str) -> list[dict[str, Any]]:
    """An unreadable, mock or malformed export cannot prove a page is built."""
    try:
        with Path(BUILD_EXPORT).open("rb") as stream:
            raw = stream.read(1_048_577)
        if len(raw) > 1_048_576:
            return []
        export = json.loads(raw)
    except (OSError, ValueError, RecursionError):
        return []
    if not isinstance(export, dict) or export.get("live", True) is not True:
        return []
    # Versioned export: if format or commit key exists, all must be valid.
    if ("format" in export or "commit" in export) and not (
        isinstance(export.get("format"), int)
        and export.get("format") == 1
        and export.get("live") is True
        and installed
        and export.get("commit") == installed
    ):
        return []
    areas = export.get("areas")
    if not isinstance(areas, list):
        return []
    return [
        row
        for row in areas
        if isinstance(row, dict)
        and isinstance(row.get("path"), str)
        and isinstance(row.get("status"), str)
    ]


def _publish(path: Path, data: dict[str, Any]) -> None:
    """Complete the temporary document before publishing it in the same directory."""
    if path.parent.is_symlink():
        raise ValueError("refusing linked output directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete_on_close=False
    ) as staged:
        json.dump(data, staged)
        staged.close()
        Path(staged.name).replace(path)


def main(argv: Sequence[str] | None = None) -> int:
    """One pass: ``--queue <dir>``, ``--main-sha <sha>``, ``--pages <path> ...``.

    Reads :data:`COMMIT_FILE` ("" when missing) and :data:`BUILD_EXPORT` (no file: every page
    is absent), runs :func:`failures`, writes each failure's :func:`evidence` to
    ``<queue>/heal/<signature>.json`` and ``{"ok", "installed", "main", "failures"}`` to
    ``<queue>/validation.json``, both atomically.

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.

    Returns:
        0 when there are no failures, else 1.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", required=True)
    parser.add_argument("--main-sha", required=True)
    parser.add_argument("--pages", nargs="+", default=[])
    args = parser.parse_args(argv)

    if not re.fullmatch(r"[a-f0-9]{40}", args.main_sha):
        parser.error("expected the full main commit id")
    if any(not re.fullmatch(r"/[a-z0-9/_-]{0,127}", page) for page in args.pages):
        parser.error("expected a Brain page path")

    now = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    installed = _commit()
    lines = failures(installed, args.main_sha, _areas(installed), args.pages)
    queue = Path(args.queue)
    result = {"ok": not lines, "installed": installed, "main": args.main_sha, "failures": lines}
    # Publish failure first so a subsequent evidence error cannot leave a stale green result.
    _publish(queue / "validation.json", result)
    for line in lines:
        data = evidence(line, installed, now)
        _publish(queue / "heal" / f"{data['signature']}.json", data)
    return int(bool(lines))


if __name__ == "__main__":
    raise SystemExit(main())
