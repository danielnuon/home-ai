"""The weekly personal review's content (spec 20.13), Sunday 18:00.

``collect_weekly`` gathers stale cases, upcoming renewals, open leads and the routing or
categorization rules still waiting for the Owner to confirm. Budget status needs the budget
records of 20.9, which are not built yet, so the review says so rather than showing a figure
(decision 222: unbuilt features are flagged, never mocked). Like the daily brief it only reads
``personal.db``; filing and posting are the scheduler's job.
"""

import datetime as dt
import sqlite3
from dataclasses import dataclass

from aiplatform.personal.brief import Item
from aiplatform.personal.store import Records

STALE_DAYS = 14
"""An open case not updated for this many days is stale (20.13 [DEFAULT])."""

RENEWAL_DAYS = 30
"""Warranties and documents that end within this many days are upcoming renewals."""

CLOSED_LEADS = ("won", "lost", "closed")
"""Lead statuses that are no longer open; any other status counts as open."""

BUDGET_NOT_BUILT = "Budget status is not built yet (spec 20.9)."


@dataclass(frozen=True)
class WeeklyReview:
    """The weekly review for the week ending on ``date``.

    Attributes:
        date: The review's date (a Sunday in practice), ISO.
        stale_cases: Open cases with no update for ``STALE_DAYS``; ``when`` is the last update.
        renewals: Asset warranties and document expiries within ``RENEWAL_DAYS``, and already
            past but within the last ``RENEWAL_DAYS``; ``when`` is the end date.
        leads: Open leads; ``when`` is the last update.
        rules_to_confirm: Rules with ``confirmed = 0``; ``when`` is when they were created.
        budget: One line on budget status.
    """

    date: str
    stale_cases: tuple[Item, ...] = ()
    renewals: tuple[Item, ...] = ()
    leads: tuple[Item, ...] = ()
    rules_to_confirm: tuple[Item, ...] = ()
    budget: str = BUDGET_NOT_BUILT


def collect_weekly(records: Records, today: dt.date) -> WeeklyReview:
    """Return the weekly review for ``today``.

    Each section is sorted by ``when`` (``None`` first), then title, as the daily brief does.

    Args:
        records: The personal records store.
        today: The review's date in the Owner's time zone.

    Returns:
        The review.
    """
    return WeeklyReview(
        date=today.isoformat(),
        stale_cases=_by_when(stale_cases(records.conn, today)),
        renewals=_by_when(renewals(records.conn, today)),
        leads=_by_when(open_leads(records.conn)),
        rules_to_confirm=_by_when(rules_to_confirm(records.conn)),
    )


def _by_when(items: list[Item]) -> tuple[Item, ...]:
    return tuple(sorted(items, key=lambda i: (i.when or "", i.title)))


def stale_cases(conn: sqlite3.Connection, today: dt.date) -> list[Item]:
    """Open cases whose ``updated`` date is on or before the cutoff.

    Open means a status not in ``aiplatform.personal.brief.CLOSED`` (import it).

    The cutoff is ``today - STALE_DAYS`` days; compare ``updated[:10]`` with it as ISO text.
    Each item is ``Item(title, updated, id, domain)``.

    Args:
        conn: ``personal.db``, rows as ``sqlite3.Row``.
        today: The review's date.

    Returns:
        The items, unsorted.
    """
    from aiplatform.personal.brief import CLOSED

    cutoff = (today - dt.timedelta(days=STALE_DAYS)).isoformat()
    marks = ", ".join("?" * len(CLOSED))
    sql = (
        "SELECT title, updated, id, domain FROM cases "
        "WHERE status NOT IN (" + marks + ") "
        "AND SUBSTR(updated, 1, 10) <= ?"
    )
    rows = conn.execute(sql, (*CLOSED, cutoff)).fetchall()
    return [Item(r["title"], r["updated"], r["id"], r["domain"]) for r in rows]


