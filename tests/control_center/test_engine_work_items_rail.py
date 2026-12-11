"""Tests for stage_rail in work_items."""

import pytest

from aiplatform.development import lifecycle
from control_center.backends.engine.work_items import stage_rail


class TestStageRailR1BeforeD0:
    """R1 before D0 gives 11 todo."""

    def test_r1_before_d0_all_todo(self):
        """R1 with stage None gives 11 todo stages."""
        result = stage_rail("R1", None, "active")
        assert len(result) == 11
        assert all(s.state == "todo" for s in result)


class TestStageRailR1AtD2:
    """R1 at D2 gives done, done, current then 8 todo, codes D0..D10."""

    def test_r1_at_d2(self):
        """R1 at D2: D0 done, D1 done, D2 current, D3-D10 todo."""
        result = stage_rail("R1", "D2", "active")
        assert len(result) == 11
        assert result[0].code == "D0"
        assert result[0].state == "done"
        assert result[1].code == "D1"
        assert result[1].state == "done"
        assert result[2].code == "D2"
        assert result[2].state == "current"
        for i in range(3, 11):
            assert result[i].state == "todo"


class TestStageRailR0AtD4:
    """R0 at D4 gives D0 done, D4 current, D5 todo, D6 todo."""

    def test_r0_at_d4(self):
        """R0 at D4: D0 done, D4 current, D5 todo, D6 todo."""
        result = stage_rail("R0", "D4", "active")
        assert len(result) == 4
        assert result[0].code == "D0"
        assert result[0].state == "done"
        assert result[1].code == "D4"
        assert result[1].state == "current"
        assert result[2].code == "D5"
        assert result[2].state == "todo"
        assert result[3].code == "D6"
        assert result[3].state == "todo"


class TestStageRailR0Done:
    """R0 done gives 4 done."""

    def test_r0_done_all_done(self):
        """R0 with state done gives 4 done stages."""
        result = stage_rail("R0", "D4", "done")
        assert len(result) == 4
        assert all(s.state == "done" for s in result)


class TestStageRailCodesMatchLifecyclePath:
    """Codes match lifecycle.path."""

    def test_codes_match_lifecycle_path_r1(self):
        """R1 codes match lifecycle.path."""
        result = stage_rail("R1", "D5", "active")
        expected = lifecycle.path("R1")
        assert [s.code for s in result] == list(expected)

    def test_codes_match_lifecycle_path_r0(self):
        """R0 codes match lifecycle.path."""
        result = stage_rail("R0", "D5", "active")
        expected = lifecycle.path("R0")
        assert [s.code for s in result] == list(expected)


class TestStageRailR3Raises:
    """R3 raises lifecycle.RiskClassError."""

    def test_r3_raises_risk_class_error(self):
        """R3 raises RiskClassError."""
        with pytest.raises(lifecycle.RiskClassError):
            stage_rail("R3", "D0", "active")


class TestStageRailCancelledAtD3:
    """A cancelled item at D3 still shows D3 as current."""

    def test_cancelled_at_d3_current(self):
        """Cancelled item at D3: D0 done, D3 current, D4-D10 todo."""
        result = stage_rail("R1", "D3", "cancelled")
        assert len(result) == 11
        assert result[0].state == "done"
        assert result[1].state == "done"
        assert result[2].state == "done"
        assert result[3].code == "D3"
        assert result[3].state == "current"
        for i in range(4, 11):
            assert result[i].state == "todo"
