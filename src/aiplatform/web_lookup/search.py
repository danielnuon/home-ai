"""The search company, behind one adapter (spec v2 section 17.4).

Today that is Tavily without an account: a POST with the header ``X-Tavily-Access-Mode: keyless``.
Another company means another module with the same two functions and constants, and its host in the
``lookup`` network profile. Its answer is a stranger's text: `reading` handles the words, and only
addresses that pass `parse_results` can reach the Owner's source list.

Queue task wl5 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from typing import Any, NoReturn

from aiplatform.web_lookup.reading import Page

HOST = "api.tavily.com"
PATH = "/search"
HEADERS = {"X-Tavily-Access-Mode": "keyless"}
MAX_URL = 500


class SearchError(ValueError):
    """The company's answer doesn't have the expected shape. The message holds none of it."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def request_body(query: str) -> dict[str, Any]:
    """What is sent, and all that is sent: ``{"query": query, "max_results": 5}``.

    Args:
        query: The checked search words.

    Returns:
        The JSON body.
    """
    _ = query
    _not_written("wl5")


def safe_url(raw: Any) -> str | None:
    """``raw`` when it may be shown to the Owner as a link, else None.

    It is text of at most :data:`MAX_URL` characters that starts with ``https://`` and holds only
    ASCII letters, digits and ``-._~:/?#@!$&'*+,;=%``: no blank space, bracket, parenthesis,
    quote, backslash, ``<`` or ``>``, so it can't break out of a Markdown link. ``urlsplit`` gives
    it a host with a dot, no user name, no password and no port, and the host is not an IP address.

    Args:
        raw: The address from the answer.

    Returns:
        The same address, or None.
    """
    _ = raw
    _not_written("wl5")


def parse_results(data: Any) -> list[Page]:
    """The usable results, at most five, in order.

    ``data`` is an object with a list ``results``. A result is used when it is an object with text
    ``title`` and ``content``, ``content`` is not blank, and ``url`` passes `safe_url`; others are
    left out. The same address counts once. Title and text are cut to 200 and 2,000 characters.

    Args:
        data: The decoded JSON.

    Returns:
        The pages; an empty list when nothing is usable.

    Raises:
        SearchError: ``"unexpected answer"`` when ``data`` has no list ``results``.
    """  # noqa: DOC502 raised by the body the queue task writes
    _ = data
    _not_written("wl5")
