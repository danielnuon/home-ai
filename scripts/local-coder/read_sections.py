"""Extract quoted commands from '## Read only these' sections.

Parses Markdown specs to find backtick-quoted commands within the
'## Read only these' section, ignoring fenced code blocks and other
headings that end the section.
"""

import re


def commands(spec: str) -> tuple[str, ...]:
    """Extract quoted commands from '## Read only these' sections.

    Finds all backtick-quoted strings on each line within a
    '## Read only these' section. Fenced code blocks (triple
    backticks) and their content are ignored. A level 1 or level 2
    heading ends the section. Empty or unclosed backtick content is
    ignored.

    Args:
        spec: The full spec text to parse.

    Returns:
        A tuple of quoted command strings found, in order.
    """
    lines = spec.splitlines()
    in_section = False
    in_fence = False
    results: list[str] = []

    for line in lines:
        stripped = line.strip()

        # Toggle fenced code block state on triple backtick lines
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue

        # Skip lines inside fenced code blocks
        if in_fence:
            continue

        # Section start
        if stripped == "## Read only these":
            in_section = True
            continue

        # Section end: level 1 or 2 heading
        if in_section and re.match(r"^#{1,2} ", line):
            in_section = False
            continue

        # Extract backtick-quoted commands
        if in_section:
            _extract(line, results)

    return tuple(results)


def _extract(line: str, results: list[str]) -> None:
    """Append stripped backtick content from *line* to *results*."""
    for match in re.finditer(r"`([^`]+)`", line):
        content = match.group(1).strip()
        if content:
            results.append(content)
