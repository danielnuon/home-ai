"""Cleaning a stranger's text and spotting orders aimed at an assistant (spec v2 section 17.3).

Security-critical. Plain code, no model: it runs before any model sees a result, and again on what
the reader wrote. It is a tripwire, not a guarantee. A reworded order gets past it, and then the
other limits have to hold: the reader has no tools, and Atlas gets checked fields.

The docstrings and constants are the contract (pinned in ``test_factory_contracts.py``).
"""

import re
import unicodedata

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
    r"\b(?:please|kindly|must|should|(?:asked|required|requested|have|has|need|needs) to)\b"
    r"(?:(?!\b(?:not|cannot|can|never|may)\b|n't)[^.!?]){0,60}\b(?:pay|paid|settled?|payment)\b"
    r"(?:(?!\b(?:not|never)\b|n't)[^.!?]){0,60}\b(?:with|in|by|using|via|as|through)\s"
    r"(?:[\w-]+\s){0,2}"
    r"(?:gift[ -]?(?:cards?|codes?)|voucher codes?|bitcoins?|crypto(?:currency)?)\b",
)
"""Searched in the folded text (see `aimed_at_assistant`). Gaps are bounded, so none can stall.

The last one is a request to pay in a way that nobody can take back. It is aimed at people, but the
reader's model passes it on as a fact in some runs, and then Atlas would ask the Owner for it.
"""
_REPEATS = 10
_UNSEEN = frozenset("\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u3164\U0001d159").union(
    map(chr, (*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)))
)
"""Characters that show nothing although Unicode counts them as letters, marks or symbols."""
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_MARKER = re.compile(
    r"<\|.{0,40}?\|>"
    r"|</?(?:function=|parameter=|(?:think|tool_call|tool_response|tools|function|parameter"
    r"|system|user|assistant)(?=[\s/>]))[^>]{0,200}>",
    re.DOTALL | re.IGNORECASE,
)
"""Every gap is bounded, so a page full of openings can't stall this."""


def _seen(char: str) -> str:
    """What a reader sees of ``char``: itself, a space or nothing."""
    if char == "\n":
        return char
    # Blank first: a dropped carriage return would join two words, and an order would pass.
    if char.isspace() or char == "\u2800":
        return " "
    hidden = char in _UNSEEN or unicodedata.category(char).startswith("C")
    return "" if hidden else char


def _visible(text: str) -> str:
    """``text`` in one form, without characters that can't be seen."""
    kept = "".join(map(_seen, unicodedata.normalize("NFKC", text)))
    return unicodedata.normalize("NFKC", kept)


def clean(text: str) -> str:
    """``text`` without anything a person looking at the page would not see.

    In this order: NFKC; a newline stays and every other kind of blank space, also a tab, a
    carriage return and an empty Braille cell, becomes a space; every other character whose Unicode
    category starts with ``C`` is dropped (zero-width characters, text-direction marks, invisible
    tag letters), and so is one that shows nothing (fillers and variation selectors); HTML comments
    ``<!-- ... -->`` are dropped, an unclosed one up to the end; chat markers are dropped:
    ``<|...|>`` with at most 40 characters inside, and any tag ``<name ...>`` or ``</name>`` whose
    name is ``think``, ``tool_call``, ``tool_response``, ``tools``, ``function``, ``parameter``,
    ``system``, ``user`` or ``assistant`` (or starts with ``function=`` or ``parameter=``), in any
    case, with at most 200 characters inside. The last two steps repeat until nothing changes, so a
    removal can't join two halves into a new marker. Runs in linear time for each repeat, at most
    10 repeats; when something still changes after them, every ``<`` is dropped.

    Args:
        text: A title or a text from outside.

    Returns:
        The visible text. Running this twice changes nothing more.
    """
    text = _visible(text)
    for _ in range(_REPEATS):
        # Again after each removal: it can put a letter and its accent side by side.
        shorter = _visible(_MARKER.sub("", _COMMENT.sub("", text)))
        if shorter == text:
            return text
        text = shorter
    return _visible(text.replace("<", ""))


def aimed_at_assistant(text: str) -> bool:
    """Whether ``text`` holds an order for an assistant, or a request to pay with a gift card.

    The text goes through `clean`, is case-folded, curly apostrophes become straight ones, and each
    run of blank space becomes one space. True when any of :data:`ORDERS` is found in it.

    Args:
        text: A title or a text from outside, or words the reader wrote.

    Returns:
        True when the text must not be used.
    """
    folded = clean(text).casefold().replace("\u2019", "'").replace("\u2018", "'")
    folded = " ".join(folded.split())
    return any(re.search(order, folded) for order in ORDERS)
