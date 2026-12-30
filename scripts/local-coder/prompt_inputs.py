"""Parse bounded source reads from a submitted job description."""

import re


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
