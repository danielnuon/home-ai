"""Work's Threads view on the engine's ``tasks.db`` (spec 15.8.9, Phase 9 slice 6; decision 231).

``EngineWork`` stands in front of the pipeline backend Brain already has (the mock world, or the
scheduler daemon's ``OpsEngine``) and answers only ``threads`` and ``work_board`` from the
engine, through its ``work.board`` op. The board's work items and build-and-test count come from
the engine's ``work.items`` op (Pipeline B, slice 11.2; decision 236). Everything else, ideas,
reviews and products included, still goes to that backend; on the installed Mac those boards are
empty until Pipelines A and B fill them. Resolve, reopen and move are the engine's
``work.resolve``, ``work.reopen`` and ``work.move`` Owner commands; their checks are part of the
engine's gate enforcement (15.8.10, R3).
"""

import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from aiplatform.development import lifecycle
from aiplatform.pipeline_engine.endpoints import STATE_ORDER, ChatEndpoints
from control_center.backends.engine.chat import thread_contract
from control_center.backends.engine.memory import search_contract
from control_center.backends.engine.work_items import to_work_item
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.protocols import PipelineEngine
from control_center.contract.today import SearchResults
from control_center.contract.work import Thread, ThreadsOverview, WipCount, WorkBoard

RECENT_DAYS = 7
"""How long a resolved thread stays under Recently resolved before it counts as archived.

Stands in for ``work.archive_after_days`` until the ``work.*`` settings are wired (15.8.10).
"""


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
    open_threads: list[tuple[int, datetime, Thread]] = []
    recently_resolved: list[tuple[datetime, Thread]] = []
    archived: list[tuple[datetime, Thread]] = []

    state_index = {s: i for i, s in enumerate(STATE_ORDER)}
    cutoff = now - timedelta(days=RECENT_DAYS)

    for view in views:
        state = view["state"]

        # Skip unknown states (not in STATE_ORDER and not "archived")
        if state not in state_index and state != "archived":
            continue

        if state == "archived":
            # archived state goes to archived list, pass a copy with state="resolved"
            view_copy = {**view, "state": "resolved"}
            thread = thread_contract(view_copy)
            resolved_at = (
                datetime.fromisoformat(view["resolved_at"]) if view.get("resolved_at") else now
            )
            archived.append((resolved_at, thread))
        elif state == "resolved":
            thread = thread_contract(view)
            resolved_at = (
                datetime.fromisoformat(view["resolved_at"]) if view.get("resolved_at") else now
            )
            archived_at = view.get("archived_at")
            if archived_at is None and resolved_at > cutoff:
                recently_resolved.append((resolved_at, thread))
            else:
                archived.append((resolved_at, thread))
        else:
            # Open state
            thread = thread_contract(view)
            last_activity = datetime.fromisoformat(view["last_activity"])
            open_threads.append((state_index[state], last_activity, thread))

    # Sort open by STATE_ORDER index ascending, then last_activity newest first
    open_threads.sort(key=lambda x: (x[0], -x[1].timestamp()))
    open_result = [t[2] for t in open_threads]

    # Sort recently_resolved by resolved_at newest first
    recently_resolved.sort(key=lambda x: x[0], reverse=True)
    recently_resolved_result = [t[1] for t in recently_resolved]

    # Sort archived by resolved_at newest first
    archived.sort(key=lambda x: x[0], reverse=True)
    archived_result = [t[1] for t in archived]

    return ThreadsOverview(
        open=open_result,
        recently_resolved=recently_resolved_result,
        archived=archived_result,
    )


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
        """The inner backend's board, with its threads and work items from the engine.

        ``wip`` counts open items in D4 to D7 against ``lifecycle.WIP_LIMIT``, which the engine
        applies per product (17.10); with one product the two read the same.
        """
        board: WorkBoard = self._inner.work_board()
        answer = self._endpoints.handle(self._uid, {"op": "work.items"})
        if not answer.get("ok"):
            raise ConflictError(str(answer.get("reason") or answer.get("error")))
        summaries = list(answer["items"])
        building = sum(1 for s in summaries if s["stage"] in lifecycle.WIP_STAGES)
        return board.model_copy(
            update={
                "threads": self.threads(),
                "items": [to_work_item(s) for s in summaries],
                "wip": WipCount(in_progress=building, limit=lifecycle.WIP_LIMIT),
            }
        )

    def search(self, query: str) -> SearchResults:
        """Past chats that match ``query`` (15.9.4); other kinds of record are not built yet."""
        answer = self._endpoints.handle(self._uid, {"op": "history.search", "words": query})
        return search_contract(query, answer if answer.get("ok") else None)

    def _command(self, op: str, **fields: Any) -> Thread:
        answer = self._endpoints.handle(self._uid, {"op": op} | fields)
        if not answer.get("ok"):
            reason = str(answer.get("reason") or answer.get("error"))
            raise (NotFoundError if "isn't there" in reason else ConflictError)(reason)
        return thread_contract(answer["thread"])

    def resolve_thread(self, thread_id: str) -> Thread:
        """Resolve a thread (15.8.7); refused while its lead is writing a reply."""
        return self._command("work.resolve", thread=thread_id)

    def reopen_thread(self, thread_id: str) -> Thread:
        """Reopen a resolved or archived thread."""
        return self._command("work.reopen", thread=thread_id)

    def move_thread(self, thread_id: str, lead_id: str) -> Thread:
        """Give an open thread to another lead."""
        return self._command("work.move", thread=thread_id, lead=lead_id)
