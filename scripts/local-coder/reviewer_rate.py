"""Summarize detection of known defects for the latest local reviewer only.

Pure functions that parse seeded review results, filter to the latest window,
and produce a human-readable summary for the local reviewer's catch rate.
"""

import datetime
from collections.abc import Mapping
from typing import Any

import merge_policy
import seeded_review


def _has_conflicting_counts(text: str, end: datetime.date, model: str | None) -> int:
    """Count distinct (day, seed) pairs with conflicting caught or sha.

    Checks every original line via :func:`seeded_review.parse_results` in a
    separate pass.  Only considers valid rows strictly before *end* matching
    the chosen model.  Repeated identical observations count once.

    Returns the count of conflicting pairs.
    """
    pairs: dict[tuple[str, str], tuple[set[bool], set[str | None]]] = {}
    for line in text.split("\n"):
        if not line.strip():
            continue
        parsed, problems = seeded_review.parse_results(line)
        if problems or not parsed:
            continue
        row = parsed[0]
        row_date = datetime.date.fromisoformat(row["day"])
        if row_date >= end:
            continue
        if row["model"] != model:
            continue
        key = (row["day"], row["seed"])
        if key not in pairs:
            pairs[key] = (set(), set())
        caught_set, sha_set = pairs[key]
        caught_set.add(row["caught"])
        sha_set.add(row["sha"])
    conflicts = 0
    for caught_set, sha_set in pairs.values():
        if (True in caught_set and False in caught_set) or len(sha_set) > 1:
            conflicts += 1
    return conflicts


def figures(text: str, end: datetime.date) -> dict[str, Any] | None:
    """Parse results, keep rows before *end*, and return windowed statistics.

    Args:
        text: The seeded-reviews file content.
        end: Exclusive upper bound on the ISO day to keep.

    Returns:
        A dict with ``model``, ``caught``, ``tried``, ``enough``, and
        ``unreadable`` keys, or ``None`` when no rows remain and there
        are no parse problems.
    """
    results, problems = seeded_review.parse_results(text)
    kept = [r for r in results if datetime.date.fromisoformat(r["day"]) < end]

    if not kept and not problems:
        return None

    model = kept[-1]["model"] if kept else None
    conflict_count = _has_conflicting_counts(text, end, model) if model else 0

    if conflict_count > 0:
        return {
            "model": model,
            "caught": 0,
            "tried": 0,
            "enough": False,
            "unreadable": len(problems) + conflict_count,
        }

    brake = seeded_review.brake_results(kept)
    window = brake[-merge_policy.SEEDED_WINDOW :] if brake else []
    caught = sum(1 for c in window if c)
    tried = len(window)
    enough = tried >= merge_policy.SEEDED_MIN_SAMPLES

    return {
        "model": model,
        "caught": caught,
        "tried": tried,
        "enough": enough,
        "unreadable": len(problems),
    }


def section(found: Mapping[str, Any] | None) -> str:
    """Return a Markdown section with the local reviewer's catch summary.

    Args:
        found: The mapping returned by :func:`figures`, or ``None``.

    Returns:
        A Markdown string ending with a single newline.
    """
    lines: list[str] = ["## Local reviewer", ""]

    if found is None or found["tried"] == 0:
        lines.append("- No data yet")
    else:
        caught = found["caught"]
        tried = found["tried"]
        percent = round(caught * 100 / tried) if tried > 0 else 0
        lines.append(f"- Known bugs caught: {caught} of {tried} ({percent}%)")
        if tried > 0 and not found["enough"]:
            lines.append("- Too few to judge yet")

    unreadable = found.get("unreadable", 0) if found else 0
    if unreadable > 0:
        lines.append(f"- Unreadable results: {unreadable}")

    return "\n".join(lines) + "\n"
