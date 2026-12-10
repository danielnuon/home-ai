"""Tests for src/aiplatform/operations/resources.py (spec 8.11)."""

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.operations import resources

t = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


# ── 1. disk_modes ──────────────────────────────────────────────────────────


class TestDiskModes:
    """Tests for disk_modes and needs_prune (spec 8.11.5)."""

    @pytest.mark.parametrize(
        "pct, expected",
        [
            ([], {"disk_filling": False, "disk_hold": False, "disk_critical": False}),
            ([84.9], {"disk_filling": False, "disk_hold": False, "disk_critical": False}),
            (
                [85.0],
                {"disk_filling": True, "disk_hold": False, "disk_critical": False},
            ),
            (
                [90.0],
                {"disk_filling": True, "disk_hold": True, "disk_critical": False},
            ),
            (
                [95.0],
                {"disk_filling": True, "disk_hold": True, "disk_critical": True},
            ),
        ],
    )
    def test_disk_modes(self, pct, expected):
        """disk_modes returns the correct degraded modes for various thresholds."""
        assert resources.disk_modes(pct) == expected

    def test_disk_modes_worst_drive(self):
        """disk_modes uses the worst drive across a list."""
        result = resources.disk_modes([10.0, 96.0, 50.0])
        assert result == {
            "disk_filling": True,
            "disk_hold": True,
            "disk_critical": True,
        }


# ── 3. needs_prune ─────────────────────────────────────────────────────────


class TestNeedsPrune:
    """Tests for needs_prune (spec 8.11.5)."""

    @pytest.mark.parametrize(
        "pct, expected",
        [
            ([], False),
            ([74.99], False),
            ([75.0], True),
            ([10.0, 80.0], True),
        ],
    )
    def test_needs_prune(self, pct, expected):
        """needs_prune is True when any drive is at or above 75%."""
        assert resources.needs_prune(pct) == expected


# ── 4. next_disk_action ────────────────────────────────────────────────────


class TestNextDiskAction:
    """Tests for next_disk_action (spec 8.11.5)."""

    @pytest.mark.parametrize(
        "pct, expected",
        [
            (0, "prunes at 75%"),
            (74.9, "prunes at 75%"),
            (75.0, "alerts and pauses downloads at 85%"),
            (89.9, "holds new work at 90%"),
            (90.0, "runs only chat and backups at 95%"),
            (94.9, "runs only chat and backups at 95%"),
            (95.0, "at its last threshold"),
            (100.0, "at its last threshold"),
        ],
    )
    def test_next_disk_action(self, pct, expected):
        """next_disk_action returns the first threshold strictly above the value."""
        assert resources.next_disk_action(pct) == expected


# ── 5. bulk_write_allowed ──────────────────────────────────────────────────


class TestBulkWriteAllowed:
    """Tests for bulk_write_allowed (spec 8.11.5)."""

    def test_bulk_write_allowed_exactly_floor(self):
        """bulk_write_allowed is True when free - size equals the floor."""
        assert resources.bulk_write_allowed(300, 100, 200) is True

    def test_bulk_write_allowed_over_floor(self):
        """bulk_write_allowed is False when free - size is below the floor."""
        assert resources.bulk_write_allowed(300, 100.1, 200) is False


# ── 6. thermal_modes ───────────────────────────────────────────────────────


class TestThermalModes:
    """Tests for thermal_modes (spec 8.11.4)."""

    @pytest.mark.parametrize(
        "step, expected",
        [
            (
                "serious",
                {"thermal_serious": True, "thermal_critical": False},
            ),
            (
                "critical",
                {"thermal_serious": False, "thermal_critical": True},
            ),
            (
                "nominal",
                {"thermal_serious": False, "thermal_critical": False},
            ),
            (
                "fair",
                {"thermal_serious": False, "thermal_critical": False},
            ),
        ],
    )
    def test_thermal_modes(self, step, expected):
        """thermal_modes returns the correct degraded modes for each step."""
        assert resources.thermal_modes(step) == expected


# ── 7. memory_modes ────────────────────────────────────────────────────────


