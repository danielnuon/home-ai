"""Tests for select_week rotation with 25 equal-priority findings.

Verifies the exact 20-item selection on week one, rotation on week two
after all 20 receive answers, stale history preservation and that input
mappings remain unchanged.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

from aiplatform.jobs.weekly_triage import LIMIT, select_week


@dataclass
class _F:
    """Minimal Finding-like dataclass for testing."""

    id: str
    repo: str = "test-repo"
    fingerprint: str = ""
    title: str = ""
    detail: str = ""
    location: str = ""
    category: str = ""
    severity: int = 1
    confidence: int = 1
    blast_radius: int = 1
    effort: int = 1
    evidence: tuple[str, ...] = ()
    status: str = "open"
    link: str | None = None
    reason: str | None = None
    first_seen: str = "2025-01-01"
    last_seen: str = "2025-01-02"
    updated: str = "2025-01-03"

    @property
    def priority(self) -> float:
        return self.severity * self.confidence * self.blast_radius / self.effort


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make(id: str, **kwargs) -> _F:
    """Create a _F with the given id and optional overrides."""
    return _F(id=id, **kwargs)


# ---------------------------------------------------------------------------
# Test: week-one selection with 25 equal-priority open findings
# ---------------------------------------------------------------------------


def test_week_one_exact_twenty() -> None:
    """Week one selects exactly f00-f19 from 25 equal-priority open findings.

    Input is provided in reversed order (f24..f00) to prove input order
    does not affect the selection.  One additional fixed finding is also
    present and must be excluded.
    """
    # 25 open findings with identical priority and first_seen, ids f00-f24
    open_findings = [_make(id=f"f{i:02d}", fingerprint=f"fp{i:02d}") for i in range(25)]
    # One fixed finding that must be excluded from the eligible set
    fixed_finding = _make(id="f_fixed", fingerprint="fp_fixed", status="fixed")
    rows = [*open_findings, fixed_finding]
    # Provide in reversed order to stress input-order independence
    rows = list(reversed(rows))

    selected, prior = select_week(rows, {})

    expected_ids = tuple(f"f{i:02d}" for i in range(20))
    assert selected == expected_ids
    assert prior == {}


# ---------------------------------------------------------------------------
# Test: week-two rotation after all 20 receive answers
# ---------------------------------------------------------------------------


def test_week_two_rotation() -> None:
    """Week two picks f20-f24 then f00-f14 after all 20 got answers.

    All 20 from week one are placed into the triaged mapping with the
    same answer date.  Because untriaged entries sort before triaged
    ones, f20-f24 appear first, followed by f00-f14 (the first 15 of
    the now-triaged group).
    """
    open_findings = [_make(id=f"f{i:02d}", fingerprint=f"fp{i:02d}") for i in range(25)]
    fixed_finding = _make(id="f_fixed", fingerprint="fp_fixed", status="fixed")
    rows = list(reversed([*open_findings, fixed_finding]))

    # Week one
    selected_w1, _ = select_week(rows, {})
    assert len(selected_w1) == LIMIT

    # Simulate all 20 receiving answers on the same date
    answer_date = "2025-02-01"
    triaged: dict[str, str] = {eid: answer_date for eid in selected_w1}

    # Week two
    selected_w2, _ = select_week(rows, triaged)

    expected_w2 = tuple(f"f{i:02d}" for i in range(20, 25)) + tuple(f"f{i:02d}" for i in range(15))
    assert selected_w2 == expected_w2


# ---------------------------------------------------------------------------
# Test: stale history for removed and fixed ids
# ---------------------------------------------------------------------------


def test_stale_history_not_included() -> None:
    """Stale triaged entries for non-eligible ids are excluded.

    A removed-id (not in rows) and a fixed-id (status=fixed) that were
    triaged in a previous cycle must NOT appear in the returned
    prior_dates dict because they are not eligible findings.
    """
    open_findings = [_make(id=f"f{i:02d}", fingerprint=f"fp{i:02d}") for i in range(25)]
    fixed_finding = _make(id="f_fixed", fingerprint="fp_fixed", status="fixed")
    rows = list(reversed([*open_findings, fixed_finding]))

    # Stale history entries for a removed id and a fixed id
    stale_date = "2024-11-01"
    triaged: dict[str, str] = {
        "f_removed": stale_date,
        "f_fixed": stale_date,
    }

    _selected, prior = select_week(rows, triaged)

    # Stale entries for non-eligible ids must not appear
    assert "f_removed" not in prior
    assert "f_fixed" not in prior


# ---------------------------------------------------------------------------
# Test: prior_dates contains all eligible ids including f15-f19
# ---------------------------------------------------------------------------


def test_prior_dates_all_eligible() -> None:
    """Returned prior dict has precisely the 20 eligible ids from week one.

    After week-one selection the returned dict must contain exactly the
    20 eligible open finding ids (f00-f19), including f15-f19 which were
    not selected but are still eligible.
    """
    open_findings = [_make(id=f"f{i:02d}", fingerprint=f"fp{i:02d}") for i in range(25)]
    fixed_finding = _make(id="f_fixed", fingerprint="fp_fixed", status="fixed")
    rows = list(reversed([*open_findings, fixed_finding]))

    # Prior dates for the 20 eligible ids
    prior_input: dict[str, str] = {f"f{i:02d}": f"2024-12-{i + 1:02d}" for i in range(20)}

    _selected, prior = select_week(rows, prior_input)

    assert prior == prior_input


# ---------------------------------------------------------------------------
# Test: input mappings remain unchanged
# ---------------------------------------------------------------------------


def test_input_mappings_unchanged() -> None:
    """Input rows and triaged mapping are not mutated by select_week."""
    open_findings = [_make(id=f"f{i:02d}", fingerprint=f"fp{i:02d}") for i in range(25)]
    fixed_finding = _make(id="f_fixed", fingerprint="fp_fixed", status="fixed")
    rows = list(reversed([*open_findings, fixed_finding]))

    triaged: dict[str, str] = {
        "f_removed": "2024-11-01",
        "f_fixed": "2024-12-15",
    }

    rows_copy = copy.deepcopy(rows)
    triaged_copy = copy.deepcopy(triaged)

    select_week(rows, triaged)

    assert rows == rows_copy
    assert triaged == triaged_copy


# ---------------------------------------------------------------------------
# Test: independent expected sequences (no production ranking helper)
# ---------------------------------------------------------------------------


def test_independent_expected_sequences() -> None:
    """Expected sequences are built independently of input order.

    Providing findings in multiple different orders must still yield
    the same expected result when priorities and first_seen are equal.
    """
    base = [_make(id=f"f{i:02d}", fingerprint=f"fp{i:02d}") for i in range(25)]
    expected_w1 = tuple(f"f{i:02d}" for i in range(20))

    for order_fn in (
        lambda x: x,
        lambda x: list(reversed(x)),
        lambda x: x[::2] + x[1::2],
    ):
        rows = order_fn(base)
        selected, _ = select_week(rows, {})
        assert selected == expected_w1, f"Failed for order_fn={order_fn.__name__}"
