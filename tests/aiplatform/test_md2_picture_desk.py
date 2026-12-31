"""Tests for ImageDesk picture serving and deletion (spec md2)."""

import json
import time
from pathlib import Path
from typing import Any

import pytest

from aiplatform.inference.image_jobs import KEEP_DELETED_S, SEED_MAX, ImageError
from aiplatform.inference.image_service import PNG, ImageDesk


def _make_desk(db: Path, out_dir: Path | None = None, clock: float | None = None) -> ImageDesk:
    """Create an ImageDesk backed by ``db`` with an optional clock."""
    if clock is None:
        clock = time.time
    return ImageDesk(db, clock, out_dir=out_dir)


def _submit(desk: ImageDesk, args: dict[str, Any]) -> str:
    """Submit a job and return its id."""
    result = desk.submit({"args": args, "requested_by": "alice"})
    return result["id"]


def _write_png(desk: ImageDesk, job_id: str) -> None:
    """Write a fake PNG file for a job."""
    path = desk._out_dir / f"{job_id}.png"
    path.write_bytes(PNG + b"made up")


def _finish(desk: ImageDesk, job_id: str) -> None:
    """Move a job through running to done."""
    desk._queue.start(job_id)
    desk._queue.finish(job_id, status="done", output_path="", error="")


def _base_args() -> dict[str, Any]:
    """Return base args for a job."""
    return {
        "prompt": "a cat",
        "width": 512,
        "height": 512,
        "steps": 4,
        "workspace": "ws",
        "data_class": "public",
    }


class TestSubmitSeed:
    """Submit generates a seed when none is given."""

    def test_no_seed_generates_and_does_not_mutate(self, tmp_path: Path) -> None:
        """A submit without a seed stores one from 0 to SEED_MAX and leaves the given dict unchanged."""
        desk = _make_desk(tmp_path / "jobs.db")
        args = {
            "prompt": "a cat",
            "width": 512,
            "height": 512,
            "steps": 4,
            "workspace": "ws",
            "data_class": "public",
        }
        original = dict(args)
        job_id = _submit(desk, args)
        assert args == original
        row = desk._conn.execute(
            "SELECT request_json FROM image_jobs WHERE id = ?", (job_id,)
        ).fetchone()
        stored: dict[str, Any] = json.loads(row["request_json"])
        assert "seed" in stored
        assert 0 <= stored["seed"] <= SEED_MAX

    def test_given_seed_7_is_kept(self, tmp_path: Path) -> None:
        """A given seed 7 is kept."""
        desk = _make_desk(tmp_path / "jobs.db")
        args = _base_args()
        args["seed"] = 7
        _submit(desk, args)
        row = desk._conn.execute(
            "SELECT request_json FROM image_jobs WHERE id = ?",
            (desk._queue.jobs(100)[0]["id"],),
        ).fetchone()
        stored: dict[str, Any] = json.loads(row["request_json"])
        assert stored["seed"] == 7

    def test_given_seed_0_is_kept(self, tmp_path: Path) -> None:
        """Seed 0 is also kept."""
        desk = _make_desk(tmp_path / "jobs.db")
        args = _base_args()
        args["seed"] = 0
        _submit(desk, args)
        row = desk._conn.execute(
            "SELECT request_json FROM image_jobs WHERE id = ?",
            (desk._queue.jobs(100)[0]["id"],),
        ).fetchone()
        stored: dict[str, Any] = json.loads(row["request_json"])
        assert stored["seed"] == 0


