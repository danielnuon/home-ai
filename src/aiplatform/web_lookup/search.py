"""The search company, behind one adapter (spec v2 section 17.4).

Today that is Tavily without an account: a POST with the header ``X-Tavily-Access-Mode: keyless``.
It also opens pages, so the Mac itself never connects to a page's site. Another company means
another module with the same functions and constants, and its host in the
``lookup`` network profile. Its answer is a stranger's text: `reading` handles the words, and only
addresses that pass `parse_results` can reach the Owner's source list.

Queue task wl5 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from typing import Any, NoReturn

from aiplatform.web_lookup.reading import Page

HOST = "api.tavily.com"
PATH = "/search"
OPEN_PATH = "/extract"
HEADERS = {"X-Tavily-Access-Mode": "keyless"}
MAX_URL = 500
MAX_OPEN_TEXT = 12_000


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


def request_body(query: str, when: str = "any") -> dict[str, Any]:
    """What a search sends, and all it sends.

    ``{"query": query, "max_results": 5, "search_depth": "basic"}``, and ``"time_range": when``
    unless ``when`` is ``any``. No answer written by the company's own model is asked for.

    Args:
        query: The checked search words.
        when: One of ``query.WHEN``.

    Returns:
        The JSON body.
    """
    _ = (query, when)
    _not_written("wl5")


def open_body(url: str, query: str) -> dict[str, Any]:
    """What opening a page sends, and all it sends.

    ``{"urls": [url], "extract_depth": "basic", "format": "text"}``, and with a query that is not
    empty also ``"query": query, "chunks_per_source": 5``, which gives the parts that fit it.

    Args:
        url: An address that passed `safe_url`.
        query: The search it was found with, or empty for the page from its start.

    Returns:
        The JSON body.
    """
    _ = (url, query)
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
    left out. The same address counts once. Title and text go through
    ``reading.without_links(screen.clean(...))`` and are then cut to 200 and 2,000 characters; a
    text that is blank after that is left out.

    Args:
        data: The decoded JSON.

    Returns:
        The pages; an empty list when nothing is usable.

    Raises:
        SearchError: ``"unexpected answer"`` when ``data`` has no list ``results``.
    """  # noqa: DOC502 raised by the body the queue task writes
    _ = data
    _not_written("wl5")


def parse_open(data: Any, url: str) -> Page | None:
    """The opened page.

    ``data`` is an object with a list ``results``. The first result that is an object with a text
    ``raw_content`` is used: cleaned as in `parse_results` and cut to :data:`MAX_OPEN_TEXT`. The
    page gets ``url``, not the address in the answer, and an empty title.

    Args:
        data: The decoded JSON.
        url: The address that was asked for.

    Returns:
        The page, or None when it could not be opened or is blank.

    Raises:
        SearchError: ``"unexpected answer"`` when ``data`` has no list ``results``.
    """  # noqa: DOC502 raised by the body the queue task writes
    _ = (data, url)
    _not_written("wl5")
