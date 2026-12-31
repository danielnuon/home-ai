"""The search company, behind one adapter (spec v2 section 17.4).

Today that is Tavily without an account: a POST with the header ``X-Tavily-Access-Mode: keyless``.
It also opens pages, so the Mac itself never connects to a page's site. Another company means
another module with the same functions and constants, and its host in the
``lookup`` network profile. Its answer is a stranger's text: `reading` handles the words, and only
addresses that pass `parse_results` can reach the Owner's source list.

The docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

import re
from typing import Any
from urllib.parse import urlsplit

from aiplatform.web_lookup.reading import Page, without_links
from aiplatform.web_lookup.screen import clean

HOST = "api.tavily.com"
PATH = "/search"
OPEN_PATH = "/extract"
HEADERS = {"X-Tavily-Access-Mode": "keyless"}
MAX_URL = 500
MAX_OPEN_TEXT = 12_000

PRIVATE_NAMES = (
    ".ts.net",
    ".local",
    ".localdomain",
    ".localhost",
    ".lan",
    ".home",
    ".home.arpa",
    ".internal",
    ".intranet",
    ".corp",
    ".private",
)
"""Endings of names that only mean something on a private network, such as Brain's own address."""
_ALLOWED = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~:/?#@!$&'*+,;=%"
)


class SearchError(ValueError):
    """The company's answer doesn't have the expected shape. The message holds none of it."""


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
    body: dict[str, Any] = {
        "query": query,
        "max_results": 5,
        "search_depth": "basic",
    }
    if when != "any":
        body["time_range"] = when
    return body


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
    body: dict[str, Any] = {
        "urls": [url],
        "extract_depth": "basic",
        "format": "text",
    }
    if query:
        body["query"] = query
        body["chunks_per_source"] = 5
    return body


def _url_ok(raw: str) -> bool:
    """Only a plain DNS name can occupy the authority of a link sent to the Owner."""
    # Check the original bytes before urlsplit strips controls or parses brackets.
    if len(raw) > MAX_URL or not raw.startswith("https://") or not _ALLOWED.issuperset(raw):
        return False
    authority = urlsplit(raw).netloc
    # Validate the entire authority. This also excludes user info, percent escapes,
    # empty ports and malformed ports without asking urlsplit to convert a port.
    name = authority.removesuffix(".").lower()
    if "." not in name or len(name) > 253 or f".{name}".endswith(PRIVATE_NAMES):
        return False
    labels = name.split(".")
    # Browsers can interpret shortened, octal and hexadecimal hosts as IP addresses.
    if re.fullmatch(r"[0-9]+|0x[0-9a-f]*", labels[-1]):
        return False
    return all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in labels)


def safe_url(raw: Any) -> str | None:
    """``raw`` when it may be shown to the Owner as a link, else None.

    It is text of at most :data:`MAX_URL` characters that starts with ``https://`` and holds only
    ASCII letters, digits and ``-._~:/?#@!$&'*+,;=%``: no blank space, bracket, parenthesis,
    quote, backslash, ``<`` or ``>``, so it can't break out of a Markdown link. ``urlsplit`` gives
    it a host with a dot, no user name, no password and no port, and the host is not an IP address
    and doesn't end in one of :data:`PRIVATE_NAMES`.

    Args:
        raw: The address from the answer.

    Returns:
        The same address, or None.
    """
    if not isinstance(raw, str):
        return None
    if _url_ok(raw):
        return raw
    return None


def _clean_text(text: str) -> str:
    """Clean and remove links from text.

    Args:
        text: The raw text.

    Returns:
        The cleaned text without links.
    """
    return without_links(clean(text))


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
    """
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise SearchError("unexpected answer")
    seen: set[str] = set()
    pages: list[Page] = []
    for item in data["results"]:
        if len(pages) == 5:
            break
        if not isinstance(item, dict):
            continue
        title_raw = item.get("title")
        content_raw = item.get("content")
        url_raw = item.get("url")
        if not isinstance(title_raw, str) or not isinstance(content_raw, str):
            continue
        if not content_raw.strip():
            continue
        if not isinstance(url_raw, str):
            continue
        url = safe_url(url_raw)
        if url is None or url in seen:
            continue
        title = _clean_text(title_raw)[:200]
        text = _clean_text(content_raw)[:2000]
        if not text.strip():
            continue
        seen.add(url)
        pages.append(Page(url=url, title=title, text=text))
    return pages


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
    """
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise SearchError("unexpected answer")
    for item in data["results"]:
        if not isinstance(item, dict):
            continue
        raw_content = item.get("raw_content")
        if raw_content is None or not isinstance(raw_content, str):
            continue
        text = _clean_text(raw_content)[:MAX_OPEN_TEXT]
        if not text.strip():
            return None
        return Page(url=url, title="", text=text)
    return None
