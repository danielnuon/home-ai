"""The Media page reads the answer the model worker really gives."""

from datetime import UTC, datetime
from typing import Any, cast

import pytest

from aiplatform.inference.image_client import ImageClient, ImagesUnavailable
from control_center.backends.errors import ConflictError
from control_center.backends.media import LiveMedia
from control_center.contract.media import MediaPage

NOW = 1_000_000.0


def _row(status: str, **changed: Any) -> dict[str, Any]:
    """One row with every key the worker sends."""
    row: dict[str, Any] = {
        "id": "img_0123456789abcdef",
        "status": status,
        "prompt": "a made-up lighthouse",
        "width": 1024,
        "height": 768,
        "seed": None,
        "requested_by": "owner",
        "created": NOW - 100,
        "started": None,
        "finished": None,
        "deleted": None,
    }
    return row | changed


def _done(seconds: float) -> dict[str, Any]:
    """A finished picture that took `seconds`."""
    return _row("done", started=NOW - 90, finished=NOW - 90 + seconds)


def _library(**changed: Any) -> dict[str, Any]:
    """The worker's whole answer, empty but for `changed`."""
    lists: dict[str, Any] = {"queue": [], "failed": [], "pictures": [], "deleted": []}
    numbers = {"total": 0, "this_week": 0, "used_bytes": 0, "free_bytes": None}
    return lists | numbers | changed


class Worker:
    """An image client with one scripted answer."""

    def __init__(self, answer: dict[str, Any]) -> None:
        """Keep the answer."""
        self.answer = answer

    def library(self) -> dict[str, Any]:
        """The scripted answer."""
        return self.answer

    def picture(self, _job_id: str) -> bytes:
        """The worker is away."""
        raise ImagesUnavailable("away")


def _page(answer: dict[str, Any]) -> MediaPage:
    """The page made from one answer, at a fixed time."""
    client = cast(ImageClient, Worker(answer))
    return LiveMedia(client, lambda: datetime.fromtimestamp(NOW, UTC)).page()


def test_the_whole_answer_becomes_the_page() -> None:
    """Each list lands in its place, a deleted picture with its time, and bytes as gigabytes."""
    page = _page(
        _library(
            queue=[_row("queued", prompt="waiting")],
            failed=[_row("failed", prompt="broken", started=NOW - 9, finished=NOW - 5)],
            pictures=[_done(12.34)],
            deleted=[_row("done", prompt="gone", deleted=NOW - 60)],
            total=7,
            this_week=3,
            used_bytes=1_260_000_000,
            free_bytes=212_000_000_000,
        )
    )
    assert (page.available, page.problem, page.waiting_for) == (True, "", "")
    assert [p.prompt for p in page.queue + page.failed + page.deleted] == [
        "waiting",
        "broken",
        "gone",
    ]
    assert page.deleted[0].deleted == datetime.fromtimestamp(NOW - 60, UTC).isoformat()
    assert page.queue[0].started is None and page.queue[0].deleted is None
    assert [p.seconds for p in page.pictures + page.failed] == [12.3, None]
    assert (page.failed[0].error, page.pictures[0].error) == ("The picture couldn't be made.", "")
    assert (page.total, page.this_week, page.used_gb, page.free_gb) == (7, 3, 1.3, 212.0)
    assert _page(_library()).free_gb is None


@pytest.mark.parametrize(
    ("queue", "left"),
    [
        ([_row("running", started=NOW - 5), _row("queued")], 35.0),
        ([_row("running", started=NOW - 500), _row("queued")], 20.0),  # late: only its own share
        ([_row("running", started=NOW + 5)], 20.0),  # a clock that went back
        ([_row("queued"), _row("queued")], 40.0),
        ([], None),
    ],
)
def test_time_left(queue: list[dict[str, Any]], left: float | None) -> None:
    """The usual time for each job, less what the running one has used of its own."""
    assert _page(_library(queue=queue, pictures=[_done(20)])).seconds_left == left


def test_the_five_newest_times_count() -> None:
    """One without a time is passed over, and the sixth with one is left out."""
    untimed = _row("done", started=None, finished=NOW)
    pictures = [untimed, *(_done(s) for s in (10, 20, 30, 40, 50, 1))]
    assert _page(_library(queue=[_row("queued")], pictures=pictures)).seconds_left == 30.0


@pytest.mark.parametrize(
    "broken",
    [
        {"total": "many"},
        {"used_bytes": "1"},
        {"deleted": [_row("done", deleted="yesterday")]},
        {"pictures": [{"id": "img_0123456789abcdef"}]},
        {"queue": [_row("running", started="now")]},
    ],
)
def test_an_answer_that_cant_be_read(broken: dict[str, Any]) -> None:
    """Any part of a wrong type gives the plain page and no crash."""
    page = _page(_library(**broken))
    assert (page.available, page.problem) == (False, "The picture service isn't answering.")


def test_a_picture_while_the_worker_is_away() -> None:
    """Opening one says so."""
    with pytest.raises(ConflictError, match="isn't answering"):
        LiveMedia(cast(ImageClient, Worker({}))).file("img_0123456789abcdef")
