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
