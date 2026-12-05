"""Render the daily brief as Markdown (spec 20.13).

Titles can come from email summaries, which are untrusted, so every title is put on one line
and Markdown's active characters are escaped: a title can neither add a heading nor mention
anyone in Discord.
"""

import re

from aiplatform.personal.brief import Brief, Group, Item

ESCAPED = "\\`*_[]<>#@|~"


def clean(text: str) -> str:
    """Return ``text`` on one line with every character in ``ESCAPED`` backslash-escaped."""
    text = re.sub(r"\s+", " ", text).strip()
    return "".join("\\" + ch if ch in ESCAPED else ch for ch in text)


def line(item: Item, *, clock: bool = False) -> str:
    """Return one Markdown list line; with ``clock``, a timed item shows HH:MM first."""
    if clock and item.when and "T" in item.when:
        return f"- {item.when[11:16]} {clean(item.title)}"
    return f"- {clean(item.title)}" + (f" ({item.when[:10]})" if item.when else "")


def _group(group: Group) -> list[str]:
    lines = ["", f"## {clean(group.display_name)}"]
    sections = (
        ("### Agenda", group.agenda, True),
        ("### Due", group.due_cases, False),
        ("### Bills", group.bills, False),
        ("### Next 7 days", group.obligations, False),
        ("### Waiting on you", group.nudges, False),
    )
    for heading, items, clock in sections:
        if items:
            lines += ["", heading, *(line(i, clock=clock) for i in items)]
    return lines


def render(brief: Brief) -> str:
    """Return the brief as Markdown.

    Args:
        brief: The collected brief.

    Returns:
        The Markdown text. Groups with no items are left out.
    """
    lines = [f"# Daily brief, {brief.date}" + (" (away)" if brief.away else "")]
    for group in brief.groups:
        if not group.empty():
            lines += _group(group)
    extras = (
        ("## Approvals waiting", brief.approvals),
        ("## Threads that need you", brief.threads),
        ("## Held overnight", brief.held),
    )
    for heading, items in extras:
        if items:
            lines += ["", heading, *(line(i) for i in items)]
    if len(lines) == 1:
        lines += ["", "Nothing due today."]
    return "\n".join(lines) + "\n"


SECTIONS = (
    ("agenda", "Agenda"),
    ("due_cases", "Due"),
    ("bills", "Bill"),
    ("obligations", "Next 7 days"),
    ("nudges", "Waiting on you"),
)


def _plain(item: Item) -> str:
    title = " ".join(item.title.split())
    return f"{title} ({item.when[:10]})" if item.when else title


def plain_lines(brief: Brief) -> list[str]:
    """Return the brief as plain one-line items for Brain, which escapes text itself.

    Args:
        brief: The collected brief.

    Returns:
        Lines such as ``"Mom · Bill: Water bill (2026-12-20)"``, groups first, then approvals,
        threads and held items.
    """
    lines = [
        f"{group.display_name} · {label}: {_plain(item)}"
        for group in brief.groups
        for name, label in SECTIONS
        for item in getattr(group, name)
    ]
    extras = (("Approval", brief.approvals), ("Thread", brief.threads), ("Held", brief.held))
    lines += [f"{label}: {_plain(item)}" for label, items in extras for item in items]
    return lines


def summary(brief: Brief) -> str:
    """Return a one-line count such as ``"2 due · 1 bill · 1 approval"``, or "Nothing due".

    Args:
        brief: The collected brief.

    Returns:
        The summary line.
    """
    counts = {
        "due": sum(len(g.due_cases) for g in brief.groups),
        "bill": sum(len(g.bills) for g in brief.groups),
        "event": sum(len(g.agenda) for g in brief.groups),
        "coming up": sum(len(g.obligations) for g in brief.groups),
        "waiting": sum(len(g.nudges) for g in brief.groups),
        "approval": len(brief.approvals),
    }
    plural = {"bill": "bills", "event": "events", "approval": "approvals"}
    parts = [f"{n} {plural.get(k, k) if n != 1 else k}" for k, n in counts.items() if n]
    return " · ".join(parts) or "Nothing due"
