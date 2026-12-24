"""Offline maintenance checks that are already available.

Provides a frozen dataclass ``Check`` and a ``checks()`` factory that returns
a fixed tuple of the currently installed offline tools.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from aiplatform.maintenance.findings import FindingRecord


@dataclass(frozen=True)
class Check:
    """A single offline maintenance check.

    Attributes:
        name: Human-readable identifier for the check.
        argv: Command-line arguments to execute.
        timeout_s: Maximum allowed runtime in seconds.
    """

    name: str
    argv: tuple[str, ...]
    timeout_s: int


def checks() -> tuple[Check, ...]:
    """Return the fixed set of offline maintenance checks.

    Returns:
        A tuple of ``Check`` instances in the documented order:
        ruff, mypy, vulture, pytest.
    """
    pytest_argv: tuple[str, ...] = (
        "python",
        "-m",
        "pytest",
        "-q",
        "tests/aiplatform",
        "tests/control_center",
    )
    return (
        Check(name="ruff", argv=("ruff", "check", "."), timeout_s=300),
        Check(name="mypy", argv=("mypy",), timeout_s=600),
        Check(name="vulture", argv=("vulture",), timeout_s=300),
        Check(name="pytest", argv=pytest_argv, timeout_s=1200),
    )


def _is_bad_exit(exit_code: object) -> bool:
    """Return True if *exit_code* is not a trustworthy int."""
    if isinstance(exit_code, bool):
        return True
    if not isinstance(exit_code, int):
        return True
    return exit_code < 0


def _add_findings(
    findings: tuple[FindingRecord, ...],
    seen: dict[str, FindingRecord],
) -> None:
    """Add distinct findings from *findings* into *seen* by fingerprint."""
    for record in findings:
        fp = record.fingerprint
        if fp not in seen:
            seen[fp] = record


def run(
    check_runner: Callable[[Check], tuple[int, tuple[FindingRecord, ...]]],
) -> tuple[tuple[FindingRecord, ...], tuple[str, ...]]:
    """Collect register candidates from each offline check through injected adapters.

    Calls the injected *check_runner* once per Check returned by ``checks()``,
    accumulating distinct findings in first-seen order by fingerprint.  Tools
    that produced untrustworthy results are collected separately.

    A run is considered untrustworthy when:
    - the adapter raises ``OSError`` or ``TimeoutError``;
    - the exit code is not a plain ``int`` (``bool`` counts as bad);
    - the exit code is negative;
    - the exit code is nonzero but yielded zero findings.

    A nonzero exit code that did yield typed findings is a completed run and its
    findings are kept.  A zero exit with findings is also kept.

    Args:
        check_runner: A callable that accepts a ``Check`` and returns
            ``(exit_code, findings)``.

    Returns:
        A tuple of ``(all_findings, untrustworthy_tools)`` where *all_findings*
        is a tuple of distinct ``FindingRecord`` objects in first-seen order and
        *untrustworthy_tools* is the ordered list of tool names that produced
        untrustworthy results.

    Raises:
        Exception: Any exception from *check_runner* that is not
            ``OSError``, ``TimeoutError``, or a bad-exit-type error is
            propagated immediately.
    """
    all_checks = checks()
    seen: dict[str, FindingRecord] = {}
    untrustworthy: list[str] = []

    for check in all_checks:
        try:
            exit_code, findings = check_runner(check)
        except (OSError, TimeoutError):
            untrustworthy.append(check.name)
            continue

        if _is_bad_exit(exit_code):
            untrustworthy.append(check.name)
            continue

        if exit_code == 0:
            _add_findings(findings, seen)
            continue

        if findings:
            _add_findings(findings, seen)
        else:
            untrustworthy.append(check.name)

    return tuple(seen.values()), tuple(untrustworthy)