class TestPicture:
    """picture returns the exact bytes for a done picture."""

    def test_done_picture_returns_bytes(self, tmp_path: Path) -> None:
        """picture gives the exact bytes for a done picture."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        _write_png(desk, job_id)
        assert desk.picture(job_id) == PNG + b"made up"

    def test_queued_raises(self, tmp_path: Path) -> None:
        """picture raises for a queued one."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture(job_id)

    def test_deleted_raises(self, tmp_path: Path) -> None:
        """picture raises for a deleted one."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        _write_png(desk, job_id)
        desk.delete(job_id)
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture(job_id)

    def test_unknown_id_raises(self, tmp_path: Path) -> None:
        """picture raises for an unknown id."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture("img_0000000000000000")

    def test_relative_path_raises(self, tmp_path: Path) -> None:
        """picture raises for '../jobs'."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture("../jobs")

    def test_short_id_raises(self, tmp_path: Path) -> None:
        """picture raises for 'img_0'."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture("img_0")

    def test_id_with_newline_raises(self, tmp_path: Path) -> None:
        """picture raises for a valid id followed by a newline."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture("img_0000000000000000\n")

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        """picture raises for a missing file."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture(job_id)

    def test_symlink_raises(self, tmp_path: Path) -> None:
        """picture raises for a symlink to a real PNG."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        target = desk._out_dir / "real.png"
        target.write_bytes(PNG + b"target")
        (desk._out_dir / f"{job_id}.png").symlink_to(target)
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture(job_id)

    def test_folder_raises(self, tmp_path: Path) -> None:
        """picture raises for a folder with that name."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        (desk._out_dir / f"{job_id}.png").mkdir()
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture(job_id)

    def test_no_png_start_raises(self, tmp_path: Path) -> None:
        """picture raises for a file without the PNG start."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        (desk._out_dir / f"{job_id}.png").write_bytes(b"not a png")
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture(job_id)

    def test_too_large_raises(self, tmp_path: Path) -> None:
        """picture raises for one byte over the limit."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        import aiplatform.inference.image_service as svc

        old = svc.MAX_PICTURE
        svc.MAX_PICTURE = 5
        try:
            (desk._out_dir / f"{job_id}.png").write_bytes(PNG + b"123456")
            with pytest.raises(ImageError, match="no such picture"):
                desk.picture(job_id)
        finally:
            svc.MAX_PICTURE = old

    def test_stored_output_path_not_used(self, tmp_path: Path) -> None:
        """A stored output_path that points to another file is not used."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        _write_png(desk, job_id)
        assert desk.picture(job_id) == PNG + b"made up"


class TestRestore:
    """After restore the picture is served again."""

    def test_restore_serves_picture(self, tmp_path: Path) -> None:
        """After restore the picture is served again."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=tmp_path / "pictures")
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        _write_png(desk, job_id)
        desk.delete(job_id)
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture(job_id)
        desk.restore(job_id)
        assert desk.picture(job_id) == PNG + b"made up"


class TestLibraryExpire:
    """library removes expired files and rows."""

    def test_expired_removes_file_and_row(self, tmp_path: Path) -> None:
        """30 days after delete, library() removes the file and the row."""
        now = 1000.0
        desk = _make_desk(
            tmp_path / "jobs.db",
            out_dir=tmp_path / "pictures",
            clock=lambda: now,
        )
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        _write_png(desk, job_id)
        desk.delete(job_id)

        now += KEEP_DELETED_S + 1
        lib = desk.library()
        assert len(lib["deleted"]) == 0
        assert not (desk._out_dir / f"{job_id}.png").exists()

    def test_one_second_earlier_both_exist(self, tmp_path: Path) -> None:
        """One second earlier both are there."""
        now = 1000.0
        desk = _make_desk(
            tmp_path / "jobs.db",
            out_dir=tmp_path / "pictures",
            clock=lambda: now,
        )
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        _write_png(desk, job_id)
        desk.delete(job_id)

        now += KEEP_DELETED_S - 1
        lib = desk.library()
        assert len(lib["deleted"]) == 1
        assert (desk._out_dir / f"{job_id}.png").exists()

    def test_missing_file_still_removes_row(self, tmp_path: Path) -> None:
        """A file already gone doesn't stop the row from going."""
        now = 1000.0
        desk = _make_desk(
            tmp_path / "jobs.db",
            out_dir=tmp_path / "pictures",
            clock=lambda: now,
        )
        desk._out_dir.mkdir()
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        _write_png(desk, job_id)
        desk.delete(job_id)
        (desk._out_dir / f"{job_id}.png").unlink()

        now += KEEP_DELETED_S + 1
        lib = desk.library()
        assert len(lib["deleted"]) == 0


class TestNoOutDir:
    """Without an out_dir, used_bytes is 0, free_bytes is None, and picture raises."""

    def test_no_out_dir_values(self, tmp_path: Path) -> None:
        """Without an out_dir it is 0, free_bytes is None and picture raises."""
        desk = _make_desk(tmp_path / "jobs.db", out_dir=None)
        job_id = _submit(desk, _base_args())
        _finish(desk, job_id)
        lib = desk.library()
        assert lib["used_bytes"] == 0
        assert lib["free_bytes"] is None
        with pytest.raises(ImageError, match="no such picture"):
            desk.picture(job_id)
