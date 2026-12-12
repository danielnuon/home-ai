"""Stateful property test for rework, pause and cancel on a single R1 work item."""

import sqlite3
from datetime import UTC, datetime

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, rule

from aiplatform.development import lifecycle
from aiplatform.development.work_items import GateError, WorkItems


@pytest.fixture
def items() -> WorkItems:
    """A ``WorkItems`` over an in-memory ``tasks.db`` with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return WorkItems(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def add(items: WorkItems, wid: str, risk: str = "R1", product: str = "demo") -> str:
    """Insert a work item before D0 directly (``create`` is the local agent's)."""
    items.conn.execute(
        "INSERT INTO work_items (id, product, title, origin, risk_class, state, created, updated) "
        "VALUES (?, ?, 'T', 'direct', ?, 'active', 'c', 'c')",
        (wid, product, risk),
    )
    return wid


def pass_through(items: WorkItems, wid: str, until: str) -> None:
    """Advance ``wid`` stage by stage, passing each gate, until ``until`` is running."""
    stage = items.advance(wid)
    while stage != until:
        gate = lifecycle.GATE_AFTER.get(stage or "")
        if gate:
            items.record_gate(wid, gate, "passed", evidence_path=f"docs/work/{wid}/{gate}.md")
        stage = items.advance(wid)


# ---------------------------------------------------------------------------
# Helpers for the state machine
# ---------------------------------------------------------------------------

R1_STAGES = lifecycle.path("R1")
"""Stages for R1: D0..D10."""

GATE_AFTER = lifecycle.GATE_AFTER


def _gate_for_stage(stage: str) -> str | None:
    """Return the gate that closes *stage*, or None if the stage has no gate."""
    return GATE_AFTER.get(stage)


def _all_gates_for_path() -> list[str]:
    """Return all gates on the R1 path in order."""
    return [GATE_AFTER[s] for s in R1_STAGES if s in GATE_AFTER]


# ---------------------------------------------------------------------------
# Stateful machine
# ---------------------------------------------------------------------------


class ReworkPauseCancelMachine(RuleBasedStateMachine):
    """Stateful test: rework, pause/resume, cancel on one R1 item."""

    def __init__(self) -> None:
        """Initialize the stateful test machine."""
        super().__init__()
        self.conn = sqlite3.connect(":memory:", isolation_level=None)
        self.items = WorkItems(self.conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))
        self.wid = "wi-test-001"
        add(self.items, self.wid, risk="R1")
        # Advance to D0 so we have a running stage
        self.items.advance(self.wid)
        self.current_stage = "D0"
        self.gates_passed: list[str] = []
        self.gates_failed: list[str] = []
        self.rework_counts: dict[str, int] = {}
        self.is_cancelled = False
        self.is_blocked = False
        self.is_paused = False

    def _advance_to(self, stage: str) -> None:
        """Advance through stages until *stage* is running, passing gates."""
        while self.current_stage != stage:
            gate = _gate_for_stage(self.current_stage)
            if gate:
                self.items.record_gate(
                    self.wid,
                    gate,
                    "passed",
                    evidence_path=f"docs/work/{self.wid}/{gate}.md",
                )
                self.gates_passed.append(gate)
            self.current_stage = self.items.advance(self.wid) or self.current_stage

    @rule()
    def pass_current_gate(self) -> None:
        """Pass the gate of the current stage."""
        if self.is_cancelled or self.is_blocked:
            return
        gate = _gate_for_stage(self.current_stage)
        if gate is None:
            return
        if gate in self.gates_passed:
            return
        try:
            self.items.record_gate(
                self.wid,
                gate,
                "passed",
                evidence_path=f"docs/work/{self.wid}/{gate}.md",
            )
            self.gates_passed.append(gate)
        except GateError:
            pass

    @rule()
    def advance_stage(self) -> None:
        """Advance to the next stage if the current gate has passed."""
        if self.is_cancelled or self.is_blocked:
            return
        try:
            result = self.items.advance(self.wid)
            if result is not None:
                self.current_stage = result
        except GateError:
            pass

    @rule(gate=st.sampled_from(_all_gates_for_path()))
    def fail_gate(self, gate: str) -> None:
        """Fail a gate (counts as rework)."""
        if self.is_cancelled or self.is_blocked:
            return
        # Only fail the gate of the current stage
        current_gate = _gate_for_stage(self.current_stage)
        if current_gate != gate:
            return
        try:
            self.items.record_gate(
                self.wid,
                gate,
                "failed",
                evidence_path=f"docs/work/{self.wid}/{gate}.md",
            )
            self.gates_failed.append(gate)
            self.rework_counts[gate] = self.rework_counts.get(gate, 0) + 1
            if self.rework_counts[gate] >= lifecycle.MAX_REWORK:
                self.is_blocked = True
        except GateError:
            pass

    @rule(stage=st.sampled_from(R1_STAGES[:-1]))
    def return_to_stage(self, stage: str) -> None:
        """Return the item to an earlier stage (rework cycle)."""
        if self.is_cancelled or self.is_blocked:
            return
        # Only return to a stage before the current one
        if stage not in R1_STAGES or R1_STAGES.index(stage) >= R1_STAGES.index(self.current_stage):
            return
        gate = _gate_for_stage(stage)
        if gate is None:
            return
        try:
            self.items.return_to(
                self.wid,
                stage,
                evidence_path=f"docs/work/{self.wid}/return.md",
            )
            self.current_stage = stage
            # Gates after the returned stage are reset to pending
            later_stages = R1_STAGES[R1_STAGES.index(stage) + 1 :]
            for ls in later_stages:
                lg = _gate_for_stage(ls)
                if lg and lg in self.gates_passed:
                    self.gates_passed.remove(lg)
            # The gate of the returned stage counts as a failure
            self.gates_failed.append(gate)
            self.rework_counts[gate] = self.rework_counts.get(gate, 0) + 1
            if self.rework_counts[gate] >= lifecycle.MAX_REWORK:
                self.is_blocked = True
        except GateError:
            pass

    @rule()
    def toggle_pause(self) -> None:
        """Pause or resume the item."""
        if self.is_cancelled or self.is_blocked:
            return
        try:
            self.items.set_paused(self.wid, not self.is_paused)
            self.is_paused = not self.is_paused
        except GateError:
            pass

    @rule()
    def cancel_item(self) -> None:
        """Cancel the item."""
        if self.is_cancelled or self.is_blocked:
            return
        try:
            self.items.cancel(self.wid)
            self.is_cancelled = True
        except GateError:
            pass

    # -----------------------------------------------------------------------
    # Invariant checks
    # -----------------------------------------------------------------------

    @settings(max_examples=30, stateful_step_count=20, deadline=None)
    @given(st.integers(min_value=0, max_value=100))
    def check_implementation_allowed(self, _seed: int) -> None:
        """A paused or cancelled item never has implementation_allowed."""
        if self.is_cancelled or self.is_blocked:
            assert not self.items.implementation_allowed(self.wid)
        if self.is_paused:
            assert not self.items.implementation_allowed(self.wid)

    @settings(max_examples=30, stateful_step_count=20, deadline=None)
    @given(st.integers(min_value=0, max_value=100))
    def check_later_gates_reset_on_return(self, _seed: int) -> None:
        """After a return every later gate is no longer passed."""
        current_gate = _gate_for_stage(self.current_stage)
        if current_gate:
            assert self.items.gate_status(self.wid, current_gate) != "passed"

    @settings(max_examples=30, stateful_step_count=20, deadline=None)
    @given(st.integers(min_value=0, max_value=100))
    def check_cancelled_stays_cancelled(self, _seed: int) -> None:
        """A cancelled item stays cancelled."""
        if self.is_cancelled:
            item = self.items.get(self.wid)
            assert item.state == "cancelled"

    @settings(max_examples=30, stateful_step_count=20, deadline=None)
    @given(st.integers(min_value=0, max_value=100))
    def check_blocked_after_three_failures(self, _seed: int) -> None:
        """After the third failure at one gate the item is blocked."""
        if self.is_blocked:
            item = self.items.get(self.wid)
            assert item.state == "blocked"

    def teardown(self) -> None:
        """Clean up the in-memory database."""
        self.conn.close()


