"""The Media page on the model worker (spec 6.2).

`LiveMedia` implements the ``Media`` protocol over a real ``ImageClient``,
converting the client's raw library dict into a ``MediaPage`` and routing
owner actions through the client's ``submit``, ``change`` and ``picture``
endpoints.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from statistics import median
from typing import Any

from aiplatform.inference.image_client import ImageClient, ImagesRefused, ImagesUnavailable
from aiplatform.inference.image_jobs import MAX_QUEUED
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.contract.media import SHAPES, MediaPage, Picture, PictureRequest


def _iso(seconds: float | None) -> str | None:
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
        except ImagesUnavailable:
            raise ConflictError("The picture service isn't answering.") from None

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
