"""Select relevant planner packages using only approved words.

This module provides a search-hint function that maps approved public words
to source package paths. It is never an access decision. No content logging
or live wiring. Pure computation with no I/O.
"""

import re

# Mapping of package path to the set of topic words that select it.
# AP prefix means src/aiplatform/ and CC means src/control_center/.
_TOPIC_TABLE: list[tuple[str, frozenset[str]]] = [
    ("src/aiplatform/personal", frozenset({"brief", "reminder", "calendar", "bill", "renewal"})),
    ("src/aiplatform/jobs", frozenset({"job", "jobs", "guide", "schedule"})),
    ("src/aiplatform/ideation", frozenset({"idea", "ideas", "promote"})),
    ("src/aiplatform/maintenance", frozenset({"maintenance", "finding", "findings", "scan"})),
    ("src/aiplatform/voice", frozenset({"voice", "speech", "audio"})),
    ("src/aiplatform/web_lookup", frozenset({"lookup", "search", "citation", "web"})),
    ("src/control_center/contract", frozenset({"contract", "contracts", "schema", "api"})),
    ("src/control_center/backends", frozenset({"backend", "backends", "dashboard", "widget"})),
]


def packages(approved: str) -> tuple[str, ...]:
    """Return up to three relevant source packages for the planning stage.

    Extracts lowercase alphanumeric words from *approved*, scores each topic
    entry by the number of distinct matching words, and returns the top
    entries (highest score first, first table entry wins ties) as a tuple of
    package paths. Returns an empty tuple when nothing matches.

    This is a search hint, never an access decision. No content logging or
    live wiring.

    Args:
        approved: Space-separated approved public requirements words.

    Returns:
        Up to three package paths sorted by score descending, ties broken by
        table order.
    """
    words: frozenset[str] = frozenset(re.findall(r"[a-z0-9]+", approved.lower()))
    scored: list[tuple[int, int, str]] = []
    for idx, (path, topic_words) in enumerate(_TOPIC_TABLE):
        score = len(words & topic_words)
        if score > 0:
            scored.append((-score, idx, path))
    scored.sort()
    return tuple(entry[2] for entry in scored[:3])
