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
