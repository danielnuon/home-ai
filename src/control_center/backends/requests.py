"""Factory requests on the installed Brain: reads the queue's ``work.json``, writes the outbox.

The queue writes ``work.json`` beside ``queue.json`` (``work_items.view`` in
``scripts/local-coder/work_items.py``). It is outside input, as ``queue.json`` is: opened without
following a link, refused unless it is a small regular file, and every field checked and capped
again here. The requirements are a model's words. They are shown whole or can't be approved, so
the Owner never approves text that differs from what was on screen.

Queue tasks rq1-rq3 write the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``).
"""

from pathlib import Path
from typing import NoReturn

from control_center.backends.outbox import Outbox
from control_center.contract.requests import RequestList, RequestView

EXPORT_NAME = "work.json"
"""In the folder of the queue's export (``config.queue_export``)."""
EXPORT_VERSION = 1
MAX_REQUESTS = 50
NOTE_CAP = 300
TITLE_CAP = 120
REQUIREMENTS_CAP = 16_000
"""Longer requirements are cut for display and can't be approved here."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; the last task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def read_request(raw: object) -> RequestView | None:
    """One entry of the export's ``items``, checked; None for one Brain can't use.

    None unless ``raw`` is an object, its ``id`` is a string that fully matches
    ``outbox.ID_PATTERN`` and its ``state`` is one of ``RequestState``. ``note`` is cleaned and
    capped with ``local_queue._text`` at :data:`NOTE_CAP`; ``updated`` is read with
    ``local_queue._when``. A ``note``, ``requirements`` or ``digest`` that isn't a string counts
    as ``""``.

    ``requirements`` is shown through ``local_queue._text`` at :data:`REQUIREMENTS_CAP`.
    ``digest`` is kept only when the shown text is not blank, equals the exported text exactly
    (nothing was cleaned or cut) and its UTF-8 bytes have that SHA-256 in lowercase hex; otherwise
    it is ``""``. ``title`` is the rest of the first shown line when that line starts with
    ``"# "``, stripped and cut to :data:`TITLE_CAP`; otherwise ``""``.

    Args:
        raw: The decoded entry.

    Returns:
        The request, or None.
    """
    _ = raw
    _not_written("rq1-read-request")


class FileRequests:
    """``Requests`` over the export file and Brain's outbox.

    The file is read again on every call with ``local_queue.read_export``. It must hold an object
    whose ``version`` is the integer :data:`EXPORT_VERSION` (not ``True``) and whose ``items`` is
    a list. The first :data:`MAX_REQUESTS` entries go through :func:`read_request`; unusable ones
    and any later entry with an id already seen are left out. The order is the latest ``updated``
    first, then those without one, and by id within a tie.

    ``overview`` never raises. With nothing readable it returns ``available=False``, no requests
    and as ``problem``: for a missing file "The queue has not reported any requests yet."; for any
    other ``OSError`` or a ``ValueError`` from ``read_export`` "The queue's report could not be
    read."; for content that isn't as above, too deeply nested JSON included, "The queue's report
    is not in a shape Brain understands."

    ``get``, ``approve`` and ``cancel`` raise ``ConflictError`` with that problem when there is no
    report, and ``NotFoundError("No such request.")`` for an id it doesn't hold. Then ``approve``
    raises ``ConflictError("This request isn't waiting for your approval.")`` unless the state is
    ``wait_owner``, and ``ConflictError("The requirements changed. Read them again.")`` when the
    request's digest is ``""`` or differs from ``digest``. ``cancel`` raises
    ``ConflictError("This request is already finished.")`` for ``merged`` and ``cancelled``. Only
    then is ``Outbox.approve`` or ``Outbox.cancel`` called, once; its errors propagate.
    """

    def __init__(self, export: Path, outbox: Outbox) -> None:
        """Keep the two folders' ends.

        Args:
            export: The queue's ``work.json``.
            outbox: Where decisions go.
        """
        self._export = export
        self._outbox = outbox

    def overview(self) -> RequestList:
        """Every reported request, without its requirements."""
        _not_written("rq2-read-export")

    def get(self, request_id: str) -> RequestView:
        """One request with its requirements."""
        _not_written("rq2-read-export")

    def approve(self, request_id: str, digest: str) -> None:
        """Hand over the approval of the requirements now shown."""
        _not_written("rq3-decide")

    def cancel(self, request_id: str) -> None:
        """Hand over a cancel."""
        _not_written("rq3-decide")
