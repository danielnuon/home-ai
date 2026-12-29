"""Local model interruptions for the idea planner.

Wraps the router's local-model ask so that interruption errors surface as
`ConflictError` with user-friendly messages, chaining the original exception.
"""

from collections.abc import Callable

from aiplatform.inference.arbiter import SwitchRefused
from aiplatform.inference.router import Deferred, Router
from aiplatform.inference.worker import ContextTooLong, EngineFailed, EngineUnavailable, NotLoaded
from aiplatform.jobs.idea_ask import ModelStopped, router_ask
from control_center.backends.errors import ConflictError

__all__ = ["planner_ask"]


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
