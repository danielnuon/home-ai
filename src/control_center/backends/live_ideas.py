"""The idea chat on the installed Brain: the local planner, the vault and the request writer.

``planner_ask`` wraps the router's local-model ask so that interruption errors surface as
`ConflictError` with user-friendly messages, chaining the original exception. ``live_ideas`` puts
the whole chat together.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Protocol

from aiplatform.inference.arbiter import SwitchRefused
from aiplatform.inference.router import Deferred, Router
from aiplatform.inference.worker import ContextTooLong, EngineFailed, EngineUnavailable, NotLoaded
from aiplatform.jobs.idea_ask import ModelStopped, router_ask
from aiplatform.jobs.idea_check import IdeaChecks
from aiplatform.jobs.idea_sessions import IdeaSessions
from aiplatform.web_lookup.rounds import Rounds
from control_center.backends.errors import ConflictError
from control_center.backends.ideas import SessionIdeas

IDEAS_FOLDER = "ideas"
"""Under the engine's data folder, one JSON file per conversation."""
CHECKS_FOLDER = "idea-checks"
"""Beside it, one JSON file per web check: strangers' words stay out of the conversations."""


class IdeaVault(Protocol):
    """The one thing the idea chat may do in the vault."""

    def save_idea(self, name: str, text: str) -> str:
        """Save a framed idea as a new internal note and return its path."""
        ...


def planner_ask(router: Router) -> Callable[[list[dict[str, str]]], str]:
    """Wrap ``router_ask`` so interruptions become ``ConflictError``.

    Args:
        router: The engine's router; its role table must hold the planner role.

    Returns:
        A function from chat messages to the model's answer.  On success it
        returns the text unchanged.  On model interruption it raises
        :class:`ConflictError` with a plain-English message and chains the
        original exception.  Other exceptions pass through unchanged.
    """

    def ask(messages: list[dict[str, str]]) -> str:
        """One call: the whole answer, or a ``ConflictError`` on interruption."""
        try:
            return router_ask(router)(messages)
        except ContextTooLong as exc:
            raise ConflictError(
                "This idea chat is too long for the local model. Frame it or start a new one.",
            ) from exc
        except (
            ModelStopped,
            Deferred,
            EngineUnavailable,
            EngineFailed,
            NotLoaded,
            SwitchRefused,
        ) as exc:
            raise ConflictError("The local model didn't finish. Try again.") from exc

    return ask


def live_ideas(
    router: Router,
    vault: IdeaVault,
    data_dir: Path,
    request: Callable[[str, str], str],
    rounds: Rounds | None = None,
) -> SessionIdeas:
    """Brain's idea chat on the local model.

    Args:
        router: The engine's router; the planner only ever runs on this Mac's model.
        vault: Where a framed idea's note goes.
        data_dir: The engine's data folder; conversations are kept in ``ideas`` under it.
        request: Writes the confirmed request for the queue (``Outbox().request``). It raises
            Brain's own errors, so nothing here translates them.
        rounds: The steps of a web lookup, for "Check it on the web"; None offers none.

    Returns:
        The chat, ready for the routes.
    """
    ask = planner_ask(router)
    return SessionIdeas(
        IdeaSessions(
            data_dir / IDEAS_FOLDER,
            ask,
            vault.save_idea,
            request,
            lambda: datetime.now(UTC),
        ),
        IdeaChecks(data_dir / CHECKS_FOLDER, rounds, ask, date.today) if rounds else None,
    )