class TestMemoryModes:
    """Tests for memory_modes (spec 8.11.2)."""

    @pytest.mark.parametrize(
        "level, expected",
        [
            ("normal", {"memory_warning": False, "memory_critical": False}),
            ("warning", {"memory_warning": True, "memory_critical": False}),
            ("critical", {"memory_warning": False, "memory_critical": True}),
            ("weird", {"memory_warning": False, "memory_critical": False}),
        ],
    )
    def test_memory_modes(self, level, expected):
        """memory_modes returns the correct degraded modes for each level."""
        assert resources.memory_modes(level) == expected


# ── 8. DeskMode.propose ────────────────────────────────────────────────────


class TestDeskModePropose:
    """Tests for DeskMode.propose (spec 8.11.2)."""

    def test_at_threshold(self):
        """Propose returns False when owner_zone_gb is exactly 8.0."""
        dm = resources.DeskMode()
        assert dm.propose(8.0, t) is False

    def test_above_threshold_first_call(self):
        """Propose returns False on first call even above threshold."""
        dm = resources.DeskMode()
        assert dm.propose(8.1, t) is False

    def test_below_propose_after(self):
        """Propose returns False before the 5-minute hold period."""
        dm = resources.DeskMode()
        dm.propose(8.1, t)
        assert dm.propose(8.1, t + timedelta(minutes=4, seconds=59)) is False

    def test_at_propose_after(self):
        """Propose returns True after the 5-minute hold period."""
        dm = resources.DeskMode()
        dm.propose(8.1, t)
        assert dm.propose(8.1, t + timedelta(minutes=5)) is True


# ── 9. DeskMode.propose drops below ────────────────────────────────────────


class TestDeskModeProposeDrop:
    """Tests that dropping below threshold resets the timer (spec 8.11.2)."""

    def test_drop_resets_timer(self):
        """Dropping to 8.0 or below resets the timer."""
        dm = resources.DeskMode()
        # above at t
        dm.propose(20.0, t)
        # below at t + 3 min
        dm.propose(5.0, t + timedelta(minutes=3))
        # above again at t + 4 min
        dm.propose(20.0, t + timedelta(minutes=4))
        # should be False at t + 8 min (only 4 min above since reset)
        assert dm.propose(20.0, t + timedelta(minutes=8)) is False
        # True at t + 9 min (5 min above since reset)
        assert dm.propose(20.0, t + timedelta(minutes=9)) is True


# ── 10. DeskMode(on=True) ──────────────────────────────────────────────────


class TestDeskModeAlreadyOn:
    """Tests for DeskMode when already on (spec 8.11.2)."""

    def test_already_on(self):
        """Propose returns False when DeskMode is already on."""
        dm = resources.DeskMode(on=True)
        assert dm.propose(20.0, t) is False


# ── 11. DeskMode.should_end ────────────────────────────────────────────────


class TestDeskModeShouldEnd:
    """Tests for DeskMode.should_end (spec 8.11.2)."""

    def test_off_always_false(self):
        """should_end is always False when DeskMode is off."""
        dm = resources.DeskMode(on=False)
        assert dm.should_end(timedelta(hours=3)) is False
        assert dm.should_end(timedelta(hours=10)) is False

    def test_on_below_threshold(self):
        """should_end is False when idle is below 4 hours."""
        dm = resources.DeskMode(on=True)
        assert dm.should_end(timedelta(hours=3, minutes=59)) is False

    def test_on_at_threshold(self):
        """should_end is True when idle is exactly 4 hours."""
        dm = resources.DeskMode(on=True)
        assert dm.should_end(timedelta(hours=4)) is True


# ── Hypothesis property tests ──────────────────────────────────────────────


class TestDiskModesHypothesis:
    """Property-based tests for disk_modes implications (spec 8.11.5)."""

    @given(st.lists(st.floats(0, 100), max_size=5))
    @settings(max_examples=200)
    def test_disk_modes_implications(self, pct):
        """disk_hold implies disk_filling, disk_critical implies disk_hold.

        needs_prune is True whenever disk_filling is.
        """
        result = resources.disk_modes(pct)
        if result["disk_hold"]:
            assert result["disk_filling"]
        if result["disk_critical"]:
            assert result["disk_hold"]
        if result["disk_filling"]:
            assert resources.needs_prune(pct)
