"""What other services hand the daily brief (spec 20.13, 15.8.9, 7.5; decision 231).

The 06:15 job runs inside the scheduler daemon, as root. It reads three things besides
``personal.db``, and changes none of them:

- **Approvals waiting**, from the gate's ``pending`` op over the gate socket (root may call it).
  The gate is security-critical, so the brief only reads cards and never decides them. A card's
  line names who asks and which tool, never the exact action or the agent's description, because
  the brief file is later posted to Discord. A ``restricted`` card does not name its tool either.
- **Away mode**, from the gate's ``settings`` op (``away_mode == "on"``).
- **Threads that need the Owner**, ``blocked`` and ``needs_owner``, from the engine's
  ``tasks.db``, opened read-only.

Items held overnight by quiet hours have no store yet: notifications are held by the alert
path of R-49, which is not built, so ``held`` stays empty until it is.

If the gate or ``tasks.db`` cannot be read, the brief says so in one line in that section, so a
missing source never looks like an empty one.
"""

import datetime as dt
import json
import sqlite3
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aiplatform.personal.brief import Inputs, Item

TASKS_DB = Path("/var/lib/aiplatform/portal/tasks.db")
"""The engine's ``tasks.db`` on the installed Mac (``LocalOptions.data_dir``)."""

OWNER_STATES = ("blocked", "needs_owner")
"""Thread states the brief lists (15.8.9)."""

STATE_WORDS = {"blocked": "blocked", "needs_owner": "needs you"}

GATE_DOWN = Item("Approvals could not be read: the gate did not answer", None, "gate")
TASKS_DOWN = Item("Threads could not be read from tasks.db", None, "tasks.db")

type GateCall = Callable[[str], Any]
"""The gate client's ``call``: an op name in, its result out; raises when the gate is down."""


def _one_line(text: str) -> str:
    return "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in text)


def approval_items(rows: Iterable[Mapping[str, Any]]) -> tuple[Item, ...]:
    """Return one brief line per pending approval card from the gate.

    Each row is a dict of the gate's ``approvals`` table as the ``pending`` op returns it. The
    fields read are ``id``, ``requested_by``, ``action_json`` (a JSON object with a ``tool`` key),
    ``data_class`` and ``requested_at`` (seconds since the epoch, a float).

    The line is ``Item(title, when, ref, domain="")`` where:

    - ``title`` is ``"<requested_by> asks to run <tool>"``, or for ``data_class == "restricted"``
      ``"<requested_by> asks for a restricted approval"`` (no tool named). If ``action_json`` is
      not valid JSON, is not an object or has no string ``tool``, the title is
      ``"<requested_by> asks for an approval"``.
    - ``when`` is ``requested_at`` as an ISO 8601 UTC date-time with seconds, for example
      ``"2026-12-10T05:59:00+00:00"`` (``dt.datetime.fromtimestamp(t, dt.UTC).isoformat(
      timespec="seconds")``).
    - ``ref`` is the row's ``id``.

    Any control character in ``requested_by`` or ``tool`` (code point below 32, or 127) is
    replaced by a space, so a value cannot add a line to the brief. Rows keep the gate's order
    (oldest first).

    Args:
        rows: The gate's pending approvals.

    Returns:
        The lines, in the rows' order.
    """
    result: list[Item] = []
    for row in rows:
        requested_by = _one_line(row["requested_by"])
        ref = row["id"]
        requested_at = row["requested_at"]
        when = dt.datetime.fromtimestamp(requested_at, dt.UTC).isoformat(timespec="seconds")
        data_class = row.get("data_class", "internal")

        try:
            action = json.loads(row["action_json"])
        except (ValueError, TypeError):
            action = None

        if isinstance(action, dict) and "tool" in action and isinstance(action["tool"], str):
            tool = _one_line(action["tool"])
            if data_class == "restricted":
                title = f"{requested_by} asks for a restricted approval"
            else:
                title = f"{requested_by} asks to run {tool}"
        else:
            title = f"{requested_by} asks for an approval"

        result.append(Item(title, when, ref, ""))
    return tuple(result)


