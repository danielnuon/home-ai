"""Tests for _local_verdict in work_items."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import work_items

SHA = "a" * 40
GOOD = {"verdict": "approve", "blocks": False, "sha": SHA, "findings": [], "error": "", "probes": 0}


def test_good_review_counts():
    """A good review on the correct SHA counts as approved."""
    assert work_items._local_verdict(GOOD, SHA) == "approve"


@pytest.mark.parametrize(
    "review,sha",
    [
        (None, SHA),
        ("approve", SHA),
        (GOOD, None),
        (GOOD, ""),
        (GOOD, "b" * 40),
        (GOOD | {"sha": None}, None),
        (GOOD | {"sha": ""}, ""),
    ],
)
def test_no_answer(review, sha):
    """Invalid or mismatched reviews produce an empty verdict."""
    assert work_items._local_verdict(review, sha) == ""


@pytest.mark.parametrize("verdict,expected", [("changes", "changes"), (None, "none")])
def test_other_verdicts_pass_through(verdict, expected):
    """Non-approve verdicts pass through unchanged."""
    assert work_items._local_verdict(GOOD | {"verdict": verdict}, SHA) == expected


@pytest.mark.parametrize("blocks,expected", [(True, "changes"), (None, "changes"), (0, "changes")])
def test_approval_that_blocks_is_changes(blocks, expected):
    """Approval with blocks not False yields changes."""
    assert work_items._local_verdict(GOOD | {"blocks": blocks}, SHA) == expected


@pytest.mark.parametrize(
    "extra",
    [
        {"probes": 1},
        {"error": "out of steps"},
        {"findings": [{"severity": "blocking"}]},
    ],
)
def test_approval_without_proof_is_none(extra):
    """Approval with outstanding issues yields none."""
    assert work_items._local_verdict(GOOD | extra, SHA) == "none"
