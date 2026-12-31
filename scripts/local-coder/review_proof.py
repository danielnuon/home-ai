"""Evidence required for a local work-item review to reach the merge queue."""

from typing import Any

from verdict import MAX_PROBES


def probes_passed(review: dict[str, Any], sha: str) -> bool:
    """Check the count and the sandbox result against this exact review.

    Args:
        review: The host's local review record.
        sha: The current head of the branch.

    Returns:
        Whether every requested probe passed on this head.
    """
    count = review.get("probes")
    if type(count) is not int or not 0 <= count <= MAX_PROBES:
        return False
    if count == 0:
        return "probe_result" not in review
    result = review.get("probe_result")
    return (
        isinstance(result, dict)
        and set(result) == {"sha", "count", "passed"}
        and result["sha"] == sha
        and type(result["count"]) is int
        and result["count"] == count
        and result["passed"] is True
    )


def approved(review: object, sha: str) -> bool:
    """Check a serialized approval before the integrator may act on it.

    Args:
        review: The local review attached to a work item in the queue snapshot.
        sha: The exact branch head the integrator was given.

    Returns:
        Whether the approval is current and has no outstanding checks.
    """
    if not isinstance(review, dict) or review.get("sha") != sha:
        return False
    if review.get("verdict") != "approve" or review.get("blocks") is not False:
        return False
    findings = review.get("findings")
    return (
        isinstance(findings, list)
        and not review.get("error")
        and all(isinstance(f, dict) and f.get("severity") == "minor" for f in findings)
        and probes_passed(review, sha)
    )
