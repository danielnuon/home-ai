"""Prepare a plain-Markdown maintenance request for a confirmed failing test.

This module is a pure-computation helper: it accepts a reviewed Finding and a
failing-test identifier, validates them, and returns a short Markdown document
for the planner.  No I/O, no side-effects, no risk inference.
"""

from __future__ import annotations

import json

from aiplatform.maintenance.findings import Finding

_VALID_CATEGORIES: set[str] = {"bug"}
_VALID_STATUSES: set[str] = {"open"}


def requirement(finding: Finding, failing_test: str) -> str:
    """Prepare a plain-Markdown maintenance request for a confirmed failing test.

    Args:
        finding: An already reviewed and confirmed Finding.  Must have
            category ``"bug"`` and status ``"open"``.
        failing_test: A nonblank single-line test identifier containing a
            pytest node separator ``::`` between two nonempty parts.  Must
            not contain control characters.

    Returns:
        A Markdown string with a ``## Problem`` section (JSON-encoded
        ``{"id", "title", "location"}`` on one line) followed by a
        ``## Requirement`` section asking that the named test fails on the
        base and passes unchanged after the fix.

    Raises:
        ValueError: The finding's category or status is not allowed, or
            ``failing_test`` is blank, multi-line, missing ``::``, has empty
            parts around ``::``, or contains control characters or a backtick.
    """
    if finding.category not in _VALID_CATEGORIES:
        raise ValueError(f"unsupported category {finding.category!r}; expected bug")
    if finding.status not in _VALID_STATUSES:
        raise ValueError(f"unsupported status {finding.status!r}; expected open")

    _validate_failing_test(failing_test)

    problem_json = json.dumps(
        {"id": finding.id, "title": finding.title, "location": finding.location},
        separators=(",", ":"),
    )

    return (
        f"## Problem\n\n"
        f"{problem_json}\n\n"
        f"## Requirement\n\n"
        f"Make the test ``{failing_test}`` fail on the base and pass "
        f"unchanged after the fix.\n"
    )


def _validate_failing_test(failing_test: str) -> None:
    """Validate the failing_test string.

    Args:
        failing_test: The test identifier to validate.

    Raises:
        ValueError: If the string is blank, multi-line, missing ``::``,
            has empty parts around ``::``, or contains control characters
            or a backtick.
    """
    if not failing_test:
        raise ValueError("failing_test must not be blank")
    if "\n" in failing_test or "\r" in failing_test:
        raise ValueError("failing_test must be a single line")
    if not failing_test.isprintable():
        raise ValueError("failing_test must not contain control characters")
    if "`" in failing_test:
        raise ValueError("failing_test must not contain a backtick")
    if "::" not in failing_test:
        raise ValueError("failing_test must contain a pytest node separator ::")
    parts = failing_test.split("::")
    for part in parts:
        if not part.strip():
            raise ValueError("failing_test parts around :: must be nonempty")
