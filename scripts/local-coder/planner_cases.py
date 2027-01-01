"""Read the ten planner replay cases and check them.

This module loads a JSON file of replay cases, validates their structure,
and returns the parsed cases with requirements processed.
"""

import json
import re
from pathlib import Path
from typing import Any

import work_plan

FILE = "config/factory/planner_replays.json"

_BASE_RE = re.compile(r"[0-9a-f]{40}$")


def _check_id(case: dict[str, Any]) -> None:
    """Validate the id field of a replay case."""
    if not isinstance(case["id"], str):
        raise ValueError("id must be a string")
    if not case["id"].startswith("replay-"):
        raise ValueError(f"id must start with replay-: {case['id']}")
    if not re.fullmatch(work_plan.ITEM_ID, case["id"]):
        raise ValueError(f"id does not match ITEM_ID: {case['id']}")


def _check_past(case: dict[str, Any]) -> None:
    """Validate the past field of a replay case."""
    if not isinstance(case["past"], str):
        raise ValueError("past must be a string")
    if not case["past"].strip():
        raise ValueError("past must not be blank")


def _check_base(case: dict[str, Any]) -> None:
    """Validate the base field of a replay case."""
    if not isinstance(case["base"], str):
        raise ValueError("base must be a string")
    if not _BASE_RE.fullmatch(case["base"]):
        raise ValueError(f"base must match [0-9a-f]{{40}}: {case['base']}")


def _check_request(case: dict[str, Any]) -> None:
    """Validate the request field of a replay case."""
    if not isinstance(case["request"], str):
        raise ValueError("request must be a string")
    if not case["request"].strip():
        raise ValueError("request must not be blank")


def _check_reference(case: dict[str, Any]) -> None:
    """Validate the reference_first_pass field of a replay case."""
    if type(case["reference_first_pass"]) is not bool:
        raise ValueError("reference_first_pass must be a bool")


def _check_requirements(case: dict[str, Any]) -> None:
    """Validate the requirements field of a replay case."""
    if not isinstance(case["requirements"], dict):
        raise ValueError("requirements must be a dict")


def _checked(case: dict[str, Any]) -> None:
    """Validate a single replay case dict.

    Args:
        case: A case dictionary with keys id, past, base, request,
            reference_first_pass, requirements.

    Raises:
        ValueError: If any field is invalid.
    """
    if not isinstance(case, dict):
        raise ValueError("a case must be an object")
    expected_keys = {"id", "past", "base", "request", "reference_first_pass", "requirements"}
    if set(case) != expected_keys:
        missing = expected_keys - set(case)
        extra = set(case) - expected_keys
        parts = []
        if missing:
            parts.append(f"missing {missing}")
        if extra:
            parts.append(f"extra {extra}")
        raise ValueError("; ".join(parts))
    _check_id(case)
    _check_past(case)
    _check_base(case)
    _check_request(case)
    _check_reference(case)
    _check_requirements(case)


def load(top: Path) -> list[dict[str, Any]]:
    """Load and validate the planner replay cases.

    Reads the JSON file at top / FILE, validates its structure and each case,
    then returns the cases with requirements parsed.

    Args:
        top: The repository root path.

    Returns:
        A list of case dicts in file order, with requirements parsed.

    Raises:
        ValueError: If the file structure or any case is invalid.
    """
    path = top / FILE
    text = path.read_text(encoding="utf-8")
    data = work_plan.read_object(text, ("version", "cases"))

    cases = data["cases"]
    if not isinstance(cases, list):
        raise ValueError("cases must be a list")
    if len(cases) != 10:
        raise ValueError(f"cases must have exactly 10 items, got {len(cases)}")

    seen_ids: set[str] = set()
    seen_pasts: set[str] = set()
    result: list[dict[str, Any]] = []

    for case in cases:
        _checked(case)

        if case["id"] in seen_ids:
            raise ValueError(f"duplicate id: {case['id']}")
        seen_ids.add(case["id"])

        if case["past"] in seen_pasts:
            raise ValueError(f"duplicate past: {case['past']}")
        seen_pasts.add(case["past"])

        parsed_req = work_plan.parse_requirements(json.dumps(case["requirements"]), lambda _t: True)
        result.append(
            {
                "id": case["id"],
                "past": case["past"],
                "base": case["base"],
                "request": case["request"],
                "reference_first_pass": case["reference_first_pass"],
                "requirements": parsed_req,
            }
        )

    return result
