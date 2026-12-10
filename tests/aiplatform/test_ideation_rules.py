"""Pipeline A's idea rules: checkpoints, IG1, G1 on the rubric, data class, decision log (16)."""

import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.ideation import lifecycle, rubric
from aiplatform.ideation.ideas import IdeaError, Ideas

FULL = dict.fromkeys(rubric.DIMENSIONS, 3)


@pytest.fixture
def ideas() -> Ideas:
    """An ``Ideas`` over an in-memory ``tasks.db`` with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Ideas(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def add(ideas: Ideas, iid: str = "IDEA-1", slug: str = "demo") -> str:
    """Insert a CAPTURED idea and its capture event directly (``create`` is the local agent's)."""
    ideas.conn.execute(
        "INSERT INTO ideas (id, slug, state, data_class, created, updated) "
        "VALUES (?, ?, 'CAPTURED', 'restricted', 'c', 'c')",
        (iid, slug),
    )
    ideas.conn.execute(
        "INSERT INTO idea_events (id, idea_id, action, to_state, at) "
        "VALUES (?, ?, 'capture', 'CAPTURED', 'c')",
        (f"IE-{iid}", iid),
    )
    return iid


def doc(name: str, slug: str = "demo") -> str:
    """An evidence path inside the idea's folder."""
    return f"docs/product/ideas/{slug}/{name}"


def to_synthesized(ideas: Ideas, iid: str) -> None:
    """Confirm each checkpoint and advance until SYNTHESIZED."""
    while ideas.get(iid).state != "SYNTHESIZED":
        if ideas.get(iid).state in lifecycle.CHECKPOINTS:
            ideas.confirm(iid, "owner-msg")
        ideas.advance(iid, evidence_path=doc(f"{ideas.get(iid).state.lower()}.md"))


def to_review(ideas: Ideas, iid: str) -> None:
    """Take the idea through IG1 go and full scores to READY_FOR_REVIEW."""
    to_synthesized(ideas, iid)
    ideas.decide(iid, "go", approval_id="AP-1", reason="sound")
    ideas.record_readiness(iid, FULL)
    ideas.advance(iid, evidence_path=doc("prd.md"))


def test_checkpoints_need_the_owner(ideas: Ideas) -> None:
    """CAPTURED, FRAMED and EXPLORED are left only after the Owner confirms there."""
    iid = add(ideas)
    for state in ("CAPTURED", "FRAMED", "EXPLORED"):
        assert ideas.get(iid).state == state
        with pytest.raises(IdeaError, match="not confirmed"):
            ideas.advance(iid, evidence_path=doc("x.md"))
        ideas.confirm(iid, "owner-msg")
        ideas.advance(iid, evidence_path=doc(f"{state}.md"))
    with pytest.raises(IdeaError, match="no Owner checkpoint"):
        ideas.confirm(iid, "owner-msg")


def test_a_confirmation_does_not_carry_over_a_pivot(ideas: Ideas) -> None:
    """After a pivot the new FRAMED needs a new confirmation, though FRAMED was confirmed."""
    iid = add(ideas)
    to_synthesized(ideas, iid)
    assert ideas.decide(iid, "pivot", approval_id="AP-1", reason="wrong users") == "PIVOTED"
    ideas.advance(iid, evidence_path=doc("frame-v2.md"))
    assert ideas.get(iid).state == "FRAMED"
    with pytest.raises(IdeaError, match="not confirmed"):
        ideas.advance(iid, evidence_path=doc("options.md"))
    assert ideas.get(iid).pivots == 1


def test_evidence_stays_in_the_idea_folder(ideas: Ideas) -> None:
    """Evidence outside docs/product/ideas/<slug>/ or with .. is refused."""
    iid = add(ideas)
    ideas.confirm(iid, "owner-msg")
    for bad in (
        "docs/product/ideas/other/f.md",
        "docs/product/ideas/demo/",
        "docs/product/ideas/demo/../other/f.md",
        "docs/product/ideas/demo//f.md",
        "docs/product/ideas/demo/./f.md",
        "/docs/product/ideas/demo/f.md",
    ):
        with pytest.raises(IdeaError, match="evidence"):
            ideas.advance(iid, evidence_path=bad)
    assert ideas.get(iid).state == "CAPTURED"


def test_only_ig1_leaves_synthesized(ideas: Ideas) -> None:
    """SYNTHESIZED needs IG1 go and readiness scores before the package goes to review."""
    iid = add(ideas)
    to_synthesized(ideas, iid)
    with pytest.raises(IdeaError, match="IG1"):
        ideas.advance(iid, evidence_path=doc("prd.md"))
    with pytest.raises(IdeaError, match="after an IG1 go"):
        ideas.record_readiness(iid, FULL)
    assert ideas.decide(iid, "go", approval_id="AP-1", reason="sound") == "SYNTHESIZED"
    with pytest.raises(IdeaError, match="readiness"):
        ideas.advance(iid, evidence_path=doc("prd.md"))
    with pytest.raises(IdeaError, match="already passed"):
        ideas.decide(iid, "kill", approval_id="AP-2", reason="changed mind")
    ideas.record_readiness(iid, FULL)
    assert ideas.advance(iid, evidence_path=doc("prd.md")) == "READY_FOR_REVIEW"


def test_decisions_need_approval_and_reason(ideas: Ideas) -> None:
    """IG1 without an approval, without a reason, or with an unknown outcome is refused."""
    iid = add(ideas)
    to_synthesized(ideas, iid)
    with pytest.raises(IdeaError, match="approval"):
        ideas.decide(iid, "go", approval_id=" ", reason="x")
    with pytest.raises(IdeaError, match="reason"):
        ideas.decide(iid, "go", approval_id="AP-1", reason="")
    with pytest.raises(IdeaError, match="unknown"):
        ideas.decide(iid, "ship", approval_id="AP-1", reason="x")


def test_experiments_stop_after_three_loops(ideas: Ideas) -> None:
    """The fourth experiment is refused; each loop resets IG1 so the next synthesis decides."""
    iid = add(ideas)
    to_synthesized(ideas, iid)
    for _ in range(lifecycle.MAX_EXPERIMENT_LOOPS):
        assert ideas.decide(iid, "experiment", approval_id="AP", reason="test") == "EXPERIMENTING"
        assert ideas.gate_status(iid, "IG1") == "pending"
        to_synthesized(ideas, iid)
    with pytest.raises(IdeaError, match="experiment loops"):
        ideas.decide(iid, "experiment", approval_id="AP", reason="again")
    assert ideas.decide(iid, "kill", approval_id="AP", reason="no demand") == "KILLED"


def test_g1_needs_a_passing_rubric(ideas: Ideas) -> None:
    """G1 is refused while a high-impact assumption is below E2, until the Owner accepts it."""
    iid = add(ideas)
    ideas.conn.execute(
        "INSERT INTO assumptions (id, idea_id, text, impact, evidence_grade, status) "
        "VALUES ('A-1', ?, 'people pay', 'high', 'E1', 'open')",
        (iid,),
    )
    to_review(ideas, iid)
    with pytest.raises(IdeaError, match="A-1 is high impact at E1"):
        ideas.approve_handoff(iid, approval_id="AP-G1", evidence_path=doc("handoff.yaml"))
    ideas.accept_risk("A-1", approval_id="AP-R")
    ideas.approve_handoff(iid, approval_id="AP-G1", evidence_path=doc("handoff.yaml"))
    assert ideas.get(iid).state == "APPROVED_FOR_DEV"
    assert ideas.gate_status(iid, "G1") == "passed"


def test_g1_refuses_low_scores_and_send_back_reworks(ideas: Ideas) -> None:
    """A dimension below 2 blocks G1; a declined G1 returns to SYNTHESIZED and can re-score."""
    iid = add(ideas)
    to_synthesized(ideas, iid)
    ideas.decide(iid, "go", approval_id="AP-1", reason="sound")
    low = FULL | {"users": 1}
    verdict = ideas.record_readiness(iid, low)
    assert not verdict.passes
    ideas.advance(iid, evidence_path=doc("prd.md"))
    with pytest.raises(IdeaError, match="users scored 1"):
        ideas.approve_handoff(iid, approval_id="AP-G1", evidence_path=doc("handoff.yaml"))
    ideas.send_back(iid, owner_ref="owner-msg", reason="interview users")
    assert ideas.get(iid).state == "SYNTHESIZED"
    assert ideas.record_readiness(iid, FULL).passes


def test_closed_ideas_do_not_move(ideas: Ideas) -> None:
    """KILLED and APPROVED_FOR_DEV ideas refuse every change."""
    iid = add(ideas)
    ideas.kill(iid, owner_ref="owner-msg", reason="legal blocker")
    with pytest.raises(IdeaError, match="KILLED"):
        ideas.confirm(iid, "owner-msg")
    with pytest.raises(IdeaError, match="KILLED"):
        ideas.park(iid, owner_ref="owner-msg", reason="x")
    with pytest.raises(IdeaError, match="KILLED"):
        ideas.set_data_class(iid, "public", cloud=True, owner_ref="owner-msg")


def test_park_and_resume_return_to_the_same_state(ideas: Ideas) -> None:
    """A parked idea does not progress, and resumes where it was parked."""
    iid = add(ideas)
    ideas.confirm(iid, "owner-msg")
    ideas.advance(iid, evidence_path=doc("frame.md"))
    ideas.park(iid, owner_ref="owner-msg", reason="later")
    with pytest.raises(IdeaError, match="parked"):
        ideas.advance(iid, evidence_path=doc("options.md"))
    assert ideas.resume(iid, owner_ref="owner-msg") == "FRAMED"
    assert ideas.get(iid).parked_from is None
    with pytest.raises(IdeaError, match="not parked"):
        ideas.resume(iid, owner_ref="owner-msg")


def test_paused_and_withdrawn_ideas_do_not_progress(ideas: Ideas) -> None:
    """Paused ideas refuse steps; withdrawn ones refuse everything here."""
    iid = add(ideas)
    ideas.conn.execute("UPDATE ideas SET paused = 1 WHERE id = ?", (iid,))
    with pytest.raises(IdeaError, match="paused"):
        ideas.confirm(iid, "owner-msg")
    ideas.conn.execute("UPDATE ideas SET paused = 0, withdrawn = 1 WHERE id = ?", (iid,))
    with pytest.raises(IdeaError, match="withdrawn"):
        ideas.kill(iid, owner_ref="owner-msg", reason="x")


def test_restricted_ideas_never_use_cloud(ideas: Ideas) -> None:
    """Cloud on a restricted idea is refused by the module and by the database trigger."""
    iid = add(ideas)
    with pytest.raises(IdeaError, match="local models only"):
        ideas.set_data_class(iid, "restricted", cloud=True, owner_ref="owner-msg")
    with pytest.raises(sqlite3.IntegrityError, match="local models only"):
        ideas.conn.execute("UPDATE ideas SET cloud = 1 WHERE id = ?", (iid,))
    with pytest.raises(sqlite3.IntegrityError, match="local models only"):
        ideas.conn.execute(
            "INSERT INTO ideas (id, slug, state, data_class, cloud, created, updated) "
            "VALUES ('IDEA-2', 'two', 'CAPTURED', 'restricted', 1, 'c', 'c')"
        )


def test_confirmed_data_class_only_goes_up(ideas: Ideas) -> None:
    """Before the CAPTURED confirmation any class is set; after it, lowering is refused."""
    iid = add(ideas)
    ideas.set_data_class(iid, "public", cloud=True, owner_ref="owner-msg")
    ideas.set_data_class(iid, "internal", cloud=False, owner_ref="owner-msg")
    ideas.confirm(iid, "owner-msg")
    with pytest.raises(IdeaError, match="cannot be lowered"):
        ideas.set_data_class(iid, "public", cloud=False, owner_ref="owner-msg")
    ideas.set_data_class(iid, "restricted", cloud=False, owner_ref="owner-msg")
    assert ideas.get(iid).data_class == "restricted"
    assert not ideas.get(iid).cloud


def test_every_decision_is_logged_with_its_reason(ideas: Ideas) -> None:
    """IG1, park, resume and kill each leave an idea_events row with the Owner's reference."""
    iid = add(ideas)
    to_synthesized(ideas, iid)
    ideas.decide(iid, "park", approval_id="AP-9", reason="budget")
    ideas.resume(iid, owner_ref="owner-2")
    ideas.kill(iid, owner_ref="owner-3", reason="fatal flaw")
    rows = ideas.conn.execute(
        "SELECT action, from_state, to_state, owner_ref, reason FROM idea_events "
        "WHERE idea_id = ? ORDER BY rowid DESC LIMIT 3",
        (iid,),
    ).fetchall()
    assert [tuple(row) for row in rows] == [
        ("kill", "SYNTHESIZED", "KILLED", "owner-3", "fatal flaw"),
        ("resume", "PARKED", "SYNTHESIZED", "owner-2", ""),
        ("ig1:park", "SYNTHESIZED", "PARKED", "AP-9", "budget"),
    ]


def test_rubric_rules() -> None:
    """The rubric's pass rules and reason order follow 16.6."""
    assert rubric.readiness(FULL, []).passes
    edge = dict.fromkeys(rubric.DIMENSIONS, 2) | {
        "users": 3,
        "scope": 3,
        "risks": 3,
        "operations": 3,
    }
    assert rubric.readiness(edge, []).total == 24
    assert rubric.readiness(edge, []).passes
    low = dict.fromkeys(rubric.DIMENSIONS, 2)
    weak = rubric.Assumption("A-1", "high", "E1", accepted_by_owner=False)
    verdict = rubric.readiness(low | {"scope": 1}, [weak])
    assert verdict.reasons == (
        "scope scored 1, below 2",
        "total 19 is below 24",
        "A-1 is high impact at E1",
    )
    with pytest.raises(rubric.RubricError):
        rubric.check_scores(FULL | {"users": True})
    with pytest.raises(rubric.RubricError):
        rubric.check_scores({k: v for k, v in FULL.items() if k != "users"})


def test_owner_actions_in_place_keep_the_confirmation(ideas: Ideas) -> None:
    """A data class change after confirming does not undo the confirmation; a re-entry does."""
    iid = add(ideas)
    ideas.confirm(iid, "owner-msg")
    ideas.set_data_class(iid, "restricted", cloud=False, owner_ref="owner-msg")
    assert ideas.confirmed(iid)
    ideas.advance(iid, evidence_path=doc("frame.md"))
    ideas.confirm(iid, "owner-msg")
    ideas.park(iid, owner_ref="owner-msg", reason="later")
    ideas.resume(iid, owner_ref="owner-msg")
    assert not ideas.confirmed(iid)
