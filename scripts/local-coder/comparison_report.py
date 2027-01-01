"""Compute per-slice model and wall seconds, validating all attempts."""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from comparison_cost import slice_times

__all__ = ["main", "measured", "summarize"]

_ERR = "incomplete comparison evidence"


def _validate_groups(
    groups: Mapping[str, Collection[str]],
) -> set[str]:
    """Validate groups: exactly 20 non-blank keys, nonempty values.

    Returns:
        The set of all task ids across all groups.

    Raises:
        ValueError: On any validation failure.
    """
    if not isinstance(groups, Mapping):
        raise ValueError(_ERR)
    if len(groups) != 20:
        raise ValueError(_ERR)
    all_ids: set[str] = set()
    for key, vals in groups.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(_ERR)
        if not isinstance(vals, (list, tuple)):
            raise ValueError(_ERR)
        if not vals:
            raise ValueError(_ERR)
        for v in vals:
            if not isinstance(v, str) or not v.strip():
                raise ValueError(_ERR)
            if v in all_ids:
                raise ValueError(_ERR)
            all_ids.add(v)
    return all_ids


def _validate_attempts(
    attempts: Mapping[str, int],
    all_ids: set[str],
) -> None:
    """Validate attempts: keys match all_ids, positive int counts.

    Raises:
        ValueError: On any validation failure.
    """
    if not isinstance(attempts, Mapping) or set(attempts) != all_ids:
        raise ValueError(_ERR)
    for count in attempts.values():
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError(_ERR)
        if count < 1:
            raise ValueError(_ERR)


def _check_row(
    row: Mapping[str, object],
    all_ids: set[str],
    attempts: Mapping[str, int],
    seen: set[tuple[str, int]],
) -> None:
    """Validate a single row's id and attempt fields."""
    if not isinstance(row, Mapping):
        raise ValueError(_ERR)
    rid = row.get("id")
    if rid is None or not isinstance(rid, str):
        raise ValueError(_ERR)
    att = row.get("attempt")
    if att is None:
        raise ValueError(_ERR)
    if isinstance(att, bool):
        raise ValueError(_ERR)
    if not isinstance(att, int):
        raise ValueError(_ERR)
    expected_count = attempts[rid]
    if att < 1 or att > expected_count:
        raise ValueError(_ERR)
    pair = (rid, att)
    if pair in seen:
        raise ValueError(_ERR)
    seen.add(pair)


def _filter_and_validate_rows(
    rows: Iterable[Mapping[str, object]],
    all_ids: set[str],
    attempts: Mapping[str, int],
) -> list[Mapping[str, object]]:
    """Filter selected rows and validate attempt completeness.

    Returns:
        Filtered rows for slice_times.

    Raises:
        ValueError: On any validation failure.
    """
    seen: set[tuple[str, int]] = set()
    filtered: list[Mapping[str, object]] = []
    for row in rows:
        if not isinstance(row, Mapping) or not isinstance(row.get("id"), str):
            raise ValueError(_ERR)
        if row["id"] not in all_ids:
            continue
        _check_row(row, all_ids, attempts, seen)
        filtered.append(row)

    # Every pair is distinct and within its task's count, so equal totals mean no gap.
    if len(seen) != sum(attempts.values()):
        raise ValueError(_ERR)

    return filtered


def measured(
    groups: Mapping[str, Collection[str]],
    attempts: Mapping[str, int],
    rows: Iterable[Mapping[str, object]],
) -> dict[str, tuple[float, float]]:
    """Validate inputs and compute slice costs via slice_times.

    Requires exactly 20 non-blank group keys, each a nonempty list/tuple
    of task ids.  The union of all task ids must match attempts keys
    exactly.  Every selected id must have a contiguous set of attempts
    1..count with no repeats, no bools, no coercions.

    Args:
        groups: Mapping of slice id to task-id collections.
        attempts: Mapping of task id to expected attempt count.
        rows: Iterable of attempt row mappings.

    Returns:
        Per-slice (model_seconds, wall_seconds) from slice_times.

    Raises:
        ValueError: On any validation failure, with message
            "incomplete comparison evidence".
    """
    try:
        all_ids = _validate_groups(groups)
        _validate_attempts(attempts, all_ids)
        filtered = _filter_and_validate_rows(rows, all_ids, attempts)
        return slice_times(groups, filtered)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(_ERR) from None


