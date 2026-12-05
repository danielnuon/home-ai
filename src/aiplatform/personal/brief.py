"""The daily brief's content (spec 20.13, 15.8.9).

``collect`` gathers what the brief shows from ``personal.db`` and from inputs other services
supply (today's calendar events, approvals waiting, threads that need the Owner, items held by
quiet hours). ``brief_render.render`` turns it into Markdown. Neither sends anything; posting at
06:15 is the scheduler's job.
"""

import datetime as dt
import sqlite3
from dataclasses import dataclass, field

from aiplatform.personal.bridge import Event
from aiplatform.personal.store import Records

LOOKAHEAD_DAYS = 7
"""Obligations and bills due within this many days appear (20.13)."""

NUDGE_DAYS = 3
"""A case waiting on the Owner longer than this reappears as a nudge (20.13 [DEFAULT])."""

CLOSED = ("done", "cancelled")
BILL_DOMAIN = "finance"


@dataclass(frozen=True)
class Item:
    """One line of the brief.

    Attributes:
        title: What the line says.
        when: An ISO date or date-time, or None.
        ref: The record, event, approval or thread id it links to.
        domain: The record's domain, or "" for items that have none.
    """

    title: str
    when: str | None
    ref: str
    domain: str = ""


@dataclass(frozen=True)
class Group:
    """Everything in the brief for one principal (20.4: grouped by principal)."""

    principal: str
    display_name: str
    agenda: tuple[Item, ...] = ()
    due_cases: tuple[Item, ...] = ()
    obligations: tuple[Item, ...] = ()
    bills: tuple[Item, ...] = ()
    nudges: tuple[Item, ...] = ()

    def empty(self) -> bool:
        """Whether the group has no items at all."""
        return not (self.agenda or self.due_cases or self.obligations or self.bills or self.nudges)


@dataclass(frozen=True)
class Inputs:
    """What other services hand the brief.

    Attributes:
        today: The brief's date, in the Owner's time zone.
        events: Calendar events from the Mac bridge or connectors.
        calendar_principal: Calendar id to principal id; unmapped calendars belong to the Owner.
        approvals: Approval cards waiting.
        threads: Blocked threads and threads that need the Owner (15.8.9).
        held: Items held overnight by quiet hours.
        away: Away mode: due items and approvals only (7.5).
    """

    today: dt.date
    events: tuple[Event, ...] = ()
    calendar_principal: dict[str, str] = field(default_factory=dict)
    approvals: tuple[Item, ...] = ()
    threads: tuple[Item, ...] = ()
    held: tuple[Item, ...] = ()
    away: bool = False


@dataclass(frozen=True)
class Brief:
    """The daily brief: per-principal groups plus the items that belong to no principal."""

    date: str
    away: bool
    groups: tuple[Group, ...]
    approvals: tuple[Item, ...] = ()
    threads: tuple[Item, ...] = ()
    held: tuple[Item, ...] = ()


def collect(records: Records, inputs: Inputs) -> Brief:
    """Return the daily brief for ``inputs.today``.

    Args:
        records: The personal records store.
        inputs: Events, approvals, threads and held items from other services.

    Returns:
        The brief.
    """
    today = inputs.today
    principals = _principals(records)
    self_id = next((p["id"] for p in principals if p["relationship"] == "self"), None)
    found: dict[str, dict[str, list[Item]]] = {p["id"]: {} for p in principals}

    def add(principal: str, section: str, item: Item) -> None:
        if principal in found:
            found[principal].setdefault(section, []).append(item)

    for case in _open_cases(records):
        for section in _case_sections(case, today):
            add(case["principal"], section, Item(*_case_item(case, section)))
    for principal, item in _obligations(records, today):
        add(principal, "obligations", item)
    for principal, item in _agenda(inputs, self_id):
        add(principal, "agenda", item)
    if inputs.away:
        for sections in found.values():
            for name in ("agenda", "obligations", "nudges"):
                sections.pop(name, None)
    groups = [_group(p, found[p["id"]]) for p in principals]
    return Brief(
        date=today.isoformat(),
        away=inputs.away,
        groups=tuple(g for g in groups if not g.empty()),
        approvals=_sorted(inputs.approvals),
        threads=() if inputs.away else _sorted(inputs.threads),
        held=() if inputs.away else _sorted(inputs.held),
    )


def _sorted(items: "tuple[Item, ...] | list[Item]") -> tuple[Item, ...]:
    return tuple(sorted(items, key=lambda i: (i.when or "", i.title)))


def _obligations(records: Records, today: dt.date) -> list[tuple[str, Item]]:
    horizon = (today + dt.timedelta(days=LOOKAHEAD_DAYS)).isoformat()
    rows = records.conn.execute("SELECT * FROM obligations WHERE next_due IS NOT NULL")
    return [
        (ob["principal"], Item(ob["title"], ob["next_due"], ob["id"], ob["domain"]))
        for ob in rows
        if ob["next_due"][:10] <= horizon
    ]


def _agenda(inputs: Inputs, self_id: str | None) -> list[tuple[str, Item]]:
    found = []
    for event in inputs.events:
        owner = inputs.calendar_principal.get(event.calendar_id, self_id)
        if owner is not None and event.start[:10] == inputs.today.isoformat():
            found.append((owner, Item(event.title, event.start, event.id)))
    return found


def _principals(records: Records) -> list[sqlite3.Row]:
    rows = list(records.conn.execute("SELECT id, display_name, relationship FROM principals"))
    return sorted(rows, key=lambda p: (p["relationship"] != "self", p["display_name"]))


def _open_cases(records: Records) -> list[sqlite3.Row]:
    marks = ", ".join("?" * len(CLOSED))
    sql = f"SELECT * FROM cases WHERE status NOT IN ({marks})"
    return list(records.conn.execute(sql, CLOSED))


def _case_sections(case: sqlite3.Row, today: dt.date) -> list[str]:
    """Return the sections a case belongs in: due_cases or bills, and nudges."""
    sections = []
    due = case["due"][:10] if case["due"] else None
    if due is not None and case["domain"] == BILL_DOMAIN:
        if due <= (today + dt.timedelta(days=LOOKAHEAD_DAYS)).isoformat():
            sections.append("bills")
    elif due is not None and due <= today.isoformat():
        sections.append("due_cases")
    stale = (today - dt.timedelta(days=NUDGE_DAYS)).isoformat()
    if case["status"] == "waiting_on_owner" and case["updated"][:10] <= stale:
        sections.append("nudges")
    return sections


def _case_item(case: sqlite3.Row, section: str) -> tuple[str, str | None, str, str]:
    when = case["updated"] if section == "nudges" else case["due"]
    return case["title"], when, case["id"], case["domain"]


def _group(principal: sqlite3.Row, sections: dict[str, list[Item]]) -> Group:
    return Group(
        principal=principal["id"],
        display_name=principal["display_name"],
        **{name: _sorted(items) for name, items in sections.items()},
    )
