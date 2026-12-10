"""Docs checks for product repositories (spec 19.6, 19.7, 22.9; decision 235).

Run inside ``make ci``. Documents are outside input written by agents, so the parser accepts
only the frontmatter subset of 22.9 (``key: value`` and ``key: [a, b]`` lines) and reports
problems as strings; it never evaluates anything. No PyYAML (the sandbox and CI lack it).
"""

import re

from aiplatform.development._stub import not_written

DOC_TYPES: frozenset[str] = frozenset(
    {
        "adr",
        "prd",
        "design",
        "runbook",
        "test-plan",
        "report",
        "policy",
        "postmortem",
        "release-packet",
    }
)
"""``type`` values (22.9)."""

DOC_STATUSES: frozenset[str] = frozenset(
    {"draft", "in-review", "approved", "accepted", "superseded", "deprecated"}
)
"""``status`` values (22.9, 19.6)."""

REQUIRED_KEYS: tuple[str, ...] = (
    "id", "title", "type", "status", "owner_role", "approver", "created", "last_reviewed",
    "review_cadence_days", "data_class",
)  # fmt: skip
"""Keys every engineering document has (22.9); the rest are optional."""

LIST_KEYS: frozenset[str] = frozenset({"supersedes", "covers"})
"""Keys whose value is a ``[a, b]`` list."""

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
"""``created`` and ``last_reviewed``: ISO dates."""

ADR_ID = re.compile(r"^ADR-\d{4}$")
"""An ADR's ``id``."""

TEMPLATE_SECTIONS: dict[str, tuple[str, ...]] = {
    "adr": (
        "Context", "Decision drivers", "Options considered", "Decision", "Consequences", "Links",
    ),
    "design": (
        "Summary", "Goals and non-goals", "Background", "Proposed design", "Alternatives",
        "Data and API", "Security and privacy", "Failure modes", "Observability",
        "Rollout and rollback", "Testing", "Open questions",
    ),
    "prd": (
        "Problem", "Users", "Goals and success metrics", "Scope and non-goals", "User stories",
        "Non-functional requirements", "Dependencies", "Risks", "Open questions",
    ),
    "runbook": (
        "Purpose", "Preconditions", "Detection and alerts", "Triage", "Remediation",
        "Verification", "Rollback", "Escalation", "Owners", "Last tested",
    ),
    "postmortem": (
        "Summary", "Impact", "Timeline", "Root cause", "Contributing factors",
        "What went well and badly", "Action items", "Lessons",
    ),
    "release-packet": (
        "Version", "Changelog", "Documents updated", "Migration plan", "Rollback plan",
        "Monitoring", "Known issues", "Approvals",
    ),
}  # fmt: skip
"""Required ``## `` sections per document type (19.7); title and status live in frontmatter."""


def split_frontmatter(text: str) -> tuple[dict[str, str | list[str]], str] | None:
    """Split a document into its frontmatter and body.

    The document starts with a line ``---``; the frontmatter ends at the next line that is
    exactly ``---``. Each frontmatter line is blank, a ``#`` comment, or ``key: value`` where
    ``key`` matches ``[a-z_]+``. A value has any trailing `` # comment`` removed and is
    stripped; a value of the form ``[a, b]`` becomes a list of stripped non-empty items
    (``[]`` is an empty list). Quotes around a scalar (``"x"`` or ``'x'``) are removed.

    Args:
        text: The whole document.

    Returns:
        ``(frontmatter, body)``, or None when there is no frontmatter, it is not closed, a line
        is not of the forms above, or a key repeats.
    """
    lines = text.replace("\r\n", "\n").split("\n")

    # Must start with ---
    if not lines or lines[0] != "---":
        return None

    # Find the closing ---
    close_idx = _find_closing_dashes(lines)
    if close_idx is None:
        return None

    # Parse frontmatter lines
    frontmatter: dict[str, str | list[str]] = {}
    seen_keys: set[str] = set()

    for i in range(1, close_idx):
        result = _parse_frontmatter_line(lines[i], frontmatter, seen_keys)
        if not result:
            return None

    # Body is everything after the closing ---
    body_lines = lines[close_idx + 1 :]
    body = "\n".join(body_lines)

    return (frontmatter, body)


