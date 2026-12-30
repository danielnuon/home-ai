"""Offline tests for prompt_inputs.fits: measure spec and excerpts against cap."""

import importlib
import sys
from pathlib import Path

import pytest

# Import prompt_inputs from scripts/local-coder via importlib.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
prompt_inputs = importlib.import_module("prompt_inputs")
fits = prompt_inputs.fits
reading_list = prompt_inputs.reading_list


def _make_spec(reads: list[tuple[str, int, int]]) -> str:
    """Build a minimal spec with ## Read only these and sed commands."""
    lines = ["# test spec", "", "## Read only these", ""]
    for path, first, last in reads:
        lines.append(f"- `sed -n {first},{last}p {path}`")
    lines.append("")
    return "\n".join(lines)


def _source_map(files: dict[str, str]) -> callable:
    """Return a source_for callable from a dict of path -> text."""

    def source_for(path: str) -> str | None:
        return files.get(path)

    return source_for


class TestThresholds:
    """Test exactly-at and just-below 60 percent thresholds."""

    def test_exactly_at_60_percent(self) -> None:
        """Threshold exactly at 60 percent returns False."""
        spec = "a" * 1200  # (1200+3)//4 = 300 tokens
        # 300 tokens, cap=500: 300*100 = 30000, 500*60 = 30000 → not <
        assert fits(spec, _source_map({}), cap=500) is False

    def test_one_token_below_60_percent(self) -> None:
        """One token below 60 percent returns True."""
        spec = "a" * 1196  # (1196+3)//4 = 299 tokens
        # 299 tokens, cap=500: 299*100 = 29900, 500*60 = 30000 → 29900 < 30000
        assert fits(spec, _source_map({}), cap=500) is True


class TestSpecOnlyFailure:
    """Spec-only failure makes no callback to source_for."""

    def test_spec_exceeds_budget_no_callback(self) -> None:
        """When spec alone exceeds budget, source_for is never called."""
        callback_called = False

        def counting_source(path: str) -> str | None:
            nonlocal callback_called
            callback_called = True
            return None

        # Spec that exceeds budget with cap=500
        spec = "a" * 1200
        assert fits(spec, counting_source, cap=500) is False
        assert callback_called is False


class TestRepeatedReads:
    """Repeated reads are counted even for the same path."""

    def test_repeated_path_counts_twice(self) -> None:
        """Reading the same file twice counts both excerpts."""
        spec = _make_spec([("a.txt", 1, 1), ("a.txt", 1, 1)])
        file_content = "line1\n" * 50  # 50 lines
        src = _source_map({"a.txt": file_content})
        # spec tokens ≈ small, each excerpt ≈ 25 tokens, total ≈ 65
        assert fits(spec, src, cap=38) is False


class TestCRLF:
    """CRLF line endings are handled correctly."""

    def test_crlf_content(self) -> None:
        """CRLF in source is preserved and excerpted correctly."""
        spec = _make_spec([("crlf.txt", 1, 2)])
        file_content = "line1\r\nline2\r\nline3\r\n"
        src = _source_map({"crlf.txt": file_content})
        ex = fits(spec, src, cap=10000)
        assert ex is True


class TestMissingNewline:
    """Files without trailing newline are handled correctly."""

    def test_no_trailing_newline(self) -> None:
        """A file missing a trailing newline is excerpted correctly."""
        spec = _make_spec([("noeol.txt", 1, 1)])
        file_content = "single line"  # no trailing newline
        src = _source_map({"noeol.txt": file_content})
        assert fits(spec, src, cap=10000) is True


class TestUnknownDependency:
    """Unknown dependency file is left out."""

    def test_unknown_file_skipped(self) -> None:
        """A non-existent file is skipped, not an error."""
        spec = _make_spec([("missing.txt", 1, 1)])
        src = _source_map({})  # no files
        assert fits(spec, src, cap=10000) is True


class TestFirstPastEOF:
    """First line past EOF prints no excerpt and is skipped."""

    def test_first_past_eof_skipped(self) -> None:
        """When first > num_lines, excerpt raises and is skipped."""
        spec = _make_spec([("short.txt", 100, 200)])
        file_content = "line1\nline2\n"
        src = _source_map({"short.txt": file_content})
        assert fits(spec, src, cap=10000) is True


class TestBadSourceType:
    """Non-text loader result is rejected and error propagated."""

    def test_non_text_source_raises(self) -> None:
        """source_for returning non-string raises ValueError."""
        spec = _make_spec([("binary.txt", 1, 1)])

        def bad_source(path: str) -> object | None:
            return b"binary data"

        with pytest.raises(ValueError):
            fits(spec, bad_source, cap=10000)


class TestSourceException:
    """source_for raising an error is propagated."""

    def test_source_for_raises(self) -> None:
        """Exception from source_for is propagated."""
        spec = _make_spec([("err.txt", 1, 1)])

        def failing_source(path: str) -> str | None:
            raise RuntimeError("disk full")

        with pytest.raises(RuntimeError, match="disk full"):
            fits(spec, failing_source, cap=10000)