# ---------------------------------------------------------------------------
# Example tests
# ---------------------------------------------------------------------------


def test_example_pass_and_advance(items: WorkItems) -> None:
    """Passing a gate and advancing works for a fresh R1 item."""
    wid = add(items, "wi-ex-001")
    stage = items.advance(wid)
    assert stage == "D0"
    items.record_gate(wid, "G1", "passed", evidence_path=f"docs/work/{wid}/G1.md")
    next_stage = items.advance(wid)
    assert next_stage == "D1"


def test_example_cancel_prevents_implementation(items: WorkItems) -> None:
    """Cancelling an item prevents implementation_allowed."""
    wid = add(items, "wi-ex-002")
    pass_through(items, wid, "D4")
    items.cancel(wid)
    assert not items.implementation_allowed(wid)
    item = items.get(wid)
    assert item.state == "cancelled"


def test_example_pause_prevents_implementation(items: WorkItems) -> None:
    """Pausing an item prevents implementation_allowed."""
    wid = add(items, "wi-ex-003")
    pass_through(items, wid, "D4")
    items.set_paused(wid, True)
    assert not items.implementation_allowed(wid)
    item = items.get(wid)
    assert item.paused is True


def test_example_return_resets_later_gates(items: WorkItems) -> None:
    """Returning to an earlier stage resets later gates to pending."""
    wid = add(items, "wi-ex-004")
    pass_through(items, wid, "D3")
    # D3 has gate G4; pass it
    items.record_gate(wid, "G4", "passed", evidence_path=f"docs/work/{wid}/G4.md")
    items.advance(wid)  # now at D4 (no gate)
    items.advance(wid)  # now at D5
    # Return to D1 (which has gate G2)
    items.return_to(wid, "D1", evidence_path=f"docs/work/{wid}/return.md")
    # G4 should no longer be passed
    assert items.gate_status(wid, "G4") != "passed"
    # Current stage should be D1
    item = items.get(wid)
    assert item.current_stage == "D1"


def test_example_blocked_after_max_rework(items: WorkItems) -> None:
    """After MAX_REWORK failures at one gate the item is blocked."""
    wid = add(items, "wi-ex-005")
    stage = items.advance(wid)
    assert stage == "D0"
    for _ in range(lifecycle.MAX_REWORK):
        items.record_gate(
            wid,
            "G1",
            "failed",
            evidence_path=f"docs/work/{wid}/G1.md",
        )
    item = items.get(wid)
    assert item.state == "blocked"


# Run the stateful test
TestReworkPauseCancel = ReworkPauseCancelMachine.TestCase
