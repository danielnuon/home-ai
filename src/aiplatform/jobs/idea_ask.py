"""Ask the resident model through the router, for the idea chat and the other helpers.

The router keeps the call on this Mac: the request carries the default cloud context, which allows
nothing to leave. No message text is logged or kept.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from aiplatform.inference.engine import Token
from aiplatform.inference.router import Payload, Request, Router
from aiplatform.inference.worker import Priority

ROLE = "Spark"
"""The idea planner's role in the router's table."""


class ModelStopped(RuntimeError):
    """The model gave no full answer. Not a ``ValueError``: that means an unreadable reply."""


@dataclass
class _Answer:
    """Gathers one call's answer, starting again when the worker retries."""

    attempt: int = 0
    parts: list[str] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def __call__(self, token: Token, attempt: int) -> None:
        """Keep an answer token; thinking tokens are left out."""
        with self.lock:
            if attempt != self.attempt:
                self.attempt, self.parts = attempt, []
            if not token.reasoning:
                self.parts.append(token.text)

    def text(self) -> str:
        """The answer so far, without blank space around it."""
        with self.lock:
            return "".join(self.parts).strip()


def router_ask(router: Router, role: str = ROLE) -> Callable[[list[dict[str, str]]], str]:
    """The ``Ask`` that ``idea_sessions`` takes, on the router's local model.

    Args:
        router: The engine's router; its role table must hold ``role``.
        role: The role the calls run as.

    Returns:
        A function from chat messages to the model's answer. It raises :class:`ModelStopped` when
        the answer is empty or was cut short; errors from the router pass through.
    """

    def ask(messages: list[dict[str, str]]) -> str:
        """One call: the whole answer, or an error."""
        answer = _Answer()
        size = sum(len(message["content"]) for message in messages)
        request = Request(role=role, prompt_tokens=size // 4 + 1, priority=Priority.INTERACTIVE)
        records = router.route(request, Payload(messages=tuple(messages), on_token=answer))
        stop = records[-1].stop_reason if records else "no record"
        if stop != "finished":
            raise ModelStopped(f"the model stopped: {stop}")
        text = answer.text()
        if not text:
            raise ModelStopped("the model stopped: empty answer")
        return text

    return ask
