"""Tests for Queue.add_seed_review and error handling."""

import datetime
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import seeded_review
import task_queue as tq


def _make_seed(
    seed_id: str = "bug-1",
    path: str = "src/bug.py",
    diff: str = "diff --git a/src/bug.py b/src/bug.py\n",
    hide: tuple[str, ...] = ("tests/test_bug.py",),
) -> seeded_review.Seed:
    """A minimal seed for testing."""
    return seeded_review.Seed(id=seed_id, path=path, hide=hide, diff=diff)


def _make_change(
    base: str = "a" * 40,
    head: str = "b" * 40,
    lines: tuple[int, ...] = (1, 2, 3),
) -> seeded_review.Change:
    """A minimal change for testing."""
    return seeded_review.Change(base=base, head=head, lines=lines)


def _queue(tmp_path: Path) -> tq.Queue:
    """A queue under tmp_path / q with a finished task ``a``."""
    q = tq.Queue(tmp_path / "q")
    text = "---\nid: a\ndata_class: public\n---\n# A task\n\nBody.\n"
    (q.root / "inbox" / "a.md").write_text(text)
    q.ingest()
    q.save(q.load("a") | {"state": "review", "branch": "local/a", "sha": "c" * 40}, "review")
    return q


# ── Success path ────────────────────────────────────────────────────────────


def test_add_seed_review_success(tmp_path: Path) -> None:
    """A successful seeded review is queued with all metadata."""
    q = _queue(tmp_path)
    seed = _make_seed()
    change = _make_change()
    day = datetime.date(2026, 1, 15)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        assert s.id == seed.id
        assert ref == "origin/main"
        return change

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review("a", seed, "qwen3.6-27b", day)

    rid = tq.review_job.review_id("a")
    # The review .md file was written
    assert (q.root / "tasks" / f"{rid}.md").exists()
    spec_text = (q.root / "tasks" / f"{rid}.md").read_text()
    # The spec has front matter and the right body
    assert "---" in spec_text
    assert "Write src/bug.py" in spec_text

    # The task record has all metadata
    record = q.load(rid)
    assert record["title"] == "Review a"
    assert record["depends_on"] == []
    assert record["reviews"] == "a"
    assert record["review_sha"] == change.head
    assert record["review_base"] == change.base
    assert record["review_model"] == "qwen3.6-27b"
    assert record["seed"] == seed.id
    assert record["seed_day"] == "2026-01-15"
    assert record["seed_path"] == seed.path
    assert record["seed_lines"] == [1, 2, 3]
    # State is pending
    assert record["state"] == "pending"


def test_add_seed_review_no_seed_name_in_title(tmp_path: Path) -> None:
    """The review title contains no seed name or the word seed."""
    q = _queue(tmp_path)
    seed = _make_seed(seed_id="my-bug-id", path="src/bug.py")
    change = _make_change()
    day = datetime.date(2026, 1, 15)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        return change

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review("a", seed, "qwen3.6-27b", day)

    rid = tq.review_job.review_id("a")
    record = q.load(rid)
    assert "my-bug-id" not in record["title"]
    assert "seed" not in record["title"].lower()


def test_add_seed_review_public_class(tmp_path: Path) -> None:
    """The queued review has class test (from new_task default)."""
    q = _queue(tmp_path)
    seed = _make_seed()
    change = _make_change()
    day = datetime.date(2026, 1, 15)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        return change

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review("a", seed, "qwen3.6-27b", day)

    rid = tq.review_job.review_id("a")
    record = q.load(rid)
    assert record["class"] == "test"
    assert record["data_class"] == "public"
    assert record["job"] == "review"


# ── Error paths ─────────────────────────────────────────────────────────────


