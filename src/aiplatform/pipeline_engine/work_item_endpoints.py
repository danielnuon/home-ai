"""Brain's operations on development work items (7.2, 7.10, 17.3; slice 11.2, decision 236).

Served to Brain's user only, through ``ChatEndpoints.serve``. Reads return the shapes in
``work_item_ops``; Owner commands return only the item id, and Brain reads the item again.
Every command is audited as ``owner_command``. A new item is a direct request (17.1): it starts
at D0 and waits there for the lite G1, which only the gate can pass, so nothing here can move an
item past a gate. Every call holds the engine store's lock, because both share one connection.
"""

import threading
from collections.abc import Callable
from typing import Any

from aiplatform.audit_logger.client import AuditSink
from aiplatform.development import lifecycle
from aiplatform.development.forge import SLUG
from aiplatform.development.work_items import GateError, WorkItems
from aiplatform.pipeline_engine.endpoints import EndpointError
from aiplatform.pipeline_engine.work_item_ops import item_detail, item_summary

type Json = dict[str, Any]

MAX_TITLE = 200
"""Longest title a new work item may have, in characters."""


class WorkItemOps:
    """``work.items``, ``work.item`` and the Owner's work-item commands."""

    def __init__(self, items: WorkItems, lock: threading.RLock, audit: AuditSink) -> None:
        """Serve ``items``; ``lock`` is the engine store's lock (shared connection)."""
        self.items = items
        self.lock = lock
        self.audit = audit

    def ops(self) -> dict[str, Callable[[Json], Json]]:
        """The operations, by name, for ``ChatEndpoints`` to serve to Brain."""
        return {
            "work.items": self._list,
            "work.item": self._detail,
            "work.item.new": self._new,
            "work.item.pause": lambda r: self._command(r, "pause"),
            "work.item.resume": lambda r: self._command(r, "resume"),
            "work.item.cancel": lambda r: self._command(r, "cancel"),
        }

    def _list(self, request: Json) -> Json:
        product = request.get("product")
        with self.lock:
            rows = self.items.list_items(
                product=str(product) if product else None,
                include_closed=bool(request.get("include_closed", False)),
            )
            return {"items": [item_summary(item) for item in rows]}

    def _detail(self, request: Json) -> Json:
        with self.lock:
            return {"item": item_detail(self.items, str(request.get("id", "")))}

    def _new(self, request: Json) -> Json:
        product = str(request.get("product", ""))
        title = str(request.get("title", "")).strip()
        risk = str(request.get("risk_class", ""))
        if not SLUG.fullmatch(product) or "--" in product or product.endswith("-"):
            raise EndpointError("That isn't a product name.")
        if not title or len(title) > MAX_TITLE:
            raise EndpointError(f"Give the work item a title of 1 to {MAX_TITLE} characters.")
        if risk not in lifecycle.ACCEPTED_CLASSES:
            raise EndpointError("Only R0 and R1 work items are accepted until Phase 13.")
        with self.lock:
            work_item_id = self.items.create(product, title, "direct", risk)
            self.items.advance(work_item_id)
        self.audit.emit(
            {"event": "owner_command", "command": "work_item.new", "work_item": work_item_id}
        )
        return {"id": work_item_id}

    def _command(self, request: Json, command: str) -> Json:
        work_item_id = str(request.get("id", ""))
        with self.lock:
            try:
                if command == "cancel":
                    self.items.cancel(work_item_id)
                else:
                    self.items.set_paused(work_item_id, command == "pause")
            except KeyError:
                raise EndpointError("That work item isn't there.") from None
            except GateError as exc:
                raise EndpointError(str(exc)) from None
        self.audit.emit(
            {"event": "owner_command", "command": f"work_item.{command}", "work_item": work_item_id}
        )
        return {"id": work_item_id}