def _find_closing_dashes(lines: list[str]) -> int | None:
    """Find the index of the closing --- line."""
    for i in range(1, len(lines)):
        if lines[i] == "---":
            return i
    return None


def _parse_frontmatter_line(
    line: str, frontmatter: dict[str, str | list[str]], seen_keys: set[str]
) -> bool:
    """Parse a single frontmatter line. Returns False if the line is invalid."""
    # Skip blank lines
    if line == "":
        return True

    # Skip comment lines
    if line.startswith("#"):
        return True

    # Must be key: value
    colon_idx = line.find(":")
    if colon_idx == -1:
        return False

    key = line[:colon_idx]
    value = line[colon_idx + 1 :]

    # Key must match [a-z_]+ with no surrounding spaces
    if not re.match(r"^[a-z_]+$", key):
        return False

    # Check for repeated keys
    if key in seen_keys:
        return False
    seen_keys.add(key)

    # Remove trailing comment (space then #)
    comment_idx = value.find(" #")
    if comment_idx != -1:
        value = value[:comment_idx]

    # Strip the value
    value = value.strip()

    # Handle list values [...]
    if value.startswith("[") and value.endswith("]"):
        frontmatter[key] = _parse_list_value(value)
    else:
        frontmatter[key] = _strip_quotes(value)

    return True


def _parse_list_value(value: str) -> list[str]:
    """Parse a [a, b] list value into a list of stripped, unquoted items."""
    inner = value[1:-1]
    if inner == "":
        return []
    items = [item.strip() for item in inner.split(",")]
    items = [item for item in items if item]
    return [_strip_quotes(item) for item in items]


def _strip_quotes(value: str) -> str:
    """Remove surrounding quotes from a scalar value."""
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    return value


def _check_cadence(path: str, cadence: str | list[str]) -> list[str]:
    """Check review_cadence_days is a positive integer."""
    if not isinstance(cadence, str):
        return [f"{path}: review_cadence_days must be a positive integer"]
    try:
        val = int(cadence)
        if val <= 0:
            return [f"{path}: review_cadence_days must be positive"]
    except (ValueError, TypeError):
        return [f"{path}: review_cadence_days must be a positive integer"]
    return []


def _check_date(path: str, date_key: str, value: str | list[str]) -> list[str]:
    """Check a date field matches the DATE pattern."""
    if not isinstance(value, str) or not DATE.match(value):
        return [f"{path}: {date_key} does not match DATE"]
    return []


def _check_list_key(path: str, key: str, value: str | list[str]) -> list[str]:
    """Check a LIST_KEYS value is a list."""
    if not isinstance(value, list):
        return [f"{path}: {key} must be a list"]
    return []


def _check_non_list_key(path: str, key: str, value: str | list[str]) -> list[str]:
    """Check a non-LIST_KEYS value is not a list."""
    if isinstance(value, list):
        return [f"{path}: {key} must not be a list"]
    return []


def _check_dates(path: str, meta: dict[str, str | list[str]]) -> list[str]:
    """Check created and last_reviewed match DATE."""
    problems: list[str] = []
    for date_key in ("created", "last_reviewed"):
        if date_key in meta:
            problems.extend(_check_date(path, date_key, meta[date_key]))
    return problems


def _check_list_keys(path: str, meta: dict[str, str | list[str]]) -> list[str]:
    """Check LIST_KEYS values are lists and other keys are not."""
    problems: list[str] = []
    for key in sorted(LIST_KEYS):
        if key in meta:
            problems.extend(_check_list_key(path, key, meta[key]))
    for key in sorted(meta.keys()):
        if key not in LIST_KEYS:
            problems.extend(_check_non_list_key(path, key, meta[key]))
    return problems


