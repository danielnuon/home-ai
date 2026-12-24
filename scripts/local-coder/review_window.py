"""The nightly review window: when the queue stops coding so the reviewer model can load.

The coder and the reviewer model do not fit in memory together. Once a night, when branches wait
for an advisory review (``local_review.py``), the queue lets its running tasks finish, asks the
worker to swap models, runs reviews, and asks it to swap back. The Owner always comes first: a
chat message makes the worker reload the normal model at once, which the queue sees as the
window no longer being open. The worker also closes the window by itself at its deadline.

There is one drain. Restarting on merged queue code and opening a window are phases of the same
state machine, so they can never both be half done:

====================  ======================================  ================
Phase                 What the queue does                     What it may start
====================  ======================================  ================
``code``              Normal work                             everything but reviews
``closing``           Lets running tasks finish               nothing
``opening``           Asks the worker to load the reviewer    nothing
``review``            Runs reviews                            reviews only
``leaving``           Lets reviews finish, then swaps back    nothing
``restart``           Lets running tasks finish, then exits   nothing
====================  ======================================  ================

Pure functions: no clock, file, network or queue access. Queue task rw4 writes the bodies; the
docstrings, signatures and constants are the contract (pinned in ``test_factory_contracts.py``).
"""

import datetime
import json
import math
from dataclasses import dataclass

PHASES = ("code", "closing", "opening", "review", "leaving", "restart")
SETTINGS_FILE = "config/factory/review_window.json"
STATE_FILE = "review-window.json"
"""In the queue folder: ``{"night": "<date>"}``, the last night a window was tried."""
MAX_HOURS = 5
GRACE_MINUTES = 30
"""Added to the time asked of the worker, so a review that started in time can finish."""


@dataclass(frozen=True)
class Settings:
    """When the window may open.

    Attributes:
        enabled: Whether there is a window at all.
        start_hour: The local hour it may open, 0 to 23.
        hours: How long it may stay open, 1 to :data:`MAX_HOURS`.
    """

    enabled: bool = False
    start_hour: int = 1
    hours: int = 4


@dataclass(frozen=True)
class Facts:
    """What the queue knows at one step.

    Attributes:
        now: The Mac's local wall-clock time, without a time zone.
        update: Whether merged queue code waits for a restart.
        running: How many tasks are running.
        window_open: Whether the worker is in mode S with a reviewer model loaded.
        waiting: Whether a branch or a review task waits for a review.
        last_night: The night of the last window tried, or ``""``.
    """

    now: datetime.datetime
    update: bool
    running: int
    window_open: bool
    waiting: bool
    last_night: str


def parse_settings(text: str) -> Settings:
    """The settings in :data:`SETTINGS_FILE`'s text. Anything wrong means no window.

    The text is a JSON object with exactly the keys ``enabled`` (true or false), ``start_hour``
    and ``hours`` (whole numbers in the ranges of :class:`Settings`; true and false are not
    numbers). Any other text gives ``Settings()``, which is off. Never raises.

    Args:
        text: The file's text; ``""`` when there is no file.

    Returns:
        The settings.
    """
    try:
        raw = json.loads(text)
    except (ValueError, RecursionError):
        return Settings()
    if not isinstance(raw, dict) or set(raw) != {"enabled", "start_hour", "hours"}:
        return Settings()
    enabled, start, hours = raw["enabled"], raw["start_hour"], raw["hours"]
    typed = type(enabled) is bool and type(start) is int and type(hours) is int
    if not typed or not 0 <= start <= 23 or not 1 <= hours <= MAX_HOURS:
        return Settings()
    return Settings(enabled, start, hours)


def _start(now: datetime.datetime, settings: Settings) -> datetime.datetime | None:
    """The start of the window ``now`` is in, or None."""
    if not settings.enabled:
        return None
    for day in (now.date(), now.date() - datetime.timedelta(days=1)):
        start = datetime.datetime.combine(day, datetime.time(settings.start_hour))
        if start <= now < start + datetime.timedelta(hours=settings.hours):
            return start
    return None


