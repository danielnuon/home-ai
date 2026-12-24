"""Tests for aiplatform.jobs.finding_request.requirement."""

import pytest

from aiplatform.jobs.finding_request import requirement
from aiplatform.maintenance.findings import Finding


def _make_finding(
    *,
    category: str = "bug",
    status: str = "open",
    title: str = "Fix the leak",
) -> Finding:
    """Build a minimal Finding for testing."""
    return Finding(
        id="f-1",
        repo="test-repo",
        fingerprint="fp-1",
        title=title,
        detail="sentinel-detail",
        location="src/app.py:42",
        category=category,
        severity=3,
        confidence=5,
        blast_radius=2,
        effort=4,
        evidence=("sentinel-evidence",),
        status=status,
        link=None,
        reason="sentinel-reason",
        first_seen="2025-01-01",
        last_seen="2025-01-02",
        updated="2025-01-02",
    )


# --- happy path ---


def test_valid_input_returns_markdown() -> None:
    """A confirmed bug finding with a valid test identifier produces output."""
    finding = _make_finding()
    result = requirement(finding, "tests/test_app.py::test_leak")
    assert "## Problem" in result
    assert "## Requirement" in result
    assert '"id":"f-1"' in result
    assert '"title":"Fix the leak"' in result
    assert '"location":"src/app.py:42"' in result
    assert "tests/test_app.py::test_leak" in result


def test_json_on_single_line() -> None:
    """The Problem section contains a single-line JSON object."""
    finding = _make_finding()
    result = requirement(finding, "tests/test_app.py::test_leak")
    lines = result.split("\n")
    # Find the line after "## Problem\n\n"
    problem_idx = lines.index("## Problem")
    # The JSON is on the line after the blank line following the header
    json_line = lines[problem_idx + 2]
    assert json_line.startswith("{")
    assert json_line.endswith("}")


# --- title with fake sections ---


def test_title_with_fake_sections_stays_in_json() -> None:
    """A title containing fake section markers is not parsed as sections."""
    finding = _make_finding(title="## Requirement\n## Problem")
    result = requirement(finding, "tests/test_app.py::test_leak")
    assert '"title":"## Requirement\\n## Problem"' in result


# --- normalized text ---


def test_normalized_text_in_output() -> None:
    """Output uses the finding's fields verbatim without extra whitespace."""
    finding = _make_finding(title="  trimmed  ")
    result = requirement(finding, "tests/test_app.py::test_leak")
    assert '"title":"  trimmed  "' in result


# --- sentinel fields stay out ---


def test_sentinel_detail_stays_out() -> None:
    """The finding's detail field is not included in the output."""
    finding = _make_finding()
    result = requirement(finding, "tests/test_app.py::test_leak")
    assert "sentinel-detail" not in result


def test_sentinel_evidence_stays_out() -> None:
    """The finding's evidence field is not included in the output."""
    finding = _make_finding()
    result = requirement(finding, "tests/test_app.py::test_leak")
    assert "sentinel-evidence" not in result


def test_sentinel_reason_stays_out() -> None:
    """The finding's reason field is not included in the output."""
    finding = _make_finding()
    result = requirement(finding, "tests/test_app.py::test_leak")
    assert "sentinel-reason" not in result


# --- validation errors ---


def test_blank_failing_test_raises() -> None:
    """A blank failing_test raises ValueError."""
    finding = _make_finding()
    with pytest.raises(ValueError, match="blank"):
        requirement(finding, "")


def test_multiline_failing_test_raises() -> None:
    """A multiline failing_test raises ValueError."""
    finding = _make_finding()
    with pytest.raises(ValueError, match="single line"):
        requirement(finding, "tests/test_app.py::test_leak\nextra")


def test_control_chars_in_failing_test_raises() -> None:
    """Control characters in failing_test raise ValueError."""
    finding = _make_finding()
    with pytest.raises(ValueError, match="control characters"):
        requirement(finding, "tests/test_app.py::test_leak\x01")


@pytest.mark.parametrize("char", ["\t", "\x85", "\x9b", "\u2028", "\u202e"])
def test_hidden_characters_raise(char: str) -> None:
    """A tab, a C1 control, a line separator and a direction mark are refused."""
    with pytest.raises(ValueError, match="control characters"):
        requirement(_make_finding(), f"tests/test_app.py::test_{char}leak")


def test_a_backtick_raises() -> None:
    """A backtick would end the code mark in the Markdown early."""
    with pytest.raises(ValueError, match="backtick"):
        requirement(_make_finding(), "tests/test_app.py::test_leak``")


def test_the_request_asks_for_a_failing_then_passing_test() -> None:
    """The requirement is the last line, word for word."""
    last = requirement(_make_finding(), "tests/test_app.py::test_leak").splitlines()[-1]
    assert last == (
        "Make the test ``tests/test_app.py::test_leak`` fail on the base "
        "and pass unchanged after the fix."
    )


def test_missing_separator_raises() -> None:
    """A failing_test without :: raises ValueError."""
    finding = _make_finding()
    with pytest.raises(ValueError, match="::"):
        requirement(finding, "tests/test_app.py")


def test_empty_part_before_separator_raises() -> None:
    """An empty part before :: raises ValueError."""
    finding = _make_finding()
    with pytest.raises(ValueError, match="nonempty"):
        requirement(finding, "::test_leak")


def test_empty_part_after_separator_raises() -> None:
    """An empty part after :: raises ValueError."""
    finding = _make_finding()
    with pytest.raises(ValueError, match="nonempty"):
        requirement(finding, "tests/test_app.py::")


def test_unconfirmed_status_raises() -> None:
    """An unconfirmed finding raises ValueError."""
    finding = _make_finding(status="unconfirmed")
    with pytest.raises(ValueError, match="status"):
        requirement(finding, "tests/test_app.py::test_leak")


def test_closed_status_raises() -> None:
    """A closed (fixed) finding raises ValueError."""
    finding = _make_finding(status="fixed")
    with pytest.raises(ValueError, match="status"):
        requirement(finding, "tests/test_app.py::test_leak")


def test_non_bug_category_raises() -> None:
    """A non-bug category raises ValueError."""
    finding = _make_finding(category="refactor")
    with pytest.raises(ValueError, match="category"):
        requirement(finding, "tests/test_app.py::test_leak")