def _check_adr_id(path: str, meta: dict[str, str | list[str]]) -> list[str]:
    """Check ADR id matches ADR_ID pattern."""
    if "type" in meta and meta["type"] == "adr" and "id" in meta:
        id_val = meta["id"]
        if isinstance(id_val, str) and not ADR_ID.match(id_val):
            return [f"{path}: id does not match ADR_ID"]
    return []


def frontmatter_problems(meta: dict[str, str | list[str]], *, path: str) -> list[str]:
    """Problems with one document's frontmatter, as ``"<path>: <problem>"`` strings.

    In this order: each missing ``REQUIRED_KEYS`` key (``missing <key>``); ``type`` not in
    ``DOC_TYPES``; ``status`` not in ``DOC_STATUSES``; ``created`` or ``last_reviewed`` not
    matching ``DATE``; ``review_cadence_days`` not a positive integer; ``data_class`` not one of
    ``public``, ``internal``, ``restricted``; an ``adr`` whose ``id`` does not match ``ADR_ID``;
    a ``LIST_KEYS`` key whose value is not a list, or any other key whose value is a list.
    A key that is missing is reported once and not checked further.

    Args:
        meta: The frontmatter from ``split_frontmatter``.
        path: The document's repository path, for the messages.

    Returns:
        The problems; empty when the frontmatter is valid.
    """
    problems: list[str] = []

    # 1. Missing required keys
    for key in REQUIRED_KEYS:
        if key not in meta:
            problems.append(f"{path}: missing {key}")

    # 2. type not in DOC_TYPES
    if "type" in meta and meta["type"] not in DOC_TYPES:
        problems.append(f"{path}: type not in {sorted(DOC_TYPES)}")

    # 3. status not in DOC_STATUSES
    if "status" in meta and meta["status"] not in DOC_STATUSES:
        problems.append(f"{path}: status not in {sorted(DOC_STATUSES)}")

    # 4. created or last_reviewed not matching DATE
    problems.extend(_check_dates(path, meta))

    # 5. review_cadence_days not a positive integer
    if "review_cadence_days" in meta:
        problems.extend(_check_cadence(path, meta["review_cadence_days"]))

    # 6. data_class not one of public, internal, restricted
    if "data_class" in meta and meta["data_class"] not in ("public", "internal", "restricted"):
        problems.append(f"{path}: data_class must be public, internal, or restricted")

    # 7. ADR id check
    problems.extend(_check_adr_id(path, meta))

    # 8. LIST_KEYS check and any other key with list value
    problems.extend(_check_list_keys(path, meta))

    return problems


def headings(body: str) -> list[str]:
    """The level-2 headings (lines starting ``## ``) outside fenced code blocks, stripped."""
    _ = body
    not_written("ds1")


def missing_sections(body: str, doc_type: str) -> list[str]:
    """The ``TEMPLATE_SECTIONS`` entries for ``doc_type`` with no matching level-2 heading.

    A heading matches a section when, lower-cased and with surrounding whitespace removed, it
    equals the section or starts with the section followed by a space, ``:`` or ``(``. Types not
    in ``TEMPLATE_SECTIONS`` have no required sections.

    Args:
        body: The document after its frontmatter.
        doc_type: The frontmatter ``type``.

    Returns:
        Missing sections in template order.
    """
    _ = (body, doc_type)
    not_written("ds2")


def adr_numbering_problems(ids: list[str]) -> list[str]:
    """Problems with a repository's ADR ids: they must be ``ADR-0001`` to ``ADR-<n>`` with no gap.

    Reports ``duplicate <id>``, ``malformed <id>`` (not ``ADR_ID``) and ``missing ADR-<nnnn>``
    for each gap below the highest number, each list sorted.

    Args:
        ids: Every ADR id found, in any order.

    Returns:
        The problems; empty when numbering is sequential.
    """
    _ = ids
    not_written("ds3")
