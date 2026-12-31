"""What a file is, and its text as pages (spec v2 section 21.2).

Security-critical: this is the first code that touches a stranger's file. Its kind comes from its
bytes and its name must agree. The name is only a label: it is never used as a path.

The docstrings and constants are the contract (pinned in ``test_factory_contracts.py``).
"""

import codecs
from collections.abc import Callable
from dataclasses import dataclass

from aiplatform.chat_files.pdf_child import PdfError, read_pdf
from aiplatform.web_lookup.screen import aimed_at_assistant, clean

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
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = clean(name)
    result = []
    for ch in name:
        if ch.isalnum() or ch in " ._-()":
            result.append(ch)
        else:
            result.append("_")
    name = "".join(result)
    name = " ".join(name.split())
    ending = ""
    for e in ENDINGS:
        if name.lower().endswith(e):
            ending = e
            break
    without_ending = name[: -len(ending)] if ending else name
    for ch in "_.-":
        without_ending = without_ending.replace(ch, " ")
    if not without_ending.strip() or aimed_at_assistant(without_ending):
        return "file" + ending
    if len(name) > MAX_NAME:
        name = "..." + name[-(MAX_NAME - 3) :]
    return name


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
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    cut = len(text) > MAX_CHARS
    text = text[:MAX_CHARS]
    pages = []
    start = 0
    while start < len(text):
        end = start + PAGE_CHARS
        if end >= len(text):
            pages.append(text[start:])
            break
        last_nl = text.rfind("\n", start, end)
        if last_nl > start:
            pages.append(text[start:last_nl])
            start = last_nl + 1
        else:
            pages.append(text[start:end])
            start = end
    return tuple(pages), cut


def _decoded(data: bytes) -> str:
    """Decode file bytes to text.

    UTF-16 (``utf-16``) only after codecs.BOM_UTF16_LE or _BE; if that fails, UNREADABLE.
    UTF-8 is ``utf-8-sig``; else data.decode (``cp1252``, ``replace``).

    Args:
        data: The file bytes.

    Returns:
        The decoded text.

    Raises:
        FileRefusedError: If the file is UNREADABLE.
    """
    if data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            raise FileRefusedError(UNREADABLE) from None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    return data.decode("cp1252", "replace")


def _check_size(data: bytes) -> None:
    """Check file size constraints.

    Args:
        data: The file bytes.

    Raises:
        FileRefusedError: If file is too big or empty.
    """
    if len(data) > MAX_FILE_BYTES:
        raise FileRefusedError(TOO_BIG) from None
    if not data:
        raise FileRefusedError(EMPTY) from None


def _check_ending(name: str) -> str:
    """Check the file ending is allowed.

    Args:
        name: The file name.

    Returns:
        The matching ending string.

    Raises:
        FileRefusedError: If the ending is not in ENDINGS.
    """
    name_lower = name.lower()
    for e in ENDINGS:
        if name_lower.endswith(e):
            return e
    raise FileRefusedError(WRONG_KIND) from None


def _handle_pdf(
    data: bytes, name: str, pdf: Callable[[bytes], tuple[tuple[str, ...], bool]]
) -> Extracted:
    """Handle a PDF file.

    Args:
        data: The file bytes.
        name: The file name.
        pdf: The PDF reader function.

    Returns:
        The Extracted result for the PDF.

    Raises:
        FileRefusedError: If unreadable, password-protected, or scanned.
    """
    if not data[:1024].startswith(b"%PDF-"):
        raise FileRefusedError(UNREADABLE) from None
    try:
        pages, _cut = pdf(data)
    except PdfError as exc:
        if hasattr(exc, "code") and exc.code == "password":
            raise FileRefusedError(PASSWORD) from None
        raise FileRefusedError(UNREADABLE) from None
    if all(p.isspace() or p == "" for p in pages):
        raise FileRefusedError(SCANNED) from None
    return Extracted(name=label(name), kind="pdf", pages=pages, cut=False)


def _handle_text(data: bytes, name: str) -> Extracted:
    """Handle a text file.

    Args:
        data: The file bytes.
        name: The file name.

    Returns:
        The Extracted result for the text file.

    Raises:
        FileRefusedError: If it looks like a PDF, contains NUL, or is empty.
    """
    if data[:1024].startswith(b"%PDF-"):
        raise FileRefusedError(WRONG_KIND) from None
    text = _decoded(data)
    if "\x00" in text:
        raise FileRefusedError(WRONG_KIND) from None
    pages, cut = split(text)
    if all(p.isspace() or p == "" for p in pages):
        raise FileRefusedError(EMPTY) from None
    return Extracted(name=label(name), kind="text", pages=pages, cut=cut)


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
    _check_size(data)
    kind = _check_ending(name)
    if kind == ".pdf":
        return _handle_pdf(data, name, pdf)
    return _handle_text(data, name)
