"""Pipeline B's work-item rules: gates on evidence, no code before G4, WIP, rework (spec 17)."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.development import lifecycle
from aiplatform.development.work_items import GateError, WorkItems, evidence_in_folder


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


def test_paths_follow_17_3() -> None:
    """Paths follow 17 3."""
    assert lifecycle.path("R0") == ("D0", "D4", "D5", "D6")
    assert lifecycle.path("R1") == lifecycle.STAGES
    with pytest.raises(lifecycle.RiskClassError):
        lifecycle.path("R3")
    assert lifecycle.implementation_gate("R0") == "G1"
    assert lifecycle.implementation_gate("R1") == "G4"


def test_no_stage_is_left_before_its_gate_passes(items: WorkItems) -> None:
    """No stage is left before its gate passes."""
    wid = add(items, "WI-1")
    assert items.advance(wid) == "D0"
    with pytest.raises(GateError, match="G1 has not passed"):
        items.advance(wid)
    items.record_gate(wid, "G1", "failed", evidence_path=f"docs/work/{wid}/g1.md")
    with pytest.raises(GateError):
        items.advance(wid)
    items.record_gate(wid, "G1", "passed", evidence_path=f"docs/work/{wid}/g1.md")
    assert items.advance(wid) == "D1"


@pytest.mark.parametrize("stage", ["D1", "D2", "D3"])
def test_no_code_before_g4_at_d1_d2_d3(items: WorkItems, stage: str) -> None:
    """No code before g4 at d1 d2 d3."""
    wid = add(items, "WI-2")
    pass_through(items, wid, stage)
    assert not items.implementation_allowed(wid)
    g4 = f"docs/work/{wid}/g4.md"
    if stage == "D3":
        items.record_gate(wid, "G4", "passed", evidence_path=g4)
        assert not items.implementation_allowed(wid)
    else:
        with pytest.raises(GateError, match="not the gate"):
            items.record_gate(wid, "G4", "passed", evidence_path=g4)


def test_implementation_opens_at_d4_after_g4_and_closes_on_pause(items: WorkItems) -> None:
    """Implementation opens at d4 after g4 and closes on pause."""
    wid = add(items, "WI-3")
    pass_through(items, wid, "D4")
    assert items.implementation_allowed(wid)
    items.conn.execute("UPDATE work_items SET paused = 1 WHERE id = ?", (wid,))
    assert not items.implementation_allowed(wid)
    assert not items.implementation_allowed("WI-missing")


def test_r0_implements_after_g1(items: WorkItems) -> None:
    """R0 implements after g1."""
    wid = add(items, "WI-4", risk="R0")
    pass_through(items, wid, "D4")
    assert items.implementation_allowed(wid)


@pytest.mark.parametrize(
    "path",
    ["", "docs/work/WI-5/", "docs/work/WI-6/x.md", "docs/work/WI-5/../../src/a.py", "src/a.py"],
)
def test_evidence_must_be_in_the_items_folder(items: WorkItems, path: str) -> None:
    """Evidence must be in the items folder."""
    wid = add(items, "WI-5")
    items.advance(wid)
    assert not evidence_in_folder(wid, path)
    with pytest.raises(GateError, match="evidence"):
        items.record_gate(wid, "G1", "passed", evidence_path=path)


def test_wip_limit_per_product(items: WorkItems) -> None:
    """Wip limit per product."""
    for n in range(lifecycle.WIP_LIMIT):
        pass_through(items, add(items, f"WI-W{n}"), "D4")
    late = add(items, "WI-late")
    pass_through(items, late, "D3")
    items.record_gate(late, "G4", "passed", evidence_path=f"docs/work/{late}/g4.md")
    with pytest.raises(GateError, match="D4-D7"):
        items.advance(late)
    other = add(items, "WI-other", product="else")
    pass_through(items, other, "D4")


def test_third_failure_blocks(items: WorkItems) -> None:
    """Third failure blocks."""
    wid = add(items, "WI-7")
    items.advance(wid)
    for _ in range(lifecycle.MAX_REWORK):
        items.record_gate(wid, "G1", "failed", evidence_path=f"docs/work/{wid}/g1.md")
    assert items.get(wid).state == "blocked"
    with pytest.raises(GateError):
        items.record_gate(wid, "G1", "passed", evidence_path=f"docs/work/{wid}/g1.md")


def test_return_to_design_needs_every_later_gate_again(items: WorkItems) -> None:
    """Return to design needs every later gate again."""
    wid = add(items, "WI-8")
    pass_through(items, wid, "D4")
    items.return_to(wid, "D2", evidence_path=f"docs/work/{wid}/dcr-1.md")
    assert items.get(wid).current_stage == "D2"
    assert not items.implementation_allowed(wid)
    assert items.gate_status(wid, "G4") == "pending"
    assert items.rework_count(wid, "G3") == 1
    with pytest.raises(GateError):
        items.advance(wid)


def test_class_never_goes_down_and_r0_raised_returns_to_d1(items: WorkItems) -> None:
    """Class never goes down and r0 raised returns to d1."""
    wid = add(items, "WI-9", risk="R0")
    pass_through(items, wid, "D4")
    items.reclassify(wid, "R1")
    item = items.get(wid)
    assert (item.risk_class, item.current_stage) == ("R1", "D1")
    assert not items.implementation_allowed(wid)
    with pytest.raises(lifecycle.RiskClassError):
        items.reclassify(wid, "R0")
    with pytest.raises(lifecycle.RiskClassError):
        items.reclassify(wid, "R2")


def test_r0_raised_at_d0_still_needs_g1(items: WorkItems) -> None:
    """R0 raised at d0 still needs g1."""
    wid = add(items, "WI-10", risk="R0")
    items.advance(wid)
    items.reclassify(wid, "R1")
    assert items.get(wid).current_stage == "D0"
    with pytest.raises(GateError):
        items.advance(wid)


def test_r0_finishes_after_g5b(items: WorkItems) -> None:
    """R0 finishes after g5b."""
    wid = add(items, "WI-11", risk="R0")
    pass_through(items, wid, "D6")
    items.record_gate(wid, "G5b", "passed", evidence_path=f"docs/work/{wid}/review.md")
    assert items.advance(wid) is None
    assert items.get(wid).state == "done"
    assert not items.implementation_allowed(wid)
