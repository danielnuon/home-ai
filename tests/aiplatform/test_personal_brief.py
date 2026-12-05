"""Tests for the daily brief's collect step (spec 20.13)."""

import datetime as dt
import sqlite3

import pytest

from aiplatform.personal.bridge import Event
from aiplatform.personal.brief import BILL_DOMAIN, NUDGE_DAYS, Brief, Inputs, Item, collect
from aiplatform.personal.store import Records, migrate

TODAY = dt.date(2026, 12, 5)
OLD = "2026-11-01T00:00:00Z"


def day(offset: int) -> str:
    """The date ``offset`` days from TODAY, as stored (with a time part)."""
    return (TODAY + dt.timedelta(days=offset)).isoformat() + "T00:00:00Z"


def empty_store() -> Records:
    """A migrated in-memory store with no principals."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    return Records(conn)


def principal(records: Records, pid: str, name: str, relationship: str = "parent") -> None:
    """Insert a principal."""
    records.insert(
        "principals", {"id": pid, "display_name": name, "relationship": relationship}, actor="t"
    )


def case(records: Records, title: str, due: str | None, **kw: str) -> str:
    """Insert a case for Me in domain legal unless ``kw`` says otherwise."""
    values = {"domain": "legal", "principal": "me", "status": "open", "updated": OLD} | kw
    values |= {"title": title, "due": due, "source": "owner", "created": OLD}
    return records.insert("cases", values, actor="t")


def obligation(records: Records, title: str, next_due: str | None, who: str = "me") -> str:
    """Insert an obligation."""
    values = {"domain": "home", "principal": who, "title": title, "next_due": next_due}
    return records.insert("obligations", values | {"rule": "FREQ=YEARLY"}, actor="t")


def event(eid: str, start: str, calendar: str = "cal-me") -> Event:
    """A calendar event starting at ``start``."""
    return Event(eid, calendar, f"Event {eid}", start, start)


@pytest.fixture
def records() -> Records:
    """A store with principals me (self, "Me") and mom (parent, "Mom")."""
    recs = empty_store()
    principal(recs, "me", "Me", "self")
    principal(recs, "mom", "Mom")
    return recs


def titles(items: tuple[Item, ...]) -> list[str]:
    """The titles of ``items`` in order."""
    return [i.title for i in items]


def test_empty_store() -> None:
    """A store with nothing in it gives an empty brief."""
    assert collect(empty_store(), Inputs(TODAY)) == Brief("2026-12-05", False, ())


def test_principal_order_self_first_then_by_name() -> None:
    """Self comes first even when its name sorts last; parents follow by name."""
    recs = empty_store()
    principal(recs, "me", "Zebra", "self")
    principal(recs, "mom", "Mom")
    principal(recs, "aunt", "Aunt")
    for who in ("mom", "aunt", "me"):
        case(recs, f"Task {who}", day(0), principal=who)
    brief = collect(recs, Inputs(TODAY))
    assert [g.principal for g in brief.groups] == ["me", "aunt", "mom"]
    assert [g.display_name for g in brief.groups] == ["Zebra", "Aunt", "Mom"]


def test_due_cases_edges(records: Records) -> None:
    """Due today or earlier is in; tomorrow, no due date, done and cancelled are out."""
    ref = case(records, "Today", day(0))
    case(records, "Overdue", day(-3))
    case(records, "Late tonight", TODAY.isoformat() + "T23:30:00Z")
    case(records, "Tomorrow", day(1))
    case(records, "No due", None)
    case(records, "Done", day(0), status="done")
    case(records, "Cancelled", day(0), status="cancelled")
    (group,) = collect(records, Inputs(TODAY)).groups
    assert titles(group.due_cases) == ["Overdue", "Today", "Late tonight"]
    assert Item("Today", day(0), ref, "legal") in group.due_cases
    assert group.bills == ()


def test_bills_edges(records: Records) -> None:
    """Bills due through day 7 (overdue included) are in; day 8 and paid bills are out."""
    case(records, "Day 7", day(7), domain=BILL_DOMAIN)
    case(records, "Day 8", day(8), domain=BILL_DOMAIN)
    case(records, "Overdue", day(-1), domain=BILL_DOMAIN)
    case(records, "Paid", day(0), domain=BILL_DOMAIN, status="done")
    case(records, "Undated", None, domain=BILL_DOMAIN)
    (group,) = collect(records, Inputs(TODAY)).groups
    assert titles(group.bills) == ["Overdue", "Day 7"]
    assert group.due_cases == ()


def test_obligations_edges(records: Records) -> None:
    """Overdue and day-7 obligations are in; day 8 and no next_due are out."""
    obligation(records, "Overdue", day(-4))
    obligation(records, "Day 7", day(7))
    obligation(records, "Day 8", day(8))
    obligation(records, "Never", None)
    obligation(records, "Mom's", day(1), who="mom")
    me, mom = collect(records, Inputs(TODAY)).groups
    assert titles(me.obligations) == ["Overdue", "Day 7"]
    assert titles(mom.obligations) == ["Mom's"]


def test_nudges_edges(records: Records) -> None:
    """Waiting on the Owner for 3 days is a nudge, 2 days is not, and open cases never are."""
    ref = case(records, "Three", None, status="waiting_on_owner", updated=day(-NUDGE_DAYS))
    case(records, "Two", None, status="waiting_on_owner", updated=day(-2))
    case(records, "Old open", None, updated=day(-30))
    (group,) = collect(records, Inputs(TODAY)).groups
    assert group.nudges == (Item("Three", day(-NUDGE_DAYS), ref, "legal"),)


def test_waiting_case_due_today_is_due_and_a_nudge(records: Records) -> None:
    """A case can be both due and a nudge."""
    case(records, "Both", day(0), status="waiting_on_owner", updated=day(-5))
    (group,) = collect(records, Inputs(TODAY)).groups
    assert titles(group.due_cases) == titles(group.nudges) == ["Both"]


def test_agenda_mapping(records: Records) -> None:
    """Today's events go to the mapped principal or to Me; tomorrow's are left out."""
    events = (
        event("mom1", "2026-12-05T10:00:00", "cal-mom"),
        event("me2", "2026-12-05T14:00:00"),
        event("me1", "2026-12-05T08:00:00"),
        event("next", "2026-12-06T10:00:00"),
    )
    me, mom = collect(records, Inputs(TODAY, events, {"cal-mom": "mom"})).groups
    assert titles(me.agenda) == ["Event me1", "Event me2"]
    assert mom.agenda == (Item("Event mom1", "2026-12-05T10:00:00", "mom1"),)


def test_unmapped_event_without_self_is_skipped() -> None:
    """With no self principal an unmapped event goes nowhere."""
    recs = empty_store()
    principal(recs, "mom", "Mom")
    assert collect(recs, Inputs(TODAY, (event("x", "2026-12-05T10:00:00"),))).groups == ()


def test_event_mapped_to_unknown_principal_is_skipped(records: Records) -> None:
    """A calendar mapped to a principal that does not exist adds nothing."""
    inputs = Inputs(TODAY, (event("x", "2026-12-05T10:00:00", "c"),), {"c": "ghost"})
    assert collect(records, inputs).groups == ()


def test_empty_groups_left_out(records: Records) -> None:
    """Only principals with items get a group."""
    case(records, "Task", day(0), principal="mom")
    assert [g.principal for g in collect(records, Inputs(TODAY)).groups] == ["mom"]


def test_away_mode(records: Records) -> None:
    """Away keeps due items and approvals and drops everything else."""
    case(records, "Due", day(0))
    case(records, "Bill", day(7), domain=BILL_DOMAIN)
    case(records, "Nudge", None, status="waiting_on_owner", updated=day(-9))
    obligation(records, "Filter", day(1))
    obligation(records, "Mom only", day(1), who="mom")
    inputs = Inputs(
        TODAY,
        (event("e", "2026-12-05T10:00:00"),),
        approvals=(Item("Approve", None, "a1"),),
        threads=(Item("Thread", None, "t1"),),
        held=(Item("Held", None, "h1"),),
        away=True,
    )
    brief = collect(records, inputs)
    (group,) = brief.groups
    assert (titles(group.due_cases), titles(group.bills)) == (["Due"], ["Bill"])
    assert group.agenda == group.obligations == group.nudges == ()
    assert brief.away is True
    assert (titles(brief.approvals), brief.threads, brief.held) == (["Approve"], (), ())


def test_extras_pass_through_sorted(records: Records) -> None:
    """Approvals, threads and held items are kept and sorted by when, then title."""
    approvals = (Item("B", "2026-12-05", "b"), Item("A", "2026-12-05", "a"), Item("C", None, "c"))
    brief = collect(records, Inputs(TODAY, approvals=approvals, threads=approvals, held=approvals))
    assert titles(brief.approvals) == titles(brief.threads) == titles(brief.held) == ["C", "A", "B"]


def test_items_sorted_by_when_then_title(records: Records) -> None:
    """Items sort by date first, then by title."""
    case(records, "Zebra", day(0))
    case(records, "Alpha", day(0))
    case(records, "Mid", day(-1))
    (group,) = collect(records, Inputs(TODAY)).groups
    assert titles(group.due_cases) == ["Mid", "Alpha", "Zebra"]
