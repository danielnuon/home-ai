"""Tests for scan export format (rfm14e)."""

import json
from dataclasses import FrozenInstanceError, asdict, fields

import pytest

from aiplatform.jobs.scan_export import (
    MAX_BYTES,
    ScanExport,
    from_text,
    to_text,
)
from aiplatform.maintenance.findings import FindingRecord

REPO = "test-repo"
COMMIT = "c" * 40
SCANNED = "2026-12-27T12:00:00+00:00"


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
        repo=REPO,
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
    records: tuple[FindingRecord, ...] | None = None,
) -> ScanExport:
    """Create a ScanExport with the given fields."""
    if records is None:
        records = ()
    return ScanExport(
        repo=REPO,
        commit=COMMIT,
        scanned=SCANNED,
        incomplete=(),
        records=records,
    )


class TestScanExportImmutability:
    """ScanExport fields must be immutable (FrozenInstanceError)."""

    def test_cannot_set_repo(self) -> None:
        """Setting repo on a frozen ScanExport must raise FrozenInstanceError."""
        export = _make_export()
        with pytest.raises(FrozenInstanceError):
            export.repo = "other"

    def test_cannot_set_commit(self) -> None:
        """Setting commit on a frozen ScanExport must raise FrozenInstanceError."""
        export = _make_export()
        with pytest.raises(FrozenInstanceError):
            export.commit = "a" * 40

    def test_cannot_set_scanned(self) -> None:
        """Setting scanned on a frozen ScanExport must raise FrozenInstanceError."""
        export = _make_export()
        with pytest.raises(FrozenInstanceError):
            export.scanned = "2020-01-01T00:00:00+00:00"

    def test_cannot_set_incomplete(self) -> None:
        """Setting incomplete on a frozen ScanExport must raise FrozenInstanceError."""
        export = _make_export()
        with pytest.raises(FrozenInstanceError):
            export.incomplete = ("foo",)

    def test_cannot_set_records(self) -> None:
        """Setting records on a frozen ScanExport must raise FrozenInstanceError."""
        export = _make_export()
        with pytest.raises(FrozenInstanceError):
            export.records = ()

    def test_cannot_modify_incomplete_in_place(self) -> None:
        """Modifying incomplete tuple in place must raise FrozenInstanceError."""
        export = _make_export()
        with pytest.raises(FrozenInstanceError):
            export.incomplete += ("extra",)


class TestToTextTwoLinesOneRecord:
    """to_text for one record returns exactly two lines with one final LF."""

    def test_two_lines_one_record(self) -> None:
        """to_text with one record must return exactly two lines ending with LF."""
        record = _make_record(title="A real non-ASCII title: café résumé naïve")
        export = _make_export(records=(record,))
        text = to_text(export)
        lines = text.split("\n")
        assert lines[-1] == "", "must end with a newline"
        assert len(lines) == 3, f"expected 3 split parts, got {len(lines)}"

    def test_line_count_via_lines(self) -> None:
        """to_text text.lines must be exactly 2."""
        record = _make_record(title="A real non-ASCII title: café résumé naïve")
        export = _make_export(records=(record,))
        text = to_text(export)
        assert text.count("\n") == 2, f"expected 2 newlines, got {text.count(chr(10))}"


class TestLineContentMatchesJsonDumps:
    """Every line matches independently formed json.dumps."""

    def test_header_line_matches(self) -> None:
        """Header line must match json.dumps of expected header dict."""
        record = _make_record(title="A real non-ASCII title: café résumé naïve")
        export = _make_export(records=(record,))
        text = to_text(export)
        lines = text.split("\n")
        header_line = lines[0]
        expected_header = {
            "version": 1,
            "repo": export.repo,
            "commit": export.commit,
            "scanned": export.scanned,
            "incomplete": list(export.incomplete),
            "count": len(export.records),
        }
        assert header_line == json.dumps(expected_header, sort_keys=True, ensure_ascii=False)

    def test_record_line_matches(self) -> None:
        """Record line must match json.dumps of record dict without repo."""
        record = _make_record(title="A real non-ASCII title: café résumé naïve")
        export = _make_export(records=(record,))
        text = to_text(export)
        lines = text.split("\n")
        record_line = lines[1]
        rec_dict = asdict(record)
        rec_dict.pop("repo", None)
        expected_record_line = json.dumps(rec_dict, sort_keys=True, ensure_ascii=False)
        assert record_line == expected_record_line

    def test_all_lines_match_multiple_records(self) -> None:
        """All lines match for multiple records."""
        records = (
            _make_record(title="Title 1"),
            _make_record(title="Title 2: über"),
            _make_record(title="Title 3: ñ"),
        )
        export = _make_export(records=records)
        text = to_text(export)
        lines = text.split("\n")
        # Lines 0 = header, 1..3 = records, 4 = "" (trailing)
        assert len(lines) == 5

        # Verify header
        expected_header = {
            "version": 1,
            "repo": export.repo,
            "commit": export.commit,
            "scanned": export.scanned,
            "incomplete": list(export.incomplete),
            "count": len(export.records),
        }
        assert lines[0] == json.dumps(expected_header, sort_keys=True, ensure_ascii=False)

        # Verify each record line
        for i, rec in enumerate(records):
            rec_dict = asdict(rec)
            rec_dict.pop("repo", None)
            assert lines[i + 1] == json.dumps(rec_dict, sort_keys=True, ensure_ascii=False)


