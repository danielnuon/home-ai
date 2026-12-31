"""Distinct low-risk trial receipts for the run sheet."""

import json
import math
import re
import sys
from collections.abc import Iterable, Mapping

import integrator

_TRIAL_RE = re.compile(r"^(trial-(?:0[1-9]|1[0-2]))(?:-(?:note|fix1|fix2))?$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def _is_eligible(row: Mapping[str, object]) -> dict | None:
    """Check one merge row and return a result dict or None."""
    item = row.get("item")
    if not isinstance(item, str):
        return None
    m = _TRIAL_RE.fullmatch(item)
    if m is None:
        return None
    sha = row.get("sha")
    if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
        return None
    flags = row.get("owner_tapped"), row.get("reverted"), row.get("escape")
    if flags != (False, False, False):
        return None
    if row.get("risk") != "R0":
        return None
    return {"item": item, "sha": sha, "trial_root": m.group(1)}


def candidates(
    merges: Iterable[Mapping[str, object]],
    prs: Mapping[str, int],
) -> tuple[tuple[str, str, str, int], ...]:
    """Return distinct eligible trial receipts from the merge ledger.

    Args:
        merges: Iterable of merge-row mappings with keys ``sha``, ``item``,
            ``risk``, ``owner_tapped``, ``reverted``, ``escape``.
        prs: Mapping from task id to its PR number.

    Returns:
        A tuple of ``(trial_id, task_id, sha, pr_number)`` in input order,
        deduplicated by trial root, PR number and SHA.

    Raises:
        ValueError: When a row is not a mapping, a duplicate identity is
            found, or eligible proof is missing.
    """
    seen_roots: set[str] = set()
    seen_prs: set[int] = set()
    seen_shas: set[str] = set()
    results: list[tuple[str, str, str, int]] = []

    for row in merges:
        if not isinstance(row, Mapping):
            raise ValueError("invalid trial receipts")

        eligible = _is_eligible(row)
        if eligible is None:
            continue

        item = eligible["item"]
        sha = eligible["sha"]
        trial_root = eligible["trial_root"]
        pr_num = prs.get(item)

        if pr_num is None or isinstance(pr_num, bool) or not isinstance(pr_num, int) or pr_num <= 0:
            continue

        if trial_root in seen_roots:
            raise ValueError("invalid trial receipts")
        if pr_num in seen_prs:
            raise ValueError("invalid trial receipts")
        if sha in seen_shas:
            raise ValueError("invalid trial receipts")

        seen_roots.add(trial_root)
        seen_prs.add(pr_num)
        seen_shas.add(sha)
        results.append((trial_root, item, sha, pr_num))

    return tuple(results)


def progress(
    merges: Iterable[Mapping[str, object]],
    prs: Mapping[str, int],
    confirmations: Mapping[int, tuple[str, bool, bool]],
) -> dict[str, int]:
    """Compute verified progress from trial merges and independent confirmations.

    Calls candidates exactly once, then counts how many confirmed entries
    match the candidate's SHA with both flags True.

    Args:
        merges: Iterable of merge-row mappings.
        prs: Mapping from task id to its PR number.
        confirmations: Mapping from PR number to
            ``(actual merged commit SHA, PR CI passed, no frontier intervention)``.

    Returns:
        A dict with keys ``"candidates"``, ``"confirmed"``, and ``"remaining"``.

    Raises:
        ValueError: When a confirmation key is not a positive int (not bool) or
            a confirmation value is not a tuple of a 40-char lowercase hex SHA
            and two actual bools, with message "invalid trial confirmation".
    """
    _SHA_RE = re.compile(r"^[0-9a-f]{40}$")

    # Validate all confirmations first
    for key, val in confirmations.items():
        if isinstance(key, bool) or not isinstance(key, int) or key <= 0:
            raise ValueError("invalid trial confirmation") from None
        if not isinstance(val, tuple) or len(val) != 3:
            raise ValueError("invalid trial confirmation") from None
        sha, ci_passed, no_frontier = val
        if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
            raise ValueError("invalid trial confirmation") from None
        if not isinstance(ci_passed, bool) or not isinstance(no_frontier, bool):
            raise ValueError("invalid trial confirmation") from None

    candidates_list = candidates(merges, prs)
    total_candidates = len(candidates_list)

    # Build lookup: pr_number -> sha from candidates
    pr_to_sha: dict[int, str] = {}
    for _trial_id, _task_id, sha, pr_num in candidates_list:
        pr_to_sha[pr_num] = sha

    # Count confirmed: exact SHA match and both flags True
    confirmed = 0
    for pr_num, (conf_sha, ci_passed, no_frontier) in confirmations.items():
        if pr_num not in pr_to_sha:
            continue
        if pr_to_sha[pr_num] == conf_sha and ci_passed and no_frontier:
            confirmed += 1

    return {
        "candidates": total_candidates,
        "confirmed": confirmed,
        "remaining": max(0, 10 - confirmed),
    }


def snapshot(ledger_text: str, checks_text: str | None = None) -> dict[str, int]:
    """Parse a ledger and optional checks, then compute verified progress.

    Decodes bounded JSON strings to arguments of progress. Uses
    ``json.loads(..., object_pairs_hook=integrator._unique_fields)`` for both,
    rejects nonfinite constants. Ledger format as integrator.load_ledger with
    exactly version, merges, prs and seeded. Validates version, fields and types
    like that function and calls integrator._check_history(merges). checks_text
    if present is a JSON list of EXACT dicts with pr, sha, ci, unassisted only.
    Requires unique positive int pr excluding bool, does not coerce any field.
    For omitted checks uses no confirmations. Passes {pr: (sha, ci, unassisted)}
    to progress so its validation and eligibility rules decide. Returns its three
    counts unchanged.

    Args:
        ledger_text: Bounded JSON string of the ledger.
        checks_text: Optional bounded JSON string of checks list.

    Returns:
        A dict with keys ``"candidates"``, ``"confirmed"``, and ``"remaining"``.

    Raises:
        ValueError: When input is invalid, with message "invalid trial snapshot".
    """
    try:
        ledger = json.loads(ledger_text, object_pairs_hook=integrator._unique_fields)
    except (json.JSONDecodeError, ValueError, OverflowError):
        raise ValueError("invalid trial snapshot") from None

    if not isinstance(ledger, dict):
        raise ValueError("invalid trial snapshot") from None

    # Validate ledger fields
    if type(ledger.get("version")) is not int or ledger["version"] != integrator.LEDGER_VERSION:
        raise ValueError("invalid trial snapshot") from None
    if (
        not isinstance(ledger.get("merges"), list)
        or not isinstance(ledger.get("seeded"), list)
        or not isinstance(ledger.get("prs"), dict)
        or any(not isinstance(m, dict) for m in ledger["merges"])
        or any(not isinstance(s, bool) for s in ledger["seeded"])
        or any(type(n) is not int or n < 1 for n in ledger["prs"].values())
    ):
        raise ValueError("invalid trial snapshot") from None

    # Check for nonfinite constants
    _reject_nonfinite(ledger)

    # Call _check_history on merges
    try:
        integrator._check_history(ledger["merges"])
    except ValueError:
        raise ValueError("invalid trial snapshot") from None

    # Build confirmations from checks_text
    confirmations: dict[int, tuple[str, bool, bool]] = {}
    if checks_text is not None:
        confirmations = _parse_checks(checks_text)
    return progress(ledger["merges"], ledger["prs"], confirmations)


def _parse_checks(checks_text: str) -> dict[int, tuple[str, bool, bool]]:
    """Parse and validate a checks JSON string.

    Args:
        checks_text: Bounded JSON string of a checks list.

    Returns:
        A dict mapping PR number to (sha, ci, unassisted).

    Raises:
        ValueError: When input is invalid, with message "invalid trial snapshot".
    """
    try:
        checks = json.loads(checks_text, object_pairs_hook=integrator._unique_fields)
    except (json.JSONDecodeError, ValueError, OverflowError):
        raise ValueError("invalid trial snapshot") from None
    if not isinstance(checks, list):
        raise ValueError("invalid trial snapshot") from None

    confirmations: dict[int, tuple[str, bool, bool]] = {}
    seen_prs: set[int] = set()
    for check in checks:
        _validate_check(check, seen_prs, confirmations)
    return confirmations


def _validate_check(
    check: object,
    seen_prs: set[int],
    confirmations: dict[int, tuple[str, bool, bool]],
) -> None:
    """Validate a single check dict.

    Raises:
        ValueError: When input is invalid, with message "invalid trial snapshot".
    """
    if not isinstance(check, dict):
        raise ValueError("invalid trial snapshot") from None
    if set(check.keys()) != {"pr", "sha", "ci", "unassisted"}:
        raise ValueError("invalid trial snapshot") from None

    pr = check["pr"]
    if isinstance(pr, bool) or not isinstance(pr, int) or pr <= 0:
        raise ValueError("invalid trial snapshot") from None
    if pr in seen_prs:
        raise ValueError("invalid trial snapshot") from None
    seen_prs.add(pr)

    sha = check["sha"]
    if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
        raise ValueError("invalid trial snapshot") from None

    ci = check["ci"]
    if not isinstance(ci, bool):
        raise ValueError("invalid trial snapshot") from None

    unassisted = check["unassisted"]
    if not isinstance(unassisted, bool):
        raise ValueError("invalid trial snapshot") from None

    _reject_nonfinite(check)
    confirmations[pr] = (sha, ci, unassisted)


def _reject_nonfinite(obj: object) -> None:
    """Raise ValueError if obj contains any nonfinite numeric constants."""
    if isinstance(obj, float):
        if math.isinf(obj) or math.isnan(obj):
            raise ValueError("invalid trial snapshot") from None
    elif isinstance(obj, dict):
        for val in obj.values():
            _reject_nonfinite(val)
    elif isinstance(obj, list):
        for val in obj:
            _reject_nonfinite(val)


def _err() -> None:
    """Print the error message to stderr."""
    sys.stderr.write("Trial evidence unavailable.\n")


def main(argv: list[str] | None = None) -> int:
    """Run the trial evidence counts command from the CLI.

    Args:
        argv: Command-line arguments; defaults to sys.argv[1:].

    Returns:
        0 on success, 2 on any error.
    """
    import sys
    from pathlib import Path

    from work_items import read_file

    if argv is None:
        argv = sys.argv[1:]

    if len(argv) < 1 or len(argv) > 2:
        _err()
        return 2

    for arg in argv:
        if arg.startswith("-") or not arg:
            _err()
            return 2

    ledger_text = read_file(Path(argv[0]))
    if ledger_text is None:
        _err()
        return 2

    checks_text: str | None = None
    if len(argv) == 2:
        checks_text = read_file(Path(argv[1]))
        if checks_text is None:
            _err()
            return 2

    try:
        result = snapshot(ledger_text, checks_text)
    except ValueError:
        _err()
        return 2

    sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
