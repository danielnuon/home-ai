"""The Markdown vault as Brain's user reaches it: one request per call to the ``aivault`` socket.

Brain is in no vault group, so it never opens a vault file itself. The service decides what Brain
may see from the kernel-reported caller (spec v2 7.1); this client only maps answers to the
contract models and the service's refusals to the errors Brain's routes understand.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from aiplatform.ipc import call
from control_center.backends.errors import (
    BackendError,
    ConflictError,
    NotFoundError,
    RefusedError,
    StepUpRequiredError,
)
from control_center.contract.vault import (
    AreaDetail,
    AreasOverview,
    CaptureRequest,
    CaptureResult,
    FileCaptureRequest,
    FileCaptureResult,
    NoteHits,
    NoteView,
    RecentFolder,
    RecentNotes,
    VaultClass,
    VaultToday,
)

DEFAULT_SOCKET = Path("/var/aiplatform/aivault/aivault.sock")
ERRORS: dict[str, type[Exception]] = {
    "not_found": NotFoundError,
    "step_up_required": StepUpRequiredError,
    "forbidden": RefusedError,
    "refused": RefusedError,
    "bad_request": RefusedError,
}
"""Service error codes -> Brain errors; anything else (busy, a crash) is a `ConflictError`."""


class AivaultVault:
    """`Vault` over the ``aivault`` socket."""

    def __init__(self, path: Path = DEFAULT_SOCKET) -> None:
        """Talk to the service at `path`."""
        self.path = path

    def _ask(self, op: str, **fields: Any) -> dict[str, Any]:
        """Send `op`; the answer without its ``ok`` flag, or the mapped error."""
        try:
            answer = call(self.path, {"op": op, **fields}, timeout=5.0)
        except (OSError, ValueError) as exc:
            msg = "The vault service isn't answering. It restarts by itself; try again in a minute."
            raise ConflictError(msg) from exc
        if answer.get("ok") is not True:
            error = ERRORS.get(str(answer.get("error")), ConflictError)
            raise error(str(answer.get("message") or "The vault service refused that."))
        return {k: v for k, v in answer.items() if k != "ok"}

    def areas(self) -> AreasOverview:
        """Every area Brain may see, with its rollup counts."""
        return AreasOverview.model_validate(self._ask("brain.areas"))

    def area(self, slug: str, proof: str | None = None) -> AreaDetail:
        """One area's lists; the proof, if any, goes to the service to open restricted ones."""
        extra = {} if proof is None else {"proof": proof}
        return AreaDetail.model_validate(self._ask("brain.area", slug=slug, **extra))

    def note(self, cls: VaultClass, rel: str, proof: str | None = None) -> NoteView:
        """One note; a restricted one only with a proof or an open view grant."""
        extra = {} if proof is None else {"proof": proof}
        return NoteView.model_validate(self._ask("brain.note", cls=cls, rel=rel, **extra))

    def today(self) -> VaultToday:
        """Overdue, due-soon and waiting items across Brain's areas."""
        return VaultToday.model_validate(self._ask("brain.today"))

    def search(self, query: str) -> NoteHits:
        """Search notes matching the query."""
        answer = self._ask("brain.search", query=query)
        try:
            return NoteHits.model_validate(answer)
        except ValidationError:  # its text quotes the answer, so it isn't passed on
            msg = "The vault service's answer can't be read."
            raise ConflictError(msg) from None

    def capture(self, request: CaptureRequest) -> CaptureResult:
        """A new note under ``<cls>/captures/``."""
        fields = request.model_dump()
        return CaptureResult.model_validate(self._ask("brain.capture", **fields))

    def save_idea(self, name: str, text: str) -> str:
        """Save a framed idea as a new internal note; its path in the class folder."""
        return str(self._ask("brain.idea", name=name, text=text)["rel"])

    def recent(self, folder: RecentFolder) -> RecentNotes:
        """The newest notes in the captures or drafts folder."""
        return RecentNotes.model_validate(self._ask("brain.recent", folder=folder))

    def file_capture(self, request: FileCaptureRequest) -> FileCaptureResult:
        """Move one capture to its place in the same class."""
        fields = request.model_dump() | {"due": request.due.isoformat() if request.due else ""}
        return FileCaptureResult.model_validate(self._ask("brain.file", **fields))

    def fingerprint(self) -> str:
        """A hash of the areas answer; ``"unavailable"`` while the service is down or refuses."""
        try:
            data = self._ask("brain.areas")
        except BackendError:
            return "unavailable"
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
