"""Brain's Work cards from the engine's ``work.items`` answer (spec 7.10, 17.3; decision 236).

The engine returns ``work_item_ops.item_summary`` dicts. This maps one to the ``WorkItem``
status card. Fields the engine does not know yet (ETA, cost, employee state) get the neutral
values named below, never invented figures (decision 222: no mock data in the installed Brain).
"""

from collections.abc import Mapping
from typing import Any

from aiplatform.development import lifecycle
from aiplatform.development._stub import not_written
from control_center.contract.common import StatusLabel
from control_center.contract.work import Stage, WorkItem

STATE_STATUS: dict[str, tuple[str, str]] = {
    "active": ("in_progress", "In progress"),
    "blocked": ("problem", "Blocked"),
    "done": ("healthy", "Done"),
    "cancelled": ("neutral", "Cancelled"),
}
"""Card status and label per ``work_items.state``; paused shows ``("attention", "Paused")``."""


def stage_rail(risk_class: str, stage: str | None, state: str) -> list[Stage]:
    """The card's stage rail: every stage of ``lifecycle.path(risk_class)`` in order.

    Stages before ``stage`` are ``done``, ``stage`` itself is ``current`` and later ones are
    ``todo``. Before D0 (``stage`` None) all are ``todo``; when ``state`` is ``done`` all are
    ``done``.
    """
    path = lifecycle.path(risk_class)
    if state == "done":
        return [Stage(code=code, state="done") for code in path]
    if stage is None:
        return [Stage(code=code, state="todo") for code in path]
    stage_index = path.index(stage)
    result = []
    for i, code in enumerate(path):
        if i < stage_index:
            result.append(Stage(code=code, state="done"))
        elif i == stage_index:
            result.append(Stage(code=code, state="current"))
        else:
            result.append(Stage(code=code, state="todo"))
    return result


def to_work_item(summary: Mapping[str, Any]) -> WorkItem:
    """One Work card from an ``item_summary`` dict.

    ``id``, ``title``, ``paused`` and ``product_id`` (from ``product``) are copied; ``risk`` is
    ``risk_class``; ``status`` is ``StatusLabel`` from ``STATE_STATUS`` (``("attention",
    "Paused")`` when paused and active); ``stages`` is ``stage_rail``; ``progress`` is the
    ``"<n>/<m>"`` string as a float ``n / m`` rounded to 2 places; ``employee_name`` is
    ``stage_lead`` or ``""``; ``department`` is ``"engineering"``; ``employee_state`` is
    ``"waiting"`` when paused, ``"blocked"`` when blocked, otherwise ``"idle"``; ``now`` is
    ``"<stage> <lifecycle stage lead>"`` such as ``"D2 ARC-1"`` (``""`` before D0);
    ``eta`` is ``""``; ``cost_usd`` is ``0.0``; ``waiting_on_owner`` is True only for an
    active item at D0 (lite G1 waits on the Owner).
    """
    _ = (summary, lifecycle, STATE_STATUS, StatusLabel, WorkItem)
    not_written("bw2")
