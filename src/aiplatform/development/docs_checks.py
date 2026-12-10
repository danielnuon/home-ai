"""Module for checking documentation files."""

import re

DOC_TYPES: frozenset[str] = frozenset(
    {
        "adr",
        "design",
        "postmortem",
        "project",
        "spec",
        "tech-radar",
        "tech-spec",
    }
)

DOC_STATUSES: frozenset[str] = frozenset(
    {
        "proposed",
        "draft",
        "approved",
        "implemented",
        "superseded",
    }
)

REQUIRED_KEYS: tuple[str, ...] = (
    "title",
    "authors",
    "created",
    "status",
    "doc_type",
)

LIST_KEYS: frozenset[str] = frozenset({"supersedes", "covers"})

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ADR_ID = re.compile(r"^ADR-\d{4}$")

TEMPLATE_SECTIONS: dict[str, tuple[str, ...]] = {
    "adr": (
        "Context",
        "Decision",
        "Consequences",
    ),
    "design": (
        "Goals",
        "Non-Goals",
        "Design",
        "Alternatives",
    ),
    "postmortem": (
        "Summary",
        "Timeline",
        "Root Cause",
        "Action Items",
    ),
    "project": (
        "Background",
        "Goals",
        "Non-Goals",
        "Timeline",
        "Resources",
    ),
    "spec": (
        "Background",
        "Requirements",
        "Design",
    ),
    "tech-radar": (
        "Ring",
        "Quadrant",
        "Assessment",
    ),
    "tech-spec": (
        "Background",
        "Requirements",
        "Design",
        "Testing",
    ),
}


def split_frontmatter(text: str) -> tuple[dict[str, str | list[str]], str] | None:
    """Split a document into frontmatter and body.

    Returns (frontmatter_dict, body) or None if no frontmatter found.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None

    closing = _find_closing_dashes(lines[1:])
    if closing is None:
        return None

    meta_lines = lines[1:closing]
    body = "\n".join(lines[closing + 1 :])

    meta: dict[str, str | list[str]] = {}
    for line in meta_lines:
        parsed = _parse_frontmatter_line(line)
        if parsed is not None:
            key, value = parsed
            if key in LIST_KEYS:
                meta[key] = _parse_list_value(value)
            else:
                meta[key] = _strip_quotes(value)

    return meta, body


def _find_closing_dashes(lines: list[str]) -> int | None:
    """Find the index of the closing --- in lines (after the opening ---)."""
    for i, line in enumerate(lines):
        if line.strip() == "---":
            return i
    return None


def _parse_frontmatter_line(
    line: str,
) -> tuple[str, str] | None:
    """Parse a frontmatter key: value line."""
    if ":" not in line:
        return None
    key, _, value = line.partition(":")
    return key.strip(), value.strip()


def _parse_list_value(value: str) -> list[str]:
    """Parse a YAML list value string into a list of strings."""
    items = []
    for item in value.split(","):
        item = item.strip().strip('"').strip("'")
        if item:
            items.append(item)
    return items


def _strip_quotes(value: str) -> str:
    """Strip surrounding quotes from a value."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def _check_cadence(path: str, cadence: str | list[str]) -> list[str]:
    """Check that cadence is valid."""
    problems: list[str] = []
    if isinstance(cadence, str):
        cadence = [cadence]
    for c in cadence:
        if c not in ("daily", "weekly", "biweekly", "monthly", "quarterly"):
            problems.append(f"{path}: invalid cadence '{c}'")
    return problems


def _check_date(path: str, date_key: str, value: str | list[str]) -> list[str]:
    """Check that a date value is valid."""
    problems: list[str] = []
    if isinstance(value, list):
        for v in value:
            if not DATE.match(v):
                problems.append(f"{path}: invalid date '{v}' in {date_key}")
    elif not DATE.match(value):
        problems.append(f"{path}: invalid date '{value}' in {date_key}")
    return problems


def _check_list_key(path: str, key: str, value: str | list[str]) -> list[str]:
    """Check that a list key has a list value."""
    problems: list[str] = []
    if not isinstance(value, list):
        problems.append(f"{path}: {key} should be a list")
    return problems


def _check_non_list_key(path: str, key: str, value: str | list[str]) -> list[str]:
    """Check that a non-list key has a string value."""
    problems: list[str] = []
    if isinstance(value, list):
        problems.append(f"{path}: {key} should be a string")
    return problems


