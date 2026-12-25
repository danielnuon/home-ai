"""Factory requests on the installed Brain: reads the queue's ``work.json``, writes the outbox.

The queue writes ``work.json`` beside ``queue.json`` (``work_items.view`` in
``scripts/local-coder/work_items.py``). It is outside input, as ``queue.json`` is: opened without
following a link, refused unless it is a small regular file, and every field checked and capped
again here. The requirements are a model's words. They are shown whole or can't be approved, so
the Owner never approves text that differs from what was on screen.

Queue tasks rq1-rq3 write the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``).
"""

import hashlib
import json
import re
from pathlib import Path
from typing import get_args

from control_center.backends import local_queue, outbox
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.outbox import Outbox
from control_center.contract.requests import RequestList, RequestRow, RequestState, RequestView

EXPORT_NAME = "work.json"
"""In the folder of the queue's export (``config.queue_export``)."""
EXPORT_VERSION = 1
MAX_REQUESTS = 50
NOTE_CAP = 300
TITLE_CAP = 120
REQUIREMENTS_CAP = 16_000
"""Longer requirements are cut for display and can't be approved here."""


def _valid_id(raw: dict[str, object]) -> str | None:
    """Return the id if it is a string matching ID_PATTERN, else None."""
    item_id = raw.get("id")
    if not isinstance(item_id, str):
        return None
    if not re.fullmatch(outbox.ID_PATTERN, item_id):
        return None
    return item_id


def _valid_state(raw: dict[str, object]) -> RequestState | None:
    """Return the state if it is one of RequestState, else None."""
    state = raw.get("state")
    if not isinstance(state, str):
        return None
    if state not in get_args(RequestState):
        return None
    return state  # type: ignore[return-value]


def _compute_digest(raw_req: str, shown_req: str, raw_digest: str) -> str:
    """Return the digest if requirements are non-blank, unchanged, and hash matches."""
    if not shown_req.strip():
        return ""
    if raw_req != shown_req:
        return ""
    actual_hash = hashlib.sha256(shown_req.encode("utf-8")).hexdigest()
    if raw_digest != actual_hash:
        return ""
    return raw_digest


def _extract_title(shown_req: str) -> str:
    """Extract title from first line starting with '# ', cut to TITLE_CAP."""
    if not shown_req:
        return ""
    first_line = shown_req.split("\n")[0]
    if not first_line.startswith("# "):
        return ""
    return first_line[2:].strip()[:TITLE_CAP]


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
    if not isinstance(raw, dict):
        return None

    item_id = _valid_id(raw)
    if item_id is None:
        return None

    state = _valid_state(raw)
    if state is None:
        return None

    # Handle requirements: non-string counts as ""
    raw_requirements = raw.get("requirements", "")
    if not isinstance(raw_requirements, str):
        raw_requirements = ""

    # Show requirements through _text at REQUIREMENTS_CAP
    shown_requirements = local_queue._text(raw_requirements, REQUIREMENTS_CAP)

    # Handle digest: non-string counts as ""
    raw_digest = raw.get("digest", "")
    if not isinstance(raw_digest, str):
        raw_digest = ""

    computed_digest = _compute_digest(raw_requirements, shown_requirements, raw_digest)

    # Handle note: non-string counts as "", then clean/cap
    raw_note = raw.get("note", "")
    if not isinstance(raw_note, str):
        raw_note = ""
    note = local_queue._text(raw_note, NOTE_CAP)

    # Handle updated
    updated = local_queue._when(raw.get("updated"))

    # Handle title
    title = _extract_title(shown_requirements)

    return RequestView(
        id=item_id,
        title=title,
        state=state,
        note=note,
        updated=updated,
        requirements=shown_requirements,
        digest=computed_digest,
    )


def _latest_first(view: RequestView) -> tuple[float, str]:
    """Sort key: the latest ``updated`` first, those without one last, then by id."""
    return (-view.updated.timestamp() if view.updated else float("inf"), view.id)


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

    def _read(self) -> tuple[str, list[RequestView]]:
        """Read the report; the problem ("" when there is none) and the requests in order."""
        try:
            data = local_queue.read_export(self._export)
        except FileNotFoundError:
            return "The queue has not reported any requests yet.", []
        except (OSError, ValueError):
            return "The queue's report could not be read.", []
        try:
            report = json.loads(data)
        except (ValueError, RecursionError):
            report = None
        items = report.get("items") if isinstance(report, dict) else None
        version = report.get("version") if isinstance(report, dict) else None
        if type(version) is not int or version != EXPORT_VERSION or not isinstance(items, list):
            return "The queue's report is not in a shape Brain understands.", []
        views: dict[str, RequestView] = {}
        for raw in items[:MAX_REQUESTS]:
            view = read_request(raw)
            if view is not None:
                views.setdefault(view.id, view)
        return "", sorted(views.values(), key=_latest_first)

    def overview(self) -> RequestList:
        """Every reported request, without its requirements."""
        problem, views = self._read()
        rows = [
            RequestRow(id=v.id, title=v.title, state=v.state, note=v.note, updated=v.updated)
            for v in views
        ]
        return RequestList(available=not problem, problem=problem, requests=rows)

    def get(self, request_id: str) -> RequestView:
        """One request with its requirements."""
        problem, views = self._read()
        if problem:
            raise ConflictError(problem)
        for view in views:
            if view.id == request_id:
                return view
        raise NotFoundError("No such request.")

    def approve(self, request_id: str, digest: str) -> None:
        """Hand over the approval of the requirements now shown."""
        problem, views = self._read()
        if problem:
            raise ConflictError(problem)
        view = None
        for v in views:
            if v.id == request_id:
                view = v
                break
        if view is None:
            raise NotFoundError("No such request.")
        if view.state != "wait_owner":
            raise ConflictError("This request isn't waiting for your approval.")
        if view.digest == "" or view.digest != digest:
            raise ConflictError("The requirements changed. Read them again.")
        self._outbox.approve(request_id, digest)

    def cancel(self, request_id: str) -> None:
        """Hand over a cancel."""
        problem, views = self._read()
        if problem:
            raise ConflictError(problem)
        view = None
        for v in views:
            if v.id == request_id:
                view = v
                break
        if view is None:
            raise NotFoundError("No such request.")
        if view.state in ("merged", "cancelled"):
            raise ConflictError("This request is already finished.")
        self._outbox.cancel(request_id)
