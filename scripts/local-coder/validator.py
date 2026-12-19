"""Post-install validator: does the installed release match ``main`` and show what merged?

Spec v2 9.3.1 step 10 and 9.3.7 (decisions 259, 262). After an install it checks that the
installed commit is ``main``'s, and that every Brain page a merged item names is not
``not_built`` in the page states Brain exports. Each failure is written as heal evidence in
``queue/heal/<signature>.json`` (9.3.7), and the pass result in ``queue/validation.json``.
Standard library only, no network: ``main``'s sha comes from the caller and the page states
from Brain's export file.

Queue tasks vl1-vl3 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import argparse
import hashlib
import json
import re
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
    failures: list[str] = []

    # Check installed commit
    if installed == "":
        failures.append("installed commit unknown")
    elif installed != main_sha:
        failures.append(f"installed {installed[:12]} is not main {main_sha[:12]}")

    # Check each page (in order, each once)
    seen: set[str] = set()
    for p in pages:
        if p in seen:
            continue
        seen.add(p)
        # Check if page is in areas
        found = False
        status = None
        for area in areas:
            if area["path"] == p:
                found = True
                status = area["status"]
                break
        if not found:
            failures.append(f"page {p} is not in Brain")
        elif status == "not_built":
            failures.append(f"page {p} shows as not built")

    return failures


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

    # Read COMMIT_FILE ("" when missing)
    try:
        installed = Path(COMMIT_FILE).read_text().strip()
    except FileNotFoundError:
        installed = ""

    # Read BUILD_EXPORT (no file: every page is absent)
    try:
        build_data = json.loads(Path(BUILD_EXPORT).read_text())
        areas = build_data.get("areas", [])
    except (FileNotFoundError, json.JSONDecodeError):
        areas = []

    # Run failures
    failure_lines = failures(installed, args.main_sha, areas, args.pages)

    queue_path = Path(args.queue)
    heal_dir = queue_path / "heal"

    # Write each failure's evidence to <queue>/heal/<signature>.json
    for line in failure_lines:
        sig = signature(line)
        evidence_data = evidence(line, installed, "2025-01-01T00:00:00")
        heal_file = heal_dir / f"{sig}.json"
        heal_file.parent.mkdir(parents=True, exist_ok=True)
        heal_file.write_text(json.dumps(evidence_data))

    # Write validation.json atomically
    result = {
        "ok": len(failure_lines) == 0,
        "installed": installed,
        "main": args.main_sha,
        "failures": failure_lines,
    }
    validation_file = queue_path / "validation.json"
    tmp_file = queue_path / "validation.json.tmp"
    tmp_file.write_text(json.dumps(result))
    tmp_file.rename(validation_file)

    return 0 if not failure_lines else 1
