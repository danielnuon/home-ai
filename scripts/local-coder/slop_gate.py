"""Slop-gate report: source-free findings tuple for sandbox verification."""

from __future__ import annotations

from collections.abc import Mapping

from aiplatform.development.slop_check import check_source


def report(files: Mapping[str, str]) -> tuple[tuple[str, int, str], ...]:
    """Build a source-free report of slop findings for the given files.

    For each ``.py`` path in sorted order, calls ``check_source`` and emits
    ``(path, finding.line, finding.rule)`` for every finding, including
    repeats.  On ``ValueError`` (parse failure) emits ``(path, 0, "parse")``
    and continues to later files.  Unexpected errors are propagated.
    Non-Python paths are ignored.

    Args:
        files: Source text keyed by repository-relative path.

    Returns:
        A tuple of ``(path, line, rule)`` triples in check_source order.

    Raises:
        ValueError: When a file does not parse (one ``(path, 0, "parse")``
            entry is emitted and processing continues).
        Exception: Any unexpected error from ``check_source`` is propagated.
    """
    results: list[tuple[str, int, str]] = []
    for path in sorted(p for p in files if p.endswith(".py")):
        try:
            findings = check_source(files[path])
        except ValueError:
            results.append((path, 0, "parse"))
            continue
        for finding in findings:
            results.append((path, finding.line, finding.rule))
    return tuple(results)
