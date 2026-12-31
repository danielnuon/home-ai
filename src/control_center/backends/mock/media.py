"""The Media page on made-up pictures, for development and tests: no picture is ever made."""

import base64
from datetime import UTC, datetime

from control_center.backends.errors import ConflictError, NotFoundError
from control_center.contract.media import SHAPES, MediaPage, Picture, PictureRequest

MAX_WAITING = 20
"""The same limit as the real queue (`image_jobs.MAX_QUEUED`)."""
SAMPLE_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAIAAAA7ljmRAAAAFElEQVR4nGN8dHIVAwwwMSABFA4AVx0CW1838wgAAAAASUVORK5CYII="
)
"""A small sand-coloured picture, served for every finished sample picture."""
_AT = "2026-12-20T14:20:00+00:00"


def _picture(number: int, prompt: str, status: str) -> Picture:
    """A sample picture; finished ones took 72 seconds."""
    ended = status in ("done", "failed")
    return Picture.model_validate(
        {
            "id": f"img-mock-{number}",
            "status": status,
            "width": 1024,
            "height": 768,
            "created": _AT,
            "started": _AT if ended else None,
            "finished": _AT if ended else None,
            "prompt": prompt,
            "seed": 482_113 + number,
            "asked_by": "owner",
            "seconds": 72.0 if ended else None,
            "error": "The picture couldn't be made." if status == "failed" else "",
            "deleted": None,
        }
    )


class MockMedia:
    """In-memory pictures that follow the ``Media`` protocol's rules; nothing ever renders."""

    def __init__(self) -> None:
        """Start with two waiting pictures, one failed and three finished, newest first."""
        samples = (
            ("Tea cup, simple line drawing", "queued"),
            ("Rain on a window, city lights", "queued"),
            ("Poster for the garden plan", "failed"),
            ("Hills at sunset, soft paper texture", "done"),
            ("A quiet lake in the morning", "done"),
            ("Fern in a clay pot", "done"),
        )
        self._pictures = [
            _picture(len(samples) - i, prompt, status) for i, (prompt, status) in enumerate(samples)
        ]
        self._made = len(samples)

    def _find(self, picture_id: str) -> Picture:
        """The picture with this id, or `NotFoundError`."""
        for picture in self._pictures:
            if picture.id == picture_id:
                return picture
        raise NotFoundError("That picture isn't here any more.")

    def page(self) -> MediaPage:
        """Every sample picture, sorted into the page's lists."""
        kept = [p for p in self._pictures if p.deleted is None]
        queue = [p for p in reversed(kept) if p.status in ("queued", "running")]
        done = [p for p in kept if p.status == "done"]
        return MediaPage(
            available=True,
            problem="",
            queue=queue,
            max_waiting=MAX_WAITING,
            waiting_for="A coding job is running." if queue else "",
            seconds_left=72.0 * len(queue) if queue else None,
            failed=[p for p in kept if p.status == "failed"],
            pictures=done,
            total=len(done),
            this_week=len(done),
            deleted=[p for p in self._pictures if p.deleted is not None],
            used_gb=0.1,
            free_gb=212.0,
        )

    def make(self, request: PictureRequest) -> None:
        """Add a waiting picture; `ConflictError` when `MAX_WAITING` already wait."""
        if len(self.page().queue) >= MAX_WAITING:
            raise ConflictError(f"{MAX_WAITING} pictures are already waiting.")
        self._made += 1
        width, height = SHAPES[request.shape]
        made = _picture(self._made, request.prompt.strip(), "queued")
        self._pictures.insert(0, made.model_copy(update={"width": width, "height": height}))

    def cancel(self, picture_id: str) -> None:
        """Take a waiting picture out; `ConflictError` when it isn't waiting."""
        picture = self._find(picture_id)
        if picture.status != "queued":
            raise ConflictError("Only a waiting picture can be cancelled.")
        picture.status = "cancelled"

    def file(self, picture_id: str) -> bytes:
        """The sample PNG for a finished picture that isn't deleted."""
        picture = self._find(picture_id)
        if picture.status != "done" or picture.deleted is not None:
            raise NotFoundError("That picture isn't here any more.")
        return SAMPLE_PNG

    def delete(self, picture_id: str) -> None:
        """Mark a finished or failed picture deleted; `ConflictError` for any other."""
        picture = self._find(picture_id)
        if picture.status not in ("done", "failed") or picture.deleted is not None:
            raise ConflictError("Only a finished picture can be deleted.")
        picture.deleted = datetime.now(UTC).isoformat()

    def restore(self, picture_id: str) -> None:
        """Put a deleted picture back; `ConflictError` when it isn't deleted."""
        picture = self._find(picture_id)
        if picture.deleted is None:
            raise ConflictError("That picture isn't deleted.")
        picture.deleted = None
