"""The Media page on the model worker (spec 6.2).

`LiveMedia` implements the ``Media`` protocol over a real ``ImageClient``,
converting the client's raw library dict into a ``MediaPage`` and routing
owner actions through the client's ``submit``, ``change`` and ``picture``
endpoints.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from aiplatform.inference.image_client import ImageClient, ImagesRefused, ImagesUnavailable
from aiplatform.inference.image_jobs import MAX_QUEUED
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.contract.media import SHAPES, MediaPage, Picture, PictureRequest


def _make_picture(row: dict[str, Any]) -> Picture:
    """Build a ``Picture`` from a library row.

    The three timestamps become ISO text in UTC; ``None`` stays ``None``.
    ``asked_by`` comes from ``requested_by``.  ``seconds`` is the rounded
    difference of finished minus started for a done row with both, else
    ``None``.  ``error`` is a plain sentence for a failed row, else empty.
    """
    raw_created = row.get("created")
    created = (
        datetime.fromtimestamp(raw_created, UTC).isoformat() if raw_created is not None else None
    )
    raw_started = row.get("started")
    started = (
        datetime.fromtimestamp(raw_started, UTC).isoformat() if raw_started is not None else None
    )
    raw_finished = row.get("finished")
    finished = (
        datetime.fromtimestamp(raw_finished, UTC).isoformat() if raw_finished is not None else None
    )
    status = row.get("status", "")
    seconds: float | None = None
    if status == "done" and raw_started is not None and raw_finished is not None:
        try:
            seconds = round(float(raw_finished) - float(raw_started), 1)
        except (ValueError, TypeError):
            seconds = None
    error = ""
    if status == "failed":
        error = "The picture couldn't be made."
    return Picture.model_validate(
        {
            "id": row.get("id", ""),
            "status": row.get("status", ""),
            "width": row.get("width", 0),
            "height": row.get("height", 0),
            "created": created,
            "started": started,
            "finished": finished,
            "prompt": row.get("prompt", ""),
            "seed": row.get("seed"),
            "asked_by": row.get("requested_by", ""),
            "seconds": seconds,
            "error": error,
            "deleted": row.get("deleted"),
        }
    )


def _unavailable_page() -> MediaPage:
    """Return a page signalling the service is unreachable."""
    return MediaPage(
        available=False,
        problem="The picture service isn't answering.",
        queue=[],
        max_waiting=MAX_QUEUED,
        waiting_for="",
        seconds_left=None,
        failed=[],
        pictures=[],
        total=0,
        this_week=0,
        deleted=[],
        used_gb=0.0,
        free_gb=None,
    )


def _seconds_left(
    queue_rows: list[dict[str, Any]],
    pictures: list[Picture],
    now: Callable[[], datetime],
) -> float | None:
    """Estimate seconds remaining for the queue.

    Uses the median ``seconds`` of the first five pictures that have one,
    multiplies by the queue length, and subtracts what the running picture
    has already used (never less than 0 for that one).  Returns ``None``
    when the queue is empty or no picture has a time.
    """
    if not queue_rows:
        return None
    times = [p.seconds for p in pictures[:5] if p.seconds is not None]
    if not times:
        return None
    times_sorted = sorted(times)
    n = len(times_sorted)
    if n % 2 == 1:
        median = times_sorted[n // 2]
    else:
        median = (times_sorted[n // 2 - 1] + times_sorted[n // 2]) / 2
    queue_len = len(queue_rows)
    # First item in queue is running; subtract what it has used
    first_row = queue_rows[0]
    raw_started = first_row.get("started")
    raw_finished = first_row.get("finished")
    used = 0.0
    if raw_started is not None and raw_finished is None:
        try:
            used = now().timestamp() - float(raw_started)
        except (ValueError, TypeError):
            used = 0.0
    if used < 0:
        used = 0.0
    result = median * queue_len - used
    return max(result, 0.0)


class LiveMedia:
    """Pictures made on this Mac via a live ``ImageClient`` (spec v2 5.1)."""

    def __init__(
        self,
        client: ImageClient,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """Wrap the client and an optional clock.

        Args:
            client: The image client for library, submit, change and picture.
            now: A callable returning the current UTC time.
        """
        self._client = client
        self._now = now

    def page(self) -> MediaPage:
        """The whole page; an image service that doesn't answer is ``available=False``."""
        try:
            library = self._client.library()
        except ImagesUnavailable:
            return _unavailable_page()
        try:
            queue_rows = library["queue"]
            pictures_rows = library["pictures"]
            failed_rows = library["failed"]
            total = library["total"]
            this_week = library["this_week"]
            used_bytes = library["used_bytes"]
            free_bytes = library["free_gb"]
            waiting_for = library["waiting_for"]
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            return _unavailable_page()
        try:
            queue = [_make_picture(r) for r in queue_rows]
            pictures = [_make_picture(r) for r in pictures_rows]
            failed = [_make_picture(r) for r in failed_rows]
            used_gb = round(used_bytes / 1e9, 1)
            if isinstance(free_bytes, (int, float)):
                free_gb = round(free_bytes / 1e9, 1)
            else:
                free_gb = None
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            return _unavailable_page()
        sl = _seconds_left(queue_rows, pictures, self._now)
        return MediaPage(
            available=True,
            problem="",
            queue=queue,
            max_waiting=MAX_QUEUED,
            waiting_for=waiting_for,
            seconds_left=sl,
            failed=failed,
            pictures=pictures,
            total=total,
            this_week=this_week,
            deleted=[],
            used_gb=used_gb,
            free_gb=free_gb,
        )

    def make(self, request: PictureRequest) -> None:
        """Queue a picture; ``ConflictError`` when the queue is full."""
        w, h = SHAPES[request.shape]
        body = {
            "prompt": request.prompt,
            "width": w,
            "height": h,
            "workspace": "owner",
            "data_class": "internal",
        }
        try:
            self._client.submit(body)
        except ImagesRefused:
            raise ConflictError(
                "The picture service refused that. Check the words, or wait if many are queued."
            ) from None
        except ImagesUnavailable:
            raise ConflictError("The picture service isn't answering.") from None

    def cancel(self, picture_id: str) -> None:
        """Take a waiting picture out of the queue."""
        try:
            cancelled = self._client.change("cancel", picture_id)
        except ImagesRefused:
            raise NotFoundError("That picture isn't here any more.") from None
        except ImagesUnavailable:
            raise ConflictError("The picture service isn't answering.") from None
        if not cancelled:
            raise ConflictError("Only a waiting picture can be cancelled.")

    def file(self, picture_id: str) -> bytes:
        """The PNG of a finished picture that isn't deleted."""
        try:
            return self._client.picture(picture_id)
        except ImagesRefused:
            raise NotFoundError("That picture isn't here any more.") from None

    def delete(self, picture_id: str) -> None:
        """Move a finished or failed picture to Recently deleted."""
        try:
            changed = self._client.change("delete", picture_id)
        except ImagesRefused:
            raise NotFoundError("That picture isn't here any more.") from None
        except ImagesUnavailable:
            raise ConflictError("The picture service isn't answering.") from None
        if not changed:
            raise ConflictError("Only a finished picture can be deleted.")

    def restore(self, picture_id: str) -> None:
        """Put a deleted picture back."""
        try:
            changed = self._client.change("restore", picture_id)
        except ImagesRefused:
            raise NotFoundError("That picture isn't here any more.") from None
        except ImagesUnavailable:
            raise ConflictError("The picture service isn't answering.") from None
        if not changed:
            raise ConflictError("That picture isn't deleted.")
