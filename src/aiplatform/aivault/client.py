"""The ``aivault`` socket as the tool server's user calls it: the ``job.*`` ops (spec v2 7.1).

The service decides what the caller may do from its kernel-reported user ID; this client only
sends one request per call and turns a refusal into :class:`VaultCallError`. It never opens a
vault file itself. Queue task ac1 writes the bodies; the contract below is Claude's.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aiplatform.ipc import call
from aiplatform.tool_server.identity import DataClass

DEFAULT_SOCKET = Path("/var/aiplatform/aivault/aivault.sock")
TIMEOUT_S = 10.0
CLASS_NAMES = {DataClass.PUBLIC: "public", DataClass.INTERNAL: "internal",
               DataClass.RESTRICTED: "restricted"}  # fmt: skip
"""The ``cls`` value the service expects for each class."""


class VaultCallError(Exception):
    """The service refused the call or did not answer.

    ``code`` is the service's error code (``forbidden``, ``not_found``, ``refused``,
    ``bad_request``, ``step_up_required``, ``busy``) or ``unavailable`` when the socket could not
    be reached, timed out, or answered something that is not a JSON object. ``message`` is the
    service's ``message`` text, or a short plain sentence for ``unavailable``.
    """

    def __init__(self, code: str, message: str) -> None:
        """Keep the code and the message."""
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class AivaultClient:
    """One ``aiplatform.ipc.call`` per method, with ``timeout=TIMEOUT_S``.

    Every method sends ``{"op": <op>, "cls": CLASS_NAMES[cls], ...}`` and returns the answer
    without its ``ok`` key when ``ok`` is ``True``. When ``ok`` is anything else it raises
    ``VaultCallError(str(answer.get("error")), str(answer.get("message", "")))``. ``OSError``,
    ``ConnectionError`` and ``ValueError`` from the call become
    ``VaultCallError("unavailable", "The vault service isn't answering.")``.

    - ``read(cls, rel)`` -> op ``job.read`` with ``rel``; answer ``{"rel", "text"}``.
    - ``list(cls, folder)`` -> op ``job.list`` with ``folder``; answer
      ``{"names": [...], "truncated": bool}``.
    - ``search(cls, query, limit)`` -> op ``job.search`` with ``query`` and ``limit``; answer
      ``{"hits": [{"rel", "title", "snippet"}, ...]}``.
    - ``draft(cls, name, text)`` -> op ``job.draft`` with ``name`` and ``text``; answer
      ``{"rel", "cls"}``.
    - ``candidates()`` -> op ``job.candidates``, for the internal class; answer
      ``{"candidates": [{"rule", "cls", "rel", "title", "area", "detail"}, ...], "watch"}``.
    - ``suggest(items)`` -> op ``job.suggest`` with ``items``, for the internal class; answer
      ``{"stored", "left_out"}``. Only the queue's account may use these two.
    """

    path: Path = DEFAULT_SOCKET

    def _call(self, op: str, cls: DataClass, **fields: Any) -> dict[str, Any]:
        try:
            answer = call(
                self.path, {"op": op, "cls": CLASS_NAMES[cls], **fields}, timeout=TIMEOUT_S
            )
        except (OSError, ValueError) as exc:  # ConnectionError is an OSError
            raise VaultCallError("unavailable", "The vault service isn't answering.") from exc
        if answer.get("ok") is not True:
            raise VaultCallError(str(answer.get("error")), str(answer.get("message", "")))
        return {k: v for k, v in answer.items() if k != "ok"}

    def read(self, cls: DataClass, rel: str) -> dict[str, Any]:
        """One note's text."""
        return self._call("job.read", cls, rel=rel)

    def list(self, cls: DataClass, folder: str) -> dict[str, Any]:
        """Note names in one folder."""
        return self._call("job.list", cls, folder=folder)

    def search(self, cls: DataClass, query: str, limit: int) -> dict[str, Any]:
        """Full-text hits in one class."""
        return self._call("job.search", cls, query=query, limit=limit)

    def draft(self, cls: DataClass, name: str, text: str) -> dict[str, Any]:
        """A new note in ``<cls>/drafts/``."""
        return self._call("job.draft", cls, name=name, text=text)

    def candidates(self) -> dict[str, Any]:
        """The notes worth a look and the Owner's watch list."""
        return self._call("job.candidates", DataClass.INTERNAL)

    def suggest(self, items: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """Offer Atlas's suggestions; the vault service checks and builds each one."""
        return self._call("job.suggest", DataClass.INTERNAL, items=items)


@dataclass(frozen=True)
class AivaultDraftWriter:
    """``jobs.draft_runner.DraftWriter`` over :class:`AivaultClient`.

    ``write_draft(cls, name, text)`` calls ``client.draft(cls, name, text)`` and returns the
    answer's ``rel`` as a string. A :class:`VaultCallError` propagates unchanged.
    """

    client: AivaultClient

    def write_draft(self, cls: DataClass, name: str, text: str) -> str:
        """Create ``<cls>/drafts/<name>``; returns its path relative to the class folder."""
        return str(self.client.draft(cls, name, text)["rel"])