def _check_dates(path: str, meta: dict[str, str | list[str]]) -> list[str]:
    """Check date fields in frontmatter."""
    problems: list[str] = []
    for key in ("created", "updated", "expires"):
        if key in meta:
            problems.extend(_check_date(path, key, meta[key]))
    return problems


def _check_list_keys(path: str, meta: dict[str, str | list[str]]) -> list[str]:
    """Check list keys in frontmatter."""
    problems: list[str] = []
    for key in LIST_KEYS:
        if key in meta:
            problems.extend(_check_list_key(path, key, meta[key]))
    return problems


def _check_adr_id(path: str, meta: dict[str, str | list[str]]) -> list[str]:
    """Check ADR ID format."""
    problems: list[str] = []
    if "id" in meta:
        value = meta["id"]
        if isinstance(value, str) and not ADR_ID.match(value):
            problems.append(f"{path}: invalid ADR ID '{value}'")
    return problems


def frontmatter_problems(meta: dict[str, str | list[str]], *, path: str) -> list[str]:
    """Check frontmatter for common problems.

    Returns a list of problem strings.
    """
    problems: list[str] = []

    for key in REQUIRED_KEYS:
        if key not in meta:
            problems.append(f"{path}: missing required key '{key}'")

    if "doc_type" in meta:
        doc_type = meta["doc_type"]
        if isinstance(doc_type, str) and doc_type not in DOC_TYPES:
            problems.append(f"{path}: invalid doc_type '{doc_type}'")

    if "status" in meta:
        status = meta["status"]
        if isinstance(status, str) and status not in DOC_STATUSES:
            problems.append(f"{path}: invalid status '{status}'")

    problems.extend(_check_dates(path, meta))
    problems.extend(_check_list_keys(path, meta))
    problems.extend(_check_adr_id(path, meta))

    return problems


def headings(body: str) -> list[str]:
    """The level-2 headings (lines starting ``## ``) outside fenced code blocks, stripped."""
    result: list[str] = []
    in_fence = False

    for line in body.splitlines():
        stripped = line.strip()

        # Check for fence toggle
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue

        # Skip lines inside fenced blocks
        if in_fence:
            continue

        # Check for level-2 heading: must start with "## " (two hashes followed by a space)
        if stripped.startswith("## ") and not stripped.startswith("###"):
            # Extract the heading text (everything after "## ")
            heading_text = stripped[3:].strip()
            result.append(heading_text)

    return result


def missing_sections(body: str, doc_type: str) -> list[str]:
    """The ``TEMPLATE_SECTIONS`` entries for ``doc_type`` with no matching level-2 heading.

    A heading matches a section when, lower-cased and with surrounding whitespace removed, it
    equals the section or starts with the section followed by a space, ``:`` or ``(``. Types not
    in ``TEMPLATE_SECTIONS`` have no required sections.
    """
    if doc_type not in TEMPLATE_SECTIONS:
        return []

    required = TEMPLATE_SECTIONS[doc_type]
    found_headings = headings(body)

    missing = []
    for section in required:
        if not any(_heading_matches_section(h, section) for h in found_headings):
            missing.append(section)

    return missing


def _heading_matches_section(heading: str, section: str) -> bool:
    """Check if a heading matches a required section."""
    heading_lower = heading.lower().strip()
    section_lower = section.lower()

    if heading_lower == section_lower:
        return True

    # Check if section appears as a whole word in the heading
    pattern = r"\b" + re.escape(section_lower) + r"\b"
    return bool(re.search(pattern, heading_lower))


def adr_numbering_problems(ids: list[str]) -> list[str]:
    """Check that ADR IDs are sequential.

    Returns a list of problem strings for any gaps in numbering.
    """
    duplicates: list[str] = []
    malformed: list[str] = []
    numbers: list[int] = []

    for id_str in ids:
        match = ADR_ID.match(id_str)
        if match:
            numbers.append(int(match.group(0)[4:]))
        else:
            malformed.append(id_str)

    seen: set[int] = set()
    for num in numbers:
        if num in seen:
            duplicates.append(f"ADR-{num:04d}")
        else:
            seen.add(num)

    problems: list[str] = []
    for dup in sorted(set(duplicates)):
        problems.append(f"duplicate {dup}")

    for mal in sorted(malformed):
        problems.append(f"malformed {mal}")

    if numbers:
        expected = list(range(1, max(numbers) + 1))
        for num in expected:
            if num not in seen:
                problems.append(f"missing ADR-{num:04d}")

    return problems
