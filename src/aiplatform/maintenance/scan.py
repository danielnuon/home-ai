"""Nightly scan runner for Pipeline C maintenance (spec 18.4).

Provides check definitions, a runner that invokes them via an injected callable,
and a factory-request formatter for findings.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import NoReturn

from aiplatform.maintenance.findings import FindingRecord


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


@dataclass(frozen=True)
class Check:
    """A single scan check definition.

    Attributes:
        name: The check name, e.g. ``"ruff"``.
        argv: The command-line arguments to pass to the runner.
        timeout_s: Maximum seconds the runner may spend.
    """

    name: str
    argv: list[str]
    timeout_s: int


def checks() -> list[Check]:
    """Return the check definitions without running anything.

    Returns:
        A list of :class:`Check` for ruff, mypy, vulture, pytest (with
        ``--reruns 1``), and pip-audit.
    """
    _not_written("ma1-scan-checks")


def run_check(
    check: Check,
    runner: Callable[[list[str], int], tuple[int, str]],
) -> list[FindingRecord]:
    """Run one check via the injected ``runner`` and parse its output.

    The ``runner`` receives ``check.argv`` and ``check.timeout_s`` and returns
    ``(exit_code, output)``.  A parser per tool turns output into
    :class:`FindingRecord` instances.  A runner error (non-zero exit code)
    produces one record with rule ``"runner-error"``.

    Args:
        check: The check definition to run.
        runner: A callable ``(argv, timeout_s) -> (exit_code, output)``.

    Returns:
        A list of :class:`FindingRecord` findings.
    """
    _not_written("ma2-scan-run-check")


def to_request(finding: FindingRecord) -> str:
    """Format a finding as a factory REQUEST text.

    The request contains:
    - A title line.
    - The finding details.
    - The failing test name as the requirement.

    Args:
        finding: The finding to format.

    Returns:
        Plain-text factory request.
    """
    _not_written("ma3-scan-to-request")
