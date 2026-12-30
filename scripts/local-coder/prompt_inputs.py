"""Parse bounded source reads from a submitted job description."""

import re
from collections.abc import Callable

from prompt_budget import excerpt, within_budget


def _parse_range(command: str) -> tuple[str, int, int] | None:
    """Parse a single sed -n range command and return (file, start, end).

    Returns None if the command does not match the expected pattern.
    Raises ValueError only when the command starts with 'sed -n' but is
    malformed or unsafe.
    """
    # Match: sed -n A,Bp FILE  or  sed -n 'A,Bp' FILE
    m = re.match(r"^sed -n '(?P<range>\d+,\d+)p' (?P<file>.+)$", command)
    if m:
        return _validate(command, m.group("range"), m.group("file"))

    m = re.match(r"^sed -n (?P<range>\d+,\d+)p (?P<file>.+)$", command)
    if m:
        return _validate(command, m.group("range"), m.group("file"))

    if command.startswith("sed -n"):
        raise ValueError(f"Malformed sed command: {command}")
    return None


def _validate(command: str, range_str: str, file_str: str) -> tuple[str, int, int] | None:
    """Validate the parsed range and file components."""
    parts = range_str.split(",")
    if len(parts) != 2:
        raise ValueError(f"Invalid range in command: {command}")

    start_str, end_str = parts
    if len(start_str) > 9 or len(end_str) > 9:
        raise ValueError(f"Line number exceeds 9 digits in: {command}")

    if not start_str.isdigit() or not end_str.isdigit():
        raise ValueError(f"Non-numeric range in: {command}")

    start = int(start_str)
    end = int(end_str)

    if start <= 0 or end <= 0:
        raise ValueError(f"Line numbers must be positive in: {command}")

    if start > end:
        raise ValueError(f"Start must be <= end in: {command}")

    file_path = file_str.strip()

    if not file_path:
        raise ValueError(f"No file specified in: {command}")

    if not _is_valid_path(file_path):
        raise ValueError(f"Invalid file path in: {command}")

    return (file_path, start, end)


def _is_valid_path(path: str) -> bool:
    """Check if path is a valid relative file path.

    Rejects absolute paths, and path components starting with hyphen,
    a dot, or a double-dot.
    """
    if path.startswith("/"):
        return False

    components = path.split("/")
    for comp in components:
        if not comp:
            return False
        if comp.startswith("-"):
            return False
        if comp.startswith("."):
            return False
        if not re.match(r"^[A-Za-z0-9._+\-]+$", comp):
            return False
    return True


def _collect_commands_in_section(lines: list[str]) -> list[str]:
    """Collect backtick commands from one Read only these section."""
    commands: list[str] = []
    in_section = False
    for line in lines:
        stripped = line.strip()
        if stripped == "## Read only these":
            in_section = True
        elif stripped.startswith("## ") and in_section:
            in_section = False
        elif in_section:
            m = re.match(r"^- `(?P<cmd>[^`]+)`$", line)
            if m:
                commands.append(m.group("cmd"))
    return commands


def reading_list(spec: str) -> tuple[tuple[str, int, int], ...]:
    """Parse reading list from a job description spec.

    Extracts ``sed -n A,Bp FILE`` commands from every ``## Read only these``
    section in *spec*.  Each command must use single backticks and follow the
    exact ``sed -n`` format described below.

    Args:
        spec: The full job description text.

    Returns:
        A tuple of ``(FILE, A, B)`` tuples in the order they appear in the
        spec.

    Raises:
        ValueError: If a backtick command starts with ``sed -n`` but is
            malformed or unsafe.
    """
    results: list[tuple[str, int, int]] = []
    commands = _collect_commands_in_section(spec.splitlines())
    for cmd in commands:
        result = _parse_range(cmd)
        if result is not None:
            results.append(result)
    return tuple(results)


def _count_tokens(text: str) -> int:
    """Return the worker-estimate token count for a nonempty string.

    A nonempty string is counted as ``(len(text)+3)//4`` tokens.
    """
    return 0 if not text else (len(text) + 3) // 4


def fits(
    spec: str,
    source_for: Callable[[str], str | None],
    cap: int = 32768,
) -> bool:
    """Return True when the spec and all its declared excerpts fit within budget.

    Counts a nonempty string as ``(len(text)+3)//4`` tokens per worker estimate.
    Checks the spec first and returns False without loading any files if the
    spec alone already exceeds the budget.  Iterates ``reading_list(spec)`` in
    order, counting repeats even for the same path.  Resolves only by calling
    ``source_for(path)``, never accessing files directly.  A ``None`` result
    denotes a missing dependency and is left out.  If the source is empty or
    starts after EOF, no excerpt is printed so it is skipped.  Non-text loader
    results are rejected and errors are propagated.

    Args:
        spec: The job description text to check.
        source_for: A callable that maps a file path to its source text, or
            ``None`` if the file is missing.
        cap: The context cap in tokens.  Defaults to 32768.

    Returns:
        ``True`` when the spec plus all valid excerpts fit strictly below
        60 % of *cap*; ``False`` otherwise.

    Raises:
        ValueError: When *spec* is not a non-blank string, *cap* is not a
            positive integer, or *source_for* raises.
    """
    # Validate cap upfront (within_budget also validates spec, but we check
    # spec budget before loading any files).
    if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
        raise ValueError("cap must be a positive integer")

    # Charge spec first; return False without loading files if it exceeds budget.
    spec_tokens = _count_tokens(spec)
    if spec_tokens * 100 >= cap * 60:
        return False

    # Iterate reading_list in order, counting repeats.
    excerpts: list[str] = []
    for path, first, last in reading_list(spec):
        src = source_for(path)
        if src is None:
            # Missing dependency, leave it out.
            continue
        if not isinstance(src, str):
            raise ValueError(f"source_for returned non-text for {path}")
        try:
            ex = excerpt(src, first, last)
        except ValueError:
            # Empty source or first past EOF: skip.
            continue
        if ex:
            excerpts.append(ex)

    return within_budget(spec, excerpts, cap, _count_tokens)
