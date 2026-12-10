"""Work item operations for the pipeline engine.

Phase 11, decision 235.
"""

from aiplatform.development import lifecycle
from aiplatform.development.work_items import WorkItems


def _not_written() -> None:
    """Placeholder for unimplemented operations."""
    raise NotImplementedError("not written")


def item_summary(items: WorkItems, work_item_id: str) -> dict[str, str | bool | None]:
    """Return a summary dict for Work's board.

    The dict has exactly these keys:

    - ``stage``: the current stage name, or ``None`` before D0.
    - ``stage_lead``: the role leading the current stage, or ``None`` before D0.
    - ``progress``: ``"completed/total"`` where *completed* counts done stages plus the
      currently running one, and *total* is the number of stages on the item's path.
    - ``paused``: whether the item is paused.
    - ``state``: the work item's state.

    Args:
        items: The WorkItems instance.
        work_item_id: The work item to summarise.

    Returns:
        The summary dict.
    """
    item = items.get(work_item_id)
    stage = item.current_stage
    stage_lead = lifecycle.STAGE_LEAD.get(stage) if stage else None
    path = lifecycle.path(item.risk_class)
    total = len(path)

    rows = items.stage_history(work_item_id)
    completed = sum(1 for r in rows if r["status"] == "done")
    if stage and item.state == "active":
        completed += 1

    progress = f"{completed}/{total}"

    return {
        "stage": stage,
        "stage_lead": stage_lead,
        "progress": progress,
        "paused": item.paused,
        "state": item.state,
    }
