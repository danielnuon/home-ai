"""Wayfinder answers from the Guide panel, using the document library.

``EngineGuide`` stands in front of the pipeline backend (like ``EngineMaintenance``) and
answers only ``guide_ask`` from the engine's guide operations. Everything else goes to
the inner backend via ``__getattr__``.
"""

import secrets
from collections.abc import Callable
from typing import Any

from aiplatform.inference.arbiter import SwitchRefused
from aiplatform.inference.router import Deferred
from aiplatform.inference.worker import ContextTooLong, EngineFailed, EngineUnavailable, NotLoaded
from aiplatform.jobs.guide_ask import guide_messages, labels
from aiplatform.jobs.guide_docs import GuideLibrary
from aiplatform.jobs.idea_ask import ModelStopped
from control_center.backends.errors import ConflictError
from control_center.backends.protocols import PipelineEngine
from control_center.contract.shell import GuideAnswer, GuideQuestion, GuideSource

MAX_QUESTION: int = 1_000
MAX_ANSWER: int = 4_000

NO_HITS: str = "I couldn't find that in the platform's documents. Try naming the page or feature."

HREFS: dict[str, str] = {
    "Status": "/build-progress",
    "Build spec": "/build-progress",
    "Pivot plan": "/build-progress",
    "Infrastructure": "/system",
}

MODEL_ERRORS = (
    ModelStopped,
    Deferred,
    EngineUnavailable,
    EngineFailed,
    NotLoaded,
    SwitchRefused,
    ContextTooLong,
)


class EngineGuide:
    """The Guide panel answers from the document library.

    Everything else is forwarded to the backend the engine already has.
    """

    def __init__(
        self,
        inner: PipelineEngine,
        library: GuideLibrary,
        ask: Callable[[list[dict[str, str]]], str],
    ) -> None:
        """Serve guide answers from *library* via *ask*.

        Args:
            inner: The pipeline backend that handles everything else.
            library: The ``GuideLibrary`` for document search.
            ask: A function that takes messages and returns the model's answer.
        """
        self._inner = inner
        self._library = library
        self._ask = ask

    def __getattr__(self, name: str) -> Any:
        """Every other pipeline call goes to the backend Brain already had."""
        return getattr(self._inner, name)

    def guide_ask(self, question: GuideQuestion) -> GuideAnswer:
        """Answer a question from the Guide panel.

        Args:
            question: The user's question with page and context metadata.

        Returns:
            A ``GuideAnswer`` with the answer text and sources.

        Raises:
            ConflictError: If the question is blank, too long, or the model
                is unavailable.
        """
        stripped = question.question.strip()
        if not stripped:
            raise ConflictError("Type a question first.")
        if len(stripped) > MAX_QUESTION:
            raise ConflictError("Keep the question under 1,000 characters.")

        hits = self._library.hits(f"{stripped} {question.context or ''}".strip(), k=6)

        if not hits:
            return GuideAnswer(
                id="GA-" + secrets.token_hex(3),
                question=question.question,
                page=question.page,
                answer=NO_HITS,
                sources=[],
            )

        try:
            messages = guide_messages(
                question=stripped,
                page=question.page,
                context=question.context,
                hits=hits,
            )
            raw = self._ask(messages)
            answer_text = raw[:MAX_ANSWER]
        except MODEL_ERRORS as exc:
            raise ConflictError(
                "Wayfinder isn't available right now. Try again in a minute."
            ) from exc

        answer_id = "GA-" + secrets.token_hex(3)
        sources = _build_sources(hits)
        return GuideAnswer(
            id=answer_id,
            question=question.question,
            page=question.page,
            answer=answer_text,
            sources=sources,
        )


def _build_sources(hits: list[dict[str, str]]) -> list[GuideSource]:
    """Build source list from hits, deduplicating by href.

    Only labels that have an entry in HREFS are kept, and the first
    source per href wins.

    Args:
        hits: Search results from the library.

    Returns:
        A deduplicated list of GuideSource.
    """
    seen_hrefs: set[str] = set()
    sources: list[GuideSource] = []
    for label in labels(hits):
        if label not in HREFS:
            continue
        href = HREFS[label]
        if href in seen_hrefs:
            continue
        seen_hrefs.add(href)
        sources.append(GuideSource(title=label, href=href))
    return sources
