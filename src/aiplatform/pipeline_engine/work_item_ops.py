"""What the engine's ``work.items`` and ``work.item`` ops return to Brain (17.3; decision 235).

Plain dicts of strings, numbers, booleans and lists, so Brain's mapping stays a thin layer. The
ops are registered in ``endpoints.py`` by Claude once these bodies land (slice 11.2).
"""

from typing import Any

from aiplatform.development import lifecycle
from aiplatform.development._stub import not_written
from aiplatform.development.work_items import WorkItem, WorkItems


def item_summary(item: WorkItem) -> dict[str, Any]:
    """One card on Work's board.

    Keys: ``id``, ``product``, ``title``, ``risk_class``, ``state``, ``stage`` (the current
    stage or ``None``), ``stage_lead`` (``lifecycle.STAGE_LEAD`` of the stage, or ``None``),
    ``paused``, ``progress`` (``"<n>/<m>"``: the 1-based position of the stage on the class's
    path and the path's length; ``"0/<m>"`` before D0; ``"<m>/<m>"`` when done) and ``updated``.
    """
    stages = lifecycle.path(item.risk_class)
    m = len(stages)

    if item.state == "done":
        progress = f"{m}/{m}"
    elif item.current_stage is None:
        progress = f"0/{m}"
    else:
        n = stages.index(item.current_stage) + 1
        progress = f"{n}/{m}"

    stage_lead = lifecycle.STAGE_LEAD.get(item.current_stage) if item.current_stage else None

    return {
        "id": item.id,
        "product": item.product,
        "title": item.title,
        "risk_class": item.risk_class,
        "state": item.state,
        "stage": item.current_stage,
        "stage_lead": stage_lead,
        "paused": item.paused,
        "progress": progress,
        "updated": item.updated,
    }


def item_detail(items: WorkItems, work_item_id: str) -> dict[str, Any]:
    """Work's item sheet.

    ``item_summary`` plus ``stages`` (``items.stage_history``), ``gates`` (for each gate that
    closes a stage on the class's path, in order, ``{"gate": g, "status": s}`` with
    ``items.gate_status`` or ``"not_reached"`` when None), ``implementation_allowed`` and
    ``budget_usd`` and ``spent_usd``.

    Args:
        items: The work-item store.
        work_item_id: The item.

    Returns:
        The sheet as a dict.

    Raises:
        KeyError: No such work item.
    """  # noqa: DOC502 raised by the body queue task op2 writes
    _ = (items, work_item_id)
    not_written("op2")
