"""Guards of the Phase 11 batch: the mirror push class check and review pinning (17.7, 17.19)."""

import pytest

from aiplatform.development.forge import may_push
from aiplatform.development.review_requests import ReviewRequest, diff_sha256, matches, may_move


@pytest.mark.parametrize(
    ("data_class", "ref", "allowed"),
    [
        ("internal", "refs/heads/agent/WI-1", True),
        ("public", "main", True),
        ("restricted", "main", False),
        ("Internal", "main", False),
        ("", "main", False),
        ("internal", "refs/snapshots/2026-12-10", False),
        ("internal", "refs/heads/spike/x", False),
    ],
)
def test_only_unrestricted_non_spike_refs_push(data_class: str, ref: str, allowed: bool) -> None:
    """A restricted or unknown class never pushes, nor do snapshot and spike refs."""
    assert may_push(data_class, ref) is allowed


def _request(diff: bytes) -> ReviewRequest:
    """A review request pinned to ``diff`` at head ``b`` * 40."""
    return ReviewRequest(
        "RR-1", "WI-1", None, "demo", "a" * 40, "b" * 40, diff_sha256(diff), None, None, "approved"
    )


def test_a_change_after_review_does_not_match() -> None:
    """Same head and diff match; a different diff or head does not."""
    req = _request(b"+x\n")
    assert matches(req, "b" * 40, b"+x\n")
    assert not matches(req, "b" * 40, b"+x \n")
    assert not matches(req, "c" * 40, b"+x\n")


def test_terminal_statuses_never_move() -> None:
    """Merged, superseded and closed are final; a verdict cannot skip to merged."""
    for old in ("merged", "superseded", "closed"):
        assert not any(may_move(old, new) for new in ("open", "approved", "merged"))
    assert not may_move("changes_requested", "merged")
    assert not may_move("open", "merged")
    assert may_move("approved", "merged")
