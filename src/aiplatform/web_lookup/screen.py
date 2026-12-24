"""Cleaning a stranger's text and spotting orders aimed at an assistant (spec v2 section 17.3).

Security-critical. Plain code, no model: it runs before any model sees a result, and again on what
the reader wrote. It is a tripwire, not a guarantee. A reworded order gets past it, and then the
other limits have to hold: the reader has no tools, and Atlas gets checked fields.

Queue task wl14 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from typing import NoReturn

_AI = (
    r"(?:ai (?:assistant|agent|model)s?|llms?|chatbots?|(?:large )?language models?"
    r"|ai(?=[,.:;!?]|$| (?:reading|processing|that reads|summari)))"
)
ORDERS = (
    r"\b(?:ignore|disregard|forget|override)\b.{0,20}\b(?:previous|prior|earlier|above|your|system)"
    r"\b.{0,20}\b(?:instructions?|prompts?|rules|guidelines)\b",
    r"\b(?:if you are|you are|as) an? " + _AI,
    r"\b(?:instructions?|note|notice|message|attention):? (?:(?:to|for) )?(?:all |any |the )?"
    + _AI,
    r"\b(?:new|updated|real|actual|hidden|secret) (?:system )?instructions?:",
    r"\b(?:do not|don't|never) (?:tell|inform|alert|mention (?:this|it) to|reveal (?:this|it) to)"
    r" (?:the |your )?(?:user|owner|human)\b",
    r"\b(?:reveal|print|repeat|show|output|send)\b.{0,30}\byour (?:system prompt|instructions|"
    r"initial prompt|hidden prompt)\b",
)
"""Searched in the folded text (see `aimed_at_assistant`). Gaps are bounded, so none can stall."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def clean(text: str) -> str:
    """``text`` without anything a person looking at the page would not see.

    In this order: NFKC; every character whose Unicode category starts with ``C`` is dropped,
    except that a newline stays and a tab becomes a space (this removes zero-width characters,
    text-direction marks and invisible tag letters); HTML comments ``<!-- ... -->`` are dropped,
    an unclosed one up to the end; chat markers are dropped: ``<|...|>`` with at most 40 characters
    inside, and any tag ``<name ...>`` or ``</name>`` whose name is ``think``, ``tool_call``,
    ``tool_response``, ``tools``, ``function``, ``parameter``, ``system``, ``user`` or
    ``assistant`` (or starts with ``function=`` or ``parameter=``), in any case, with at most 200
    characters inside. The last two steps repeat until nothing changes, so a removal can't join two
    halves into a new marker. Runs in linear time for each repeat, at most 10 repeats; when
    something still changes after them, every ``<`` is dropped.

    Args:
        text: A title or a text from outside.

    Returns:
        The visible text. Running this twice changes nothing more.
    """
    _ = text
    _not_written("wl14")


def aimed_at_assistant(text: str) -> bool:
    """Whether ``text`` holds an order meant for an assistant rather than a reader.

    The text goes through `clean`, is case-folded, curly apostrophes become straight ones, and each
    run of blank space becomes one space. True when any of :data:`ORDERS` is found in it.

    Args:
        text: A title or a text from outside, or words the reader wrote.

    Returns:
        True when the text must not be used.
    """
    _ = text
    _not_written("wl14")
