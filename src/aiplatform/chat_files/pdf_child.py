"""Taking the text out of a PDF, in a process of its own (spec v2 section 21.2).

Security-critical. A PDF is a stranger's input to a large parser. The parser is pure Python, so a
bad file can waste time or memory but not run code of its own; the child bounds both and dies with
them. It gets the bytes on stdin, no arguments, no environment and no file name, and answers one
JSON object: ``{"pages": [...], "cut": bool}`` or ``{"error": "<code>"}``. Nothing it or the parser
prints about a file is ever kept, as it could hold words from the file.
"""

import contextlib
import io
import json
import resource
import subprocess
import sys

MAX_PAGES = 200
"""Pages after this are left out and the file is marked as cut."""
MAX_CHARS = 300_000
"""Text after this is left out too."""
CHILD_SECONDS = 30
MEMORY_BYTES = 1024 * 1024 * 1024
"""Where the system enforces it (Linux; macOS ignores it). The time limit always holds."""
ERRORS = ("password", "unreadable")


class PdfError(ValueError):
    """The PDF gave no text. ``code`` is one of :data:`ERRORS`."""

    def __init__(self, code: str) -> None:
        """Carry the code only; never a word of the file."""
        super().__init__(code)
        self.code = code


def pages_of(data: bytes) -> tuple[list[str], bool]:
    """The text of each page, in this process. Only `main` and tests call this.

    Args:
        data: The whole file.

    Returns:
        One text for each page, blank for a page without any, and whether something was left out.

    Raises:
        PdfError: ``password`` when it can't be opened without one, ``unreadable`` for anything
            the parser can't read.
    """
    # Imported here: Brain's own process never loads the parser.
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            raise PdfError("password")
        pages: list[str] = []
        left = MAX_CHARS
        count = len(reader.pages)
        for number in range(min(count, MAX_PAGES)):
            text = reader.pages[number].extract_text()
            pages.append(text[:left])
            left -= len(pages[-1])
            if left <= 0:
                return pages, len(text) > len(pages[-1]) or number + 1 < count
        return pages, count > MAX_PAGES
    except PdfError:
        raise
    except Exception:  # noqa: BLE001 the parser raises many kinds for a malformed file
        raise PdfError("unreadable") from None


def read_pdf(data: bytes) -> tuple[tuple[str, ...], bool]:
    """The text of each page, read in a child process.

    Args:
        data: The whole file.

    Returns:
        As `pages_of`.

    Raises:
        PdfError: As `pages_of`; ``unreadable`` also when the child runs out of time or memory, or
            answers anything but its two forms.
    """
    try:
        done = subprocess.run(
            [sys.executable, "-I", "-m", "aiplatform.chat_files.pdf_child"],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=CHILD_SECONDS,
            env={},
            cwd="/",
            check=False,
        )
        answer = json.loads(done.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        raise PdfError("unreadable") from None
    if isinstance(answer, dict) and answer.get("error") in ERRORS:
        raise PdfError(answer["error"])
    if done.returncode != 0 or not isinstance(answer, dict) or set(answer) != {"pages", "cut"}:
        raise PdfError("unreadable")
    # A half character from the parser can't be stored or sent, so it becomes a question mark.
    pages = (str(page).encode("utf-8", "replace").decode("utf-8") for page in answer["pages"])
    return tuple(pages), bool(answer["cut"])


def _limit(kind: int, most: int) -> None:
    """Set one limit, where the system knows it."""
    with contextlib.suppress(OSError, ValueError):
        resource.setrlimit(kind, (most, most))


def main() -> int:
    """Read a PDF from stdin and answer on stdout.

    Returns:
        The exit code, 0 also for a refused file.
    """
    _limit(resource.RLIMIT_CPU, CHILD_SECONDS)
    _limit(resource.RLIMIT_AS, MEMORY_BYTES)
    _limit(resource.RLIMIT_FSIZE, 0)  # it may write no file
    try:
        pages, cut = pages_of(sys.stdin.buffer.read())
        answer: dict[str, object] = {"pages": pages, "cut": cut}
    except PdfError as exc:
        answer = {"error": exc.code}
    # ASCII only, so a lone surrogate from the parser can't stop the answer.
    sys.stdout.write(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