def thread_items(conn: sqlite3.Connection) -> tuple[Item, ...]:
    """Return one brief line per ``blocked`` or ``needs_owner`` thread in ``tasks.db``.

    Reads ``threads`` columns ``id``, ``title``, ``state``, ``state_reason``, ``blocked_code``,
    ``temporary`` and ``last_activity``. Temporary chats (``temporary = 1``) are left out.

    The line is ``Item(title, when, ref, domain="")`` where:

    - ``title`` is ``"<name> · <STATE_WORDS[state]>"``; ``<name>`` is the thread's ``title``, or
      its ``id`` when the title is NULL or empty. A blocked thread with a ``blocked_code`` adds
      ``" (<blocked_code with _ as space>)"``, for example ``"Pay rent · blocked (rework limit)"``.
    - ``when`` is ``last_activity`` as stored.
    - ``ref`` is the thread's ``id``.

    Blocked threads come first, then those that need the Owner; within each, oldest
    ``last_activity`` first.

    Args:
        conn: ``tasks.db``, opened read-only; rows may be tuples or ``sqlite3.Row``.

    Returns:
        The lines.
    """
    rows = conn.execute(
        "SELECT id, title, state, blocked_code, last_activity "
        "FROM threads "
        "WHERE state IN ('blocked', 'needs_owner') AND temporary = 0"
    ).fetchall()

    result: list[Item] = []
    for row in rows:
        tid = row["id"]
        title = row["title"]
        state = row["state"]
        blocked_code = row["blocked_code"]
        last_activity = row["last_activity"]

        name = title if title else tid
        state_word = STATE_WORDS[state]
        line_title = f"{name} · {state_word}"

        if state == "blocked" and blocked_code:
            line_title += f" ({blocked_code.replace('_', ' ')})"

        result.append(Item(line_title, last_activity, tid, ""))

    # Build a lookup from id to (state, last_activity) for sorting
    id_info = {row["id"]: (row["state"], row["last_activity"]) for row in rows}

    result.sort(
        key=lambda item: (
            OWNER_STATES.index(id_info[item.ref][0]),
            id_info[item.ref][1],
        )
    )

    return tuple(result)


@dataclass(frozen=True)
class Sources:
    """Where the brief's other inputs come from.

    Attributes:
        gate: The gate client's ``call``, or None where there is no gate (tests, the desk).
        tasks_db: The engine's ``tasks.db``; None, or a file that is absent (the engine is not
            installed), gives no thread lines.
    """

    gate: GateCall | None = None
    tasks_db: Path | None = TASKS_DB


def gather(today: dt.date, sources: Sources) -> Inputs:
    """Return the brief's inputs for ``today`` from the gate and ``tasks.db``.

    Args:
        today: The brief's date in the Owner's time zone.
        sources: The gate and ``tasks.db``.

    Returns:
        Approvals, threads and away mode; ``held`` is empty until R-49.
    """
    approvals: tuple[Item, ...] = ()
    away = False
    if sources.gate is not None:
        try:
            approvals = approval_items(sources.gate("pending"))
            settings = sources.gate("settings")
            away = isinstance(settings, dict) and settings.get("away_mode") == "on"
        except (OSError, RuntimeError, ValueError):
            approvals = (GATE_DOWN,)
    return Inputs(today, approvals=approvals, threads=_threads(sources.tasks_db), away=away)


def _threads(path: Path | None) -> tuple[Item, ...]:
    if path is None or not path.exists():
        return ()
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return (TASKS_DOWN,)
    try:
        conn.row_factory = sqlite3.Row
        return thread_items(conn)
    except sqlite3.Error:
        return (TASKS_DOWN,)
    finally:
        conn.close()
