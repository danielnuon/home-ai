"""Offline maintenance checks that are already available.

Provides a frozen dataclass ``Check`` and a ``checks()`` factory that returns
a fixed tuple of the currently installed offline tools.
"""

from __future__ import annotations

from dataclasses import dataclass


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
