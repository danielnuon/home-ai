"""Deterministic helpers for self-healing failed factory checks (spec v2 §9.3.7, decision 262).

The queue's heal step calls these to name a failure, write its evidence, tell infrastructure
noise from a real failure, pick the next action and keep heals within their limits. Pure
functions over text and values: no git, no files, no clock. Queue tasks hl1 to hl5 write the
bodies; the docstrings, signatures and constants are pinned in
``tests/aiplatform/test_factory_contracts.py``.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

OUTPUT_CAP = 4000
"""Characters kept from each end of a failed check's output in the evidence."""
MAX_ATTEMPTS = 3
"""Heal attempts allowed per signature inside :data:`ATTEMPT_WINDOW`."""
ATTEMPT_WINDOW = timedelta(hours=48)
"""How far back attempts on the same signature count."""
MAX_OPEN = 5
"""Open heal cases allowed at once, across all signatures."""
MAX_REPAIRS = 2
"""Automatic repairs or splits one task lineage may have before it parks."""
ACTIONS = {
    "steps": "retry_more_steps",
    "outside_paths": "retry_with_files",
    "no_change": "retry_with_message",
    "check_failed": "retry_with_output",
    "overflow": "split",
    "spec_error": "repair_spec",
    "infra": "backoff",
}
"""Queue failure cause to next action (the §9.3.7 table)."""


def normalize(line: str) -> str:
    r"""The first error line with its run-to-run noise removed, for :func:`signature`.

    Applies these ``re.sub`` replacements in this order, then strips the result: ISO times
    ``\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?`` become ``<time>``;
    paths ``/tmp/\S*`` and ``/private/var/folders/\S*`` become ``<tmp>``; hex runs
    ``\b[0-9a-fA-F]{7,}\b`` that contain at least one digit become ``<hex>``; any remaining
    digit run ``\d+`` becomes ``<n>``.

    Args:
        line: One line of check output.

    Returns:
        The normalized line.
    """
    import re

    line = line.strip()
    # ISO times
    line = re.sub(
        r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?",
        "<time>",
        line,
    )
    # /tmp/ and /private/var/folders/ paths
    line = re.sub(r"/tmp/\S*|/private/var/folders/\S*", "<tmp>", line)

    # hex runs with at least one digit
    def _hex_repl(m: re.Match[str]) -> str:
        s = m.group(0)
        if any(c.isdigit() for c in s):
            return "<hex>"
        return s

    line = re.sub(r"\b[0-9a-fA-F]{7,}\b", _hex_repl, line)
    # remaining digit runs
    line = re.sub(r"\d+", "<n>", line)
    return line


def signature(check: str, first_error: str) -> str:
    r"""The dedup key of a failure: the same failure seen twice is one heal case.

    ``hashlib.sha256((check + "\n" + normalize(first_error)).encode()).hexdigest()[:16]``.

    Args:
        check: The check's name, such as ``ruff`` or a spec check command.
        first_error: The first error line of its output.

    Returns:
        16 lowercase hex characters.
    """
    import hashlib

    return hashlib.sha256((check + "\n" + normalize(first_error)).encode()).hexdigest()[:16]


def evidence(  # noqa: PLR0913 one record's fields
    check: str,
    *,
    command: str,
    exit_code: int,
    output: str,
    commit: str,
    now: datetime,
    redact: Callable[[str], str],
) -> dict[str, Any]:
    """The evidence record for one failed check (written as ``queue/heal/<signature>.json``).

    ``head`` is ``redact(output[:OUTPUT_CAP])`` and ``tail`` is
    ``redact(output[-OUTPUT_CAP:])`` when ``output`` is longer than :data:`OUTPUT_CAP`, else
    ``""`` (the head already holds all of it). ``first_error`` is the first line of
    ``output``, stripped, that starts with ``E `` or whose lowercase contains ``error`` or
    ``failed``; else the first non-blank stripped line; else ``""``. It goes through
    ``redact`` too; ``signature`` is :func:`signature` of ``check`` and the unredacted line.

    Args:
        check: The check's name.
        command: The command that ran.
        exit_code: Its exit code.
        output: Its combined output.
        commit: The commit it ran on.
        now: When it failed; written as ``now.isoformat()``.
        redact: Removes private values from text (the queue passes the scrubber's redaction).

    Returns:
        ``{"version": 1, "check", "command", "exit_code", "first_error", "head", "tail",
        "commit", "time", "signature"}``.
    """
    lines = output.splitlines()

    # Determine head and tail
    if len(output) > OUTPUT_CAP:
        head = redact(output[:OUTPUT_CAP])
        tail = redact(output[-OUTPUT_CAP:])
    else:
        head = redact(output)
        tail = ""

    # Determine first_error (unredacted)
    first_error_unredacted = ""
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("E ") or "error" in stripped.lower() or "failed" in stripped.lower():
            first_error_unredacted = stripped
            break
    if not first_error_unredacted:
        for line in lines:
            stripped = line.strip()
            if stripped:
                first_error_unredacted = stripped
                break

    first_error = redact(first_error_unredacted)

    sig = signature(check, first_error_unredacted)

    return {
        "version": 1,
        "check": check,
        "command": command,
        "exit_code": exit_code,
        "first_error": first_error,
        "head": head,
        "tail": tail,
        "commit": commit,
        "time": now.isoformat(),
        "signature": sig,
    }


