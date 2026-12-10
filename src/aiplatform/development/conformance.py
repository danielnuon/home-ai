"""G3's design standards conformance record and the D1/D2 checklists (spec 17.16, 17.17, 19.7).

G2 and G3 fail on a missing checklist line, and G3 refuses a conformance record that marks a
row not applicable without a reason or waived without the Owner's approval id. These are the
deterministic halves of those gates; the reviewing roles judge the content. Decision 235.
"""

import re
from dataclasses import dataclass

STANDARDS: tuple[str, ...] = (
    "Performance per unit of hardware", "Free by default", "Fail closed",
    "Two layers of configuration", "Hostile text is displayed, never executed", "Observable",
    "Still Water", "Intuitive by familiarity", "Undo beats confirmation", "Mobile first",
    "Calm motion", "Within the performance budget", "Accessible", "Documented as code",
)  # fmt: skip
"""The rows of 17.16, in order."""

VERDICTS: frozenset[str] = frozenset({"met", "not applicable", "waived"})
"""What a conformance row may say."""

D1_LINES = 7
"""Numbered items in the D1 checklist (17.17); G2 needs every one."""

D2_LINES = 11
"""Numbered items in the D2 checklist (17.17); G3 needs every one (9 only for R2)."""


@dataclass(frozen=True)
class Row:
    """One conformance-record row: ``| standard | verdict | evidence or reason |``."""

    standard: str
    verdict: str
    note: str


def parse_rows(markdown: str) -> list[Row]:
    """The rows of the first Markdown table whose header's first cell is ``Standard``.

    Header and ``---`` separator rows are skipped. Each cell is stripped; ``verdict`` is
    lower-cased. Rows with fewer than 3 cells get ``""`` for the missing ones; extra cells are
    ignored. Lines that do not start with ``|`` end the table.

    Args:
        markdown: The conformance record document.

    Returns:
        The rows in order; ``[]`` when there is no such table.
    """
    lines = markdown.splitlines()
    in_table = False
    rows: list[Row] = []

    for line in lines:
        stripped = line.strip()

        # Lines that do not start with | end the table
        if not stripped.startswith("|"):
            if in_table:
                break
            continue

        # Split on | and drop first and last empty pieces
        cells = stripped.split("|")[1:-1]
        cells = [c.strip() for c in cells]

        # Check if this is a separator row (all cells made of -, :, and spaces)
        is_separator = all(all(c in "-: " for c in cell) for cell in cells)

        if is_separator:
            continue

        if not in_table:
            # This is the header row
            in_table = True
            if not cells or cells[0] != "Standard":
                # Skip this table, look for next one
                in_table = False
                continue
            continue

        # This is a data row
        standard = cells[0] if len(cells) >= 1 else ""
        verdict = cells[1].lower() if len(cells) >= 2 else ""
        note = cells[2] if len(cells) >= 3 else ""

        rows.append(Row(standard=standard, verdict=verdict, note=note))

    return rows


def conformance_problems(rows: list[Row]) -> list[str]:
    """Why G3 refuses this record, as messages; empty when it passes.

    In this order: each ``STANDARDS`` entry with no row (``missing: <standard>``), matched
    case-insensitively after stripping; each row whose standard is not in ``STANDARDS``
    (``unknown: <standard>``); each repeated standard (``duplicate: <standard>``); each verdict
    not in ``VERDICTS`` (``bad verdict: <standard>``); ``met`` with an empty note (``no
    evidence: <standard>``); ``not applicable`` with an empty note (``no reason: <standard>``);
    ``waived`` whose note does not contain an approval id ``AP-`` followed by at least 6
    letters or digits (``no approval: <standard>``).

    Args:
        rows: From ``parse_rows``.

    Returns:
        The problems.
    """
    # Build a mapping from stripped-lowercase standard to list of rows
    standard_to_rows: dict[str, list[Row]] = {}
    for row in rows:
        key = row.standard.strip().lower()
        standard_to_rows.setdefault(key, []).append(row)

    problems: list[str] = []

    # 1. Missing standards (in STANDARDS order)
    for std in STANDARDS:
        if std.strip().lower() not in standard_to_rows:
            problems.append(f"missing: {std}")

    # 2. Unknown standards
    known = {s.strip().lower() for s in STANDARDS}
    for row in rows:
        if row.standard.strip().lower() not in known:
            problems.append(f"unknown: {row.standard}")

    # 3. Duplicate standards
    for std in STANDARDS:
        if len(standard_to_rows.get(std.strip().lower(), [])) > 1:
            problems.append(f"duplicate: {std}")

    # 4-7. Row-level checks
    approval_re = re.compile(r"AP-[A-Za-z0-9]{6,}")
    for row in rows:
        _check_row(row, approval_re, problems)

    return problems


