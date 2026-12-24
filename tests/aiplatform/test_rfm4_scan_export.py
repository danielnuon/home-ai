"""Tests for scan_export module."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.jobs.scan_export import (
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


# ── Round-trip tests ──────────────────────────────────────────────────


class TestRoundTrip:
    """Round-trip: from_text(to_text(e), e.repo) == e."""

    def test_hand_made_export(self) -> None:
        """A hand-made export survives the round trip."""
        rec = _make_record(title="hello", detail="world")
        export = _make_export(records=(rec,))
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result == export

    def test_empty_records(self) -> None:
        """An export with no records survives the round trip."""
        export = _make_export()
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result == export

    def test_multiple_records(self) -> None:
        """An export with multiple records survives the round trip."""
        recs = tuple(_make_record(title=f"title-{i}") for i in range(5))
        export = _make_export(records=recs)
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result == export

    def test_incomplete_list(self) -> None:
        """An export with an incomplete list survives the round trip."""
        export = _make_export(incomplete=("a", "b-c", "d"))
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result == export

    @given(
        st.just("test-repo"),
        st.just("a" * 40),
        st.just(datetime.now(UTC).isoformat()),
        st.tuples(
            st.just("a"),
            st.just("b-c"),
            st.just("d"),
        ).map(lambda t: t),
        st.tuples(
            st.builds(
                _make_record,
                rule=st.just("R001"),
                category=st.just("bug"),
                title=st.just("title"),
                detail=st.just("detail"),
                location=st.just("src/main.py"),
                severity=st.just(3),
                confidence=st.just(4),
                blast_radius=st.just(2),
                effort=st.just(3),
                evidence=st.just(()),
            )
        ).map(lambda t: t),
    )
    def test_hypothesis_round_trip(
        self,
        repo: str,
        commit: str,
        scanned: str,
        incomplete: tuple[str, ...],
        records: tuple[FindingRecord, ...],
    ) -> None:
        """Exports built from valid field values survive the round trip."""
        export = _make_export(
            repo=repo,
            commit=commit,
            scanned=scanned,
            incomplete=incomplete,
            records=records,
        )
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result == export


# ── Refusal tests ─────────────────────────────────────────────────────


class TestRefusals:
    """Every refusal case."""

    def test_text_over_max_bytes(self) -> None:
        """Text over MAX_BYTES is refused."""
        export = _make_export()
        text = to_text(export) + "x" * (5_000_000 + 1)
        with pytest.raises(ValueError, match="MAX_BYTES"):
            from_text(text, "test-repo")

    def test_header_not_json(self) -> None:
        """A header that is not JSON is refused."""
        text = "not json\n"
        with pytest.raises(ValueError, match="not JSON"):
            from_text(text, "test-repo")

    def test_header_not_object(self) -> None:
        """A header that is not an object is refused."""
        text = json.dumps([1, 2, 3]) + "\n"
        with pytest.raises(ValueError, match="not an object"):
            from_text(text, "test-repo")

    def test_header_wrong_keys(self) -> None:
        """A header with wrong keys is refused."""
        header = {"version": 1, "repo": "test-repo", "extra": "key"}
        text = json.dumps(header, sort_keys=True) + "\n"
        with pytest.raises(ValueError, match="wrong keys"):
            from_text(text, "test-repo")

    def test_version_not_int(self) -> None:
        """Version other than int 1 is refused."""
        export = _make_export()
        text = to_text(export)
        lines = text.split("\n")
        header = json.loads(lines[0])
        header["version"] = True
        lines[0] = json.dumps(header, sort_keys=True)
        text = "\n".join(lines) + "\n"
        with pytest.raises(ValueError, match="version"):
            from_text(text, "test-repo")

    def test_version_wrong_value(self) -> None:
        """Version other than 1 is refused."""
        export = _make_export()
        text = to_text(export)
        lines = text.split("\n")
        header = json.loads(lines[0])
        header["version"] = 2
        lines[0] = json.dumps(header, sort_keys=True)
        text = "\n".join(lines) + "\n"
        with pytest.raises(ValueError, match="version"):
            from_text(text, "test-repo")

    def test_repo_mismatch(self) -> None:
        """A repo other than the argument is refused."""
        export = _make_export()
        text = to_text(export)
        with pytest.raises(ValueError, match="repo mismatch"):
            from_text(text, "other-repo")

    def test_commit_not_40_hex(self) -> None:
        """A commit that is not 40 lowercase hex chars is refused."""
        export = _make_export(commit="short")
        text = to_text(export)
        with pytest.raises(ValueError, match="commit"):
            from_text(text, "test-repo")

    def test_commit_uppercase(self) -> None:
        """A commit with uppercase letters is refused."""
        export = _make_export(commit="A" * 40)
        text = to_text(export)
        with pytest.raises(ValueError, match="commit"):
            from_text(text, "test-repo")

    def test_scanned_not_iso(self) -> None:
        """A scanned that is not an ISO time with offset is refused."""
        export = _make_export(scanned="not-a-time")
        text = to_text(export)
        with pytest.raises(ValueError, match="scanned"):
            from_text(text, "test-repo")

    def test_scanned_no_offset(self) -> None:
        """A scanned without an offset is refused."""
        export = _make_export(scanned="2024-01-01T00:00:00")
        text = to_text(export)
        with pytest.raises(ValueError, match="scanned"):
            from_text(text, "test-repo")

    def test_incomplete_not_list(self) -> None:
        """An incomplete that is not a list is refused."""
        export = _make_export(incomplete=("a",))
        text = to_text(export)
        lines = text.split("\n")
        header = json.loads(lines[0])
        header["incomplete"] = "not-a-list"
        lines[0] = json.dumps(header, sort_keys=True)
        text = "\n".join(lines) + "\n"
        with pytest.raises(ValueError, match="incomplete"):
            from_text(text, "test-repo")

    def test_incomplete_too_many(self) -> None:
        """An incomplete with more than 20 entries is refused."""
        incomplete = tuple(f"item-{i}" for i in range(21))
        export = _make_export(incomplete=incomplete)
        text = to_text(export)
        with pytest.raises(ValueError, match="incomplete"):
            from_text(text, "test-repo")

    def test_incomplete_invalid_chars(self) -> None:
        """An incomplete with invalid characters is refused."""
        export = _make_export(incomplete=("INVALID!",))
        text = to_text(export)
        with pytest.raises(ValueError, match="incomplete"):
            from_text(text, "test-repo")

    def test_incomplete_too_long(self) -> None:
        """An incomplete entry that is too long is refused."""
        export = _make_export(incomplete=("a" * 41,))
        text = to_text(export)
        with pytest.raises(ValueError, match="incomplete"):
            from_text(text, "test-repo")

    def test_incomplete_empty(self) -> None:
        """An incomplete entry that is empty is refused."""
        export = _make_export(incomplete=("",))
        text = to_text(export)
        with pytest.raises(ValueError, match="incomplete"):
            from_text(text, "test-repo")

    def test_count_not_int(self) -> None:
        """A count that is not an int is refused."""
        export = _make_export()
        text = to_text(export)
        lines = text.split("\n")
        header = json.loads(lines[0])
        header["count"] = True
        lines[0] = json.dumps(header, sort_keys=True)
        text = "\n".join(lines) + "\n"
        with pytest.raises(ValueError, match="count"):
            from_text(text, "test-repo")

    def test_count_mismatch(self) -> None:
        """A count not equal to the number of record lines is refused."""
        export = _make_export()
        text = to_text(export)
        lines = text.split("\n")
        header = json.loads(lines[0])
        header["count"] = 5
        lines[0] = json.dumps(header, sort_keys=True)
        text = "\n".join(lines) + "\n"
        with pytest.raises(ValueError, match="count"):
            from_text(text, "test-repo")

    def test_too_many_records(self) -> None:
        """More than MAX_RECORDS is refused."""
        recs = tuple(_make_record(title=f"title-{i}") for i in range(2_000 + 1))
        export = _make_export(records=recs)
        text = to_text(export)
        with pytest.raises(ValueError, match="too many records"):
            from_text(text, "test-repo")

    def test_cut_off_file(self) -> None:
        """A cut-off file (last line missing) is refused through count."""
        recs = tuple(_make_record(title=f"title-{i}") for i in range(3))
        export = _make_export(records=recs)
        text = to_text(export)
        # Remove the last record line
        lines = text.split("\n")
        # Remove last non-empty line
        while lines and lines[-1] == "":
            lines.pop()
        lines.pop()  # remove last record
        text = "\n".join(lines) + "\n"
        with pytest.raises(ValueError, match="count"):
            from_text(text, "test-repo")


# ── Special character tests ───────────────────────────────────────────


class TestSpecialCharacters:
    """Records with special characters survive the round trip."""

    def test_title_with_u2028(self) -> None:
        """A record whose title holds U+2028 survives the round trip."""
        rec = _make_record(title="line\u2028break")
        export = _make_export(records=(rec,))
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result == export

    def test_detail_4000_non_ascii(self) -> None:
        """A record with 4,000 non-ASCII characters of detail survives."""
        detail = "é" * 4000
        rec = _make_record(detail=detail)
        export = _make_export(records=(rec,))
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result == export


# ── Bad record line test ──────────────────────────────────────────────


class TestBadRecord:
    """One bad record line refuses the file."""

    def test_bad_record_line(self) -> None:
        """A bad record line refuses the file."""
        export = _make_export()
        text = to_text(export)
        lines = text.split("\n")
        # Add a bad record line and update count
        lines.append("not a valid record")
        header = json.loads(lines[0])
        header["count"] = len(lines) - 1
        lines[0] = json.dumps(header, sort_keys=True)
        text = "\n".join(lines) + "\n"
        with pytest.raises(ValueError, match="record parse error"):
            from_text(text, "test-repo")


# ── Write tests ───────────────────────────────────────────────────────


class TestWrite:
    """Write replaces an older file and gives mode 0o640."""

    def test_write_replaces_and_mode(self, tmp_path: Path) -> None:
        """Write replaces an older file and gives mode 0o640."""
        old_file = tmp_path / "export.txt"
        old_file.write_text("old content")
        export = _make_export()
        write(old_file, export)
        # Old content is gone
        assert old_file.read_text() != "old content"
        # Mode is 0o640
        mode = os.stat(old_file).st_mode & 0o777
        assert mode == 0o640

    def test_write_os_replace_failure(self, tmp_path: Path) -> None:
        """When os.replace raises, the old file and no temporary file remain."""
        old_file = tmp_path / "export.txt"
        old_file.write_text("old content")
        export = _make_export()

        # Patch os.replace to raise
        import os as _os

        original_replace = _os.replace

        def failing_replace(src: str, dst: str) -> None:
            raise OSError("replace failed")

        _os.replace = failing_replace
        try:
            with pytest.raises(OSError, match="replace failed"):
                write(old_file, export)
        finally:
            _os.replace = original_replace

        # Old file still exists with old content
        assert old_file.read_text() == "old content"
        # No temporary file remains
        tmp_files = list(tmp_path.glob(".scan_export_*"))
        assert len(tmp_files) == 0