def load_infra_patterns(text: str) -> list[str]:
    """Read ``config/factory/infra_patterns.txt``: one case-insensitive substring per line.

    Lines are stripped; blank lines and lines starting with ``#`` are skipped; duplicates
    (compared lowercased) keep the first. A pattern shorter than 4 characters raises, because
    it would match almost any output.

    Args:
        text: The file's text.

    Returns:
        The patterns, lowercased, in file order.

    Raises:
        ValueError: A pattern under 4 characters, naming its line number.
    """
    patterns: list[str] = []
    seen: set[str] = set()
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pattern = line.lower()
        if len(pattern) < 4:
            raise ValueError(f"line {lineno}: pattern under 4 characters ({len(pattern)})")
        if pattern not in seen:
            seen.add(pattern)
            patterns.append(pattern)
    return patterns


def triage(output: str, patterns: Sequence[str]) -> str:
    """Whether a failure looks like infrastructure (one rerun) or real (diagnose).

    Args:
        output: The check's output.
        patterns: From :func:`load_infra_patterns`.

    Returns:
        ``"infra"`` when ``output.lower()`` contains any pattern, else ``"real"``.
    """
    lower_output = output.lower()
    for pattern in patterns:
        if pattern in lower_output:
            return "infra"
    return "real"


def next_action(cause: str, lineage_repairs: int) -> str:
    """The next step for a failed queue task (§9.3.7 table and lineage cap).

    ``"infra"`` always gives ``"backoff"`` (it spends no repair). Otherwise, when
    ``lineage_repairs >= MAX_REPAIRS`` or ``cause`` is not in :data:`ACTIONS`, the answer is
    ``"park"``; else ``ACTIONS[cause]``.

    Args:
        cause: The failure cause the queue recorded.
        lineage_repairs: Repairs and splits the task's lineage has had so far.

    Returns:
        An action name.

    Raises:
        ValueError: ``lineage_repairs`` is negative.
    """
    if lineage_repairs < 0:
        raise ValueError("lineage_repairs must be non-negative")
    if cause == "infra":
        return "backoff"
    if lineage_repairs >= MAX_REPAIRS or cause not in ACTIONS:
        return "park"
    return ACTIONS[cause]


def limits_ok(cases: Sequence[Mapping[str, Any]], sig: str, now: datetime) -> bool:
    """Whether one more heal attempt on ``sig`` is allowed now.

    Each case has ``"signature"`` (str), ``"time"`` (a timezone-aware datetime) and
    ``"open"`` (bool). Refused when the cases with ``signature == sig`` and ``now - time <
    ATTEMPT_WINDOW`` number :data:`MAX_ATTEMPTS` or more, or when the open cases for other
    signatures number :data:`MAX_OPEN` or more. Cases dated after ``now`` count as inside the
    window.

    Args:
        cases: Earlier heal attempts.
        sig: The failure's :func:`signature`.
        now: The current time, timezone-aware.

    Returns:
        True when the attempt may go ahead.
    """
    sig_attempts = 0
    other_open = 0
    for case in cases:
        if case["signature"] == sig:
            if case["time"] > now or now - case["time"] < ATTEMPT_WINDOW:
                sig_attempts += 1
        elif case.get("open", False):
            other_open += 1
    if sig_attempts >= MAX_ATTEMPTS:
        return False
    return not other_open >= MAX_OPEN
