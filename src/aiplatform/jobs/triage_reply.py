"""Triage reply: ask for a verdict and read it."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from aiplatform.maintenance.findings import Finding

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
    messages = _triage_messages(finding)
    messages[0]["content"] = messages[0]["content"] + "\n\n" + FORMAT
    return messages


def _extract_json(reply: str) -> str:
    """Extract the JSON object from a reply string.

    Accepts the object alone or inside a Markdown code fence.

    Args:
        reply: The raw reply string.

    Returns:
        The JSON object string.

    Raises:
        ValueError: If extraction fails.
    """
    stripped = reply.strip()

    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", stripped, re.DOTALL)
    if fence_match:
        candidate = fence_match.group(1).strip()
        before = stripped[: fence_match.start()].strip()
        after = stripped[fence_match.end() :].strip()
        if before or after:
            raise ValueError("text found outside code fence")
        return candidate

    if not stripped.startswith("{"):
        raise ValueError("reply does not start with a JSON object")

    brace_depth = 0
    end_idx = -1
    for i, ch in enumerate(stripped):
        if ch == "{":
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth == 0:
                end_idx = i
                break

    if end_idx == -1:
        raise ValueError("no matching closing brace")

    candidate = stripped[: end_idx + 1]
    after = stripped[end_idx + 1 :].strip()
    if after:
        raise ValueError("text found after JSON object")
    return candidate


def _check_keys(obj: dict[str, object]) -> None:
    """Check that the dict has exactly the required keys."""
    required_keys = {"real", "failing_test", "recommendation"}
    if set(obj.keys()) != required_keys:
        raise ValueError("missing or extra keys")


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
    failing_test = failing_test.strip()
    if len(failing_test) > 300:
        raise ValueError("'failing_test' exceeds 300 characters")
    return failing_test


def _check_recommendation(obj: dict[str, object]) -> str:
    """Validate and return the 'recommendation' field."""
    recommendation = obj["recommendation"]
    if not isinstance(recommendation, str):
        raise ValueError("'recommendation' is not a string")
    recommendation = recommendation.strip()
    if not recommendation:
        raise ValueError("'recommendation' is blank")
    if len(recommendation) > 1_000:
        raise ValueError("'recommendation' exceeds 1,000 characters")
    for ch in recommendation:
        if ch == "\n":
            continue
        if ord(ch) < 32 or ord(ch) == 127:
            raise ValueError("'recommendation' contains control characters")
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
        obj = json.loads(candidate)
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


# Import triage_messages locally to avoid circular imports
def _triage_messages(finding: Finding) -> list[dict[str, str]]:
    """Import and call triage_messages from maintenance_triage."""
    from aiplatform.jobs import maintenance_triage

    return maintenance_triage.triage_messages(finding)
