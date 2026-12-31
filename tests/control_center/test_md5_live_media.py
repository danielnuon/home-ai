"""Tests for ``LiveMedia`` in ``src/control_center/backends/media.py``."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from aiplatform.inference.image_client import ImageClient, ImagesRefused, ImagesUnavailable
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.media import LiveMedia, _seconds_left
from control_center.contract.media import Picture, PictureRequest

# ── fake client ──────────────────────────────────────────────────────────


@pytest.fixture
def fake_client() -> FakeClient:
    """A fresh fake client for each test."""
    return FakeClient()


class FakeClient:
    """A plain-class stand-in for ``ImageClient`` that records calls."""

    def __init__(self) -> None:
        """Start with no recorded calls and no library data."""
        self.calls: list[tuple[str, ...]] = []
        self._library: dict[str, Any] | None = None
        self._raise: type[Exception] | None = None
        self._change_result: bool | None = None

    def library(self) -> dict[str, Any]:
        """Return the library or raise."""
        self.calls.append(("library",))
        if self._raise is not None:
            raise self._raise()
        if self._library is None:
            raise ImagesUnavailable("no library")
        return self._library

    def submit(self, args: dict[str, Any]) -> str:
        """Record and raise or return an id."""
        self.calls.append(("submit", json.dumps(args)))
        if self._raise is not None:
            raise self._raise()
        return "img_abcdef0123456789"

    def change(self, what: str, job_id: str) -> bool:
        """Record and return the configured result or raise."""
        self.calls.append(("change", what, job_id))
        if self._raise is not None:
            raise self._raise()
        if self._change_result is None:
            return True
        return self._change_result

    def picture(self, job_id: str) -> bytes:
        """Record and return a tiny PNG."""
        self.calls.append(("picture", job_id))
        if self._raise is not None:
            raise self._raise()
        return b"\x89PNG"


def _now_ts(offset: int = 0) -> float:
    """Current timestamp minus *offset* seconds."""
    return datetime.now(UTC).timestamp() - offset


def _row(
    status: str = "done",
    created: float | None = None,
    started: float | None = None,
    finished: float | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """A minimal library row."""
    if created is None:
        created = _now_ts(100)
    if started is None:
        started = _now_ts(50)
    if finished is None:
        finished = _now_ts(0)
    return {
        "id": "img_0000000000000000",
        "status": status,
        "width": 1024,
        "height": 768,
        "created": created,
        "started": started,
        "finished": finished,
        "requested_by": "owner",
        "prompt": "test",
        "seed": 1,
        "deleted": None,
        **extra,
    }


def _make_library(
    queue: list[dict] | None = None,
    pictures: list[dict] | None = None,
    failed: list[dict] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """A library dict with defaults."""
    return {
        "queue": queue or [],
        "pictures": pictures or [],
        "failed": failed or [],
        "total": 1,
        "this_week": 1,
        "used_bytes": 1_000_000_000,
        "deleted": [],
        "free_bytes": 212_000_000_000,
        **extra,
    }


# ── page from one row of each kind ───────────────────────────────────────


def test_page_done_picture_fields(fake_client: FakeClient) -> None:
    """Every field of the done picture, ISO times, seconds, gigabytes."""
    now = _now_ts()
    started = now - 50
    finished = now
    library = _make_library(
        queue=[],
        pictures=[
            _row(
                status="done",
                created=now - 100,
                started=started,
                finished=finished,
                prompt="hello world",
                seed=42,
                id="img_aaaaaaaaaaaaaaaa",
            )
        ],
        failed=[],
    )
    fake_client._library = library
    lm = LiveMedia(cast(ImageClient, fake_client))
    page = lm.page()
    assert page.available is True
    assert page.problem == ""
    assert len(page.pictures) == 1
    p = page.pictures[0]
    assert p.id == "img_aaaaaaaaaaaaaaaa"
    assert p.prompt == "hello world"
    assert p.seed == 42
    assert p.asked_by == "owner"
    assert p.seconds == round(finished - started, 1)
    assert p.error == ""
    assert p.deleted is None
    # ISO text
    assert p.created == datetime.fromtimestamp(now - 100, UTC).isoformat()
    assert p.started == datetime.fromtimestamp(started, UTC).isoformat()
    assert p.finished == datetime.fromtimestamp(finished, UTC).isoformat()
    assert page.used_gb == 1.0
    assert page.free_gb == 212.0


def test_page_failed_picture_error_text(fake_client: FakeClient) -> None:
    """The plain error text for a failed picture."""
    library = _make_library(
        queue=[],
        pictures=[],
        failed=[
            _row(
                status="failed",
                created=_now_ts(200),
                started=_now_ts(150),
                finished=_now_ts(100),
                prompt="bad prompt",
                id="img_bbbbbbbbbbbbbbbb",
            )
        ],
    )
    fake_client._library = library
    lm = LiveMedia(cast(ImageClient, fake_client))
    page = lm.page()
    assert len(page.failed) == 1
    assert page.failed[0].error == "The picture couldn't be made."
    assert page.failed[0].seconds is None


# ── seconds_left ─────────────────────────────────────────────────────────


def test_seconds_left_two_queued_pictures_10_20_90() -> None:
    """Median of [10, 20, 90] is 20; 20 * 2 = 40.0."""
    pics = [
        Picture.model_validate(
            {
                "id": "img_1",
                "status": "done",
                "width": 1024,
                "height": 768,
                "created": "2026-01-01T00:00:00+00:00",
                "started": "2026-01-01T00:00:00+00:00",
                "finished": "2026-01-01T00:00:00+00:00",
                "prompt": "a",
                "seed": 1,
                "asked_by": "owner",
                "seconds": 10.0,
                "error": "",
                "deleted": None,
            }
        ),
        Picture.model_validate(
            {
                "id": "img_2",
                "status": "done",
                "width": 1024,
                "height": 768,
                "created": "2026-01-01T00:00:00+00:00",
                "started": "2026-01-01T00:00:00+00:00",
                "finished": "2026-01-01T00:00:00+00:00",
                "prompt": "b",
                "seed": 2,
                "asked_by": "owner",
                "seconds": 20.0,
                "error": "",
                "deleted": None,
            }
        ),
        Picture.model_validate(
            {
                "id": "img_3",
                "status": "done",
                "width": 1024,
                "height": 768,
                "created": "2026-01-01T00:00:00+00:00",
                "started": "2026-01-01T00:00:00+00:00",
                "finished": "2026-01-01T00:00:00+00:00",
                "prompt": "c",
                "seed": 3,
                "asked_by": "owner",
                "seconds": 90.0,
                "error": "",
                "deleted": None,
            }
        ),
    ]
    queue = [_row(status="queued"), _row(status="queued")]
    result = _seconds_left(queue, pics, lambda: datetime.now(UTC))
    assert result == 40.0


def test_seconds_left_one_running_used_5_of_median_20() -> None:
    """20 * 1 - 5 = 15.0."""
    pics = [
        Picture.model_validate(
            {
                "id": "img_1",
                "status": "done",
                "width": 1024,
                "height": 768,
                "created": "2026-01-01T00:00:00+00:00",
                "started": "2026-01-01T00:00:00+00:00",
                "finished": "2026-01-01T00:00:00+00:00",
                "prompt": "a",
                "seed": 1,
                "asked_by": "owner",
                "seconds": 20.0,
                "error": "",
                "deleted": None,
            }
        ),
    ]
    now = _now_ts()
    started = now - 5
    queue = [
        {
            "id": "img_0000000000000000",
            "status": "running",
            "started": started,
            "finished": None,
            "width": 1024,
            "height": 768,
            "created": _now_ts(100),
            "requested_by": "owner",
            "prompt": "",
            "seed": 1,
        }
    ]
    result = _seconds_left(queue, pics, lambda: datetime.fromtimestamp(now, UTC))
    assert result == pytest.approx(15.0, abs=1.0)


def test_seconds_left_running_longer_than_median_gives_0() -> None:
    """median=20, queue_len=1, used=25 → max(0, -5) = 0.0."""
    pics = [
        Picture.model_validate(
            {
                "id": "img_1",
                "status": "done",
                "width": 1024,
                "height": 768,
                "created": "2026-01-01T00:00:00+00:00",
                "started": "2026-01-01T00:00:00+00:00",
                "finished": "2026-01-01T00:00:00+00:00",
                "prompt": "a",
                "seed": 1,
                "asked_by": "owner",
                "seconds": 20.0,
                "error": "",
                "deleted": None,
            }
        ),
    ]
    now = _now_ts()
    started = now - 25
    queue = [
        {
            "id": "img_0000000000000000",
            "status": "running",
            "started": started,
            "finished": None,
            "width": 1024,
            "height": 768,
            "created": _now_ts(100),
            "requested_by": "owner",
            "prompt": "",
            "seed": 1,
        }
    ]
    result = _seconds_left(queue, pics, lambda: datetime.fromtimestamp(now, UTC))
    assert result == 0.0


def test_seconds_left_no_pictures_gives_none() -> None:
    """No pictures with a time → None."""
    pics: list[Picture] = []
    queue = [_row(status="queued")]
    result = _seconds_left(queue, pics, lambda: datetime.now(UTC))
    assert result is None


# ── unavailable client scenarios ─────────────────────────────────────────


def test_unavailable_client(fake_client: FakeClient) -> None:
    """An unavailable client gives the unavailable page."""
    fake_client._raise = ImagesUnavailable
    lm = LiveMedia(cast(ImageClient, fake_client))
    page = lm.page()
    assert page.available is False
    assert page.problem == "The picture service isn't answering."
    assert page.queue == []
    assert page.seconds_left is None


def test_library_without_queue(fake_client: FakeClient) -> None:
    """A library missing 'queue' gives the unavailable page."""
    fake_client._library = {"pictures": []}
    lm = LiveMedia(cast(ImageClient, fake_client))
    page = lm.page()
    assert page.available is False


def test_library_text_as_created(fake_client: FakeClient) -> None:
    """A library with a text value as 'created' gives the unavailable page."""
    fake_client._library = _make_library(
        queue=[{"created": "not-a-timestamp", "status": "done"}],
        pictures=[],
        failed=[],
    )
    lm = LiveMedia(cast(ImageClient, fake_client))
    page = lm.page()
    assert page.available is False


# ── make ─────────────────────────────────────────────────────────────────


def test_make_sends_exact_dict_for_wide(fake_client: FakeClient) -> None:
    """make sends the exact dict for 'wide'."""
    lm = LiveMedia(cast(ImageClient, fake_client))
    req = PictureRequest(prompt="test prompt", shape="wide")
    lm.make(req)
    assert fake_client.calls == [
        (
            "submit",
            '{"prompt": "test prompt", "width": 1024, "height": 768, "workspace": "owner", "data_class": "internal"}',
        )
    ]


def test_make_no_prompt_in_error_message(fake_client: FakeClient) -> None:
    """The error message from make does not hold the prompt."""
    fake_client._raise = ImagesRefused
    lm = LiveMedia(cast(ImageClient, fake_client))
    req = PictureRequest(prompt="secret prompt", shape="wide")
    with pytest.raises(ConflictError) as exc_info:
        lm.make(req)
    assert "secret prompt" not in str(exc_info.value)


# ── cancel, delete, restore ──────────────────────────────────────────────


def test_cancel_false_raises_conflict(fake_client: FakeClient) -> None:
    """cancel with False raises ConflictError."""
    fake_client._change_result = False
    lm = LiveMedia(cast(ImageClient, fake_client))
    with pytest.raises(ConflictError) as exc_info:
        lm.cancel("img_0000000000000000")
    assert str(exc_info.value) == "Only a waiting picture can be cancelled."


def test_delete_false_raises_conflict(fake_client: FakeClient) -> None:
    """delete with False raises ConflictError."""
    fake_client._change_result = False
    lm = LiveMedia(cast(ImageClient, fake_client))
    with pytest.raises(ConflictError) as exc_info:
        lm.delete("img_0000000000000000")
    assert str(exc_info.value) == "Only a finished picture can be deleted."


def test_restore_false_raises_conflict(fake_client: FakeClient) -> None:
    """restore with False raises ConflictError."""
    fake_client._change_result = False
    lm = LiveMedia(cast(ImageClient, fake_client))
    with pytest.raises(ConflictError) as exc_info:
        lm.restore("img_0000000000000000")
    assert str(exc_info.value) == "That picture isn't deleted."


def test_each_change_sends_name_and_id(fake_client: FakeClient) -> None:
    """Each change sends its name and id."""
    lm = LiveMedia(cast(ImageClient, fake_client))
    lm.cancel("img_aaaaaaaaaaaaaaaa")
    lm.delete("img_bbbbbbbbbbbbbbbb")
    lm.restore("img_cccccccccccccccc")
    assert fake_client.calls == [
        ("change", "cancel", "img_aaaaaaaaaaaaaaaa"),
        ("change", "delete", "img_bbbbbbbbbbbbbbbb"),
        ("change", "restore", "img_cccccccccccccccc"),
    ]


def test_cancel_images_refused_is_not_found(fake_client: FakeClient) -> None:
    """ImagesRefused in cancel becomes NotFoundError."""
    fake_client._raise = ImagesRefused
    lm = LiveMedia(cast(ImageClient, fake_client))
    with pytest.raises(NotFoundError):
        lm.cancel("img_0000000000000000")


def test_delete_images_refused_is_not_found(fake_client: FakeClient) -> None:
    """ImagesRefused in delete becomes NotFoundError."""
    fake_client._raise = ImagesRefused
    lm = LiveMedia(cast(ImageClient, fake_client))
    with pytest.raises(NotFoundError):
        lm.delete("img_0000000000000000")


def test_restore_images_refused_is_not_found(fake_client: FakeClient) -> None:
    """ImagesRefused in restore becomes NotFoundError."""
    fake_client._raise = ImagesRefused
    lm = LiveMedia(cast(ImageClient, fake_client))
    with pytest.raises(NotFoundError):
        lm.restore("img_0000000000000000")


def test_file_images_refused_is_not_found(fake_client: FakeClient) -> None:
    """ImagesRefused in file becomes NotFoundError."""
    fake_client._raise = ImagesRefused
    lm = LiveMedia(cast(ImageClient, fake_client))
    with pytest.raises(NotFoundError):
        lm.file("img_0000000000000000")
