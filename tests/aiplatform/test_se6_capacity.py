"""Tests for plan_seeds capacity: two slots, one done, one more, then none."""

import datetime
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq
from local_review import MAX_OPEN, REVIEWERS

# 15 synthetic seeds for deterministic selection
SEEDS: list[tq.seeded_review.Seed] = [
    tq.seeded_review.Seed(
        id=f"seed-{i:02d}",
        path=f"src/file_{i}.py",
        hide=(f"tests/test_{i}.py",),
        diff=f"diff {i}",
    )
    for i in range(15)
]


def _queue(tmp_path: Path) -> tq.Queue:
    """A temporary queue under *tmp_path*/q with no tasks."""
    return tq.Queue(tmp_path / "q")


def _make_change(
    base: str = "a" * 40,
    head: str = "b" * 40,
    lines: tuple[int, ...] = (1, 2, 3),
) -> tq.seeded_review.Change:
    """A minimal change for testing."""
    return tq.seeded_review.Change(base=base, head=head, lines=lines)


def _patch_build(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give every seed a minimal change, and plan for one fixed day."""
    real_due = tq.seeded_review.due

    def fake_build(s: tq.seeded_review.Seed, ref: str, git: Any) -> tq.seeded_review.Change:
        return _make_change()

    def fixed_due(seeds: Any, day: Any, known: Any, room: int) -> list[tuple[str, str]]:
        return real_due(seeds, datetime.date(2027, 1, 5), known, room)

    monkeypatch.setattr(tq.seeded_review, "build", fake_build)
    monkeypatch.setattr(tq.seeded_review, "due", fixed_due)


class TestPlanSeedsCapacity:
    """Capacity tests: MAX_OPEN=2, three seeds total, then none."""

    def test_two_then_one_then_none(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """First plan fills 2 slots, second fills none, after one done fills 1, then none."""
        q = _queue(tmp_path)
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        _patch_build(monkeypatch)

        # Use a fixed date so seed_schedule.select_seeds is deterministic.

        # --- Call 1: empty queue, room = MAX_OPEN = 2. ---
        tq.plan_seeds(q, [REVIEWERS[0][0]])
        tasks = q.tasks()
        assert len(tasks) == MAX_OPEN
        assert all(t["state"] == "pending" for t in tasks)
        assert all(t["job"] == "review" for t in tasks)
        seed_ids_call1 = [t.get("seed") for t in tasks]
        assert len(set(seed_ids_call1)) == 2

        # --- Call 2: still 2 pending, room = 0, nothing added. ---
        tq.plan_seeds(q, [REVIEWERS[0][0]])
        tasks = q.tasks()
        assert len(tasks) == 2

        # --- Simulate finishing one review. ---
        review1 = tasks[0].copy()
        review1["state"] = "done"
        q.save(review1, "done", "simulated")

        # --- Call 3: room = MAX_OPEN - 1 = 1, fills exactly 1 more slot. ---
        tq.plan_seeds(q, [REVIEWERS[0][0]])
        tasks = q.tasks()
        assert len(tasks) == 3
        seed_ids_all = [t.get("seed") for t in tasks]
        assert len(set(seed_ids_all)) == 3

        # --- Mark all three done and replan with no fourth. ---
        for t in tasks:
            t["state"] = "done"
            q.save(t, "done", "simulated")

        tq.plan_seeds(q, [REVIEWERS[0][0]])
        tasks = q.tasks()
        assert len(tasks) == 3, "no fourth seed after all three done"

        # --- Assert all pending rows are eligible. ---
        # All three reviews are now done, so there are zero pending rows.
        pending_tasks = [t for t in tasks if t["state"] == "pending"]
        assert len(pending_tasks) == 0
        eligible = q.eligible()
        assert len(eligible) == 0

    def test_pending_rows_eligible(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """All pending review rows are eligible to start."""
        q = _queue(tmp_path)
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        _patch_build(monkeypatch)

        # Plan to fill two slots.
        tq.plan_seeds(q, [REVIEWERS[0][0]])
        tasks = q.tasks()
        assert len(tasks) == MAX_OPEN

        # All pending tasks should be eligible.
        eligible = q.eligible()
        eligible_ids = {t["id"] for t in eligible}
        for t in tasks:
            assert t["id"] in eligible_ids, f"{t['id']} should be eligible"

        # Mark all pending reviews as done.
        for t in tasks:
            t["state"] = "done"
            q.save(t, "done", "simulated")

        # Plan again: room = MAX_OPEN = 2, due filters out 2 known review_ids
        # from the 3 selected seeds, leaving 1 new seed.
        tq.plan_seeds(q, [REVIEWERS[0][0]])
        tasks = q.tasks()
        pending_tasks = [t for t in tasks if t["state"] == "pending"]
        assert len(pending_tasks) == 1

        # The single pending task should be eligible.
        eligible = q.eligible()
        eligible_ids = {t["id"] for t in eligible}
        for pt in pending_tasks:
            assert pt["id"] in eligible_ids, f"{pt['id']} should be eligible"
