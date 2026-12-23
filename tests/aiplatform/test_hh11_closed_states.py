"""Tests that a closed heal case stays closed."""

from __future__ import annotations

import importlib
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
heal_history = importlib.import_module("heal_history")

case_state = heal_history.case_state
repeated = heal_history.repeated


@pytest.mark.parametrize(
    "events",
    [
        ["fix_merged", "park"],
        ["not_reproduced", "park"],
        ["park", "fix_merged"],
        ["rerun_green", "fix_merged"],
    ],
)
def test_case_state_raises_after_terminal(events: list[str]) -> None:
    """case_state must raise ValueError when events follow a terminal state."""
    with pytest.raises(ValueError):
        case_state("ci", events)


def test_case_state_install_raises_after_terminal() -> None:
    """case_state with install source must raise when events follow terminal."""
    with pytest.raises(ValueError):
        case_state("install", ["fix_merged", "install_ok", "park"])


@pytest.mark.parametrize("sig", ["", " ", "\t\n"])
def test_repeated_raises_for_blank_sig(sig: str) -> None:
    """Repeated must raise ValueError for whitespace-only signatures."""
    when = datetime(2026, 1, 2, tzinfo=UTC)
    with pytest.raises(ValueError):
        repeated([(sig, when)], "boom", when)


def test_repeated_returns_true_for_matching_sig() -> None:
    """Repeated returns True when the signature matches within 7 days."""
    when = datetime(2026, 1, 2, tzinfo=UTC)
    assert repeated([("boom", when)], "boom", when) is True


def test_repeated_returns_false_for_non_matching_sig() -> None:
    """Repeated returns False when the signature does not match."""
    when = datetime(2026, 1, 2, tzinfo=UTC)
    assert repeated([("other", when)], "boom", when) is False
