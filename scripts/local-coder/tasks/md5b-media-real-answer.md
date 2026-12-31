---
id: md5b-media-real-answer
kind: feature
risk: R2
priority: 40
steps: 20
minutes: 20
data_class: public
depends_on: [md5-live-media]
allowed_paths:
  - src/control_center/backends/media.py
  - tests/control_center/test_md5_live_media.py
  - tests/control_center/test_md5b_live_media_page.py
checks:
  - python -m pytest -q tests/control_center/test_md5b_live_media_page.py tests/control_center/test_md5_live_media.py tests/control_center/test_media_finder_routes.py
  - ruff check src/control_center/backends/media.py tests/control_center/test_md5_live_media.py tests/control_center/test_md5b_live_media_page.py
  - ruff format --check src/control_center/backends/media.py tests/control_center/test_md5_live_media.py tests/control_center/test_md5b_live_media_page.py
  - mypy --follow-imports=silent src/control_center/backends/media.py
  - pydoclint src/control_center/backends/media.py
---
# Media page: read the answer the model worker really gives

## Goal
The review of `md5-live-media` found that the page could never open on the real worker:

- it asks the answer for `free_gb` and `waiting_for`; the worker sends `free_bytes` and no `waiting_for` (md1, md2);
- the deleted pictures are always empty, and their time isn't turned into text;
- a late running picture eats the time of the ones behind it, and a picture without a time counts among the five;
- a number of a wrong type crashes the page, and so does opening a picture while the worker is away.

The edit and the tests are finished. Apply them exactly as given, then run the checks.

1. Save this as `/tmp/edit.py` and run `python3 /tmp/edit.py` once, from the repository's root:

```python
"""Repair LiveMedia's page: the worker's real answer, deleted pictures and the time left."""

from pathlib import Path

CODE = Path("src/control_center/backends/media.py")
TEST = Path("tests/control_center/test_md5_live_media.py")

PICTURE = '''def _iso(seconds: float | None) -> str | None:
    """A time from the worker as ISO text in UTC; None stays None."""
    return None if seconds is None else datetime.fromtimestamp(seconds, UTC).isoformat()


def _make_picture(row: dict[str, Any]) -> Picture:
    """One row of the worker's library; a missing key raises, so the page says it can't be read."""
    status, started, finished = row["status"], row["started"], row["finished"]
    timed = status == "done" and started is not None and finished is not None
    return Picture(
        id=row["id"],
        status=status,
        width=row["width"],
        height=row["height"],
        created=datetime.fromtimestamp(row["created"], UTC).isoformat(),
        started=_iso(started),
        finished=_iso(finished),
        prompt=row["prompt"],
        seed=row["seed"],
        asked_by=row["requested_by"],
        seconds=round(finished - started, 1) if timed else None,
        # The worker's own words can hold a path, so they stay out.
        error="The picture couldn't be made." if status == "failed" else "",
        deleted=_iso(row["deleted"]),
    )


'''
LEFT = '''def _seconds_left(
    queue_rows: list[dict[str, Any]],
    pictures: list[Picture],
    now: Callable[[], datetime],
) -> float | None:
    """Estimate the seconds until the queue is empty.

    Each job takes the median of the five newest pictures that have a time. A running one counts
    only what is left of that, never less than 0.
    """
    times = [p.seconds for p in pictures if p.seconds is not None][:5]
    if not queue_rows or not times:
        return None
    usual = median(times)
    left = usual * len(queue_rows)
    for row in queue_rows:
        if row["status"] == "running" and row["started"] is not None:
            left -= min(max(now().timestamp() - row["started"], 0.0), usual)
    return round(left, 1)


'''
PAGE = '''    def page(self) -> MediaPage:
        """The whole page; an image service that doesn't answer is ``available=False``."""
        try:
            return self._read(self._client.library())
        except (ImagesUnavailable, KeyError, TypeError, ValueError, OverflowError, OSError):
            return _unavailable_page()

    def _read(self, library: dict[str, Any]) -> MediaPage:
        """The page from the worker's answer; raises when a part is missing or of a wrong type."""
        pictures = [_make_picture(row) for row in library["pictures"]]
        free = library["free_bytes"]
        return MediaPage(
            available=True,
            problem="",
            queue=[_make_picture(row) for row in library["queue"]],
            max_waiting=MAX_QUEUED,
            waiting_for="",  # the worker doesn't say why a picture waits
            seconds_left=_seconds_left(library["queue"], pictures, self._now),
            failed=[_make_picture(row) for row in library["failed"]],
            pictures=pictures,
            total=library["total"],
            this_week=library["this_week"],
            deleted=[_make_picture(row) for row in library["deleted"]],
            used_gb=round(library["used_bytes"] / 1e9, 1),
            free_gb=None if free is None else round(free / 1e9, 1),
        )

'''


def between(text: str, start: str, end: str, new: str) -> str:
    """Put `new` in place of everything from `start` up to `end`."""
    assert text.count(start) == 1 and text.count(end) == 1
    return text[: text.index(start)] + new + text[text.index(end) :]


def swap(text: str, old: str, new: str) -> str:
    """Replace one exact piece."""
    assert text.count(old) == 1, old
    return text.replace(old, new)


code = CODE.read_text()
code = between(code, "def _make_picture(", "def _unavailable_page(", PICTURE)
code = between(code, "def _seconds_left(", "class LiveMedia:", LEFT)
code = between(code, "    def page(self)", "    def make(self", PAGE)
code = swap(code, "UTC, datetime\n", "UTC, datetime\nfrom statistics import median\n")
code = swap(
    code,
    """            return self._client.picture(picture_id)
        except ImagesRefused:
            raise NotFoundError("That picture isn't here any more.") from None
""",
    """            return self._client.picture(picture_id)
        except ImagesRefused:
            raise NotFoundError("That picture isn't here any more.") from None
        except ImagesUnavailable:
            raise ConflictError("The picture service isn't answering.") from None
""",
)
CODE.write_text(code)

test = TEST.read_text()
test = swap(
    test,
    '        "free_gb": 212.0,\n        "waiting_for": "",\n',
    '        "deleted": [],\n        "free_bytes": 212_000_000_000,\n',
)
test = swap(test, "page.free_gb == round(212.0 / 1e9, 1)", "page.free_gb == 212.0")
test = swap(
    test,
    '        "seed": 1,\n        **extra,',
    '        "seed": 1,\n        "deleted": None,\n        **extra,',
)
test = swap(
    test,
    '[_row(status="queued"), _row(status="running")]',
    '[_row(status="queued"), _row(status="queued")]',
)
TEST.write_text(test)
```

2. Create `tests/control_center/test_md5b_live_media_page.py` with exactly this:

```python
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
```

## Read only these
Nothing else is needed. If a check fails, read only the lines it names.

## Boundaries
Only the listed paths. Don't rewrite a file: run the script once. No network, no new packages, only made-up values.

## Done when
All checks pass.
