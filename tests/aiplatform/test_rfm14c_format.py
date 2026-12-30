"""Tests for real ISO time offsets on scan headers (rfm14c)."""

import pytest

from aiplatform.jobs.scan_export import ScanExport, from_text, to_text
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
    commit: str = "c" * 40,
    scanned: str = "2026-12-27T12:00:00+00:00",
    incomplete: tuple[str, ...] = (),
    records: tuple[FindingRecord, ...] = (),
) -> ScanExport:
    """Create a ScanExport with the given fields."""
    return ScanExport(
        repo=repo,
        commit=commit,
        scanned=scanned,
        incomplete=incomplete,
        records=records,
    )


class TestScanHeaderRejectsInvalidOffsets:
    """Scanned must reject invalid time offsets even if fromisoformat normalizes them."""

    def test_plus_02_99_rejected(self) -> None:
        """A scanned value with +02:99 must raise ValueError."""
        export = _make_export(scanned="2026-12-27T12:00:00+02:99")
        text = to_text(export)
        with pytest.raises(ValueError):
            from_text(text, export.repo)

    def test_minus_00_60_rejected(self) -> None:
        """A scanned value with -00:60 must raise ValueError."""
        export = _make_export(scanned="2026-12-27T12:00:00-00:60")
        text = to_text(export)
        with pytest.raises(ValueError):
            from_text(text, export.repo)

    def test_plus_24_00_rejected(self) -> None:
        """A scanned value with +24:00 must raise ValueError."""
        export = _make_export(scanned="2026-12-27T12:00:00+24:00")
        text = to_text(export)
        with pytest.raises(ValueError):
            from_text(text, export.repo)


class TestScanHeaderValidOffsetsRoundTrip:
    """Scanned with valid offsets must round-trip exactly."""

    def test_plus_05_45_round_trip(self) -> None:
        """A scanned value with +05:45 must round-trip exactly."""
        export = _make_export(scanned="2026-12-27T12:00:00+05:45")
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result.scanned == "2026-12-27T12:00:00+05:45"

    def test_minus_04_00_round_trip(self) -> None:
        """A scanned value with -04:00 must round-trip exactly."""
        export = _make_export(scanned="2026-12-27T12:00:00-04:00")
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result.scanned == "2026-12-27T12:00:00-04:00"

    def test_z_round_trip(self) -> None:
        """A scanned value with Z must round-trip exactly."""
        export = _make_export(scanned="2026-12-27T12:00:00Z")
        text = to_text(export)
        result = from_text(text, export.repo)
        assert result.scanned == "2026-12-27T12:00:00Z"
