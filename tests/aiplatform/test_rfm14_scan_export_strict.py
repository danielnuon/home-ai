"""Tests for strict scan export validation (rfm14)."""

import os
import unittest.mock
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.jobs.scan_export import (
    MAX_BYTES,
    ScanExport,
    from_text,
    to_text,
    write,
)
from aiplatform.maintenance.findings import FindingRecord


def _make_record(  # noqa: PLR0913,PLR0917
    rule: str = "R001",
    category: str = "bug",
    title: str = "test title",
    detail: str = "test detail",
    location: str = "src/main.py",
    severity: int = 3,
    confidence: int = 4,
    blast_radius: int = 2,
    effort: int = 3,
    evidence: tuple[str, ...] = (),
) -> FindingRecord:
    """Create a FindingRecord with the given fields."""
    return FindingRecord(
        repo="test-repo",
        rule=rule,
        category=category,
        title=title,
        detail=detail,
        location=location,
        severity=severity,
        confidence=confidence,
        blast_radius=blast_radius,
        effort=effort,
        evidence=evidence,
    )


def _make_export(
    repo: str = "test-repo",
    commit: str = "a" * 40,
    scanned: str | None = None,
    incomplete: tuple[str, ...] = (),
    records: tuple[FindingRecord, ...] | None = None,
) -> ScanExport:
    """Create a ScanExport with the given fields."""
    if scanned is None:
        scanned = datetime.now(UTC).isoformat()
    if records is None:
        records = ()
    return ScanExport(
        repo=repo,
        commit=commit,
        scanned=scanned,
        incomplete=incomplete,
        records=records,
    )


class TestFromTextRejectsTrailingNewlines:
    """from_text should reject values with trailing newlines via fullmatch."""

    def test_commit_with_trailing_newline(self, tmp_path: Path) -> None:
        """A commit of 'a' * 40 + newline should raise ValueError."""
        export = _make_export(commit="a" * 40 + "\n")
        text = to_text(export)
        with pytest.raises(ValueError):
            from_text(text, export.repo)

    def test_incomplete_with_trailing_newline(self, tmp_path: Path) -> None:
        r"""An incomplete entry of ('a\n',) should raise ValueError."""
        export = _make_export(incomplete=("a\n",))
        text = to_text(export)
        with pytest.raises(ValueError):
            from_text(text, export.repo)

    def test_scanned_with_trailing_newline(self, tmp_path: Path) -> None:
        """A scanned value with a final newline should raise ValueError."""
        export = _make_export(scanned=datetime.now(UTC).isoformat() + "\n")
        text = to_text(export)
        with pytest.raises(ValueError):
            from_text(text, export.repo)


class TestWriteRejectsInvalid:
    """write should reject invalid exports via from_text check."""

    def test_write_short_commit(self, tmp_path: Path) -> None:
        """Write with a commit of 'short' raises ValueError."""
        export = _make_export(commit="short")
        path = tmp_path / "export.txt"
        with pytest.raises(ValueError):
            write(path, export)
        # Older file at the path keeps its text
        path.write_text("old content")
        # The folder holds nothing else (no export.txt written)
        assert path.read_text() == "old content"
        contents = list(tmp_path.iterdir())
        assert len(contents) == 1
        assert contents[0].name == "export.txt"

    def test_write_partial_os_write(self, tmp_path: Path) -> None:
        """With os.write patched, file reads back equal to export."""
        export = _make_export(records=(_make_record(title="test", detail="x"),))
        path = tmp_path / "export.txt"
        real_os_write = os.write

        def limited_write(fd: int, data: bytes) -> int:
            return real_os_write(fd, data[:10])

        with unittest.mock.patch("os.write", limited_write):
            write(path, export)
        text = path.read_text()
        result = from_text(text, export.repo)
        assert result == export


class TestMaxBytes:
    """Text of exactly MAX_BYTES bytes does not fail."""

    def test_exactly_max_bytes(self, tmp_path: Path) -> None:
        """Text of exactly MAX_BYTES bytes does not fail with MAX_BYTES."""
        # Build text with a valid header and one record line.
        # Pad with 'x' to reach exactly MAX_BYTES.
        base = _make_export(records=(_make_record(title="x", detail="x"),))
        base_text = to_text(base)
        base_bytes = len(base_text.encode("utf-8"))

        # Each extra 'x' in title adds 1 byte to the total.
        # For exactly MAX_BYTES: pad_len = MAX_BYTES - base_bytes + 1
        pad_len = MAX_BYTES - base_bytes + 1
        export = _make_export(records=(_make_record(title="x" * pad_len, detail="x"),))
        text = to_text(export)
        assert len(text.encode("utf-8")) == MAX_BYTES

        # from_text should not fail with "MAX_BYTES" (it may fail on record parsing)
        with pytest.raises(ValueError, match="record parse error"):
            from_text(text, export.repo)

    def test_one_byte_over(self, tmp_path: Path) -> None:
        """One byte more than MAX_BYTES raises ValueError."""
        base = _make_export(records=(_make_record(title="x", detail="x"),))
        base_text = to_text(base)
        base_bytes = len(base_text.encode("utf-8"))

        # For total == MAX_BYTES + 1: pad_len = MAX_BYTES - base_bytes + 2
        pad_len = MAX_BYTES - base_bytes + 2
        export = _make_export(records=(_make_record(title="x" * pad_len, detail="x"),))
        text = to_text(export)

        with pytest.raises(ValueError, match="MAX_BYTES"):
            from_text(text, export.repo)


class TestHypothesisRoundTrip:
    """from_text(to_text(e), e.repo) == e for valid exports."""

    _title_detail_strategy = (
        st.text(
            st.characters(codec="utf-8", exclude_categories=["Cc", "Cf", "Cs"]),
            min_size=1,
            max_size=50,
        )
        .map(str.strip)
        .filter(bool)
    )

    @given(
        records=st.builds(
            tuple,
            st.lists(
                st.builds(
                    _make_record,
                    title=_title_detail_strategy,
                    detail=_title_detail_strategy,
                    severity=st.integers(1, 5),
                    confidence=st.integers(1, 5),
                    blast_radius=st.integers(1, 5),
                    effort=st.integers(1, 5),
                ),
                min_size=0,
                max_size=5,
            ),
        ),
    )
    @settings(max_examples=50)
    def test_roundtrip(self, records: tuple[FindingRecord, ...]) -> None:
        """Round-trip should preserve the export."""
        export = _make_export(records=records)
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result == export
