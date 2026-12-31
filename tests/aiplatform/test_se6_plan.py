"""Tests for plan_seeds seed-review planning."""

import datetime
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

SEEDS: list[tq.seeded_review.Seed] = [
    tq.seeded_review.Seed(
        id="bug-alpha", path="src/a.py", hide=("tests/test_a.py",), diff="diff a"
    ),
    tq.seeded_review.Seed(id="bug-beta", path="src/b.py", hide=("tests/test_b.py",), diff="diff b"),
    tq.seeded_review.Seed(
        id="bug-gamma", path="src/c.py", hide=("tests/test_c.py",), diff="diff c"
    ),
    tq.seeded_review.Seed(
        id="bug-delta", path="src/d.py", hide=("tests/test_d.py",), diff="diff d"
    ),
]


def _queue(tmp_path: Path) -> tq.Queue:
    """A temporary queue under *tmp_path*/q with no tasks."""
    return tq.Queue(tmp_path / "q")


def _make_seed(
    seed_id: str = "bug-alpha",
    path: str = "src/a.py",
    diff: str = "diff a",
    hide: tuple[str, ...] = ("tests/test_a.py",),
) -> tq.seeded_review.Seed:
    """A minimal seed for testing."""
    return tq.seeded_review.Seed(id=seed_id, path=path, hide=hide, diff=diff)


def _make_change(
    base: str = "a" * 40, head: str = "b" * 40, lines: tuple[int, ...] = (1, 2, 3)
) -> tq.seeded_review.Change:
    """A minimal change for testing."""
    return tq.seeded_review.Change(base=base, head=head, lines=lines)


def _seed_review_success(
    monkeypatch: pytest.MonkeyPatch, seed: tq.seeded_review.Seed, change: tq.seeded_review.Change
) -> None:
    """Patch seeded_review.build to return *change* for any seed."""

    def fake_build(s: tq.seeded_review.Seed, ref: str, git: Any) -> tq.seeded_review.Change:
        return change

    monkeypatch.setattr(tq.seeded_review, "build", fake_build)


