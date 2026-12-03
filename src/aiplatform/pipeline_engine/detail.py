"""Discord detail levels (spec 7.9, 15.8.8): how much of a thread a session may see.

A session whose replies go to Discord runs at its domain's Discord detail level. Content at a
higher level never enters it: tool results are rendered down to its level before it sees them,
and it reads only turns written at or below its level, plus the thread's summary written at its
level. Web chat always runs at ``full``.
"""

from typing import Any, Literal

type Level = Literal["full", "summary", "counts"]

RANK: dict[str, int] = {"counts": 0, "summary": 1, "full": 2}

DISCORD_DEFAULT: dict[str, Level] = {
    "public": "full",
    "internal": "full",
    "restricted": "summary",
}
"""The Discord detail level each data class starts at (7.9); the Owner can change a domain's."""


def visible(content_level: str, session_level: str) -> bool:
    """Whether content written at ``content_level`` may enter a session at ``session_level``."""
    return RANK[content_level] <= RANK[session_level]


def thread_label(thread: dict[str, Any], level: str) -> str:
    """A thread as a session at ``level`` may name it: by title at ``full``, else by kind and id.

    At ``summary`` a restricted thread is named by kind and number, for example "Case 214", and at
    ``counts`` it is not named at all (15.8.1).
    """
    if level == "full" or thread["data_class"] != "restricted":
        return str(thread.get("title") or thread["id"])
    if level == "summary":
        return f"{str(thread['kind']).replace('_', ' ').capitalize()} {thread['id']}"
    return "a restricted thread"


def render_threads(threads: list[dict[str, Any]], level: str) -> list[dict[str, Any]]:
    """Thread rows rendered for a session at ``level``: restricted titles withheld below ``full``.

    At ``counts`` restricted threads are left out and only counted by the caller.
    """
    rows = []
    for thread in threads:
        if level == "counts" and thread["data_class"] == "restricted":
            continue
        rows.append(
            {
                "id": thread["id"],
                "title": thread_label(thread, level),
                "lead": thread["lead"],
                "state": thread["state"],
            }
        )
    return rows
