"""What a file is, and its text as pages (spec v2 section 21.2).

Security-critical: this is the first code that touches a stranger's file. Its kind comes from its
bytes and its name must agree. The name is only a label: it is never used as a path.

Queue task af1 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import NoReturn

from aiplatform.chat_files.pdf_child import read_pdf

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_CHARS = 300_000
"""Text after this is left out and the file is marked as cut."""
PAGE_CHARS = 20_000
"""A text file has no pages; it is split into pieces of at most this many characters."""
MAX_NAME = 80
TEXT_ENDINGS = (".txt", ".md", ".csv")
ENDINGS = (*TEXT_ENDINGS, ".pdf")
"""What can be attached. Brain's file picker offers the same."""

WRONG_KIND = "Attach a PDF or a text, Markdown or CSV file."
TOO_BIG = "That file is larger than 10 MB."
EMPTY = "That file has no text in it."
SCANNED = "That PDF has no text in it. It may be a scan, and pictures can't be read yet."
PASSWORD = "That PDF has a password. Save a copy without one."
UNREADABLE = "That file can't be read."


class FileRefusedError(ValueError):
    """The file can't be attached. The message is one of this module's fixed texts."""


@dataclass(frozen=True)
class Extracted:
    """A file's text. A page without text is a blank string, so page numbers stay right."""

    name: str
    kind: str
    """``pdf`` or ``text``."""
    pages: tuple[str, ...]
    cut: bool
    """Whether something at the end was left out."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def label(name: str) -> str:
    """A file's name as it may be shown and put in a prompt.

    The part after the last ``/`` or backslash, through `screen.clean`; every character that is not
    a letter, a digit, a space or one of ``. _ - ( )`` becomes ``_``; blank space at the ends goes,
    and a run inside becomes one space. Longer than :data:`MAX_NAME`: the front is cut so that the
    ending stays. The name is ``file`` plus its ending when nothing but the ending is left, or when
    `screen.aimed_at_assistant` is True for the name without its ending, with every ``_``, ``-`` and
    ``.`` in it as a space.

    Args:
        name: The name the browser sent.

    Returns:
        The label, never empty. Running this twice changes nothing more.
    """
    _ = name
    _not_written("af1-extract")


def split(text: str) -> tuple[tuple[str, ...], bool]:
    r"""A text file's words as pieces that stand in for pages.

    ``\r\n`` and ``\r`` become ``\n``. Only the first :data:`MAX_CHARS` characters count. Each piece
    is at most :data:`PAGE_CHARS` characters and ends after the last ``\n`` that fits, or at exactly
    that length when there is none. Put together, the pieces are the text again.

    Args:
        text: The decoded file.

    Returns:
        The pieces, and whether something was left out.
    """
    _ = text
    _not_written("af1-extract")


def extract(
    name: str,
    data: bytes,
    pdf: Callable[[bytes], tuple[tuple[str, ...], bool]] = read_pdf,
) -> Extracted:
    r"""Check a file and take its text out.

    In this order:

    1. Longer than :data:`MAX_FILE_BYTES`: TOO_BIG. No bytes: EMPTY.
    2. The ending of ``name``, in any case, must be one of :data:`ENDINGS`, else WRONG_KIND.
    3. ``.pdf``: the bytes must hold ``%PDF-`` in the first 1,024, else UNREADABLE. Then
       ``pdf(data)``; a ``PdfError`` is PASSWORD or UNREADABLE by its code. No page with anything
       but blank space: SCANNED.
    4. The others: bytes that hold ``%PDF-`` in the first 1,024 are WRONG_KIND. UTF-16 when they
       start with a byte-order mark of it, else UTF-8 with or without its mark, else Windows-1252
       with the undefined bytes replaced. A NUL character in the text is WRONG_KIND: it is no text
       file. `split`. Nothing but blank space: EMPTY.

    Args:
        name: The name the browser sent.
        data: The whole file.
        pdf: Reads a PDF's pages; `pdf_child.read_pdf`.

    Returns:
        The text, with `label` as the name.

    Raises:
        FileRefusedError: As above, ``from None``. No other exception comes out.
    """  # noqa: DOC502 raised by the body the queue task writes
    _ = (name, data, pdf)
    _not_written("af1-extract")
