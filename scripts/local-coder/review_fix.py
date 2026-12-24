"""Fix task from a reviewer's findings.

Given a task id, the original task's front matter and body, and a string of
review findings, produce a new task spec that fixes the problems found.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

MAX_FINDINGS = 20
"""Findings kept in one fix spec."""


def _parse_findings(findings: str) -> list[str]:
    """Parse findings string into a list of cleaned finding lines.

    Args:
        findings: A string of review findings, one per line.

    Returns:
        A list of cleaned finding strings.

    Raises:
        ValueError: When no valid findings remain after processing.
    """
    lines = findings.splitlines()
    processed: list[str] = []
    for line in lines:
        line = line.strip()
        line = re.sub(r"\s+", " ", line)
        if not line or line.startswith("#"):
            continue
        if len(line) > 300:
            line = line[:300]
        processed.append(line)
        if len(processed) >= MAX_FINDINGS:
            break
    if not processed:
        raise ValueError("no findings")
    return processed


def _extract_section(text: str, heading: str) -> str:
    """Extract a section body from the given text.

    Args:
        text: The full body text.
        heading: The section heading without ##.

    Returns:
        The section text, or empty string when absent.
    """
    pattern = rf"^## {heading}\s*$"
    lines = text.splitlines()
    in_section = False
    section_lines: list[str] = []
    for line in lines:
        if in_section:
            if line.startswith("## "):
                break
            section_lines.append(line)
        elif re.match(pattern, line):
            in_section = True
    return "\n".join(section_lines).strip()


def fix_spec(
    task_id: str, front: Mapping[str, Any], body: str, findings: str, number: int
) -> tuple[str, str]:
    """The task that fixes what a review of ``task_id``'s branch found; ``(new id, spec)``.

    Args:
        task_id: The original task id.
        front: The original task's parsed front matter.
        body: The original task's body text.
        findings: A string of review findings, one per line.
        number: The finding set number (1-based).

    Returns:
        A tuple of (new task id, full task spec string).

    Raises:
        ValueError: When ``number`` is less than 1 or no valid findings remain.
    """
    if number < 1:
        raise ValueError("number must be 1 or more")

    processed = _parse_findings(findings)
    new_id = f"{task_id[:58]}-f{number}"

    new_front: dict[str, Any] = {
        "id": new_id,
        "kind": "fix",
        "risk": front.get("risk", "R1"),
        "priority": front.get("priority", 50),
        "steps": front.get("steps", 60),
        "minutes": front.get("minutes", 40),
        "data_class": front.get("data_class", "public"),
        "depends_on": [task_id],
    }
    for key in ("tests", "allowed_paths", "checks"):
        if key in front:
            new_front[key] = front[key]

    goal_text = _extract_section(body, "Goal")
    if len(goal_text) > 3000:
        goal_text = goal_text[:3000]
    read_only_text = _extract_section(body, "Read only these")

    sections: list[tuple[str, str]] = [
        (
            "Goal",
            "A review of the finished branch found the problems below. "
            "Check each one. For each real one, add a test that fails now, "
            "then fix the code. Leave the rest alone and say why when you "
            "submit. You may add tests; never remove or loosen one.",
        ),
        ("Findings", "\n".join(f"- {f}" for f in processed)),
    ]
    if goal_text:
        sections.append(("Original goal", goal_text))
    if read_only_text:
        sections.append(("Read only these", read_only_text))

    import work_plan

    sections.append(("Boundaries", work_plan.BOUNDARIES))

    spec = work_plan.task_spec(
        front=new_front,
        title=f"Fix what the review of {task_id} found",
        sections=sections,
    )
    return (new_id, spec)
