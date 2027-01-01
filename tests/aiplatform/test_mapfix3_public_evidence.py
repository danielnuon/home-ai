"""Integration test for real factory evidence across the 600-job display limit."""

import collections
import importlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
tq = importlib.import_module("task_queue")

from control_center.backends.local_queue import parse_export
from control_center.routes.build_progress import live_progress, load_build_progress
from tests.aiplatform.test_map_queue_integration import _public_code_task


def test_export_view_with_real_evidence(tmp_path: Path) -> None:
    """600 capped tasks, low-risk build_tasks, verify milestone, was_private second export."""
    q = tq.Queue(tmp_path / "queue")
    bp = json.loads(
        (
            Path(__file__).resolve().parents[2]
            / "src"
            / "control_center"
            / "data"
            / "build_progress.json"
        ).read_text()
    )
    low_risk_ids: list[str] = next(
        m["tasks"] for m in bp["roadmap"]["milestones"] if m["id"] == "low-risk"
    )
    filler: list[dict[str, Any]] = [_public_code_task(f"filler-{i}") for i in range(610)]
    for t in filler:
        t["state"] = "review"
    done: list[dict[str, Any]] = [_public_code_task(tid) for tid in low_risk_ids]
    for t in done:
        t["state"] = "done"
        t["updated"] = "2020-01-01T00:00:00+00:00"
    all_tasks: list[dict[str, Any]] = filler + done
    by_id: dict[str, dict[str, Any]] = {t["id"]: t for t in all_tasks}
    counts: collections.Counter[str] = collections.Counter(t["state"] for t in all_tasks)
    view: dict[str, Any] = tq.export_view(q, all_tasks, by_id, dict(counts))
    now1: datetime = datetime.now(UTC)
    overview1: Any = parse_export(view, now1)
    assert len(view["tasks"]) == 600
    task_ids: set[str] = {t["id"] for t in view["tasks"]}
    assert "df1w2t-local-verdict" not in task_ids
    assert view["build_tasks"]["df1w2t-local-verdict"] == "done"
    plan = load_build_progress()
    lp1 = live_progress(plan, overview1)
    assert lp1.roadmap is not None
    ms = next(m for m in lp1.roadmap.milestones if m.id == "low-risk")
    assert ms.state == "verify"
    assert ms.activity != ""
    by_id["df1w2t-local-verdict"]["was_private"] = True
    by_id2: dict[str, dict[str, Any]] = {t["id"]: t for t in all_tasks}
    counts2: collections.Counter[str] = collections.Counter(t["state"] for t in all_tasks)
    view2: dict[str, Any] = tq.export_view(q, all_tasks, by_id2, dict(counts2))
    now2: datetime = datetime.now(UTC)
    overview2: Any = parse_export(view2, now2)
    assert "df1w2t-local-verdict" not in view2["build_tasks"]
    assert view2["build_tasks"].get("df1w2t-local-verdict") is None
    lp2 = live_progress(plan, overview2)
    assert lp2.roadmap is not None
    ms2 = next(m for m in lp2.roadmap.milestones if m.id == "low-risk")
    assert ms2.state == "waiting"
    assert ms2.activity == ""
