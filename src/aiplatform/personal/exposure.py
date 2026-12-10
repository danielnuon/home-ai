"""What Discord may show of a personal item at its domain's detail level (spec 7.9, 25.2).

Phase 10, decision 232. Every reminder, brief line and card text bound for Discord goes through
`render_item` or `render_digest` with the domain levels as they are at that moment, so lowering
a domain's level changes what Discord shows at once (Phase 10 exit criterion). Web chat always
renders at ``full``.

- ``full``: title, principal, amount and due date.
- ``summary``: kind, number, domain and principal, with the due date. Never the title, the
  amount, a payee or an account.
- ``counts``: nothing per item; `render_digest` adds one line per domain with how many items it
  holds.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from aiplatform.personal.restricted import is_restricted
from aiplatform.pipeline_engine.detail import Level

DOMAIN_LABELS: dict[str, str] = {
    "health": "Health",
    "finance": "Finance",
    "investing": "Investing",
    "taxes": "Taxes",
    "rental": "Rental",
}
"""How a restricted domain is named in Discord; other domains use their name capitalized."""


@dataclass(frozen=True)
class Item:
    """One thing a Discord message might mention.

    Attributes:
        kind: ``case``, ``obligation``, ``bill``, ``reminder`` or ``approval``.
        number: The short id shown at ``summary``, for example ``"214"``.
        domain: The item's domain (20.1).
        principal_name: The principal's display name.
        title: The item's title; shown only at ``full``.
        amount_cents: An amount; shown only at ``full``.
        due: A due date, ``YYYY-MM-DD``.
    """

    kind: str
    number: str
    domain: str
    principal_name: str
    title: str
    amount_cents: int | None = None
    due: str | None = None


def level_for(domain: str, levels: Mapping[str, Level]) -> Level:
    """The domain's level from ``levels``, else the default for its data class (7.9).

    Args:
        domain: The item's domain.
        levels: The Owner's per-domain settings.

    Returns:
        ``levels[domain]`` when set; otherwise ``summary`` for a restricted domain, ``full`` else.
    """
    if domain in levels:
        return levels[domain]
    return "summary" if is_restricted(domain) else "full"


def format_cents(cents: int) -> str:
    """``123456`` as ``$1,234.56`` and ``-500`` as ``-$5.00``."""
    sign = "-" if cents < 0 else ""
    whole, part = divmod(abs(cents), 100)
    return f"{sign}${whole:,}.{part:02d}"


def domain_label(domain: str) -> str:
    """How Discord names a domain."""
    return DOMAIN_LABELS.get(domain, domain.replace("_", " ").capitalize())


def render_item(item: Item, level: Level) -> str | None:
    """One line for ``item`` at ``level``, or None at ``counts``.

    Args:
        item: The item.
        level: The detail level to render at.

    Returns:
        The line, or None when the level shows no single items.
    """
    due = f", due {item.due}" if item.due else ""
    if level == "full":
        amount = f", {format_cents(item.amount_cents)}" if item.amount_cents is not None else ""
        return f"{item.title} ({item.principal_name}){amount}{due}"
    if level == "summary":
        kind = item.kind.replace("_", " ").capitalize()
        return f"{kind} {item.number} ({domain_label(item.domain)}, {item.principal_name}){due}"
    return None


def render_digest(items: Iterable[Item], levels: Mapping[str, Level]) -> list[str]:
    """Lines for a Discord brief or reminder list, each item at its domain's current level.

    Items at ``full`` or ``summary`` keep their order. Then, for each domain at ``counts`` in
    name order, one line ``"<Domain>: <n> item(s)"``.

    Args:
        items: The items, in display order.
        levels: The Owner's per-domain settings, read now.

    Returns:
        The lines to send.
    """
    lines: list[str] = []
    counted: Counter[str] = Counter()
    for item in items:
        line = render_item(item, level_for(item.domain, levels))
        if line is None:
            counted[item.domain] += 1
        else:
            lines.append(line)
    for domain in sorted(counted):
        n = counted[domain]
        lines.append(f"{domain_label(domain)}: {n} item{'s' if n != 1 else ''}")
    return lines