def test_add_seed_review_value_error(tmp_path: Path) -> None:
    """ValueError during build saves a cancelled record."""
    q = _queue(tmp_path)
    seed = _make_seed()
    day = datetime.date(2026, 1, 15)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        raise ValueError("the patch changes nothing")

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review("a", seed, "qwen3.6-27b", day)

    rid = tq.review_job.review_id("a")
    record = q.load(rid)
    assert record["state"] == "cancelled"
    assert record["depends_on"] == []
    assert record["seed"] == seed.id
    assert record["seed_day"] == "2026-01-15"
    assert "ValueError" in record["note"]
    # No exception message leaked
    assert "patch changes nothing" not in record["note"]
    assert record["job"] == "review"
    assert record["was_private"] is False
    assert "event" not in record


def test_add_seed_review_called_process_error(tmp_path: Path) -> None:
    """CalledProcessError during build saves a cancelled record."""
    q = _queue(tmp_path)
    seed = _make_seed()
    day = datetime.date(2026, 1, 15)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        raise subprocess.CalledProcessError(1, "git")

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review("a", seed, "qwen3.6-27b", day)

    rid = tq.review_job.review_id("a")
    record = q.load(rid)
    assert record["state"] == "cancelled"
    assert record["seed"] == seed.id
    assert "CalledProcessError" in record["note"]
    assert "patch changes nothing" not in record["note"]
    assert record["job"] == "review"
    assert record["was_private"] is False
    assert "event" not in record


def test_add_seed_review_os_error(tmp_path: Path) -> None:
    """OSError during build saves a cancelled record."""
    q = _queue(tmp_path)
    seed = _make_seed()
    day = datetime.date(2026, 1, 15)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        raise OSError("disk full")

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review("a", seed, "qwen3.6-27b", day)

    rid = tq.review_job.review_id("a")
    record = q.load(rid)
    assert record["state"] == "cancelled"
    assert record["seed"] == seed.id
    assert "OSError" in record["note"]
    assert record["job"] == "review"
    assert record["was_private"] is False
    assert "event" not in record


def test_add_seed_review_no_results_file(tmp_path: Path) -> None:
    """On error, no results file is created in the tasks folder."""
    q = _queue(tmp_path)
    seed = _make_seed()
    day = datetime.date(2026, 1, 15)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        raise OSError("nope")

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review("a", seed, "qwen3.6-27b", day)

    rid = tq.review_job.review_id("a")
    # Only the .json record exists, no .md spec file
    assert not (q.root / "tasks" / f"{rid}.md").exists()


def test_add_seed_review_tempdir_gone(tmp_path: Path) -> None:
    """The temporary directory from build is gone after the call."""
    day = datetime.date(2026, 1, 15)

    tmpdirs: list[str] = []

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        raise OSError("nope")

    original_tempdir = tempfile.TemporaryDirectory

    def track_tempdir(*args: Any, **kwargs: Any) -> Any:
        td = original_tempdir(*args, **kwargs)
        tmpdirs.append(td.name)
        return td

    with (
        patch.object(tq.seeded_review, "build", fake_build),
        patch("tempfile.TemporaryDirectory", track_tempdir),
    ):
        q = _queue(tmp_path)
        q.add_seed_review("a", _make_seed(), "qwen3.6-27b", day)

    # The tempdir should be cleaned up
    for td in tmpdirs:
        assert not Path(td).exists()


def test_add_seed_review_eligible_task(tmp_path: Path) -> None:
    """A review that is in review state can be seeded."""
    q = _queue(tmp_path)
    seed = _make_seed()
    change = _make_change()
    day = datetime.date(2026, 1, 15)

    def fake_build(s: seeded_review.Seed, ref: str, git: Any) -> seeded_review.Change:
        return change

    with patch.object(tq.seeded_review, "build", fake_build):
        q.add_seed_review("a", seed, "qwen3.6-27b", day)

    rid = tq.review_job.review_id("a")
    record = q.load(rid)
    # The reviewed task is still review state
    task = q.load("a")
    assert task["state"] == "review"
    # The review record is pending
    assert record["state"] == "pending"
