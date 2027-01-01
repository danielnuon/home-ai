"""Check complete, partial and missing evidence on the real factory map."""

from control_center.routes.build_progress import live_progress, load_build_progress
from tests.control_center.test_live_build_map import _make_queue

IDs = [
    "df1p2t-receipt-only-f1",
    "df1r2t-checkout-guards-f1-f1",
    "df1s3t-approval-evidence-f1",
    "df1w2t-local-verdict",
    "df1y-recovery-baseline-f1",
]


def test_mapfix1_trial_evidence() -> None:
    """Verify evidence states on the low-risk milestone from the real plan."""
    plan = load_build_progress()
    assert plan.roadmap is not None
    by_id = {m.id: m for m in plan.roadmap.milestones}

    assert "df1e-recovery-evidence" in by_id["low-risk"].tasks
    assert "df1o2t-probe-limits" in by_id["low-risk"].tasks
    assert "df1m2t-partial-review" not in by_id["low-risk"].tasks
    for eid in IDs:
        assert eid in by_id["low-risk"].tasks

    states = {t: "done" for t in by_id["low-risk"].tasks}
    queue = _make_queue(build_tasks=states, build_counts={"done": len(states)})
    result = live_progress(plan, queue)
    assert result.roadmap is not None
    result_by_id = {m.id: m for m in result.roadmap.milestones}
    assert result_by_id["low-risk"].state == "verify"
    assert result_by_id["low-risk"].activity != ""
    assert result_by_id["low-risk"].activity is not None

    states["df1w2t-local-verdict"] = "running"
    queue2 = _make_queue(build_tasks=states, build_counts={"done": len(states) - 1, "running": 1})
    result2 = live_progress(plan, queue2)
    assert result2.roadmap is not None
    result2_by_id = {m.id: m for m in result2.roadmap.milestones}
    assert result2_by_id["low-risk"].state == "building"

    del states["df1w2t-local-verdict"]
    queue3 = _make_queue(build_tasks=states, build_counts={"done": len(states)})
    result3 = live_progress(plan, queue3)
    assert result3.roadmap is not None
    result3_by_id = {m.id: m for m in result3.roadmap.milestones}
    assert result3_by_id["low-risk"].state == "waiting"
    assert result3_by_id["low-risk"].activity == ""

    assert by_id["low-risk"].state == "waiting"
    assert result3_by_id["review"].state == "done"
