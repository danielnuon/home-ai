"""Tests for rejecting ambiguous JSON from scan files (rfm14d)."""

import json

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


class TestValidRoundTrip:
    """Test that a valid export round-trips correctly."""

    def test_round_trip_one_finding(self) -> None:
        """A valid one-finding export should round-trip successfully."""
        record = _make_record()
        export = _make_export(records=(record,))
        text = to_text(export)
        parsed = from_text(text, export.repo)
        assert parsed == export

    def test_round_trip_with_emoji(self) -> None:
        """A valid export with a valid emoji should round-trip successfully."""
        record = _make_record(title="found emoji 😀 in code")
        export = _make_export(records=(record,))
        text = to_text(export)
        parsed = from_text(text, export.repo)
        assert parsed == export


class TestDuplicateHeaderKeys:
    """from_text should reject headers with duplicate keys."""

    def test_duplicate_version_key(self) -> None:
        """A header with duplicate 'version' keys should raise ValueError."""
        record = _make_record()
        export = _make_export(records=(record,))
        header_line = to_text(export).split("\n")[0]
        header_json = json.loads(header_line)
        # Build JSON string with duplicate 'version' key manually
        # so the LAST value (valid) wins in Python dict, but we want
        # from_text to reject it. We prepend a duplicate 'version'.
        parts = []
        parts.append('"version": 999')
        parts.append('"version": ' + str(header_json["version"]))
        parts.append('"repo": ' + json.dumps(header_json["repo"]))
        parts.append('"commit": ' + json.dumps(header_json["commit"]))
        parts.append('"scanned": ' + json.dumps(header_json["scanned"]))
        parts.append('"incomplete": ' + json.dumps(header_json["incomplete"]))
        parts.append('"count": ' + str(header_json["count"]))
        header_str = "{" + ", ".join(parts) + "}"
        text = header_str + "\n" + to_text(export).split("\n")[1]
        with pytest.raises(ValueError):
            from_text(text, export.repo)

    def test_duplicate_count_key(self) -> None:
        """A header with duplicate 'count' keys should raise ValueError."""
        record = _make_record()
        export = _make_export(records=(record,))
        header_line = to_text(export).split("\n")[0]
        header_json = json.loads(header_line)
        parts = []
        parts.append('"version": ' + str(header_json["version"]))
        parts.append('"repo": ' + json.dumps(header_json["repo"]))
        parts.append('"commit": ' + json.dumps(header_json["commit"]))
        parts.append('"scanned": ' + json.dumps(header_json["scanned"]))
        parts.append('"incomplete": ' + json.dumps(header_json["incomplete"]))
        parts.append('"count": 0')
        parts.append('"count": ' + str(header_json["count"]))
        header_str = "{" + ", ".join(parts) + "}"
        text = header_str + "\n" + to_text(export).split("\n")[1]
        with pytest.raises(ValueError):
            from_text(text, export.repo)


class TestDuplicateRecordFields:
    """from_text should reject records with duplicate keys."""

    def test_duplicate_title_in_record(self) -> None:
        """A record with duplicate 'title' keys should raise ValueError."""
        record = _make_record()
        export = _make_export(records=(record,))
        record_line = to_text(export).split("\n")[1]
        record_json = json.loads(record_line)
        parts = []
        parts.append('"category": ' + json.dumps(record_json["category"]))
        parts.append('"detail": ' + json.dumps(record_json["detail"]))
        parts.append('"effort": ' + str(record_json["effort"]))
        parts.append('"evidence": ' + json.dumps(record_json["evidence"]))
        parts.append('"confidence": ' + str(record_json["confidence"]))
        parts.append('"location": ' + json.dumps(record_json["location"]))
        parts.append('"rule": ' + json.dumps(record_json["rule"]))
        parts.append('"severity": ' + str(record_json["severity"]))
        parts.append('"blast_radius": ' + str(record_json["blast_radius"]))
        parts.append('"title": ' + json.dumps(record_json["title"]))
        parts.append('"title": ' + json.dumps(record_json["title"]))
        record_str = "{" + ", ".join(parts) + "}"
        text = to_text(export).split("\n")[0] + "\n" + record_str
        with pytest.raises(ValueError):
            from_text(text, export.repo)

    def test_duplicate_location_in_record(self) -> None:
        """A record with duplicate 'location' keys should raise ValueError."""
        record = _make_record()
        export = _make_export(records=(record,))
        record_line = to_text(export).split("\n")[1]
        record_json = json.loads(record_line)
        parts = []
        parts.append('"category": ' + json.dumps(record_json["category"]))
        parts.append('"detail": ' + json.dumps(record_json["detail"]))
        parts.append('"effort": ' + str(record_json["effort"]))
        parts.append('"evidence": ' + json.dumps(record_json["evidence"]))
        parts.append('"confidence": ' + str(record_json["confidence"]))
        parts.append('"location": ' + json.dumps(record_json["location"]))
        parts.append('"location": ' + json.dumps(record_json["location"]))
        parts.append('"rule": ' + json.dumps(record_json["rule"]))
        parts.append('"severity": ' + str(record_json["severity"]))
        parts.append('"blast_radius": ' + str(record_json["blast_radius"]))
        parts.append('"title": ' + json.dumps(record_json["title"]))
        record_str = "{" + ", ".join(parts) + "}"
        text = to_text(export).split("\n")[0] + "\n" + record_str
        with pytest.raises(ValueError):
            from_text(text, export.repo)


class TestLoneHighSurrogate:
    """from_text should reject lone high surrogates in field values."""

    def test_lone_high_surrogate_in_title(self) -> None:
        """A title containing a lone high surrogate should raise ValueError."""
        # Construct a title with a lone high surrogate using json.dumps
        # ensure_ascii=True. The surrogate is \\ud800 which is not a valid
        # UTF-8 character.
        title_with_surrogate = "\ud800"
        record = _make_record(title=title_with_surrogate)
        export = _make_export(records=(record,))
        # Build the record JSON with ensure_ascii=True so the surrogate is
        # escaped as \\ud800 in the JSON text.
        record_json = json.loads(to_text(export).split("\n")[1])
        record_json["title"] = title_with_surrogate
        record_str = json.dumps(record_json, sort_keys=True, ensure_ascii=True)
        # Build the header from the valid export
        header_line = to_text(export).split("\n")[0]
        text = header_line + "\n" + record_str
        with pytest.raises(ValueError):
            from_text(text, export.repo)
