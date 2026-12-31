"""Preserve the next diagnostic after a rejected long line (rfm2l)."""

from aiplatform.jobs.scan_parse import ruff_records


def test_ruff_records_single_line_has_length_one() -> None:
    """A single ordinary ruff line produces exactly one FindingRecord."""
    text = "src/b.py:2:1: F401 real issue"
    result = ruff_records(text, "example")
    assert len(result) == 1


def test_ruff_records_overlong_diagnostic_is_skipped() -> None:
    """An overlong diagnostic is skipped; the ordinary line still produces the same tuple."""
    ordinary = "src/b.py:2:1: F401 real issue"
    expected = ruff_records(ordinary, "example")
    long_msg = "x" * 32000
    long_line_a = f"src/a.py:1:1: F401 {long_msg}"
    text_a = f"{long_line_a}\n{ordinary}"
    assert ruff_records(text_a, "example") == expected
    long_line_b = f"src/b.py:5:1: F401 {long_msg}"
    text_b = f"{long_line_b}\n{ordinary}"
    assert ruff_records(text_b, "example") == expected