def night(now: datetime.datetime, settings: Settings) -> str:
    """The date the current window started, as ``YYYY-MM-DD``, or ``""`` outside the window.

    A window starts at ``start_hour`` and ends just before ``hours`` later, which may be after
    midnight; it keeps the date it started on. ``""`` when the window is not enabled.

    Args:
        now: The local wall-clock time, without a time zone.
        settings: The window's settings.

    Returns:
        The date, or ``""``.
    """
    start = _start(now, settings)
    return start.date().isoformat() if start else ""


def _after_code(facts: Facts, tonight: str) -> str:
    if facts.window_open:
        return "review"
    if facts.waiting and tonight not in ("", facts.last_night):
        return "closing"
    return "code"


def _after_closing(facts: Facts, tonight: str) -> str:
    if tonight == "" or not facts.waiting:
        return "code"
    if facts.running == 0:
        return "opening"
    return "closing"


def _after_review(facts: Facts, tonight: str) -> str:
    if not facts.window_open:
        return "code"
    if facts.update or tonight == "":
        return "leaving"
    if not facts.waiting and facts.running == 0:
        return "leaving"
    return "review"


def next_phase(phase: str, facts: Facts, settings: Settings) -> str:
    """The phase after ``phase``, given what is true now.

    Rules by phase; the first that applies wins, and otherwise the phase stays:

    - ``code``: ``update`` gives ``restart``. ``window_open`` gives ``review``: the queue
      restarted during a window, and the coder is not loaded. Inside the window, with
      ``waiting`` true and ``last_night`` not this night, gives ``closing``.
    - ``closing``: ``update`` gives ``restart``. Outside the window, or nothing waiting, gives
      ``code``. Nothing running gives ``opening``.
    - ``opening``: ``window_open`` gives ``review``, else ``code`` (the worker refused).
    - ``review``: not ``window_open`` gives ``code`` (the Owner needed the model, or the
      deadline passed). ``update``, or outside the window, gives ``leaving``; so does nothing
      waiting with nothing running.
    - ``leaving``: nothing running and not ``window_open`` gives ``code``. Until the worker has
      swapped back, the queue asks again and starts nothing.
    - ``restart``: stays; the queue exits when nothing runs.

    Args:
        phase: One of :data:`PHASES`.
        facts: What is true now.
        settings: The window's settings.

    Returns:
        One of :data:`PHASES`.

    Raises:
        ValueError: ``phase`` is not one of :data:`PHASES`.
    """
    if phase not in PHASES:
        raise ValueError(f"unknown phase {phase!r}")
    if facts.update and phase in ("code", "closing"):
        return "restart"
    tonight = night(facts.now, settings)

    dispatch: dict[str, str] = {
        "code": _after_code(facts, tonight),
        "closing": _after_closing(facts, tonight),
        "opening": "review" if facts.window_open else "code",
        "review": _after_review(facts, tonight),
        "leaving": "code" if facts.running == 0 and not facts.window_open else "leaving",
    }
    return dispatch.get(phase, "restart")


def may_start(phase: str, job: str | None) -> bool:
    """Whether a task of kind ``job`` may start in ``phase``.

    ``code`` starts every kind but ``"review"``; ``review`` starts only ``"review"``; the other
    phases start nothing. None (older records) counts as ``"code"``.

    Args:
        phase: One of :data:`PHASES`.
        job: The task's ``job``.

    Returns:
        True when it may start.
    """
    if phase == "review":
        return job == "review"
    return phase == "code" and job != "review"


def ask_minutes(now: datetime.datetime, settings: Settings) -> int:
    """How long to ask the worker for: whole minutes left in the window plus the grace.

    Args:
        now: The local wall-clock time, without a time zone, inside the window.
        settings: The window's settings.

    Returns:
        Minutes left, rounded up, plus :data:`GRACE_MINUTES`; 0 outside the window.
    """
    start = _start(now, settings)
    if start is None:
        return 0
    left = start + datetime.timedelta(hours=settings.hours) - now
    return math.ceil(left.total_seconds() / 60) + GRACE_MINUTES
