"""Reject an ambiguous reviewer history on a full mocked merge pass."""

from pathlib import Path

import pytest

from tests.aiplatform.test_ig42_known_bug_figures import (
    _line,
    _run,
    seeded_review,
)
from tests.aiplatform.test_ig42_known_bug_figures import (
    queue as _queue_fixture,  # noqa: F401
)


def test_conflicting_copy_after_30_successes(
    queue: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Thirty distinct successes with a conflicting copy for bug 7 appended rejects the brake."""
    rows = [_line(n) for n in range(30)]
    rows.append(_line(7, caught=False))
    (queue / seeded_review.RESULTS_FILE).write_text("".join(rows))
    ledger = _run(queue)
    assert ledger["merges"] == []
    assert ledger["seeded"] == []
    assert "quality brake is on" in capsys.readouterr().out


def test_conflicting_copy_before_30_successes(
    queue: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A conflicting copy for bug 7 before thirty distinct successes rejects the brake."""
    rows = [_line(7, caught=False)]
    rows.extend(_line(n) for n in range(30))
    (queue / seeded_review.RESULTS_FILE).write_text("".join(rows))
    ledger = _run(queue)
    assert ledger["merges"] == []
    assert ledger["seeded"] == []
    assert "quality brake is on" in capsys.readouterr().out


def test_repeated_success_counts_once_and_merges_t1(queue: Path) -> None:
    """The same success repeated three times plus thirty other successes merges t1."""
    rows = [_line(0)] * 3
    rows.extend(_line(n) for n in range(1, 30))
    (queue / seeded_review.RESULTS_FILE).write_text("".join(rows))
    ledger = _run(queue)
    assert [m["item"] for m in ledger["merges"]] == ["t1"]
