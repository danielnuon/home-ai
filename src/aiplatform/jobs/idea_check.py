"""Check a framed idea on the web (spec v2 §24): what exists already, for the Owner to judge.

Security-critical. Pages are written by strangers, and a confirmed idea becomes work for coding
agents. So what a check finds is only ever shown to the Owner. It is kept in files of its own, and
no part of it goes into an `IdeaSession`, its note or its request. An Owner who wants to act on it
writes the change in their own words.

What leaves the Mac is written by `web_lookup.query` from :data:`QUESTION` and the idea as the
Owner first typed it: never the plan, the questions or the answers, which hold a model's words.
"""

import contextlib
import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from aiplatform.jobs.idea_sessions import IdeaSession
from aiplatform.web_lookup.rounds import Rounds

CHECK_VERSION = 1
"""Format version of a stored check."""
QUESTION = (
    "Which apps, services or tools already do this, what do they cost, and what do people "
    "complain about? This is my idea:"
)
"""Stands before the idea, so a loose idea is looked up as a question about what exists."""


@dataclass(frozen=True)
class IdeaCheck:
    """One check, as stored and shown.

    Attributes:
        answers: What the reader said in short, oldest first.
        points: ``(text, source)``; a source counts from 1 in ``urls``.
        urls: The sources' addresses, which no model has seen.
        searched: What was sent to the search company, in order.
        ignored: How many pages were left out because they held orders.
        unread: Whether pages came back that the reader could not read.
        plan: The digest of the plan at the time (:func:`plan_digest`).
    """

    answers: tuple[str, ...]
    points: tuple[tuple[str, int], ...]
    urls: tuple[str, ...]
    searched: tuple[str, ...]
    ignored: int
    unread: bool
    plan: str


def plan_digest(framed: str) -> str:
    """The digest that tells whether a check was about this plan or an earlier one."""
    return hashlib.sha256(framed.encode()).hexdigest()


def to_json(check: IdeaCheck) -> str:
    """The stored form of a check."""
    return json.dumps({"version": CHECK_VERSION, **asdict(check)}, ensure_ascii=False) + "\n"


def from_json(text: str) -> IdeaCheck:
    """Read a stored check back; the inverse of :func:`to_json`.

    Args:
        text: A stored file's text.

    Returns:
        The check.

    Raises:
        ValueError: Anything but a check of this version. The message holds none of the text.
    """
    try:
        data: dict[str, Any] = json.loads(text)
        if data["version"] != CHECK_VERSION:
            raise ValueError
        points = tuple((str(words), int(source)) for words, source in data["points"])
        return IdeaCheck(
            answers=tuple(map(str, data["answers"])),
            points=points,
            urls=tuple(map(str, data["urls"])),
            searched=tuple(map(str, data["searched"])),
            ignored=int(data["ignored"]),
            unread=bool(data["unread"]),
            plan=str(data["plan"]),
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("the stored check can't be read") from None


@dataclass(frozen=True)
class IdeaChecks:
    """Runs checks and keeps the last one of each idea."""

    store: Path
    """Holds ``<idea id>.json``; made on the first write, apart from the conversations."""
    rounds: Rounds
    today: Callable[[], date]

    def run(self, session: IdeaSession) -> IdeaCheck:
        """Look the idea up and store what was found.

        Args:
            session: A framed idea.

        Returns:
            The check.

        Raises:
            NothingToLookUp: The idea holds nothing for the web.
            DaemonRefused: The first request failed; nothing is stored.
        """  # noqa: DOC502 `Rounds.run` raises both
        found = self.rounds.run((f"{QUESTION}\n\n{session.idea}",), (), self.today())
        check = IdeaCheck(
            answers=found.answers,
            points=tuple((point.text, point.source) for point in found.points),
            urls=found.urls,
            searched=found.searched,
            ignored=found.ignored,
            unread=found.unread,
            plan=plan_digest(session.framed),
        )
        self._write(session.id, check)
        return check

    def get(self, idea_id: str) -> IdeaCheck | None:
        """The idea's last check; None when there is none or its file can't be read.

        Args:
            idea_id: An id that `IdeaSessions` has already accepted.

        Returns:
            The check, or None.
        """
        try:
            return from_json((self.store / f"{idea_id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _write(self, idea_id: str, check: IdeaCheck) -> None:
        """Replace the file in one step, readable by this account only."""
        self.store.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self.store, prefix=".check-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                out.write(to_json(check))
            os.replace(temp, self.store / f"{idea_id}.json")
        finally:
            with contextlib.suppress(FileNotFoundError):  # gone once it took the file's place
                os.unlink(temp)
