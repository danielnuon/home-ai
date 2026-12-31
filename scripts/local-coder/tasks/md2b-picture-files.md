---
id: md2b-picture-files
kind: feature
risk: R2
priority: 40
steps: 20
minutes: 20
data_class: public
depends_on: [md2-picture-desk]
allowed_paths:
  - src/aiplatform/inference/image_jobs.py
  - src/aiplatform/inference/image_service.py
  - tests/aiplatform/test_md2_picture_desk.py
  - tests/aiplatform/test_md2b_picture_files.py
checks:
  - python -m pytest -q tests/aiplatform/test_md2b_picture_files.py tests/aiplatform/test_md2_picture_desk.py tests/aiplatform/test_md1_picture_library.py tests/aiplatform/test_image_jobs.py tests/aiplatform/test_rfg3_worker_images.py
  - ruff check src/aiplatform/inference/image_jobs.py src/aiplatform/inference/image_service.py tests/aiplatform/test_md2_picture_desk.py tests/aiplatform/test_md2b_picture_files.py
  - ruff format --check src/aiplatform/inference/image_jobs.py src/aiplatform/inference/image_service.py tests/aiplatform/test_md2_picture_desk.py tests/aiplatform/test_md2b_picture_files.py
  - mypy --follow-imports=silent src/aiplatform/inference/image_jobs.py src/aiplatform/inference/image_service.py
  - pydoclint src/aiplatform/inference/image_jobs.py src/aiplatform/inference/image_service.py
---
# Pictures: a missing folder, whole reads, and one way to build a row

## Goal
The review of `md1-picture-library` and `md2-picture-desk` found:

- `library()` crashes while the picture folder doesn't exist, so the Media page can't open before the first picture;
- `picture()` trusts one `os.read`, which may return less than was asked for: a cut picture;
- the test of the stored path never stores one, nothing tests what `used_bytes` leaves out, and the tests `eval` JSON;
- `library()` in the queue builds the same row in four places.

The edit and the tests are finished. Apply them exactly as given, then run the checks.

1. Save this as `/tmp/edit.py` and run `python3 /tmp/edit.py` once, from the repository's root:

