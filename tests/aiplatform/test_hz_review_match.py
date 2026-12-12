"""Property tests for diff_sha256, matches, and may_move in review_requests."""

import hashlib
import re

from hypothesis import given, settings
from hypothesis import strategies as st
from src.aiplatform.development.review_requests import (
    STATUSES,
    TRANSITIONS,
    ReviewRequest,
    diff_sha256,
    matches,
    may_move,
)

# ---------------------------------------------------------------------------
# diff_sha256
# ---------------------------------------------------------------------------


@given(st.binary())
@settings(max_examples=200, deadline=None)
def test_diff_sha256_is_64_lower_hex(data: bytes) -> None:
    """diff_sha256 returns exactly 64 lowercase hex characters."""
    result = diff_sha256(data)
    assert len(result) == 64
    assert re.fullmatch(r"[0-9a-f]{64}", result) is not None


@given(st.binary())
@settings(max_examples=200, deadline=None)
def test_diff_sha256_equals_hashlib(data: bytes) -> None:
    """diff_sha256 equals hashlib.sha256(diff).hexdigest()."""
    assert diff_sha256(data) == hashlib.sha256(data).hexdigest()


@given(st.binary())
@settings(max_examples=200, deadline=None)
def test_diff_sha256_deterministic(data: bytes) -> None:
    """diff_sha256 is deterministic for the same input."""
    assert diff_sha256(data) == diff_sha256(data)


# ---------------------------------------------------------------------------
# matches
# ---------------------------------------------------------------------------


@given(
    st.binary(min_size=2, max_size=200),
    st.text(
        alphabet=st.characters(min_codepoint=0x30, max_codepoint=0x39), min_size=40, max_size=40
    ),
)
def test_matches_false_when_head_differs(diff: bytes, head_commit: str) -> None:
    """Matches is False when head_commit differs from request."""
    request = ReviewRequest(
        id="req-1",
        work_item_id=None,
        finding_id=None,
        repo="test",
        base_commit="a" * 40,
        head_commit=head_commit,
        diff_sha256=diff_sha256(diff),
        ci_evidence_path=None,
        review_path=None,
        status="open",
    )
    # Flip one hex digit in head_commit
    flipped = head_commit[:19] + (chr(ord(head_commit[19]) ^ 1)) + head_commit[20:]
    assert matches(request, flipped, diff) is False


@given(
    st.binary(min_size=2, max_size=200),
    st.text(
        alphabet=st.characters(min_codepoint=0x30, max_codepoint=0x39), min_size=40, max_size=40
    ),
)
def test_matches_false_when_diff_differs(diff: bytes, head_commit: str) -> None:
    """Matches is False when diff hash differs from request."""
    request = ReviewRequest(
        id="req-1",
        work_item_id=None,
        finding_id=None,
        repo="test",
        base_commit="a" * 40,
        head_commit=head_commit,
        diff_sha256=diff_sha256(diff),
        ci_evidence_path=None,
        review_path=None,
        status="open",
    )
    # Flip one byte in diff
    flipped = diff[:1] + bytes([diff[1] ^ 0xFF]) + diff[2:]
    assert matches(request, head_commit, flipped) is False


@given(
    st.binary(min_size=2, max_size=200),
    st.text(
        alphabet=st.characters(min_codepoint=0x30, max_codepoint=0x39), min_size=40, max_size=40
    ),
)
def test_matches_true_when_both_match(diff: bytes, head_commit: str) -> None:
    """Matches is True when both head_commit and diff match."""
    request = ReviewRequest(
        id="req-1",
        work_item_id=None,
        finding_id=None,
        repo="test",
        base_commit="a" * 40,
        head_commit=head_commit,
        diff_sha256=diff_sha256(diff),
        ci_evidence_path=None,
        review_path=None,
        status="open",
    )
    assert matches(request, head_commit, diff) is True


@given(st.binary(min_size=1, max_size=200))
@settings(max_examples=200, deadline=None)
def test_matches_uppercase_head_does_not_match(diff: bytes) -> None:
    """A head_commit with uppercase hex does not match a lowercase request."""
    request = ReviewRequest(
        id="req-1",
        work_item_id=None,
        finding_id=None,
        repo="test",
        base_commit="a" * 40,
        head_commit="a" * 40,
        diff_sha256=diff_sha256(diff),
        ci_evidence_path=None,
        review_path=None,
        status="open",
    )
    upper_head = "A" * 40
    assert matches(request, upper_head, diff) is False


# ---------------------------------------------------------------------------
# may_move
# ---------------------------------------------------------------------------


@given(st.sampled_from(STATUSES), st.sampled_from(STATUSES))
@settings(max_examples=200, deadline=None)
def test_may_move_follows_transitions_table(old: str, new: str) -> None:
    """may_move returns True exactly when TRANSITIONS allows old -> new."""
    expected = new in TRANSITIONS.get(old, frozenset())
    assert may_move(old, new) == expected


@given(st.sampled_from(STATUSES))
@settings(max_examples=200, deadline=None)
def test_no_status_moves_to_itself(old: str) -> None:
    """No status may move to itself unless explicitly allowed in TRANSITIONS."""
    allowed = TRANSITIONS.get(old, frozenset())
    if old not in allowed:
        assert may_move(old, old) is False
