"""The brief's side of the vault service's `brief.extras`.

Another task connects it.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from pathlib import Path

from aiplatform import ipc
from aiplatform.aivault.client import DEFAULT_SOCKET
from aiplatform.personal.brief import Brief, Group, Item
from aiplatform.personal.weekly import WeeklyReview

EXTRAS_DOWN = Item(
    "The vault did not send its reminders and warranty dates",
    None,
    "vault-extras",
)
"""Signal that the vault failed to send its extras."""


@dataclasses.dataclass(frozen=True)
class Extras:
    """Reminders and warranty dates from the vault.

    Attributes:
        nudges: Reminder items from the vault.
        renewals: Warranty-end items from the vault.
    """

    nudges: tuple[Item, ...] = ()
    renewals: tuple[Item, ...] = ()


def _validate_entry(entry: object) -> bool:  # noqa: PLR0911
    """Return True if *entry* is a valid extras dict."""
    if not isinstance(entry, dict):
        return False
    for key in ("rel", "title", "area", "when"):
        if key not in entry:
            return False
    rel = entry["rel"]
    title = entry["title"]
    if not isinstance(rel, str) or not rel:
        return False
    if not isinstance(title, str) or not title:
        return False
    area = entry["area"]
    if not isinstance(area, str):
        return False
    when = entry["when"]
    if not isinstance(when, str):
        return False
    try:
        parsed = dt.date.fromisoformat(when)
    except (ValueError, TypeError):
        return False
    if parsed.isoformat() != when:
        return False
    cls = entry.get("cls")
    return cls in ("public", "internal")


def _make_item(entry: dict[str, str], entry_type: str) -> Item:
    """Build an Item from a validated extras entry."""
    rel = entry["rel"]
    title = entry["title"]
    area = entry["area"]
    when = entry["when"]
    if entry_type == "nudge":
        return Item(title, when, f"{entry['cls']}/{rel}", area)
    # renewal
    return Item(f"{title} warranty ends", when, f"{entry['cls']}/{rel}", area)


def fetch(  # noqa: PLR0911
    today: dt.date,
    socket: Path = DEFAULT_SOCKET,
) -> Extras | None:
    """Fetch extras from the vault daemon.

    Args:
        today: The brief's date.
        socket: The daemon socket path.

    Returns:
        An Extras object, or None on failure.
    """
    try:
        answer = ipc.call(
            socket,
            {"op": "brief.extras", "today": today.isoformat()},
            timeout=10.0,
        )
    except (OSError, ValueError):
        return None

    if not isinstance(answer, dict):
        return None
    if answer.get("ok") is not True:
        return None

    nudges_raw = answer.get("nudges")
    renewals_raw = answer.get("renewals")

    if nudges_raw is None or renewals_raw is None:
        return None

    if not isinstance(nudges_raw, list) or not isinstance(renewals_raw, list):
        return None

    for entry in nudges_raw:
        if not _validate_entry(entry):
            return None

    for entry in renewals_raw:
        if not _validate_entry(entry):
            return None

    nudges = tuple(_make_item(e, "nudge") for e in nudges_raw)
    renewals = tuple(_make_item(e, "renewal") for e in renewals_raw)

    return Extras(nudges=nudges, renewals=renewals)


def add_nudges(
    brief: Brief,
    extras: Extras | None,
    owner: tuple[str, str],
) -> Brief:
    """Add vault nudges to the brief.

    Args:
        brief: The current brief.
        extras: The vault extras, or None.
        owner: A (principal, display_name) pair for the Owner group.

    Returns:
        A new brief with nudges added.
    """
    if brief.away:
        return brief

    if extras is None:
        # Check if an approval with ref "vault" already exists
        for approval in brief.approvals:
            if approval.ref == "vault":
                return brief
        # Add EXTRAS_DOWN at the end of approvals
        new_approvals = (*brief.approvals, EXTRAS_DOWN)
        return dataclasses.replace(brief, approvals=new_approvals)

    if not extras.nudges:
        return brief

    # Sort nudges by when (None last), then title
    sorted_nudges = sorted(
        extras.nudges,
        key=lambda i: (i.when is None, i.when or "", i.title),
    )

    # Find existing Owner group
    owner_principal = owner[0]
    owner_display = owner[1]
    new_groups = []
    found_owner = False
    for group in brief.groups:
        if group.principal == owner_principal:
            found_owner = True
            all_nudges = group.nudges + tuple(sorted_nudges)
            new_nudges = sorted(
                all_nudges,
                key=lambda i: (i.when is None, i.when or "", i.title),
            )
            new_groups.append(dataclasses.replace(group, nudges=tuple(new_nudges)))
        else:
            new_groups.append(group)

    if not found_owner:
        new_groups = [
            Group(
                owner_principal,
                owner_display,
                nudges=tuple(sorted_nudges),
            ),
            *new_groups,
        ]

    return dataclasses.replace(brief, groups=tuple(new_groups))


def with_renewals(
    review: WeeklyReview,
    extras: Extras | None,
) -> WeeklyReview:
    """Add vault renewals to the weekly review.

    Args:
        review: The current weekly review.
        extras: The vault extras, or None.

    Returns:
        A new review with renewals updated.
    """
    if extras is None:
        return review

    # Keep old renewals that do NOT end with " warranty ends"
    old_renewals = tuple(r for r in review.renewals if not r.title.endswith(" warranty ends"))

    # Add vault renewals
    all_renewals = old_renewals + extras.renewals

    # Sort by when (None last), then title
    sorted_renewals = sorted(
        all_renewals,
        key=lambda i: (i.when is None, i.when or "", i.title),
    )

    return dataclasses.replace(review, renewals=tuple(sorted_renewals))
