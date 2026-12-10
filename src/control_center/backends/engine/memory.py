"""Brain's Memory view and past-chat search on the engine (15.9.4, 15.9.7; decision 233).

``EngineMemory`` implements ``ChatMemory`` by calling the engine's ``memory.*`` operations as this
process's user; every answer carries the whole view, which ``overview_contract`` turns into the
contract. ``search_contract`` turns a ``history.search`` answer into Search's "Past chats"
section. The engine enforces every rule (source check, refusals, pins, undo window); this module
only maps.
"""

import os
from typing import Any

from aiplatform.personal.memory import PINNED_MAX
from aiplatform.pipeline_engine.tools import LEADS
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.contract.memory import ForgottenItem, MemoryItem, MemoryKind, MemoryOverview
from control_center.contract.today import SearchResult, SearchResults, SearchSection
from control_center.events import EventBus

PAST_CHATS = "Past chats"
"""The Search section that lists past-chat hits."""

MEMORY_PAGES = ("memory", "chat")
"""The resources that show memory items, told to refresh after a change."""

GONE = "isn't in memory"
"""Words in the engine's refusal for an item that is not there (``GONE_REASON``)."""


def item_contract(
    row: dict[str, Any], threads: dict[str, Any], rows: list[dict[str, Any]]
) -> MemoryItem:
    """One ``memories`` row as the Memory view shows it.

    Field by field (the row's keys are ``memories`` columns):

    - ``id``, ``text``, ``scope``, ``status``, ``source_thread_id``, ``last_used``
      (None stays None), ``use_count``: copied.
    - ``kind``: ``"avoid"`` when the row's kind is ``"avoid"``, else ``"note"``.
    - ``scope_label``: ``SCOPE_LABELS[row["scope"]]``.
    - ``lead_id``: ``row["scope_id"]`` when ``scope == "lead"``, else None.
    - ``principal``: ``"owner"``.
    - ``how``: ``HOW[row["source"]]``.
    - ``pinned``: ``bool(row["pinned"])``.
    - ``source_thread_title`` and ``source_lead_id``: ``threads[tid]["title"]`` and
      ``threads[tid]["lead"]`` when ``tid = row["source_thread_id"]`` is in ``threads``, else None.
    - ``source``: ``"from an import"`` when ``row["source"] == "imported"``, else None.
    - ``saved_at``: ``row["created"]`` (ISO text; pydantic parses it).
    - ``superseded_by``: the ``id`` of the first row in ``rows`` whose ``supersedes_id`` is this
      row's id, else None.

    Args:
        row: The item's row.
        threads: Thread id to ``{"title", "lead"}``, from the engine's answer.
        rows: Every row in the answer, to find what superseded this one.

    Returns:
        The item.
    """
    tid = row["source_thread_id"]
    source_thread_title: str | None = None
    source_lead_id: str | None = None
    if tid is not None and tid in threads:
        source_thread_title = threads[tid]["title"]
        source_lead_id = threads[tid]["lead"]

    kind: MemoryKind = "avoid" if row["kind"] == "avoid" else "note"
    lead_id: str | None = row["scope_id"] if row["scope"] == "lead" else None
    how = HOW[row["source"]]
    source: str | None = "from an import" if row["source"] == "imported" else None

    # Find superseded_by: first row whose supersedes_id matches this row's id
    superseded_by: str | None = None
    for r in rows:
        if r.get("supersedes_id") == row["id"]:
            superseded_by = r["id"]
            break

    return MemoryItem(
        id=row["id"],
        text=row["text"],
        kind=kind,
        scope=row["scope"],
        scope_label=SCOPE_LABELS[row["scope"]],
        lead_id=lead_id,
        principal="owner",
        status=row["status"],
        how=how,  # type: ignore[arg-type]
        pinned=bool(row["pinned"]),
        source_thread_id=row["source_thread_id"],
        source_thread_title=source_thread_title,
        source_lead_id=source_lead_id,
        source=source,
        saved_at=row["created"],
        last_used=row["last_used"],
        use_count=row["use_count"],
        superseded_by=superseded_by,
    )


SCOPE_LABELS = {
    "owner": "Everyone",
    "domain": "One area",
    "space": "One space",
    "product": "One product",
    "idea": "One idea",
    "lead": "One lead only",
}
"""The scope in words, as the Memory view labels it."""

HOW = {
    "owner_said": "said",
    "closing": "said",
    "learned": "learned",
    "imported": "imported",
    "owner_confirmed": "confirmed",
}
"""How an item was saved, by its ``memories.source``."""


