"""Stateful property test for the no-code rule (spec 17.17)."""

import sqlite3
from datetime import UTC, datetime

import pytest
from hypothesis import settings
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


@settings(max_examples=30, stateful_step_count=20, deadline=None)
class NoCodeRuleMachine(RuleBasedStateMachine):
    """Stateful test for the no-code rule over one R1 and one R0 item."""

    def __init__(self) -> None:
        """Initialize the state machine with R1 and R0 items."""
        super().__init__()
        conn = sqlite3.connect(":memory:", isolation_level=None)
        self.items = WorkItems(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))
        self.r1_id = add(self.items, "r1-wi", risk="R1")
        self.r0_id = add(self.items, "r0-wi", risk="R0")
        self.r1_stage: str | None = None
        self.r0_stage: str | None = None
        self.r1_gates_passed: set[str] = set()
        self.r0_gates_passed: set[str] = set()

    def _current_stage(self, risk: str) -> str | None:
        """Return the current stage for the given risk-class item."""
        if risk == "R1":
            return self.r1_stage
        return self.r0_stage

    def _set_stage(self, risk: str, stage: str | None) -> None:
        """Set the current stage for the given risk-class item."""
        if risk == "R1":
            self.r1_stage = stage
        else:
            self.r0_stage = stage

    def _record_stage(self, wid: str, stage: str | None) -> None:
        """Persist the stage in the database."""
        self.items.conn.execute(
            "UPDATE work_items SET current_stage = ? WHERE id = ?",
            (stage, wid),
        )

    @rule()
    def advance_r1(self) -> None:
        """Try to advance the R1 item one stage."""
        current = self.r1_stage
        try:
            next_stage = self.items.advance(self.r1_id)
            gate = lifecycle.GATE_AFTER.get(current or "")
            if gate:
                self.r1_gates_passed.add(gate)
            self._set_stage("R1", next_stage)
            self._record_stage(self.r1_id, next_stage)
        except GateError:
            pass

    @rule()
    def advance_r0(self) -> None:
        """Try to advance the R0 item one stage."""
        current = self.r0_stage
        try:
            next_stage = self.items.advance(self.r0_id)
            gate = lifecycle.GATE_AFTER.get(current or "")
            if gate:
                self.r0_gates_passed.add(gate)
            self._set_stage("R0", next_stage)
            self._record_stage(self.r0_id, next_stage)
        except GateError:
            pass

    @rule(gate=st.sampled_from(lifecycle.GATES), status=st.sampled_from(["passed", "failed"]))
    def record_gate_r1(self, gate: str, status: str) -> None:
        """Try to record a gate for the R1 item."""
        current = self.r1_stage
        expected = lifecycle.GATE_AFTER.get(current or "")
        if expected and gate == expected:
            try:
                self.items.record_gate(
                    self.r1_id,
                    gate,
                    status,
                    evidence_path=f"docs/work/{self.r1_id}/{gate}.md",
                )
                if status == "passed":
                    self.r1_gates_passed.add(gate)
            except GateError:
                pass

    @rule(gate=st.sampled_from(lifecycle.GATES), status=st.sampled_from(["passed", "failed"]))
    def record_gate_r0(self, gate: str, status: str) -> None:
        """Try to record a gate for the R0 item."""
        current = self.r0_stage
        expected = lifecycle.GATE_AFTER.get(current or "")
        if expected and gate == expected:
            try:
                self.items.record_gate(
                    self.r0_id,
                    gate,
                    status,
                    evidence_path=f"docs/work/{self.r0_id}/{gate}.md",
                )
                if status == "passed":
                    self.r0_gates_passed.add(gate)
            except GateError:
                pass

    @rule()
    def invariant_r1_stage_on_path(self) -> None:
        """R1 stage must always be on the R1 path."""
        stages = lifecycle.path("R1")
        current = self.r1_stage
        if current is not None:
            assert current in stages, f"R1 stage {current} not on path {stages}"

    @rule()
    def invariant_r0_stage_on_path(self) -> None:
        """R0 stage must always be on the R0 path."""
        stages = lifecycle.path("R0")
        current = self.r0_stage
        if current is not None:
            assert current in stages, f"R0 stage {current} not on path {stages}"

    @rule()
    def invariant_r1_implementation_allowed(self) -> None:
        """R1 implementation_allowed is True only if G4 passed and stage >= D4."""
        stages = lifecycle.path("R1")
        current = self.r1_stage
        allowed = self.items.implementation_allowed(self.r1_id)
        if current is None:
            assert not allowed, "implementation_allowed should be False before any stage"
        elif current not in stages:
            assert not allowed, "implementation_allowed should be False for invalid stage"
        else:
            at_or_past_d4 = stages.index(current) >= stages.index("D4")
            g4_passed = "G4" in self.r1_gates_passed
            expected = at_or_past_d4 and g4_passed
            assert allowed == expected, (
                f"implementation_allowed={allowed} but expected={expected} "
                f"(at_or_past_d4={at_or_past_d4}, g4_passed={g4_passed}, stage={current})"
            )

    @rule()
    def invariant_r0_implementation_allowed(self) -> None:
        """R0 implementation_allowed is True only if G1 passed and stage >= D4."""
        stages = lifecycle.path("R0")
        current = self.r0_stage
        allowed = self.items.implementation_allowed(self.r0_id)
        if current is None:
            assert not allowed, "implementation_allowed should be False before any stage"
        elif current not in stages:
            assert not allowed, "implementation_allowed should be False for invalid stage"
        else:
            at_or_past_d4 = stages.index(current) >= stages.index("D4")
            g1_passed = "G1" in self.r0_gates_passed
            expected = at_or_past_d4 and g1_passed
            assert allowed == expected, (
                f"implementation_allowed={allowed} but expected={expected} "
                f"(at_or_past_d4={at_or_past_d4}, g1_passed={g1_passed}, stage={current})"
            )


class TestNoCodeRuleStateMachine:
    """Example tests for the no-code rule state machine."""

    def test_r1_gates_then_implementation(self) -> None:
        """Advance R1 to D4 and check implementation_allowed."""
        machine = NoCodeRuleMachine()
        machine.advance_r1()
        machine.advance_r1()
        machine.advance_r1()
        machine.advance_r1()
        machine.advance_r1()
        machine.invariant_r1_implementation_allowed()
        machine.teardown()

    def test_r0_gates_then_implementation(self) -> None:
        """Advance R0 to D4 and check implementation_allowed."""
        machine = NoCodeRuleMachine()
        machine.advance_r0()
        machine.advance_r0()
        machine.advance_r0()
        machine.invariant_r0_implementation_allowed()
        machine.teardown()

    def test_both_items_concurrent(self) -> None:
        """Both R1 and R0 advance and record gates concurrently."""
        machine = NoCodeRuleMachine()
        machine.advance_r1()
        machine.advance_r0()
        machine.invariant_r1_stage_on_path()
        machine.invariant_r0_stage_on_path()
        machine.invariant_r1_implementation_allowed()
        machine.invariant_r0_implementation_allowed()
        machine.teardown()