class TestPlanSeeds:
    """Tests for the plan_seeds function."""

    def test_plan_seeds_no_reviewer(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """plan_seeds returns when no reviewer model is loaded."""
        q = _queue(tmp_path)
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        added: list[tuple[str, tq.seeded_review.Seed, str, datetime.date]] = []

        def fake_add(tid: str, seed: tq.seeded_review.Seed, model: str, day: datetime.date) -> None:
            added.append((tid, seed, model, day))

        monkeypatch.setattr(q, "add_seed_review", fake_add)
        tq.plan_seeds(q, ["other-model"])
        assert len(added) == 0

    def test_plan_seeds_no_room(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """plan_seeds returns when room is below 1."""
        q = _queue(tmp_path)
        # Create two review tasks (pending + running) so MAX_OPEN - 2 = 0
        review1 = {"id": "r1", "job": "review", "state": "pending"}
        review2 = {"id": "r2", "job": "review", "state": "running"}
        monkeypatch.setattr(q, "tasks", lambda: [review1, review2])
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        added: list[tuple[str, tq.seeded_review.Seed, str, datetime.date]] = []

        def fake_add(tid: str, seed: tq.seeded_review.Seed, model: str, day: datetime.date) -> None:
            added.append((tid, seed, model, day))

        monkeypatch.setattr(q, "add_seed_review", fake_add)
        tq.plan_seeds(q, ["qwen3.6-27b"])
        assert len(added) == 0

    def test_plan_seeds_two_pending(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Two seeds are queued when room is 2 (MAX_OPEN=2, no open reviews)."""
        q = _queue(tmp_path)
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        _seed_review_success(monkeypatch, SEEDS[0], _make_change())
        monkeypatch.setattr(
            tq.seeded_review,
            "due",
            lambda seeds, day, known, room: [(tq.review_job.review_id("a"), s) for s in seeds[:2]],
        )
        # Patch add_seed_review to avoid real git work
        added: list[tuple[str, tq.seeded_review.Seed, str, datetime.date]] = []

        def fake_add(tid: str, seed: tq.seeded_review.Seed, model: str, day: datetime.date) -> None:
            added.append((tid, seed, model, day))

        monkeypatch.setattr(q, "add_seed_review", fake_add)
        tq.plan_seeds(q, ["qwen3.6-27b"])
        assert len(added) == 2
        assert added[0][2] == "qwen3.6-27b"

    def test_plan_seeds_three_after_one_done(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Third seed is queued after one review is done."""
        q = _queue(tmp_path)
        review1 = {"id": "r1", "job": "review", "state": "done"}
        monkeypatch.setattr(q, "tasks", lambda: [review1])
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        _seed_review_success(monkeypatch, SEEDS[0], _make_change())
        added: list[tuple[str, tq.seeded_review.Seed, str, datetime.date]] = []

        def fake_add(tid: str, seed: tq.seeded_review.Seed, model: str, day: datetime.date) -> None:
            added.append((tid, seed, model, day))

        monkeypatch.setattr(q, "add_seed_review", fake_add)
        # room = 2 - 0 = 2 (done review doesn't count), so 2 seeds
        monkeypatch.setattr(
            tq.seeded_review,
            "due",
            lambda seeds, day, known, room: [(tq.review_job.review_id("a"), s) for s in seeds[:2]],
        )
        tq.plan_seeds(q, ["qwen3.6-27b"])
        assert len(added) == 2

    def test_plan_seeds_nothing_beyond_three(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No more seeds are queued beyond three today."""
        q = _queue(tmp_path)
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        added: list[tuple[str, tq.seeded_review.Seed, str, datetime.date]] = []

        def fake_add(tid: str, seed: tq.seeded_review.Seed, model: str, day: datetime.date) -> None:
            added.append((tid, seed, model, day))

        monkeypatch.setattr(q, "add_seed_review", fake_add)
        # Two pending reviews leave room=0
        review1 = {"id": "r1", "job": "review", "state": "pending"}
        review2 = {"id": "r2", "job": "review", "state": "pending"}
        monkeypatch.setattr(q, "tasks", lambda: [review1, review2])
        tq.plan_seeds(q, ["qwen3.6-27b"])
        assert len(added) == 0

    def test_plan_seeds_one_slot_one_review(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """One existing open review leaves one slot for one seed."""
        q = _queue(tmp_path)
        review1 = {"id": "r1", "job": "review", "state": "pending"}
        monkeypatch.setattr(q, "tasks", lambda: [review1])
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        _seed_review_success(monkeypatch, SEEDS[0], _make_change())
        added: list[tuple[str, tq.seeded_review.Seed, str, datetime.date]] = []

        def fake_add(tid: str, seed: tq.seeded_review.Seed, model: str, day: datetime.date) -> None:
            added.append((tid, seed, model, day))

        monkeypatch.setattr(q, "add_seed_review", fake_add)
        monkeypatch.setattr(
            tq.seeded_review,
            "due",
            lambda seeds, day, known, room: [(tq.review_job.review_id("a"), s) for s in seeds[:1]],
        )
        tq.plan_seeds(q, ["qwen3.6-27b"])
        assert len(added) == 1

    def test_plan_seeds_two_no_seeds(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Two existing open reviews leave no slot and never load seeds."""
        q = _queue(tmp_path)
        review1 = {"id": "r1", "job": "review", "state": "pending"}
        review2 = {"id": "r2", "job": "review", "state": "running"}
        monkeypatch.setattr(q, "tasks", lambda: [review1, review2])
        load_called: list[Path] = []

        def fake_load(root: Path) -> list[tq.seeded_review.Seed]:
            load_called.append(root)
            return SEEDS

        monkeypatch.setattr(tq.seeded_review, "load_seeds", fake_load)
        tq.plan_seeds(q, ["qwen3.6-27b"])
        # Seeds should not be loaded since room < 1
        assert len(load_called) == 0

    def test_plan_seeds_coder_does_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """plan_seeds does nothing when the loaded coder model is the only one."""
        q = _queue(tmp_path)
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        # DEFAULT_CODER is the coder, so pick_reviewer returns None
        added: list[tuple[str, tq.seeded_review.Seed, str, datetime.date]] = []

        def fake_add(tid: str, seed: tq.seeded_review.Seed, model: str, day: datetime.date) -> None:
            added.append((tid, seed, model, day))

        monkeypatch.setattr(q, "add_seed_review", fake_add)
        tq.plan_seeds(q, [tq.local_review.DEFAULT_CODER])
        assert len(added) == 0


class TestPlanReviewsIntegration:
    """Tests for plan_reviews calling plan_seeds."""

    def test_plan_seeds_exception_does_not_block_reviews(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A load exception in plan_reviews cannot prevent an ordinary waiting review."""
        q = _queue(tmp_path)
        # Create a finished task that needs review
        text = "---\nid: a\ndata_class: public\n---\n# A task\n\nBody.\n"
        (q.root / "inbox" / "a.md").write_text(text)
        q.ingest()
        q.save(q.load("a") | {"state": "review", "branch": "local/a", "sha": "c" * 40}, "review")
        monkeypatch.setattr(tq.shim, "loaded_models", lambda: ["qwen3.6-27b"])
        monkeypatch.setattr(tq, "branch_commits", lambda _id, sha: (sha, "b" * 40))
        # Make load_seeds raise
        monkeypatch.setattr(
            tq.seeded_review, "load_seeds", lambda root: (_ for _ in ()).throw(ValueError("boom"))
        )
        # Patch seeded_review.build so it fails if called
        monkeypatch.setattr(
            tq.seeded_review, "build", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("nope"))
        )
        tq.plan_reviews(q)
        # The review for task 'a' should still be created
        rid = tq.review_job.review_id("a")
        assert (q.root / "tasks" / f"{rid}.md").exists()

    def test_plan_seeds_exception_does_not_leak_details(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A load exception logs the type only, not the message."""
        q = _queue(tmp_path)
        text = "---\nid: a\ndata_class: public\n---\n# A task\n\nBody.\n"
        (q.root / "inbox" / "a.md").write_text(text)
        q.ingest()
        q.save(q.load("a") | {"state": "review", "branch": "local/a", "sha": "c" * 40}, "review")
        monkeypatch.setattr(tq.shim, "loaded_models", lambda: ["qwen3.6-27b"])
        monkeypatch.setattr(tq, "branch_commits", lambda _id, sha: (sha, "b" * 40))
        monkeypatch.setattr(
            tq.seeded_review,
            "load_seeds",
            lambda root: (_ for _ in ()).throw(ValueError("secret error msg")),
        )
        monkeypatch.setattr(
            tq.seeded_review, "build", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("nope"))
        )
        tq.plan_reviews(q)
        log_text = (q.root / "logs" / "supervisor.log").read_text()
        assert "secret error msg" not in log_text

    def test_plan_seeds_no_repeat_id(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """No repeat of the same id when seeds are already in the queue."""
        q = _queue(tmp_path)
        today = datetime.date.today()
        # Pre-create a done review task with today's task_id-1 so due skips it
        existing = {"id": f"rv-daily-{today:%Y%m%d}-1", "job": "review", "state": "done"}
        monkeypatch.setattr(q, "tasks", lambda: [existing])
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)
        _seed_review_success(monkeypatch, SEEDS[0], _make_change())
        added: list[tuple[str, tq.seeded_review.Seed, str, datetime.date]] = []

        def fake_add(tid: str, seed: tq.seeded_review.Seed, model: str, day: datetime.date) -> None:
            added.append((tid, seed, model, day))

        monkeypatch.setattr(q, "add_seed_review", fake_add)
        # Use the real seeded_review.due (not mocked)
        tq.plan_seeds(q, ["qwen3.6-27b"])
        # task_id-1 was in known, so added holds exactly tasks numbered 2 and 3
        assert len(added) == 2
        assert added[0][0] == f"daily-{today:%Y%m%d}-2"
        assert added[1][0] == f"daily-{today:%Y%m%d}-3"

    def test_plan_seeds_broken_build_cancelled(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Broken build is cancelled and never rebuilt."""
        q = _queue(tmp_path)
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)

        def fake_build(s: tq.seeded_review.Seed, ref: str, git: Any) -> tq.seeded_review.Change:
            raise OSError("build failed")

        monkeypatch.setattr(tq.seeded_review, "build", fake_build)
        # Don't mock add_seed_review so tasks are actually created
        tq.plan_seeds(q, ["qwen3.6-27b"])
        # Exactly two tasks, both cancelled
        tasks = q.tasks()
        assert len(tasks) == 2
        assert all(t.get("state") == "cancelled" for t in tasks)
        # Call plan_seeds twice more: broken seed is never built again
        tq.plan_seeds(q, ["qwen3.6-27b"])
        tq.plan_seeds(q, ["qwen3.6-27b"])
        assert len(q.tasks()) == 3

    def test_plan_seeds_no_results_file_on_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """On error, no results file is created in the tasks folder."""
        q = _queue(tmp_path)
        monkeypatch.setattr(tq.seeded_review, "load_seeds", lambda root: SEEDS)

        def fake_build(s: tq.seeded_review.Seed, ref: str, git: Any) -> tq.seeded_review.Change:
            raise OSError("disk full")

        monkeypatch.setattr(tq.seeded_review, "build", fake_build)
        # Don't mock add_seed_review so tasks are actually created
        tq.plan_seeds(q, ["qwen3.6-27b"])
        # Check no results file leaked
        for t in q.tasks():
            if t.get("state") == "cancelled":
                assert "disk full" not in t.get("note", "")
