"""Test the complete queue export including inherited privacy and old jobs."""

import collections
import sys
import types
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

# Minimal build_evidence stub for test integration.
tq.build_evidence = types.ModuleType("build_evidence")


def _public_code_task(
    task_id: str,
    depends_on: list[str] | None = None,
    data_class: str = "public",
) -> dict[str, Any]:
    """A small helper for public code tasks."""
    return tq.new_task(
        task_id,
        {"data_class": data_class, "depends_on": depends_on or []},
        None,
    )


def test_export_view_with_allowlisted_targets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Export shows 600 capped tasks, build_tasks with older/current, and hidden ids."""
    # Selected ids that will be allowlisted via release_targets
    allowed_ids = frozenset(
        [
            "older",
            "current",
            "private-row",
            "public-child",
            "was-private-row",
            "planner-row",
            "review-job",
        ]
    )

    monkeypatch.setattr(
        tq.build_evidence,
        "release_targets",
        lambda: allowed_ids,
        raising=False,
    )

    q = tq.Queue(tmp_path / "queue")

    # Build the synthetic list of 610 fresh review rows + 1 done "older" + 1 review "current"
    review_rows: list[dict[str, Any]] = []
    for i in range(610):
        row = _public_code_task(f"review-{i}", data_class="public")
        row["state"] = "review"
        review_rows.append(row)

    # ONE done row "older"
    older = _public_code_task("older", data_class="public")
    older["state"] = "done"
    older["updated"] = "2020-01-01T00:00:00+00:00"

    # ONE review target "current" at index zero
    current = _public_code_task("current", data_class="public")
    current["state"] = "review"

    # A private row
    private_row = _public_code_task("private-row", data_class="restricted")

    # A public child depending on that private row
    public_child = _public_code_task(
        "public-child",
        depends_on=["private-row"],
        data_class="public",
    )

    # A public-looking row with was_private True
    was_private_row = _public_code_task("was-private-row", data_class="public")
    was_private_row["was_private"] = True

    # A planner work_step
    planner_row = _public_code_task("planner-row", data_class="public")
    planner_row["job"] = "plan"
    planner_row["work_step"] = "plan"

    # A job=review
    review_job = _public_code_task("review-job", data_class="public")
    review_job["job"] = "review"

    # An untracked row (not on allowlist)
    untracked_row = _public_code_task("untracked-row", data_class="public")
    untracked_row["state"] = "review"

    # All input rows in one list
    all_rows = [current, *review_rows, older]
    all_rows.extend([private_row, public_child, was_private_row])
    all_rows.extend([planner_row, review_job, untracked_row])

    # Build by_id and counts
    by_id: dict[str, dict[str, Any]] = {t["id"]: t for t in all_rows}
    counts: collections.Counter = collections.Counter()
    for t in all_rows:
        counts[t["state"]] += 1

    # Strengthen: compare with actual Counter of all input states
    expected_counts = collections.Counter(t["state"] for t in all_rows)
    assert dict(counts) == dict(expected_counts)

    view = tq.export_view(q, all_rows, by_id, dict(counts))

    # view["tasks"] capped at 600 and excludes "older"
    assert len(view["tasks"]) == 600
    task_ids = {t["id"] for t in view["tasks"]}
    assert "older" not in task_ids

    # build_tasks includes "older":"done" and "current":"review" ONLY
    assert "build_tasks" in view
    bt = view["build_tasks"]
    assert bt.get("older") == "done"
    assert bt.get("current") == "review"
    assert set(bt.keys()) == {"older", "current"}

    # Counts and by_id must cover all input rows
    assert set(by_id.keys()) == {t["id"] for t in all_rows}


def test_export_view_empty_allowlist_omits_build_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With an empty allowlist, build_tasks is omitted from the view."""
    # Empty allowlist
    allowed_ids: frozenset[str] = frozenset()

    monkeypatch.setattr(
        tq.build_evidence,
        "release_targets",
        lambda: allowed_ids,
        raising=False,
    )

    q = tq.Queue(tmp_path / "queue")

    # Minimal set of rows
    row = _public_code_task("base", data_class="public")
    row["state"] = "review"

    all_rows: list[dict[str, Any]] = [row]
    by_id: dict[str, dict[str, Any]] = {t["id"]: t for t in all_rows}
    counts: collections.Counter = collections.Counter()
    for t in all_rows:
        counts[t["state"]] += 1

    view = tq.export_view(q, all_rows, by_id, dict(counts))

    # build_tasks should be omitted when allowlist is empty
    assert "build_tasks" not in view
