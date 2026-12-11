"""Brain's Work cards from the engine's ``work.items`` answer (spec 7.10, 17.3; decision 236).

The engine returns ``work_item_ops.item_summary`` dicts. This maps one to the ``WorkItem``
status card. Fields the engine does not know yet (ETA, cost, employee state) get the neutral
values named below, never invented figures (decision 222: no mock data in the installed Brain).
"""

from collections.abc import Mapping
from typing import Any

from aiplatform.development import lifecycle
from control_center.contract.common import StatusLabel
from control_center.contract.work import GateCheck, Stage, StageEvent, WorkItem, WorkItemDetail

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
    id_ = summary["id"]
    title = summary["title"]
    paused = summary["paused"]
    product_id = summary["product"]
    risk_class = summary["risk_class"]
    state = summary["state"]
    stage = summary["stage"]
    stage_lead = summary["stage_lead"]
    progress_str = summary["progress"]

    # Status: if paused and active, use attention/Paused; otherwise use STATE_STATUS
    if paused and state == "active":
        status = StatusLabel(status="attention", label="Paused")
    else:
        status_key = state
        status_status, status_label = STATE_STATUS[status_key]
        status = StatusLabel(status=status_status, label=status_label)  # type: ignore[arg-type]

    # Stages
    stages = stage_rail(risk_class, stage, state)

    # Progress: parse "<n>/<m>" and compute n/m rounded to 2 places
    n_str, m_str = progress_str.split("/")
    n = int(n_str)
    m = int(m_str)
    progress = round(n / m, 2) if m != 0 else 0.0

    # Employee name
    employee_name = stage_lead if stage_lead else ""

    # Employee state
    if paused:
        employee_state = "waiting"
    elif state == "blocked":
        employee_state = "blocked"
    else:
        employee_state = "idle"

    # Now: "<stage> <stage_lead>" or "" before D0
    now = f"{stage} {stage_lead}" if stage is not None and stage_lead is not None else ""

    # Waiting on owner: lite G1 waits on the Owner while an active item sits at D0
    waiting_on_owner = state == "active" and stage == "D0"

    return WorkItem(
        id=id_,
        title=title,
        risk=risk_class,
        status=status,
        stages=stages,
        progress=progress,
        employee_name=employee_name,
        department="engineering",
        employee_state=employee_state,  # type: ignore[arg-type]
        now=now,
        eta="",
        cost_usd=0.0,
        waiting_on_owner=waiting_on_owner,
        paused=paused,
        product_id=product_id,
    )


GATE_NAMES: dict[str, str] = {
    "G1": "Scope and handoff",
    "G2": "Plan",
    "G3": "Design",
    "G4": "Test readiness",
    "G5a": "Automated checks",
    "G5b": "Review",
    "G6": "Validation and merge",
    "G7": "Release",
    "G8": "Post-release review",
}
"""Each gate's name on the item page (spec 17.3, the D0 to D10 table)."""

GATE_STATE: dict[str, tuple[str, str]] = {
    "passed": ("passed", "Passed"),
    "failed": ("waiting", "Returned for rework"),
    "pending": ("waiting", "Waiting for evidence"),
    "not_reached": ("todo", ""),
}
"""``GateCheck`` state and note per ``item_detail`` gate status."""

STAGE_TEXT: dict[str, str] = {
    "running": "Started",
    "done": "Finished",
    "returned": "Returned",
}
"""``StageEvent`` text per ``stages.status``, followed by the stage's role."""


def to_item_detail(detail: Mapping[str, Any]) -> WorkItemDetail:
    """Map one ``work_item_ops.item_detail`` dict to Brain's ``WorkItemDetail``.

    ``item`` is ``to_work_item(detail)``. ``history`` has one ``StageEvent`` per entry of
    ``detail["stages"]``, in order: ``code`` is the entry's ``stage``, ``text`` is
    ``"<STAGE_TEXT[status]> by <role>"`` such as ``"Started by GOV-3"``, ``when`` is ``started``
    when ``status`` is ``running`` and otherwise ``finished`` (``started`` when ``finished`` is
    None). ``gates`` has one ``GateCheck`` per entry of ``detail["gates"]``, in order: ``code``
    is the gate, ``name`` is ``GATE_NAMES[gate]``, ``state`` and ``note`` come from
    ``GATE_STATE[status]``, except that the gate closing the current stage
    (``lifecycle.GATE_AFTER.get(detail["stage"])``) while ``not_reached`` takes
    ``GATE_STATE["pending"]``: it is the one the item waits on. ``product`` and ``review`` are
    None and ``diff`` and ``transcripts`` are empty: the engine does not send them yet (decision
    222: no invented data). An unknown stage status or gate status raises ``KeyError``.

    Args:
        detail: The engine's item sheet.

    Returns:
        The item page.

    Raises:
        KeyError: An unknown stage or gate status.
    """  # noqa: DOC502 raised by the lookups the body does
    # Build history from stages
    history: list[StageEvent] = []
    for s in detail["stages"]:
        status = s["status"]
        text = f"{STAGE_TEXT[status]} by {s['role']}"
        when = s["started"] if status == "running" else (s["finished"] or s["started"])
        history.append(StageEvent(code=s["stage"], text=text, when=when))

    # Build gates
    current_stage = detail.get("stage")
    closing_gate = lifecycle.GATE_AFTER.get(current_stage) if current_stage else None
    gates: list[GateCheck] = []
    for g in detail["gates"]:
        gate = g["gate"]
        status = g["status"]
        state, note = GATE_STATE[status]
        # The gate closing the current stage, if not_reached, uses pending
        if gate == closing_gate and status == "not_reached":
            state, note = GATE_STATE["pending"]
        gates.append(GateCheck(code=gate, name=GATE_NAMES[gate], state=state, note=note))  # type: ignore[arg-type]

    return WorkItemDetail(
        item=to_work_item(detail),
        product=None,
        history=history,
        gates=gates,
        review=None,
        diff=[],
        transcripts=[],
    )