class TestNonAsciiTitle:
    """Verify non-ASCII characters are preserved."""

    def test_non_ascii_in_title_round_trip(self) -> None:
        """Non-ASCII title survives round-trip."""
        title = "A real non-ASCII title: café résumé naïve"
        record = _make_record(title=title)
        export = _make_export(records=(record,))
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result.records[0].title == title


class TestFromTextOmitsFinalLf:
    """from_text accepts text when single final LF is omitted."""

    def test_accepts_without_final_lf(self) -> None:
        """from_text must accept text with the final LF stripped."""
        record = _make_record(title="A real non-ASCII title: café résumé naïve")
        export = _make_export(records=(record,))
        text = to_text(export)
        text_no_trailing = text.rstrip("\n")
        result = from_text(text_no_trailing, export.repo)
        assert result == export

    def test_refuses_extra_lf(self) -> None:
        """from_text must refuse text with an extra final LF (two trailing)."""
        record = _make_record(title="A real non-ASCII title: café résumé naïve")
        export = _make_export(records=(record,))
        text = to_text(export)
        text_extra = text + "\n"
        with pytest.raises(ValueError):
            from_text(text_extra, export.repo)

    def test_returns_same_object(self) -> None:
        """from_text must return the same object as the original export."""
        record = _make_record(title="A real non-ASCII title: café résumé naïve")
        export = _make_export(records=(record,))
        text = to_text(export)
        text_no_trailing = text.rstrip("\n")
        result = from_text(text_no_trailing, export.repo)
        assert result is not export
        assert result.repo == export.repo
        assert result.commit == export.commit
        assert result.scanned == export.scanned
        assert result.incomplete == export.incomplete
        assert result.records == export.records


class TestEmptyExportHeaderPadded:
    """Valid empty-export header right-padded to exactly 5_000_000 UTF-8 bytes."""

    def test_empty_export_header_padded_parses(self) -> None:
        """A header line right-padded to exactly MAX_BYTES with no final LF must parse."""
        # Build a minimal valid header
        header = {
            "version": 1,
            "repo": REPO,
            "commit": COMMIT,
            "scanned": SCANNED,
            "incomplete": [],
            "count": 0,
        }
        header_line = json.dumps(header, sort_keys=True, ensure_ascii=False)
        header_bytes = len(header_line.encode("utf-8"))
        pad_len = MAX_BYTES - header_bytes
        assert pad_len > 0
        padded_line = header_line + " " * pad_len
        # No final LF
        text = padded_line
        result = from_text(text, REPO)
        assert result.repo == REPO
        assert result.commit == COMMIT
        assert result.scanned == SCANNED
        assert result.incomplete == ()
        assert result.records == ()

    def test_padded_line_exact_bytes(self) -> None:
        """The padded header line must be exactly MAX_BYTES UTF-8 bytes."""
        header = {
            "version": 1,
            "repo": REPO,
            "commit": COMMIT,
            "scanned": SCANNED,
            "incomplete": [],
            "count": 0,
        }
        header_line = json.dumps(header, sort_keys=True, ensure_ascii=False)
        header_bytes = len(header_line.encode("utf-8"))
        pad_len = MAX_BYTES - header_bytes
        padded_line = header_line + " " * pad_len
        assert len(padded_line.encode("utf-8")) == MAX_BYTES

    def test_adding_single_space_fails(self) -> None:
        """Adding a single space beyond MAX_BYTES must raise ValueError."""
        header = {
            "version": 1,
            "repo": REPO,
            "commit": COMMIT,
            "scanned": SCANNED,
            "incomplete": [],
            "count": 0,
        }
        header_line = json.dumps(header, sort_keys=True, ensure_ascii=False)
        header_bytes = len(header_line.encode("utf-8"))
        pad_len = MAX_BYTES - header_bytes
        padded_line = header_line + " " * pad_len
        # Add one more space
        too_long = padded_line + " "
        with pytest.raises(ValueError):
            from_text(too_long, REPO)


class TestMaxBytesLiteral:
    """MAX_BYTES must equal 5_000_000."""

    def test_max_bytes_equals_five_million(self) -> None:
        """MAX_BYTES literal must be exactly 5_000_000."""
        assert MAX_BYTES == 5_000_000


class TestScanExportDataclassFields:
    """Verify ScanExport is a frozen dataclass with expected fields."""

    def test_scan_export_fields(self) -> None:
        """ScanExport must have exactly the expected field names."""
        field_names = {f.name for f in fields(ScanExport)}
        assert field_names == {"repo", "commit", "scanned", "incomplete", "records"}
