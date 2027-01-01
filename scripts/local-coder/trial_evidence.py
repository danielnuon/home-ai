"""Count the first factory trial's merges from the ledger and from checks made by hand.

Offline accounting only: it reads two files and prints three numbers. It approves, merges and
marks nothing, and its totals are only as good as the checks they were given.
"""

import json
import math
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import integrator
from work_items import read_file

NEEDED = 10
"""Merges the trial needs."""

_FINAL_TASK = re.compile(r"(trial-(?:0[1-9]|1[0-2]))(?:-(?:note|fix1|fix2))?")
"""The task that is merged for a trial item: its last one, or a fix after its review."""
_SHA = re.compile(r"(?!0{40})[0-9a-f]{40}")
_FLAGS = ("owner_tapped", "reverted", "escape")


def _is_sha(value: object) -> bool:
    """Whether ``value`` is a full commit id that is not all zeros."""
    return isinstance(value, str) and _SHA.fullmatch(value) is not None


def _trial(row: Mapping[str, object]) -> str | None:
    """The trial a merge counts for; None for other work, another risk or a set flag."""
    item = row.get("item")
    match = _FINAL_TASK.fullmatch(item) if isinstance(item, str) else None
    if match is None or row.get("risk") != "R0" or any(row.get(k) is not False for k in _FLAGS):
        return None
    return match[1]


def candidates(
    merges: Iterable[Mapping[str, object]],
    prs: Mapping[str, int],
) -> tuple[tuple[str, str, str, int], ...]:
    """The trial's low-risk merges that nobody tapped, reverted or found a fault in.

    Args:
        merges: The ledger's merges, oldest first.
        prs: Task id to pull request number.

    Returns:
        ``(trial id, task id, commit, pull request)`` for each, in the given order.

    Raises:
        ValueError: A row is not a mapping, or such a merge has no valid commit or pull request,
            or shares its trial, commit or pull request with another.
    """
    seen: set[object] = set()
    found: list[tuple[str, str, str, int]] = []
    for row in merges:
        if not isinstance(row, Mapping):
            raise ValueError("invalid trial receipts")
        trial = _trial(row)
        if trial is None:
            continue
        task, sha = str(row["item"]), row.get("sha")
        number = prs.get(task)
        if not _is_sha(sha) or type(number) is not int or number < 1:
            raise ValueError("invalid trial receipts")
        if seen & {trial, sha, number}:
            raise ValueError("invalid trial receipts")
        seen |= {trial, sha, number}
        found.append((trial, task, str(sha), number))
    return tuple(found)


def progress(
    merges: Iterable[Mapping[str, object]],
    prs: Mapping[str, int],
    confirmations: Mapping[int, tuple[str, bool, bool]],
) -> dict[str, int]:
    """How many of the trial's merges somebody has checked.

    Args:
        merges: The ledger's merges, oldest first.
        prs: Task id to pull request number.
        confirmations: Pull request number to ``(merged commit, its CI passed, no frontier model
            helped)``.

    Returns:
        ``candidates``, ``confirmed`` (same commit, both answers true) and ``remaining``.

    Raises:
        ValueError: A confirmation has another shape, or :func:`candidates` refuses the merges.
    """
    for number, check in confirmations.items():
        if type(number) is not int or number < 1 or not isinstance(check, tuple) or len(check) != 3:
            raise ValueError("invalid trial confirmation")
        if not _is_sha(check[0]) or any(type(answer) is not bool for answer in check[1:]):
            raise ValueError("invalid trial confirmation")
    found = candidates(merges, prs)
    confirmed = sum(confirmations.get(number) == (sha, True, True) for _, _, sha, number in found)
    return {
        "candidates": len(found),
        "confirmed": confirmed,
        "remaining": max(0, NEEDED - confirmed),
    }


def _finite(text: str) -> float:
    """Refuse NaN, Infinity and a number too large for a float."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("not a finite number")
    return value


def _decode(text: object) -> Any:
    """Decode JSON that repeats no field and holds only finite numbers."""
    if not isinstance(text, str):
        raise ValueError("not text")
    return json.loads(
        text,
        object_pairs_hook=integrator._unique_fields,
        parse_float=_finite,
        parse_constant=_finite,
    )


def _check_ledger(ledger: object) -> None:
    """Hold the ledger to the rules of ``integrator.load_ledger``, and to exactly its fields."""
    if not isinstance(ledger, dict) or set(ledger) != {"version", "merges", "prs", "seeded"}:
        raise ValueError("invalid ledger")
    merges, prs, seeded = ledger["merges"], ledger["prs"], ledger["seeded"]
    if type(ledger["version"]) is not int or ledger["version"] != integrator.LEDGER_VERSION:
        raise ValueError("unknown ledger version")
    if (
        not isinstance(merges, list)
        or not isinstance(prs, dict)
        or not isinstance(seeded, list)
        or any(not isinstance(row, dict) for row in merges)
        or any(type(number) is not int or number < 1 for number in prs.values())
        or any(type(result) is not bool for result in seeded)
    ):
        raise ValueError("invalid ledger fields")
    integrator._check_history(merges)


def _confirmations(checks: object) -> dict[int, tuple[str, bool, bool]]:
    """The checks by pull request; :func:`progress` looks at the values."""
    if not isinstance(checks, list):
        raise ValueError("not a list")
    found: dict[int, tuple[str, bool, bool]] = {}
    for check in checks:
        if not isinstance(check, dict) or set(check) != {"pr", "sha", "ci", "unassisted"}:
            raise ValueError("invalid check")
        if type(check["pr"]) is not int or check["pr"] in found:
            raise ValueError("invalid pull request")
        found[check["pr"]] = (check["sha"], check["ci"], check["unassisted"])
    return found


def snapshot(ledger_text: str, checks_text: str | None = None) -> dict[str, int]:
    """The same counts from the text of the two files.

    Args:
        ledger_text: The factory's ledger, as JSON.
        checks_text: A JSON list of ``{"pr", "sha", "ci", "unassisted"}``; None for no checks.

    Returns:
        The result of :func:`progress`.

    Raises:
        ValueError: Either text is not acceptable. The message never quotes it.
    """
    try:
        ledger = _decode(ledger_text)
        _check_ledger(ledger)
        checks = {} if checks_text is None else _confirmations(_decode(checks_text))
        return progress(ledger["merges"], ledger["prs"], checks)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("invalid trial snapshot") from None


def _read(argv: Sequence[str]) -> list[str]:
    """The text of the one or two files named."""
    if not 1 <= len(argv) <= 2 or any(not name or name.startswith("-") for name in argv):
        raise ValueError("expected LEDGER [CHECKS]")
    texts = [read_file(Path(name)) for name in argv]
    if None in texts:
        raise ValueError("unreadable file")
    return [text for text in texts if text is not None]


def main(argv: Sequence[str] | None = None) -> int:
    """Print the counts as one line of JSON.

    Args:
        argv: ``LEDGER [CHECKS]``; the command line when None.

    Returns:
        0, or 2 when a file is missing or not acceptable.
    """
    try:
        counts = snapshot(*_read(sys.argv[1:] if argv is None else argv))
    except (ValueError, OSError):
        sys.stderr.write("Trial evidence unavailable.\n")
        return 2
    sys.stdout.write(json.dumps(counts, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
