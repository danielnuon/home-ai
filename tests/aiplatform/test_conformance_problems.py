"""Tests for conformance_problems in conformance.py."""

from aiplatform.development.conformance import STANDARDS, Row, conformance_problems


class TestConformanceProblemsPassing:
    """Tests for a fully passing conformance record."""

    def test_full_passing_record_returns_empty(self):
        """A complete record with all standards met returns no problems."""
        rows = [Row(s, "met", "evidence") for s in STANDARDS]
        assert conformance_problems(rows) == []

    def test_case_insensitive_standard_matching(self):
        """Standards are matched case-insensitively after stripping."""
        rows = [Row("fail closed", "met", "evidence")]
        problems = conformance_problems(rows)
        assert not any("missing: Fail closed" in p for p in problems)


class TestConformanceProblemsMissingAndUnknown:
    """Tests for missing and unknown standards."""

    def test_dropping_one_standard_gives_missing(self):
        """Dropping one standard from a full record gives a missing message."""
        rows = [Row(s, "met", "evidence") for s in STANDARDS[1:]]
        problems = conformance_problems(rows)
        assert f"missing: {STANDARDS[0]}" in problems

    def test_unknown_standard_gives_unknown_message(self):
        """A row with a standard not in STANDARDS gives an unknown message."""
        rows = [Row("Nonexistent Standard", "met", "evidence")]
        problems = conformance_problems(rows)
        assert "unknown: Nonexistent Standard" in problems

    def test_duplicate_standard_gives_duplicate_message(self):
        """A repeated standard gives a duplicate message."""
        rows = [
            Row(STANDARDS[0], "met", "evidence"),
            Row(STANDARDS[0], "met", "evidence"),
        ]
        problems = conformance_problems(rows)
        assert "duplicate: Performance per unit of hardware" in problems


class TestConformanceProblemsVerdicts:
    """Tests for bad verdicts and empty notes."""

    def test_bad_verdict_gives_bad_verdict_message(self):
        """A verdict not in VERDICTS gives a bad verdict message."""
        rows = [Row(STANDARDS[0], "done", "evidence")]
        problems = conformance_problems(rows)
        assert "bad verdict: Performance per unit of hardware" in problems

    def test_met_with_empty_note_gives_no_evidence(self):
        """Met with an empty note gives a no evidence message."""
        rows = [Row(STANDARDS[0], "met", "")]
        problems = conformance_problems(rows)
        assert "no evidence: Performance per unit of hardware" in problems

    def test_not_applicable_with_spaces_only_gives_no_reason(self):
        """Not applicable with only spaces counts as empty note."""
        rows = [Row(STANDARDS[0], "not applicable", "  ")]
        problems = conformance_problems(rows)
        assert "no reason: Performance per unit of hardware" in problems


class TestConformanceProblemsWaived:
    """Tests for waived verdict approval id validation."""

    def test_waived_without_approval_id_is_refused(self):
        """Waived with no AP- id gives a no approval message."""
        rows = [Row(STANDARDS[0], "waived", "owner said ok")]
        problems = conformance_problems(rows)
        assert "no approval: Performance per unit of hardware" in problems

    def test_waived_with_short_id_is_refused(self):
        """Waived with an AP- id shorter than 6 chars is refused."""
        rows = [Row(STANDARDS[0], "waived", "AP-12ab")]
        problems = conformance_problems(rows)
        assert "no approval: Performance per unit of hardware" in problems

    def test_waived_with_valid_id_is_accepted(self):
        """Waived with a valid AP- id of 6+ chars is accepted."""
        rows = [Row(STANDARDS[0], "waived", "approved in AP-9F3K2Q")]
        problems = conformance_problems(rows)
        assert "no approval: Performance per unit of hardware" not in problems

    def test_waived_with_invalid_id_format_is_refused(self):
        """Waived with AP- containing hyphens in the id is refused."""
        rows = [Row(STANDARDS[0], "waived", "AP-12-456")]
        problems = conformance_problems(rows)
        assert "no approval: Performance per unit of hardware" in problems
