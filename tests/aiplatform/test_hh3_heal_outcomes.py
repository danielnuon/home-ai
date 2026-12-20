"""Tests for heal_history.case_state – source-specific closing events.

Covers terminal states, one-shot events, install lifecycle, invalid order,
invalid source, duplicate rerun and empty event lists.
"""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
heal_history = importlib.import_module("heal_history")


class TestEmptyEvents:
    """Empty event lists return the initial state."""

    @pytest.mark.parametrize("source", ["ci", "queue", "install"])
    def test_empty_returns_open(self, source: str) -> None:
        """Empty events leave the case in open."""
        assert heal_history.case_state(source, []) == "open"


class TestTerminalStates:
    """Each terminal state is reachable from open."""

    @pytest.mark.parametrize("source", ["ci", "queue"])
    def test_flaky(self, source: str) -> None:
        """rerun_green closes as flaky."""
        assert heal_history.case_state(source, ["rerun_green"]) == "flaky"

    @pytest.mark.parametrize("source", ["ci", "queue"])
    def test_healed(self, source: str) -> None:
        """fix_merged closes ci/queue as healed."""
        assert heal_history.case_state(source, ["fix_merged"]) == "healed"

    def test_healed_install(self) -> None:
        """fix_merged + install_ok closes install as healed."""
        assert heal_history.case_state("install", ["fix_merged", "install_ok"]) == "healed"

    def test_awaiting_install(self) -> None:
        """fix_merged on install goes to awaiting_install."""
        assert heal_history.case_state("install", ["fix_merged"]) == "awaiting_install"

    def test_parked(self) -> None:
        """Park closes as parked."""
        assert heal_history.case_state("ci", ["park"]) == "parked"

    def test_not_reproduced(self) -> None:
        """not_reproduced closes as not_reproduced."""
        assert heal_history.case_state("ci", ["not_reproduced"]) == "not_reproduced"


class TestOneShotEvents:
    """Single events produce the expected state."""

    def test_rerun_red_keeps_open(self) -> None:
        """A single rerun_red leaves the case open."""
        assert heal_history.case_state("ci", ["rerun_red"]) == "open"

    def test_reviewed_is_transparent(self) -> None:
        """Reviewed is not a valid transition and raises ValueError."""
        with pytest.raises(ValueError):
            heal_history.case_state("ci", ["reviewed"])


class TestInstallLifecycle:
    """Install source: fix_merged → install_ok or install_failed."""

    def test_install_failed_returns_open(self) -> None:
        """install_failed while awaiting returns to open."""
        assert heal_history.case_state("install", ["fix_merged", "install_failed"]) == "open"

    def test_install_fail_then_new_merge(self) -> None:
        """Install fails, new merge, then successful install."""
        assert (
            heal_history.case_state(
                "install",
                ["fix_merged", "install_failed", "fix_merged", "install_ok"],
            )
            == "healed"
        )

    def test_successful_install(self) -> None:
        """Successful install closes as healed."""
        assert heal_history.case_state("install", ["fix_merged", "install_ok"]) == "healed"


class TestAwaitingInstallForbidden:
    """Forbidden events while awaiting_install raise ValueError."""

    def test_reviewed_in_awaiting_install(self) -> None:
        """Reviewed while awaiting_install raises."""
        with pytest.raises(ValueError):
            heal_history.case_state("install", ["fix_merged", "reviewed"])

    def test_fix_merged_in_awaiting_install(self) -> None:
        """fix_merged while awaiting_install raises."""
        with pytest.raises(ValueError):
            heal_history.case_state("install", ["fix_merged", "fix_merged"])

    def test_rerun_in_awaiting_install(self) -> None:
        """Rerun while awaiting_install raises."""
        with pytest.raises(ValueError):
            heal_history.case_state("install", ["fix_merged", "rerun"])


class TestAwaitingInstallValid:
    """Valid transitions while awaiting_install."""

    def test_park_in_awaiting_install(self) -> None:
        """Park while awaiting_install closes as parked."""
        assert heal_history.case_state("install", ["fix_merged", "park"]) == "parked"

    def test_not_reproduced_in_awaiting_install(self) -> None:
        """not_reproduced while awaiting_install closes as not_reproduced."""
        assert (
            heal_history.case_state("install", ["fix_merged", "not_reproduced"]) == "not_reproduced"
        )


class TestInvalidOrder:
    """Invalid event sequences raise ValueError."""

    def test_install_ok_without_awaiting(self) -> None:
        """install_ok without prior fix_merged raises."""
        with pytest.raises(ValueError):
            heal_history.case_state("install", ["install_ok"])

    def test_install_failed_without_awaiting(self) -> None:
        """install_failed without prior fix_merged raises."""
        with pytest.raises(ValueError):
            heal_history.case_state("install", ["install_failed"])

    def test_event_after_terminal(self) -> None:
        """Events after a terminal state raise."""
        with pytest.raises(ValueError):
            heal_history.case_state("ci", ["park", "fix_merged"])

    def test_rerun_green_after_rerun_red(self) -> None:
        """rerun_green after rerun_red is invalid."""
        with pytest.raises(ValueError):
            heal_history.case_state("ci", ["rerun_red", "rerun_green"])


class TestInvalidSource:
    """Unknown sources raise ValueError."""

    @pytest.mark.parametrize("source", ["unknown", "deploy", ""])
    def test_unknown_source(self, source: str) -> None:
        """Unknown source raises ValueError."""
        with pytest.raises(ValueError):
            heal_history.case_state(source, [])


class TestDuplicateRerun:
    """Duplicate rerun events raise ValueError."""

    def test_duplicate_rerun_green(self) -> None:
        """Two rerun_green events raise."""
        with pytest.raises(ValueError):
            heal_history.case_state("ci", ["rerun_green", "rerun_green"])

    def test_duplicate_rerun_red(self) -> None:
        """Two rerun_red events raise."""
        with pytest.raises(ValueError):
            heal_history.case_state("ci", ["rerun_red", "rerun_red"])