def overview_contract(answer: dict[str, Any]) -> MemoryOverview:
    """The engine's ``memory.*`` answer as the Memory view.

    ``items``: ``item_contract(row, answer["threads"], answer["items"])`` for each row of
    ``answer["items"]``, in the engine's order. ``paused``: ``answer["paused"]``. ``pinned_max``:
    ``PINNED_MAX`` from ``aiplatform.personal.memory``. ``forgotten``: one ``ForgottenItem`` per
    entry of ``answer["forgotten"]`` (``id``, ``text``, ``undo_until``), in order.

    Args:
        answer: The engine's answer.

    Returns:
        The view.
    """
    items = [item_contract(row, answer["threads"], answer["items"]) for row in answer["items"]]
    forgotten = [
        ForgottenItem(id=f["id"], text=f["text"], undo_until=f["undo_until"])
        for f in answer["forgotten"]
    ]
    return MemoryOverview(
        items=items,
        paused=answer["paused"],
        pinned_max=PINNED_MAX,
        forgotten=forgotten,
    )


def search_contract(query: str, answer: dict[str, Any] | None) -> SearchResults:
    """Search's answer from the engine's ``history.search`` answer.

    - ``answer`` None or with no hits: ``SearchResults(query=query, answer=None, sections=[])``.
    - Otherwise one ``SearchSection(name=PAST_CHATS, results=[...])``, one ``SearchResult`` per
      hit in order: ``id`` the hit's ``thread``; ``title`` its ``title``; ``meta`` the lead's
      name from ``LEAD_NAMES`` (the raw lead id if unknown), then `` · ``, then the first
      excerpt's ``text`` (just the lead's name when there is no excerpt); ``href``
      ``f"/chat?lead={lead}&thread={thread}"`` (how Brain links a thread).

    Args:
        query: The words searched for.
        answer: The engine's answer, or None when search could not run.

    Returns:
        The results.
    """
    if answer is None or not answer.get("hits"):
        return SearchResults(query=query, answer=None, sections=[])

    hits = answer["hits"]
    results = []
    for hit in hits:
        thread = hit["thread"]
        lead = hit["lead"]
        title = hit["title"]
        lead_name = LEAD_NAMES.get(lead, lead)
        excerpts = hit.get("excerpts")
        meta = f"{lead_name} · {excerpts[0]['text']}" if excerpts else lead_name
        href = f"/chat?lead={lead}&thread={thread}"
        results.append(SearchResult(id=thread, title=title, meta=meta, href=href))

    return SearchResults(
        query=query, answer=None, sections=[SearchSection(name=PAST_CHATS, results=results)]
    )


LEAD_NAMES = {lead_id: lead.name for lead_id, lead in LEADS.items()}
"""Lead ids and their names, for a hit's meta line."""


class EngineMemory:
    """The Memory view on the engine. Implements ``ChatMemory``."""

    def __init__(self, endpoints: Any, bus: EventBus) -> None:
        """Call ``endpoints`` (``ChatEndpoints``) as this process's user; publish on ``bus``."""
        self._endpoints = endpoints
        self._bus = bus
        self._uid = os.getuid()

    def _call(self, op: str, changed: bool = True, **fields: Any) -> MemoryOverview:
        answer = self._endpoints.handle(self._uid, {"op": op} | fields)
        if not answer.get("ok"):
            reason = str(answer.get("reason") or answer.get("error"))
            raise (NotFoundError if GONE in reason else ConflictError)(reason)
        if changed:
            self._bus.changed(*MEMORY_PAGES)
        return overview_contract(answer)

    def overview(self) -> MemoryOverview:
        """Every item, whether memory is paused, and the forgets still undoable."""
        return self._call("memory.list", changed=False)

    def add(self, text: str, kind: MemoryKind = "avoid") -> MemoryOverview:
        """Add a note from the view."""
        return self._call("memory.add", text=text, kind=kind)

    def edit(self, item_id: str, text: str | None, pinned: bool | None) -> MemoryOverview:
        """Change an item's text, or pin or unpin it."""
        return self._call("memory.edit", id=item_id, text=text, pinned=pinned)

    def forget(self, item_id: str) -> MemoryOverview:
        """Forget an item; it can be brought back for ten minutes."""
        return self._call("memory.forget", id=item_id)

    def restore(self, item_id: str) -> MemoryOverview:
        """Undo a forget while it can still be undone."""
        return self._call("memory.restore", id=item_id)

    def confirm(self, item_id: str) -> MemoryOverview:
        """Confirm a proposed item."""
        return self._call("memory.confirm", id=item_id)

    def dismiss(self, item_id: str) -> MemoryOverview:
        """Turn down a proposed item."""
        return self._call("memory.dismiss", id=item_id)

    def set_paused(self, paused: bool) -> MemoryOverview:
        """Pause or resume memory."""
        return self._call("memory.pause", paused=paused)