def _check_row(row: Row, approval_re: re.Pattern[str], problems: list[str]) -> None:
    """Check a single row for verdict and note issues."""
    if row.verdict not in VERDICTS:
        problems.append(f"bad verdict: {row.standard}")
        return
    if row.verdict == "met" and row.note.strip() == "":
        problems.append(f"no evidence: {row.standard}")
    elif row.verdict == "not applicable" and row.note.strip() == "":
        problems.append(f"no reason: {row.standard}")
    elif row.verdict == "waived" and not approval_re.search(row.note):
        problems.append(f"no approval: {row.standard}")


def _find_section(lines: list[str], section_name: str) -> tuple[int, int]:
    """Return (start, end) indices for the section with the given heading.

    Args:
        lines: The document lines.
        section_name: The section heading to find.

    Returns:
        A tuple of (start_index, end_index). Returns (-1, -1) if not found.
    """
    for idx, line in enumerate(lines):
        m = re.match(r"^##\s+(.+)$", line)
        if m and m.group(1).strip().lower() == section_name:
            return _find_section_end(lines, idx)
    return -1, -1


def _find_section_end(lines: list[str], start: int) -> tuple[int, int]:
    """Find the end of the section starting at *start*.

    Args:
        lines: The document lines.
        start: The section start index.

    Returns:
        A tuple of (start_index, end_index).
    """
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if re.match(r"^##\s+", lines[j]):
            end = j
            break
    return start, end


def _collect_checked(lines: list[str], start: int, end: int, max_line: int) -> set[int]:
    """Collect checked line numbers from a section.

    Args:
        lines: The document lines.
        start: Section start index.
        end: Section end index.
        max_line: Maximum valid line number.

    Returns:
        Set of checked line numbers.
    """
    checked: set[int] = set()
    for idx in range(start + 1, end):
        m = re.match(r"^\- \[[xX]\] (\d+)\.\s+\S", lines[idx])
        if m:
            n = int(m.group(1))
            if 1 <= n <= max_line:
                checked.add(n)
    return checked


def checklist_problems(markdown: str, *, gate: str, risk_class: str) -> list[str]:
    """Missing lines of the D1 (``gate="G2"``) or D2 (``gate="G3"``) checklist.

    The checklist is the section whose level-2 heading is ``D1 checklist`` or ``D2 checklist``
    (case-insensitive). A line counts when it is ``- [x] <n>.`` followed by text (``x`` or
    ``X``), for ``n`` from 1 to ``D1_LINES`` or ``D2_LINES``. For G3 with ``risk_class`` other
    than ``R2``, line 9 is not required. Messages: ``no D1 checklist`` / ``no D2 checklist``
    when the section is absent (and nothing else), otherwise ``unchecked: <n>`` for each
    required number with no checked line, ascending.

    Args:
        markdown: ``plan.md`` for G2, the design document for G3.
        gate: ``G2`` or ``G3``.
        risk_class: The work item's class.

    Returns:
        The problems.

    Raises:
        ValueError: ``gate`` is neither ``G2`` nor ``G3``.
    """
    gate_upper = gate.upper()
    if gate_upper == "G2":
        section_name = "d1 checklist"
        max_line = D1_LINES
    elif gate_upper == "G3":
        section_name = "d2 checklist"
        max_line = D2_LINES
    else:
        raise ValueError(f"gate must be G2 or G3, got {gate!r}")

    lines = markdown.splitlines()
    section_start, section_end = _find_section(lines, section_name)

    if section_start == -1:
        return [f"no {section_name.split()[0].upper()} checklist"]

    checked = _collect_checked(lines, section_start, section_end, max_line)

    required = set(range(1, max_line + 1))
    if gate_upper == "G3" and risk_class != "R2":
        required.discard(9)

    unchecked = sorted(required - checked)
    return [f"unchecked: {n}" for n in unchecked]
