"""Triage reply: ask for a verdict and read it."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from aiplatform.jobs.maintenance_triage import triage_messages
from aiplatform.maintenance.findings import Finding

_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)
"""One Markdown code fence around the whole reply."""
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u200e\u200f\u2028-\u202e\u2066-\u2069]")
"""Control characters other than a newline, and marks that reorder or break text."""


def _object_pairs_hook(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Return a dict, raising ValueError on duplicate keys."""
    seen: dict[str, object] = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f'duplicate key "{key}"')
        seen[key] = value
    return seen


FORMAT: str = (
    "Reply with exactly one JSON object and nothing else:\n"
    "```json\n"
    '{"real": true or false, "failing_test": "<pytest node id or empty>", '
    '"recommendation": "<one or two sentences>"}\n'
    "```\n"
)


def verdict_messages(finding: Finding) -> list[dict[str, str]]:
    """Prepare system and user messages for the triage review.

    Calls ``maintenance_triage.triage_messages(finding)`` and appends
    ``FORMAT`` to the system message so the model knows the expected
    reply format.

    Args:
        finding: A Finding object to format for review.

    Returns:
        A list of two dicts with keys ``role`` and ``content``.
    """
    messages = triage_messages(finding)
    messages[0]["content"] = messages[0]["content"] + "\n\n" + FORMAT
    return messages


def _extract_json(reply: str) -> str:
    """Extract the JSON object from a reply string.

    Accepts the object alone or inside a Markdown code fence.

    Args:
        reply: The raw reply string.

    Returns:
        The JSON object string.
    """
    stripped = reply.strip()
    fence = _FENCE.fullmatch(stripped)
    if fence:
        return fence.group(1)
    return stripped


def _check_keys(obj: dict[str, object]) -> None:
    """Validate that the object contains exactly the required keys."""
    expected = {"real", "failing_test", "recommendation"}
    if set(obj.keys()) != expected:
        missing = expected - set(obj.keys())
        extra = set(obj.keys()) - expected
        parts = []
        if missing:
            parts.append(f"missing {missing}")
        if extra:
            parts.append(f"extra {extra}")
        raise ValueError("; ".join(parts))


def _check_real(obj: dict[str, object]) -> bool:
    """Validate and return the 'real' field."""
    real = obj["real"]
    if not isinstance(real, bool):
        raise ValueError("'real' is not a boolean")
    return real


def _check_failing_test(obj: dict[str, object]) -> str:
    """Validate and return the 'failing_test' field."""
    failing_test = obj["failing_test"]
    if not isinstance(failing_test, str):
        raise ValueError("'failing_test' is not a string")
    if _CONTROL.search(failing_test):
        raise ValueError("'failing_test' contains control characters")
    if "\n" in failing_test:
        raise ValueError("'failing_test' contains newlines")
    failing_test = failing_test.strip()
    if len(failing_test) > 300:
        raise ValueError("'failing_test' exceeds 300 characters")
    return failing_test


def _check_recommendation(obj: dict[str, object]) -> str:
    """Validate and return the 'recommendation' field."""
    recommendation = obj["recommendation"]
    if not isinstance(recommendation, str):
        raise ValueError("'recommendation' is not a string")
    if _CONTROL.search(recommendation):
        raise ValueError("'recommendation' contains control characters")
    recommendation = recommendation.strip()
    if not recommendation:
        raise ValueError("'recommendation' is blank")
    if len(recommendation) > 1_000:
        raise ValueError("'recommendation' exceeds 1,000 characters")
    return recommendation


def parse_verdict(reply: str) -> Verdict:
    """Parse a model reply into a Verdict.

    Accepts the JSON object alone or inside a Markdown code fence,
    with optional blank space around it.

    Args:
        reply: The model's reply string.

    Returns:
        A Verdict dataclass instance.

    Raises:
        ValueError: If the reply is invalid for any reason.
    """
    if len(reply) > 10_000:
        raise ValueError("reply exceeds 10,000 characters")

    candidate = _extract_json(reply)

    try:
        obj = json.loads(candidate, object_pairs_hook=_object_pairs_hook)
    except (json.JSONDecodeError, RecursionError) as exc:
        if isinstance(exc, RecursionError):
            raise ValueError("recursion error parsing JSON") from exc
        raise ValueError("invalid JSON") from exc

    if not isinstance(obj, dict):
        raise ValueError("JSON is not an object")

    _check_keys(obj)
    real = _check_real(obj)
    failing_test = _check_failing_test(obj)
    recommendation = _check_recommendation(obj)

    return Verdict(
        real=real,
        failing_test=failing_test,
        recommendation=recommendation,
    )


@dataclass(frozen=True)
class Verdict:
    """A triage verdict from the model."""

    real: bool
    failing_test: str
    recommendation: str


def proven_test(finding: Finding, verdict: Verdict) -> str:
    """Return the failing test only when it is genuinely proven.

    The verdict's ``failing_test`` is returned only when:
    - ``real`` is true,
    - the finding's category is ``bug``,
    - the scanner listed that exact text in ``finding.evidence``, and
    - the text starts with ``finding.location + "::"``.

    Args:
        finding: The original finding.
        verdict: The model's verdict.

    Returns:
        The failing test string if proven, otherwise an empty string.
    """
    if not verdict.real:
        return ""
    if finding.category != "bug":
        return ""
    failing_test = verdict.failing_test
    if not failing_test:
        return ""
    if not failing_test.startswith(finding.location + "::"):
        return ""
    if failing_test not in finding.evidence:
        return ""
    return failing_test
