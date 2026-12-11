"""Docs checks for product repositories (spec 19.6, 19.7, 22.9; decision 235).

Run inside ``make ci``. Documents are outside input written by agents, so the parser accepts
only the frontmatter subset of 22.9 (``key: value`` and ``key: [a, b]`` lines) and reports
problems as strings; it never evaluates anything. No PyYAML (the sandbox and CI lack it).
"""

import re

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

    # Find opening ---
    if not lines or lines[0].strip() != "---":
        return None

    # Find closing ---
    close_idx = _find_closing_dashes(lines)
    if close_idx is None:
        return None

    # Parse frontmatter lines
    frontmatter: dict[str, str | list[str]] = {}
    key_re = re.compile(r"^[a-z_]+$")

    for i in range(1, close_idx):
        line = lines[i]

        # Skip blank lines
        if line.strip() == "":
            continue

        # Skip comment lines
        if line.strip().startswith("#"):
            continue

        # Must be key: value
        colon_idx = line.find(":")
        if colon_idx < 0:
            return None

        key = line[:colon_idx]
        value = line[colon_idx + 1 :]

        # Key must match pattern with no surrounding spaces
        if not key_re.match(key):
            return None

        # Remove trailing comment (space then #)
        value = _strip_comment(value)

        # Strip value
        value = value.strip()

        # Check for repeated key
        if key in frontmatter:
            return None

        # Parse list values
        if value.startswith("[") and value.endswith("]"):
            frontmatter[key] = _parse_list(value)
        else:
            frontmatter[key] = _strip_quotes(value)

    body = "\n".join(lines[close_idx + 1 :])
    return (frontmatter, body)


def _find_closing_dashes(lines: list[str]) -> int | None:
    """Return the index of the closing --- or None."""
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return i
    return None


def _strip_comment(value: str) -> str:
    """Remove a trailing `` # comment`` from a value."""
    idx = value.find(" #")
    if idx >= 0:
        return value[:idx]
    return value


def _parse_list(value: str) -> list[str]:
    """Parse a ``[a, b]`` value into a list of stripped non-empty items."""
    inner = value[1:-1].strip()
    if inner == "":
        return []
    items = [item.strip() for item in inner.split(",")]
    return [item for item in items if item]


def _strip_quotes(value: str) -> str:
    """Remove surrounding quotes from a scalar value."""
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    return value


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
    missing: set[str] = set()

    for key in REQUIRED_KEYS:
        if key not in meta:
            missing.add(key)
            problems.append(f"{path}: missing {key}")

    _check_type(meta, path, problems)
    _check_status(meta, path, problems)
    _check_dates(meta, path, problems)
    _check_cadence(meta, path, problems)
    _check_data_class(meta, path, problems)
    _check_adr_id(meta, path, problems, missing)
    _check_list_keys(meta, path, problems)

    return problems


def _check_type(meta: dict[str, str | list[str]], path: str, problems: list[str]) -> None:
    """Check type is in DOC_TYPES."""
    if "type" in meta and meta["type"] not in DOC_TYPES:
        problems.append(f"{path}: type not in DOC_TYPES")


def _check_status(meta: dict[str, str | list[str]], path: str, problems: list[str]) -> None:
    """Check status is in DOC_STATUSES."""
    if "status" in meta and meta["status"] not in DOC_STATUSES:
        problems.append(f"{path}: status not in DOC_STATUSES")


def _check_dates(meta: dict[str, str | list[str]], path: str, problems: list[str]) -> None:
    """Check created and last_reviewed match DATE."""
    for date_key in ("created", "last_reviewed"):
        if date_key in meta and not DATE.match(str(meta[date_key])):
            problems.append(f"{path}: {date_key} not a valid date")


def _check_cadence(meta: dict[str, str | list[str]], path: str, problems: list[str]) -> None:
    """Check review_cadence_days is a positive integer."""
    if "review_cadence_days" not in meta:
        return
    cadence = meta["review_cadence_days"]
    if not isinstance(cadence, str):
        problems.append(f"{path}: review_cadence_days not a positive integer")
        return
    try:
        val = int(cadence)
    except ValueError:
        problems.append(f"{path}: review_cadence_days not a positive integer")
        return
    if val <= 0:
        problems.append(f"{path}: review_cadence_days not a positive integer")


def _check_data_class(meta: dict[str, str | list[str]], path: str, problems: list[str]) -> None:
    """Check data_class is one of public, internal, restricted."""
    if "data_class" in meta and meta["data_class"] not in (
        "public",
        "internal",
        "restricted",
    ):
        problems.append(f"{path}: data_class not one of public, internal, restricted")


def _check_adr_id(
    meta: dict[str, str | list[str]],
    path: str,
    problems: list[str],
    missing: set[str],
) -> None:
    """Check ADR id matches ADR_ID when type is adr."""
    if (
        "type" in meta
        and meta["type"] == "adr"
        and "id" in meta
        and not ADR_ID.match(
            str(meta["id"]),
        )
    ):
        problems.append(f"{path}: id does not match ADR_ID")


def _check_list_keys(meta: dict[str, str | list[str]], path: str, problems: list[str]) -> None:
    """Check LIST_KEYS values are lists and other keys are not lists."""
    for key in LIST_KEYS:
        if key in meta and not isinstance(meta[key], list):
            problems.append(f"{path}: {key} is not a list")
    for key, value in meta.items():
        if key not in LIST_KEYS and isinstance(value, list):
            problems.append(f"{path}: {key} is not a list")


def headings(body: str) -> list[str]:
    """The level-2 headings (lines starting ``## ``) outside fenced code blocks, stripped."""
    result: list[str] = []
    in_fence = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if stripped.startswith("## "):
            heading_text = stripped[3:].strip()
            result.append(heading_text)
    return result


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
    sections = TEMPLATE_SECTIONS.get(doc_type, ())
    found = [h.strip().lower() for h in headings(body)]
    missing: list[str] = []
    for section in sections:
        section_lower = section.lower()
        if not any(
            h == section_lower
            or h.startswith(section_lower + " ")
            or h.startswith(section_lower + ":")
            or h.startswith(section_lower + "(")
            for h in found
        ):
            missing.append(section)
    return missing


def adr_numbering_problems(ids: list[str]) -> list[str]:
    """Problems with a repository's ADR ids: they must be ``ADR-0001`` to ``ADR-<n>`` with no gap.

    Reports ``duplicate <id>``, ``malformed <id>`` (not ``ADR_ID``) and ``missing ADR-<nnnn>``
    for each gap below the highest number, each list sorted.

    Args:
        ids: Every ADR id found, in any order.

    Returns:
        The problems; empty when numbering is sequential.
    """
    duplicates: list[str] = []
    malformed: list[str] = []
    valid_ids: set[int] = set()

    for id_ in ids:
        if ADR_ID.match(id_):
            num = int(id_.split("-")[1])
            if num in valid_ids:
                duplicates.append(f"duplicate {id_}")
            else:
                valid_ids.add(num)
        else:
            malformed.append(f"malformed {id_}")

    # Find missing numbers (gaps below the highest)
    missing: list[str] = []
    if valid_ids:
        max_num = max(valid_ids)
        for n in range(1, max_num + 1):
            if n not in valid_ids:
                missing.append(f"missing ADR-{n:04d}")

    # Sort each category
    duplicates.sort()
    malformed.sort()
    missing.sort(key=lambda x: int(x.split()[-1].split("-")[1]))

    return duplicates + malformed + missing
