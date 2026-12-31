"""Distinct low-risk trial receipts for the run sheet."""

import re
from collections.abc import Iterable, Mapping

_TRIAL_RE = re.compile(r"^(trial-(?:0[1-9]|1[0-2]))(?:-(?:note|fix1|fix2))?$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def _is_eligible(row: Mapping[str, object]) -> dict | None:
    """Check one merge row and return a result dict or None."""
    item = row.get("item")
    if not isinstance(item, str):
        return None
    m = _TRIAL_RE.fullmatch(item)
    if m is None:
        return None
    sha = row.get("sha")
    if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
        return None
    flags = row.get("owner_tapped"), row.get("reverted"), row.get("escape")
    if flags != (False, False, False):
        return None
    if row.get("risk") != "R0":
        return None
    return {"item": item, "sha": sha, "trial_root": m.group(1)}


def candidates(
    merges: Iterable[Mapping[str, object]],
    prs: Mapping[str, int],
) -> tuple[tuple[str, str, str, int], ...]:
    """Return distinct eligible trial receipts from the merge ledger.

    Args:
        merges: Iterable of merge-row mappings with keys ``sha``, ``item``,
            ``risk``, ``owner_tapped``, ``reverted``, ``escape``.
        prs: Mapping from task id to its PR number.

    Returns:
        A tuple of ``(trial_id, task_id, sha, pr_number)`` in input order,
        deduplicated by trial root, PR number and SHA.

    Raises:
        ValueError: When a row is not a mapping, a duplicate identity is
            found, or eligible proof is missing.
    """
    seen_roots: set[str] = set()
    seen_prs: set[int] = set()
    seen_shas: set[str] = set()
    results: list[tuple[str, str, str, int]] = []

    for row in merges:
        if not isinstance(row, Mapping):
            raise ValueError("invalid trial receipts")

        eligible = _is_eligible(row)
        if eligible is None:
            continue

        item = eligible["item"]
        sha = eligible["sha"]
        trial_root = eligible["trial_root"]
        pr_num = prs.get(item)

        if pr_num is None or isinstance(pr_num, bool) or not isinstance(pr_num, int) or pr_num <= 0:
            continue

        if trial_root in seen_roots:
            raise ValueError("invalid trial receipts")
        if pr_num in seen_prs:
            raise ValueError("invalid trial receipts")
        if sha in seen_shas:
            raise ValueError("invalid trial receipts")

        seen_roots.add(trial_root)
        seen_prs.add(pr_num)
        seen_shas.add(sha)
        results.append((trial_root, item, sha, pr_num))

    return tuple(results)