```python
"""Repair the picture desk: a missing folder, whole reads, and one way to build a row."""

from pathlib import Path

JOBS = Path("src/aiplatform/inference/image_jobs.py")
DESK = Path("src/aiplatform/inference/image_service.py")
TEST = Path("tests/aiplatform/test_md2_picture_desk.py")

LIBRARY = """        limit = max(1, min(limit, 200))
        week_ago = self.clock() - WEEK_S
        columns = "SELECT id, status, request_json, created, started, finished, deleted "
        queue = self.conn.execute(
            columns + "FROM image_jobs WHERE status IN ('running', 'queued') "
            "ORDER BY status = 'running' DESC, created, id"
        )
        failed = self.conn.execute(
            columns + "FROM image_jobs WHERE status = 'failed' AND deleted IS NULL "
            "AND finished >= ? ORDER BY finished DESC, id DESC LIMIT ?",
            (week_ago, limit),
        )
        pictures = self.conn.execute(
            columns + "FROM image_jobs WHERE status = 'done' AND deleted IS NULL "
            "ORDER BY finished DESC, id DESC LIMIT ?",
            (limit,),
        )
        deleted = self.conn.execute(
            columns + "FROM image_jobs WHERE deleted IS NOT NULL "
            "ORDER BY deleted DESC, id DESC LIMIT ?",
            (limit,),
        )
        total, this_week = self.conn.execute(
            "SELECT COUNT(*), COUNT(CASE WHEN finished >= ? THEN 1 END) "
            "FROM image_jobs WHERE status = 'done' AND deleted IS NULL",
            (week_ago,),
        ).fetchone()
        return {
            "queue": [_library_row(row) for row in queue],
            "failed": [_library_row(row) for row in failed],
            "pictures": [_library_row(row) for row in pictures],
            "deleted": [_library_row(row) for row in deleted],
            "total": total,
            "this_week": this_week,
        }

"""
ROW = '''def _library_row(row: sqlite3.Row) -> dict[str, Any]:
    """One job for the picture library, with the prompt the plain job list leaves out."""
    request = request_from_json(row["request_json"])
    return {
        "id": row["id"],
        "status": row["status"],
        "prompt": request.prompt,
        "width": request.width,
        "height": request.height,
        "seed": request.seed,
        "requested_by": request.requested_by,
        "created": row["created"],
        "started": row["started"],
        "finished": row["finished"],
        "deleted": row["deleted"],
    }


class ImageQueue:'''
USAGE = '''    def _compute_usage(self) -> tuple[int, int | None]:
        """The bytes our pictures take and the bytes left on their drive.

        The folder may not exist before the first picture, and a drive can be away: then nothing
        is counted and the free space is unknown.

        Returns:
            A tuple of (used_bytes, free_bytes).
        """
        if self._out_dir is None:
            return 0, None
        used = 0
        try:
            for entry in self._out_dir.iterdir():
                if self._is_valid_png_name(entry.name):
                    info = entry.lstat()
                    used += info.st_size if stat.S_ISREG(info.st_mode) else 0
            return used, shutil.disk_usage(self._out_dir).free
        except OSError:
            return used, None

'''
READ_OLD = """            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode):
                    raise ImageError("no such picture")
                data = os.read(fd, MAX_PICTURE + 1)
            finally:
                os.close(fd)
"""
READ_NEW = """            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ImageError("no such picture")
                with os.fdopen(fd, "rb", closefd=False) as file:  # one os.read may stop early
                    data = file.read(MAX_PICTURE + 1)
            except OSError:
                raise ImageError("no such picture") from None
            finally:
                os.close(fd)
"""


def between(text: str, start: str, end: str, new: str) -> str:
    """Put `new` in place of everything from `start` up to the next `end`."""
    assert text.count(start) == 1, start
    first = text.index(start)
    return text[:first] + new + text[text.index(end, first) :]


def swap(text: str, old: str, new: str) -> str:
    """Replace one exact piece."""
    assert text.count(old) == 1, old
    return text.replace(old, new)


jobs = JOBS.read_text()
jobs = between(jobs, "        now = self.clock()\n        week_ago =", "    def delete(", LIBRARY)
JOBS.write_text(swap(jobs, "class ImageQueue:", ROW))

desk = DESK.read_text()
desk = between(desk, "    def _compute_usage(", "    def _expire_and_forget(", USAGE)
DESK.write_text(swap(desk, READ_OLD, READ_NEW))

test = TEST.read_text()
assert test.count("eval(") == 3
test = test.replace("eval(", "json.loads(")
test = swap(test, "import time\n", "import json\nimport time\n")
TEST.write_text(test)
```

2. Create `tests/aiplatform/test_md2b_picture_files.py` with exactly this:

