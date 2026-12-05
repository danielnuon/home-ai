"""The daily brief's content (spec 20.13, 15.8.9).

``collect`` gathers what the brief shows from ``personal.db`` and from inputs other services
supply (today's calendar events, approvals waiting, threads that need the Owner, items held by
quiet hours). ``brief_render.render`` turns it into Markdown. Neither sends anything; posting at
06:15 is the scheduler's job.
"""

import datetime as dt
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
    raise NotImplementedError
