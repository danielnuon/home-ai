"""Links in a lead's reply: only ones the Owner can trust (spec v2 section 17.3).

Security-critical. A web page could get Atlas to write a link that carries something from a note
in its address, and one tap would send it. So a model's own links lose their ``https:`` and show
as plain words. The sources of a lookup are added afterwards by code.

Queue task wl8 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from collections.abc import Collection, Sequence
from typing import NoReturn

MARK = "(link) "
BLANK = " \t\r\n"
"""What ends an address here. Python's ``\\s`` differs from the browser's, so it is not used."""
MAX_SOURCES = 8


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def links_in(text: str) -> frozenset[str]:
    """The addresses written out in ``text``.

    An address starts at ``http:``, ``https:`` or ``mailto:`` in any case, wherever it stands, and
    runs to the next :data:`BLANK` character or the end. Another invisible character doesn't end
    it, because the browser may not end it there. Characters from ``).,;:!?]*_"'>`` at its end are
    cut off, one after another.

    Args:
        text: A message.

    Returns:
        The addresses, exactly as written.
    """
    _ = text
    _not_written("wl8")


def without_links(text: str, allowed: Collection[str]) -> str:
    """``text`` where every address that is not in ``allowed`` can no longer be a link.

    Addresses are found as in `links_in`. For each one not in ``allowed`` (compared exactly),
    ``http:``, ``https:`` or ``mailto:`` and any ``/`` or backslash right after it become
    :data:`MARK`; the rest of the address stays and is searched again, so no removal can join two
    halves into a new address. The result never holds an address outside ``allowed``, and running
    this twice changes nothing more.

    Args:
        text: The model's words, also while they are still being written.
        allowed: Addresses the Owner typed, or that an earlier reply on this branch already holds.

    Returns:
        The safe text.
    """
    _ = (text, allowed)
    _not_written("wl8")


def footer(searched: Sequence[str], urls: Sequence[str], ignored: int = 0) -> str:
    r"""The lines code adds under a reply that used a lookup.

    A blank line, then ``"Looked up: “<first>”, then “<second>”"`` with each of the characters
    ``\\`*_{}[]()<>#|~`` left out of the searches and runs of blank space made one space. When
    ``urls`` is not empty, a new paragraph ``"Sources: "`` and at most :data:`MAX_SOURCES` links
    ``[<n> <host>](<url>)`` joined with ``" · "``, where ``<n>`` counts from 1, so ``[1]`` in the
    reply points at one. ``<host>`` is ``urlsplit(url).hostname`` without a leading ``www.``. A
    page's title is never shown, since its author chose it. When ``ignored`` is 1 or more, a last
    paragraph ``"Left out 1 page that tried to give Atlas orders."`` (``"2 pages"``).

    Args:
        searched: What was looked up, in order; not empty.
        urls: Addresses that passed `web_lookup.search.safe_url`.
        ignored: How many pages were left out.

    Returns:
        The text to add, starting with two newlines.
    """
    _ = (searched, urls, ignored)
    _not_written("wl8")
