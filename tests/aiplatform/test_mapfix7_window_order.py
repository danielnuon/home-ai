"""Test a saturated queue window: 620 review, 1 pending, 1 blocked, 1 done."""

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq  # type: ignore[import-not-found]


def _public_code_task(
    task_id: str,
    depends_on: list[str] | None = None,
    data_class: str = "public",
) -> dict[str, Any]:
    """A small helper for public code tasks."""
    return tq.new_task(  # type: ignore[no-any-return]
        task_id,
        {"data_class": data_class, "depends_on": depends_on or []},
        None,
    )


def test_saturated_queue_window(tmp_path: Path) -> None:
    """620 review + 1 pending + 1 blocked + 1 done, window 600, reparse checks."""
    q = tq.Queue(tmp_path / "queue")
    review_rows: list[dict[str, Any]] = []
    for i in range(620):
        row = _public_code_task(f"review-{i}", data_class="public")
        row["state"] = "review"
        review_rows.append(row)
    pending_row = _public_code_task("pending-1", data_class="public")
    pending_row["state"] = "pending"
    blocked_row = _public_code_task("blocked-1", data_class="public")
    blocked_row["state"] = "blocked"
    done_row = _public_code_task("df1w2t-local-verdict", data_class="public")
    done_row["state"] = "done"
    done_row["updated"] = "2020-01-01T00:00:00+00:00"
    all_rows: list[dict[str, Any]] = [*review_rows, pending_row, blocked_row, done_row]
    by_id: dict[str, dict[str, Any]] = {t["id"]: t for t in all_rows}
    counts: dict[str, int] = {}
    for t in all_rows:
        counts[t["state"]] = counts.get(t["state"], 0) + 1
    view = tq.export_view(q, all_rows, by_id, counts)
    assert len(view["tasks"]) == 600
    assert "df1w2t-local-verdict" not in {t["id"] for t in view["tasks"]}
    shown_counts: dict[str, int] = {}
    for t in view["tasks"]:
        shown_counts[t["state"]] = shown_counts.get(t["state"], 0) + 1
    assert shown_counts["review"] == 598 and shown_counts["pending"] == 1
    assert shown_counts["blocked"] == 1
    from control_center.backends.local_queue import parse_export

    overview = parse_export(view, datetime.now(UTC))
    bc = overview.build_counts
    assert bc is not None
    assert bc == {"review": 620, "pending": 1, "blocked": 1, "done": 1, "running": 0}
    bt = overview.build_tasks
    assert bt is not None
    assert bt.get("df1w2t-local-verdict") == "done"
    for task in view["tasks"]:
        if task["state"] == "pending":
            task["state"] = "review"
            break
    overview2 = parse_export(view, datetime.now(UTC))
    assert overview2.build_counts is None
    assert overview2.build_tasks is None
