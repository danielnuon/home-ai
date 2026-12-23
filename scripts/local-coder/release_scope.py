"""Join full release history with verified local merge and audit records.

The factory produces a first-parent commit span and a ledger of merges with
risk classifications.  This module joins the two, filtering to only commits
that appear in the ledger, and annotates each match with whether a Claude
audit was completed for that exact (sha, item_id) pair.
"""

from collections.abc import Iterable


def _validate_sha(sha: str) -> None:
    """Validate a commit SHA is a lowercase 40-hex string."""
    if not isinstance(sha, str) or len(sha) != 40:
        raise ValueError(f"Invalid SHA: {sha!r}")
    if not all(c in "0123456789abcdef" for c in sha):
        raise ValueError(f"Invalid SHA: {sha!r}")


def _validate_id(item_id: str) -> None:
    """Validate an item ID matches [a-z0-9][a-z0-9-]{0,63}."""
    if not isinstance(item_id, str) or len(item_id) < 1 or len(item_id) > 64:
        raise ValueError(f"Invalid item ID: {item_id!r}")
    if not item_id[0].isalnum():
        raise ValueError(f"Invalid item ID: {item_id!r}")
    if not all(c in "0123456789abcdefghijklmnopqrstuvwxyz-" for c in item_id):
        raise ValueError(f"Invalid item ID: {item_id!r}")


def _validate_risk(risk: str) -> None:
    """Validate a risk class is R0, R1, or R2."""
    if risk not in ("R0", "R1", "R2"):
        raise ValueError(f"Invalid risk: {risk!r}")


def factory_items(
    commits: Iterable[str],
    merges: Iterable[tuple[str, str, str]],
    audits: set[tuple[str, str]],
) -> list[dict[str, str | bool]]:
    """Join release history with verified merge and audit records.

    Args:
        commits: Complete first-parent span in release order, newest first.
        merges: Iterable of (full_sha, item_id, risk) ledger entries.
        audits: Set of (full_sha, item_id) pairs for completed Claude audits.

    Returns:
        List of dicts with keys commit, item, risk, audited for each match.

    Raises:
        ValueError: On invalid SHA, item ID, risk, or duplicate entries.
    """
    # Validate and collect commits
    commit_list = list(commits)
    seen_commits: set[str] = set()
    for sha in commit_list:
        _validate_sha(sha)
        if sha in seen_commits:
            raise ValueError(f"Duplicate commit SHA: {sha!r}")
        seen_commits.add(sha)

    # Validate and collect merges
    merge_list = list(merges)
    seen_merge_shas: set[str] = set()
    seen_merge_ids: set[str] = set()
    for sha, item_id, risk in merge_list:
        _validate_sha(sha)
        _validate_id(item_id)
        _validate_risk(risk)
        if sha in seen_merge_shas:
            raise ValueError(f"Duplicate ledger SHA: {sha!r}")
        if item_id in seen_merge_ids:
            raise ValueError(f"Duplicate ledger ID: {item_id!r}")
        seen_merge_shas.add(sha)
        seen_merge_ids.add(item_id)

    # Build merge lookup
    merge_map: dict[str, tuple[str, str]] = {}
    for sha, item_id, risk in merge_list:
        merge_map[sha] = (item_id, risk)

    # Join: keep only commits that match a merge sha, in release order
    result: list[dict[str, str | bool]] = []
    for sha in commit_list:
        if sha in merge_map:
            item_id, risk = merge_map[sha]
            result.append(
                {
                    "commit": sha,
                    "item": item_id,
                    "risk": risk,
                    "audited": (sha, item_id) in audits,
                }
            )

    return result