def renewals(conn: sqlite3.Connection, today: dt.date) -> list[Item]:
    """Warranties and document expiries from ``today - RENEWAL_DAYS`` to ``today + RENEWAL_DAYS``.

    Both ends are inclusive and compared on the date part (``[:10]``). Assets with a
    ``warranty_end`` give ``Item(f"{name} warranty ends", warranty_end, id, domain)``; documents
    with ``expires`` give ``Item(f"{kind or 'Document'} expires", expires, id, domain)``. Rows
    whose date is NULL are left out.

    Args:
        conn: ``personal.db``, rows as ``sqlite3.Row``.
        today: The review's date.

    Returns:
        The items, unsorted.
    """
    low = (today - dt.timedelta(days=RENEWAL_DAYS)).isoformat()
    high = (today + dt.timedelta(days=RENEWAL_DAYS)).isoformat()
    items: list[Item] = []
    for r in conn.execute(
        "SELECT name, warranty_end, id, domain FROM assets "
        "WHERE warranty_end IS NOT NULL "
        "AND SUBSTR(warranty_end, 1, 10) >= ? "
        "AND SUBSTR(warranty_end, 1, 10) <= ?",
        (low, high),
    ).fetchall():
        items.append(Item(f"{r['name']} warranty ends", r["warranty_end"], r["id"], r["domain"]))
    for r in conn.execute(
        "SELECT kind, expires, id, domain FROM documents "
        "WHERE expires IS NOT NULL "
        "AND SUBSTR(expires, 1, 10) >= ? "
        "AND SUBSTR(expires, 1, 10) <= ?",
        (low, high),
    ).fetchall():
        kind = r["kind"] if r["kind"] is not None else "Document"
        items.append(Item(f"{kind} expires", r["expires"], r["id"], r["domain"]))
    return items


def open_leads(conn: sqlite3.Connection) -> list[Item]:
    """Leads still open, as ``Item(name, updated, id, domain)``.

    A lead is open when its ``status``, lower-cased, is not in ``CLOSED_LEADS``.

    Args:
        conn: ``personal.db``, rows as ``sqlite3.Row``.

    Returns:
        The items, unsorted.
    """
    marks = ", ".join("?" * len(CLOSED_LEADS))
    sql = f"SELECT name, updated, id, domain FROM leads WHERE LOWER(status) NOT IN ({marks})"
    rows = conn.execute(sql, CLOSED_LEADS).fetchall()
    return [Item(r["name"], r["updated"], r["id"], r["domain"]) for r in rows]


def rules_to_confirm(conn: sqlite3.Connection) -> list[Item]:
    """Rules with ``confirmed = 0``, as ``Item(f"{kind} rule from {source}", created, id)``.

    Args:
        conn: ``personal.db``, rows as ``sqlite3.Row``.

    Returns:
        The items, unsorted.
    """
    rows = conn.execute(
        "SELECT kind, source, created, id FROM rules WHERE confirmed = 0"
    ).fetchall()
    return [Item(f"{r['kind']} rule from {r['source']}", r["created"], r["id"]) for r in rows]


SECTIONS = (
    ("stale_cases", "Stale cases"),
    ("renewals", "Upcoming renewals"),
    ("leads", "Open leads"),
    ("rules_to_confirm", "Rules to confirm"),
)
"""The review's sections in order, with their headings."""


def render_weekly(review: WeeklyReview) -> str:
    """Return the review as Markdown.

    The first line is ``# Weekly review, <date>``. Then, for each of ``SECTIONS`` in order, a
    blank line, ``## <heading>``, and one ``brief_render.line(item)`` per item, or the line
    ``Nothing.`` when the section is empty (SK-PO-04: an empty section is stated as empty).
    Then a blank line, ``## Budget`` and ``review.budget`` passed through ``brief_render.clean``.
    The text ends with one newline.

    Args:
        review: The collected review.

    Returns:
        The Markdown.
    """
    from aiplatform.personal.brief_render import clean, line

    parts = [f"# Weekly review, {review.date}"]
    for attr, heading in SECTIONS:
        items = getattr(review, attr)
        parts.append("")
        parts.append(f"## {heading}")
        if items:
            parts.extend(line(item) for item in items)
        else:
            parts.append("Nothing.")
    parts.append("")
    parts.append("## Budget")
    parts.append(clean(review.budget))
    return "\n".join(parts) + "\n"


def weekly_summary(review: WeeklyReview) -> str:
    """Return a one-line summary, e.g. ``"2 stale cases, 1 renewal, 0 leads, 3 rules to confirm"``.

    Use the singular noun when a count is 1 (``case``, ``renewal``, ``lead``, ``rule``).

    Args:
        review: The collected review.

    Returns:
        The summary.
    """
    counts = [
        (len(review.stale_cases), "stale case", "stale cases"),
        (len(review.renewals), "renewal", "renewals"),
        (len(review.leads), "lead", "leads"),
        (len(review.rules_to_confirm), "rule to confirm", "rules to confirm"),
    ]
    parts = []
    for count, singular, plural in counts:
        if count == 1:
            parts.append(f"{count} {singular}")
        else:
            parts.append(f"{count} {plural}")
    return ", ".join(parts)