```python
"""The picture desk's files: a missing folder, short reads, and what is counted or removed."""

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from aiplatform.inference import image_service
from aiplatform.inference.image_jobs import KEEP_DELETED_S, WEEK_S, ImageError
from aiplatform.inference.image_service import PNG, ImageDesk

ARGS = {"prompt": "a made-up lighthouse", "workspace": "personal", "data_class": "internal"}


class Studio:
    """A desk whose clock and pictures the test controls."""

    def __init__(self, root: Path) -> None:
        """Open a desk; its picture folder doesn't exist yet."""
        self.now = 1_000_000.0
        self.folder = root / "pictures"
        self.desk = ImageDesk(root / "jobs.db", lambda: self.now, self.folder)

    def made(self, status: str = "done", output_path: str = "") -> str:
        """The id of a job that ended with `status`."""
        job_id: str = self.desk.submit({"args": ARGS, "requested_by": "owner"})["id"]
        self.desk._queue.start(job_id)
        self.desk._queue.finish(job_id, status, output_path=output_path, error="")
        return job_id

    def file(self, job_id: str, data: bytes = PNG + b"made up") -> Path:
        """Write the picture of a job."""
        self.folder.mkdir(exist_ok=True)
        path = self.folder / f"{job_id}.png"
        path.write_bytes(data)
        return path


@pytest.fixture
def studio(tmp_path: Path) -> Studio:
    """A desk with nothing in it."""
    return Studio(tmp_path)


def test_no_folder_before_the_first_picture(studio: Studio) -> None:
    """The page still opens: nothing is used, and the free space isn't known yet."""
    library = studio.desk.library()
    assert (library["used_bytes"], library["free_bytes"]) == (0, None)
    assert library["pictures"] == []


def test_only_pictures_of_ours_are_counted(studio: Studio) -> None:
    """Other names, links and folders in the picture folder take no part."""
    path = studio.file(studio.made(), PNG + b"12345")
    (studio.folder / "notes.png").write_bytes(b"x" * 50)
    (studio.folder / f"{path.name}.tmp").write_bytes(b"x" * 50)
    (studio.folder / "img_0000000000000001.png").symlink_to(studio.folder / "notes.png")
    (studio.folder / "img_0000000000000002.png").mkdir()
    library = studio.desk.library()
    assert library["used_bytes"] == len(PNG) + 5
    assert library["free_bytes"] > 0


def test_a_picture_that_reads_in_pieces_is_whole(
    studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The system may hand over less than was asked for."""
    job_id = studio.made()
    studio.file(job_id)
    read: Callable[[int, int], bytes] = os.read
    monkeypatch.setattr(os, "read", lambda fd, count: read(fd, min(count, 4)))
    assert studio.desk.picture(job_id) == PNG + b"made up"


def test_a_picture_of_exactly_the_limit(studio: Studio, monkeypatch: pytest.MonkeyPatch) -> None:
    """The limit itself is allowed; one byte more isn't."""
    job_id = studio.made()
    size = studio.file(job_id).stat().st_size
    monkeypatch.setattr(image_service, "MAX_PICTURE", size)
    assert len(studio.desk.picture(job_id)) == size
    monkeypatch.setattr(image_service, "MAX_PICTURE", size - 1)
    with pytest.raises(ImageError, match=r"^no such picture$"):
        studio.desk.picture(job_id)


def test_the_stored_path_is_never_opened(studio: Studio, tmp_path: Path) -> None:
    """A row that names another file still gives only its own."""
    other = tmp_path / "other.png"
    other.write_bytes(PNG + b"other")
    job_id = studio.made(output_path=str(other))
    with pytest.raises(ImageError, match=r"^no such picture$"):
        studio.desk.picture(job_id)
    studio.file(job_id)
    assert studio.desk.picture(job_id) == PNG + b"made up"


def test_a_file_that_cant_be_removed_keeps_its_row(studio: Studio) -> None:
    """After 30 days the row stays while its file does, and goes with it the next time."""
    job_id = studio.made()
    studio.desk.delete(job_id)
    stuck = studio.folder / f"{job_id}.png"
    stuck.mkdir(parents=True)  # unlink refuses a folder
    studio.now += KEEP_DELETED_S
    assert [row["id"] for row in studio.desk.library()["deleted"]] == [job_id]
    stuck.rmdir()
    assert studio.desk.library()["deleted"] == []


def test_the_lists_and_numbers(studio: Studio) -> None:
    """Each list is newest first, and the week and the total count finished pictures only."""
    old = studio.made()
    studio.now += WEEK_S
    edge, failed = studio.made(), studio.made("failed")
    studio.now += 1
    new, gone = studio.made(), studio.made()
    studio.desk.delete(gone)
    library = studio.desk.library()

    def ids(name: str) -> list[Any]:
        return [row["id"] for row in library[name]]

    assert (ids("pictures"), ids("failed"), ids("deleted")) == ([new, edge, old], [failed], [gone])
    assert (library["total"], library["this_week"]) == (3, 2)
    assert library["pictures"][0]["prompt"] == ARGS["prompt"]


def test_delete_and_restore_say_whether_it_happened(studio: Studio) -> None:
    """The second time changes nothing and says so. The page promises 30 days."""
    job_id = studio.made()
    assert [studio.desk.delete(job_id), studio.desk.delete(job_id)] == [
        {"changed": True},
        {"changed": False},
    ]
    assert [studio.desk.restore(job_id), studio.desk.restore(job_id)] == [
        {"changed": True},
        {"changed": False},
    ]
    assert (WEEK_S, KEEP_DELETED_S) == (604_800, 2_592_000)
```

## Read only these
Nothing else is needed. If a check fails, read only the lines it names.

## Boundaries
Only the listed paths. Don't rewrite a file: run the script once. No network, no new packages, only made-up values.

## Done when
All checks pass.
