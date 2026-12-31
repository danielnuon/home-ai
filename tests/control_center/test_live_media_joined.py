"""Brain's Media backend on the model worker's real image routes, table and files.

Each part has its own tests with made-up answers. This one joins them, so a name or a shape that
only one side changed shows up here. No picture is made: the test writes the file itself.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from aiplatform.inference.image_client import ImageClient
from aiplatform.inference.image_service import PNG, ImageDesk
from aiplatform.inference.service import WorkerService, serve
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.media import LiveMedia
from control_center.contract.media import PictureRequest
from tests.aiplatform.test_rfg3_worker_images import script_worker

TOKEN = "t" * 40


@dataclass
class Mac:
    """Brain's side, and the worker's side that the test moves on by hand."""

    media: LiveMedia
    desk: ImageDesk
    port: int
    folder: Path

    def finish(self, job_id: str, status: str = "done") -> None:
        """The worker makes the picture, or fails to."""
        self.desk._queue.start(job_id)
        if status == "done":
            self.folder.mkdir(exist_ok=True)
            (self.folder / f"{job_id}.png").write_bytes(PNG + b"made up")
        self.desk._queue.finish(job_id, status, output_path="", error="/private/path broke")


@pytest.fixture
def mac(tmp_path: Path) -> Iterator[Mac]:
    """A running worker service with an image desk whose folder doesn't exist yet."""
    now = [1_000_000.0]

    def clock() -> float:
        now[0] += 1
        return now[0]

    folder = tmp_path / "pictures"
    desk = ImageDesk(tmp_path / "jobs.db", clock, folder)
    server = serve(WorkerService(script_worker(), TOKEN, images=desk), port=0)
    port = server.server_address[1]
    yield Mac(LiveMedia(ImageClient(TOKEN, port)), desk, port, folder)
    server.shutdown()
    server.server_close()


def test_a_picture_from_the_request_to_deleted_and_back(mac: Mac) -> None:
    """Ask, make, look, delete and put back, each seen on the page."""
    assert (mac.media.page().available, mac.media.page().pictures) == (True, [])
    mac.media.make(PictureRequest(prompt="a made-up lighthouse", shape="wide"))
    (waiting,) = mac.media.page().queue
    assert (waiting.prompt, waiting.width, waiting.height) == ("a made-up lighthouse", 1024, 768)
    assert waiting.seed is not None  # so the same picture can be made again
    mac.finish(waiting.id)
    page = mac.media.page()
    assert [p.id for p in page.pictures] == [waiting.id]
    assert (page.queue, page.total, page.this_week) == ([], 1, 1)
    assert page.free_gb is not None and page.free_gb > 0
    assert mac.media.file(waiting.id) == PNG + b"made up"
    mac.media.delete(waiting.id)
    assert [p.id for p in mac.media.page().deleted] == [waiting.id]
    with pytest.raises(NotFoundError):
        mac.media.file(waiting.id)
    mac.media.restore(waiting.id)
    assert [p.id for p in mac.media.page().pictures] == [waiting.id]


def test_a_failed_one_and_a_cancelled_one(mac: Mac) -> None:
    """The worker's own words stay out, and only a waiting picture can be cancelled."""
    for words in ("first", "second"):
        mac.media.make(PictureRequest(prompt=words, shape="square"))
    first, second = mac.media.page().queue
    mac.finish(first.id, "failed")
    mac.media.cancel(second.id)
    page = mac.media.page()
    assert [p.error for p in page.failed] == ["The picture couldn't be made."]
    assert page.queue == [] and "/private" not in page.model_dump_json()
    with pytest.raises(ConflictError, match="Only a waiting"):
        mac.media.cancel(first.id)


def test_a_wrong_token_shows_nothing(mac: Mac) -> None:
    """The worker refuses it, and the page says the service isn't answering."""
    page = LiveMedia(ImageClient("wrong", mac.port)).page()
    assert (page.available, page.problem) == (False, "The picture service isn't answering.")
