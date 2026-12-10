"""Work's Threads view on the engine's ``tasks.db`` (spec 15.8.9, Phase 9 slice 6; decision 231).

``EngineWork`` stands in front of the pipeline backend Brain already has (the mock world, or the
scheduler daemon's ``OpsEngine``) and answers only ``threads`` and ``work_board`` from the
engine, through its ``work.board`` op. Everything else, ideas, work items and products included,
still goes to that backend; on the installed Mac those boards are empty until Pipelines A and B
exist. Resolve, reopen and move are refused for now: the resolution checks are part of the
engine's gate enforcement (15.8.10, R3), so they are written by Claude in a later slice.
"""

import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, NoReturn

from aiplatform.pipeline_engine.endpoints import STATE_ORDER, ChatEndpoints  # noqa: F401 (overview)
from control_center.backends.engine.chat import thread_contract  # noqa: F401 (overview)
from control_center.backends.errors import ConflictError
from control_center.backends.protocols import PipelineEngine
from control_center.contract.work import Thread, ThreadsOverview, WorkBoard

RECENT_DAYS = 7
"""How long a resolved thread stays under Recently resolved before it counts as archived.

Stands in for ``work.archive_after_days`` until the ``work.*`` settings are wired (15.8.10).
"""

NOT_YET = "Resolving, reopening and moving threads from Work isn't built yet."


def _not_written() -> NoReturn:
    """Stand in for a body a queued local-agent task writes (t6a); delete once written.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError("written by queue task t6a")


def overview(views: list[dict[str, Any]], now: datetime) -> ThreadsOverview:
    """Return the Threads view from the engine's thread views.

    Each view is a dict as ``ChatEndpoints.thread_view`` returns it; this reads ``state``,
    ``last_activity``, ``resolved_at`` and ``archived_at`` (ISO 8601 strings with an offset, or
    None) and passes the whole view to ``thread_contract`` for the ``Thread``.

    - ``open``: every view whose state is not ``resolved`` or ``archived``, ordered by the index
      of its state in ``STATE_ORDER``, then by ``last_activity`` newest first.
    - ``recently_resolved``: views with state ``resolved``, no ``archived_at``, and
      ``resolved_at`` later than ``now - timedelta(days=RECENT_DAYS)``; newest ``resolved_at``
      first.
    - ``archived``: every other resolved view, and every view with state ``archived``, newest
      ``resolved_at`` first. A view with state ``archived`` is passed to ``thread_contract`` with
      its state replaced by ``"resolved"``, because the contract has no ``archived`` state.

    A view whose state is not in ``STATE_ORDER`` and is not ``archived`` is skipped, so a state
    added to the engine later never breaks the page. Compare times as ``datetime`` values
    (``datetime.fromisoformat``), never as strings.

    Args:
        views: The engine's thread views.
        now: The current time, timezone-aware.

    Returns:
        The three lists.
    """
    _not_written()


class EngineWork:
    """Threads from the engine, everything else from ``inner`` (see the module docstring)."""

    def __init__(
        self,
        inner: PipelineEngine,
        endpoints: ChatEndpoints,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """Serve threads from ``endpoints`` as this process's user and the rest from ``inner``."""
        self._inner = inner
        self._endpoints = endpoints
        self._clock = clock
        self._uid = os.getuid()

    def __getattr__(self, name: str) -> Any:
        """Every other ``PipelineEngine`` call goes to the backend Brain already had."""
        return getattr(self._inner, name)

    def threads(self) -> ThreadsOverview:
        """Open threads in state order, then the recently resolved, then the archived."""
        answer = self._endpoints.handle(self._uid, {"op": "work.board"})
        if not answer.get("ok"):
            raise ConflictError(str(answer.get("reason") or answer.get("error")))
        return overview(list(answer["threads"]), self._clock())

    def work_board(self) -> WorkBoard:
        """The inner backend's board, with its threads from the engine."""
        board: WorkBoard = self._inner.work_board()
        return board.model_copy(update={"threads": self.threads()})

    def resolve_thread(self, thread_id: str) -> Thread:
        """Refused until the engine's resolution checks are written."""
        raise ConflictError(NOT_YET)

    def reopen_thread(self, thread_id: str) -> Thread:
        """Refused until the engine's resolution checks are written."""
        raise ConflictError(NOT_YET)

    def move_thread(self, thread_id: str, lead_id: str) -> Thread:
        """Refused until the engine's resolution checks are written."""
        raise ConflictError(NOT_YET)
