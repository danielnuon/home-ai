"""Media routes (spec v2 5.1): the queue and the pictures, ask, cancel, delete and put back."""

from fastapi import APIRouter, Response

from control_center.contract.media import MediaPage, PictureRequest
from control_center.routes import BackendsDep

router = APIRouter()


@router.get("/media")
def media(backends: BackendsDep) -> MediaPage:
    """The queue, the finished pictures and the numbers above them."""
    return backends.media.page()


@router.post("/media/pictures")
def make_picture(body: PictureRequest, backends: BackendsDep) -> MediaPage:
    """Put a picture in the queue; 409 when the queue is full."""
    backends.media.make(body)
    return backends.media.page()


@router.get("/media/pictures/{picture_id}/file", response_class=Response)
def picture_file(picture_id: str, backends: BackendsDep) -> Response:
    """The finished picture itself, as PNG; 404 when there is none."""
    return Response(
        backends.media.file(picture_id),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/media/pictures/{picture_id}/cancel")
def cancel_picture(picture_id: str, backends: BackendsDep) -> MediaPage:
    """Take a waiting picture out of the queue; 409 once it has started."""
    backends.media.cancel(picture_id)
    return backends.media.page()


@router.post("/media/pictures/{picture_id}/delete")
def delete_picture(picture_id: str, backends: BackendsDep) -> MediaPage:
    """Move a finished or failed picture to Recently deleted."""
    backends.media.delete(picture_id)
    return backends.media.page()


@router.post("/media/pictures/{picture_id}/restore")
def restore_picture(picture_id: str, backends: BackendsDep) -> MediaPage:
    """Put a deleted picture back."""
    backends.media.restore(picture_id)
    return backends.media.page()