def _is_finite_value(value: object) -> bool:
    """Return True if value is a finite number (not bool, not NaN/Inf)."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate_findings(findings: dict[str, Any]) -> None:
    """Validate findings structure: case-01..case-20 with blocking,fixes,survived."""
    expected = {f"case-{i + 1:02d}" for i in range(20)}
    if set(findings.keys()) != expected:
        raise ValueError("invalid findings keys")
    for _case_id, finding in findings.items():
        if not isinstance(finding, dict):
            raise ValueError("finding must be dict")
        if set(finding.keys()) != {"blocking", "fixes", "survived"}:
            raise ValueError("invalid finding keys")
        for v in finding.values():
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError("finding values must be int")


def _validate_aggregate(result: dict[str, Any]) -> None:
    """Validate aggregate floats are finite and keep_lifecycle is bool."""
    for arm in ("lean", "lifecycle"):
        arm_data = result[arm]
        if not isinstance(arm_data, dict):
            raise ValueError("arm data must be dict")
        for val in arm_data.values():
            if not _is_finite_value(val):
                raise ValueError("non-finite aggregate float")
    if not isinstance(result.get("keep_lifecycle"), bool):
        raise ValueError("keep_lifecycle must be bool")


def _finite(text: str) -> float:
    """Refuse NaN, Infinity and a number too large for a float, in any field."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("not a finite number")
    return value


def _parse_json(text: str) -> dict[str, Any]:
    """Parse JSON that repeats no key and holds only finite numbers."""

    def _hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        seen: set[str] = set()
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in seen:
                raise ValueError("duplicate key")
            seen.add(key)
            result[key] = value
        return result

    data: dict[str, Any] = json.loads(
        text, object_pairs_hook=_hook, parse_float=_finite, parse_constant=_finite
    )
    return data


def summarize(text: str) -> dict[str, object]:
    """Decode a blinded JSON snapshot and return aggregate score_trial results.

    Parses a JSON string containing version, seed, groups, attempts, rows
    and findings. Uses measured() to compute costs and score_trial() to
    produce the aggregate. Refuses repeated keys, NaN/Infinity, overflow
    and any malformed shape.

    Args:
        text: A JSON string with exactly the keys version, seed, groups,
            attempts, rows and findings.

    Returns:
        A dict with keys "lean", "lifecycle" and "keep_lifecycle" from
        score_trial.

    Raises:
        ValueError: On any invalid input, with message
            "invalid comparison report".
    """
    try:
        from comparison_input import score_trial

        data = _parse_json(text)

        _check_top_level(data)
        _check_version(data)
        _check_seed(data)
        _check_types(data)

        costs = measured(data["groups"], data["attempts"], data["rows"])
        _check_costs(costs)
        _validate_findings(data["findings"])

        result = score_trial(list(data["groups"]), data["seed"], data["findings"], costs)

        _validate_aggregate(result)

        return {
            "lean": result["lean"],
            "lifecycle": result["lifecycle"],
            "keep_lifecycle": result["keep_lifecycle"],
        }

    except (ValueError, TypeError, OverflowError, KeyError, RecursionError):
        raise ValueError("invalid comparison report") from None


def _check_top_level(data: dict[str, Any]) -> None:
    """Validate top-level is a dict with exactly the required keys."""
    if not isinstance(data, dict):
        raise ValueError("top-level must be object")
    required_keys = {"version", "seed", "groups", "attempts", "rows", "findings"}
    if set(data.keys()) != required_keys:
        raise ValueError("unexpected field")


def _check_version(data: dict[str, Any]) -> None:
    """Validate version is exactly int 1."""
    version = data["version"]
    if type(version) is not int or version != 1:
        raise ValueError("version must be int 1")


def _check_seed(data: dict[str, Any]) -> None:
    """Validate seed is a plain int (not bool)."""
    seed = data["seed"]
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be int")


def _check_types(data: dict[str, Any]) -> None:
    """Validate groups/attempts/rows/findings container types."""
    if not isinstance(data["groups"], dict):
        raise ValueError("groups must be dict")
    if not isinstance(data["attempts"], dict):
        raise ValueError("attempts must be dict")
    if not isinstance(data["rows"], list):
        raise ValueError("rows must be list")
    if not isinstance(data["findings"], dict):
        raise ValueError("findings must be dict")


def _check_costs(costs: dict[str, Any]) -> None:
    """Validate each cost tuple is a pair of finite numbers."""
    for cost in costs.values():
        if not isinstance(cost, tuple) or len(cost) != 2:
            raise ValueError("cost must be tuple of 2")
        if not _is_finite_value(cost[0]) or not _is_finite_value(cost[1]):
            raise ValueError("cost values must be finite")


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: read a snapshot file and print a summary.

    Args:
        argv: Command-line arguments; defaults to sys.argv[1:].

    Returns:
        0 on success, 2 on any error.
    """
    try:
        if argv is None:
            argv = sys.argv[1:]
        if len(argv) != 1:
            raise ValueError("bad arguments")
        from work_items import read_file

        path = Path(argv[0])
        text = read_file(path)
        if text is None:
            raise ValueError("read failed")
        result = summarize(text)
        sys.stdout.write(json.dumps(result, sort_keys=True, allow_nan=False) + "\n")
        return 0
    except (ValueError, TypeError, OverflowError, json.JSONDecodeError, OSError):
        sys.stderr.write("Comparison unavailable.\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
