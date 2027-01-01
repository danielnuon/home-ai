"""Tests for the scan CLI command (rfm5)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from aiplatform.jobs.scan_batch import Check
from aiplatform.jobs.scan_cli import main
from aiplatform.jobs.scan_export import from_text
from aiplatform.maintenance.findings import FindingRecord


def _make_record(
    rule: str = "r1",
    category: str = "bug",
    title: str = "test",
    detail: str = "detail",
    location: str = "src/x.py:1",
    severity: int = 3,
    confidence: int = 4,
    blast_radius: int = 2,
    effort: int = 5,
    evidence: tuple[str, ...] = (),
    repo: str = "test-repo",
) -> FindingRecord:
    """Create a FindingRecord with the given fields."""
    return FindingRecord(
        repo=repo,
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


def _fake_check_runner(
    results: dict[str, tuple[int, tuple[FindingRecord, ...]]],
) -> type:
    """Return a mock check_runner that returns scripted results per check name."""

    def _runner(root: Path, repo: str):
        def _run(check: Check) -> tuple[int, tuple[FindingRecord, ...]]:
            if check.name in results:
                return results[check.name]
            return (0, ())

        return _run

    return _runner


class TestScanCommandNormal:
    """Test a normal scan run."""

    def test_normal_run(self, tmp_path: Path) -> None:
        """A normal run writes a file from_text reads back, with the right commit, time and records."""
        records = (
            _make_record(rule="r1", severity=5, confidence=5, blast_radius=5, effort=1),
            _make_record(rule="r2", severity=3, confidence=3, blast_radius=3, effort=3),
        )
        results = {"ruff": (1, records)}

        now_dt = datetime(2025, 1, 15, 12, 0, 0, tzinfo=UTC)
        out_file = tmp_path / "output.jsonl"

        with patch(
            "aiplatform.jobs.scan_cli.check_runner", side_effect=_fake_check_runner(results)
        ):
            exit_code = main(
                argv=[
                    "--root",
                    str(tmp_path),
                    "--repo",
                    "test-repo",
                    "--commit",
                    "a" * 40,
                    "--out",
                    str(out_file),
                ],
                now=lambda: now_dt,
            )

        assert exit_code == 0

        with open(out_file) as f:
            text = f.read()

        export = from_text(text, "test-repo")
        assert export.repo == "test-repo"
        assert export.commit == "a" * 40
        assert export.scanned == "2025-01-15T12:00:00Z"
        assert export.incomplete == ()
        assert len(export.records) == 2
        # Records sorted by highest priority first
        assert export.records[0].rule == "r1"
        assert export.records[1].rule == "r2"

    def test_prints_findings_line(self, tmp_path: Path) -> None:
        """It prints one line: N findings, incomplete: ..."""
        records = (_make_record(rule="r1", severity=5, confidence=5, blast_radius=5, effort=1),)
        results = {"ruff": (1, records)}
        out_file = tmp_path / "output.jsonl"

        captured = []

        def capture_print(*args, **kwargs):
            captured.append(" ".join(str(a) for a in args))

        now_dt = datetime(2025, 1, 15, 12, 0, 0, tzinfo=UTC)

        with (
            patch("aiplatform.jobs.scan_cli.check_runner", side_effect=_fake_check_runner(results)),
            patch("builtins.print", side_effect=capture_print),
        ):
            main(
                argv=[
                    "--root",
                    str(tmp_path),
                    "--repo",
                    "test-repo",
                    "--commit",
                    "a" * 40,
                    "--out",
                    str(out_file),
                ],
                now=lambda: now_dt,
            )

        assert len(captured) == 1
        assert captured[0] == "1 findings, incomplete: none"


class TestScanCommandIncomplete:
    """Test incomplete checks."""

    def test_file_not_error_incomplete(self, tmp_path: Path) -> None:
        """One check raising FileNotFoundError is listed in incomplete, and the result is still 0."""
        results = {
            "ruff": (0, ()),
            "mypy": (0, ()),
            "vulture": (1, ()),
            "pytest": (0, ()),
        }

        # FileNotFoundError is subclass of OSError, caught by scan_batch
        def _raise_file_not_found(check: Check) -> tuple[int, tuple[FindingRecord, ...]]:
            if check.name == "vulture":
                raise FileNotFoundError("vulture not found")
            return results[check.name]

        def _runner(root: Path, repo: str):
            def _run(check: Check) -> tuple[int, tuple[FindingRecord, ...]]:
                return _raise_file_not_found(check)

            return _run

        out_file = tmp_path / "output.jsonl"
        now_dt = datetime(2025, 1, 15, 12, 0, 0, tzinfo=UTC)

        with patch("aiplatform.jobs.scan_cli.check_runner", side_effect=_runner):
            exit_code = main(
                argv=[
                    "--root",
                    str(tmp_path),
                    "--repo",
                    "test-repo",
                    "--commit",
                    "a" * 40,
                    "--out",
                    str(out_file),
                ],
                now=lambda: now_dt,
            )

        assert exit_code == 0

        with open(out_file) as f:
            text = f.read()

        export = from_text(text, "test-repo")
        assert "vulture" in export.incomplete


class TestScanCommandRecordLimit:
    """Test record limit cutting."""

    def test_record_limit(self, tmp_path: Path) -> None:
        """More records than the limit: the three highest priorities stay and record-limit is listed."""
        # Create 5 records with different priorities
        records = (
            _make_record(
                rule="r1", severity=5, confidence=5, blast_radius=5, effort=1
            ),  # priority=125.0
            _make_record(
                rule="r2", severity=4, confidence=4, blast_radius=4, effort=2
            ),  # priority=32.0
            _make_record(
                rule="r3", severity=3, confidence=3, blast_radius=3, effort=3
            ),  # priority=3.0
            _make_record(
                rule="r4", severity=2, confidence=2, blast_radius=2, effort=4
            ),  # priority=1.0
            _make_record(
                rule="r5", severity=1, confidence=1, blast_radius=1, effort=5
            ),  # priority=0.2
        )
        results = {"ruff": (1, records)}

        # Monkeypatch MAX_RECORDS to 3
        limit = 3

        out_file = tmp_path / "output.jsonl"
        now_dt = datetime(2025, 1, 15, 12, 0, 0, tzinfo=UTC)

        with (
            patch("aiplatform.jobs.scan_cli.check_runner", side_effect=_fake_check_runner(results)),
            patch("aiplatform.jobs.scan_cli.MAX_RECORDS", limit),
        ):
            exit_code = main(
                argv=[
                    "--root",
                    str(tmp_path),
                    "--repo",
                    "test-repo",
                    "--commit",
                    "a" * 40,
                    "--out",
                    str(out_file),
                ],
                now=lambda: now_dt,
            )

        assert exit_code == 0

        with open(out_file) as f:
            text = f.read()

        export = from_text(text, "test-repo")
        assert len(export.records) == 3
        # Highest 3 priorities: r1 (125.0), r2 (32.0), r3 (3.0)
        assert export.records[0].rule == "r1"
        assert export.records[1].rule == "r2"
        assert export.records[2].rule == "r3"
        assert "record-limit" in export.incomplete


class TestScanCommandValidation:
    """Test argument validation."""

    def test_bad_repo_name(self, tmp_path: Path) -> None:
        """A bad repo name exits 2."""
        out_file = tmp_path / "output.jsonl"
        with patch("aiplatform.jobs.scan_cli.check_runner"):
            exit_code = main(
                argv=[
                    "--root",
                    str(tmp_path),
                    "--repo",
                    "INVALID",
                    "--commit",
                    "a" * 40,
                    "--out",
                    str(out_file),
                ],
            )
        assert exit_code == 2

    def test_bad_commit(self, tmp_path: Path) -> None:
        """A bad commit exits 2."""
        out_file = tmp_path / "output.jsonl"
        with patch("aiplatform.jobs.scan_cli.check_runner"):
            exit_code = main(
                argv=[
                    "--root",
                    str(tmp_path),
                    "--repo",
                    "test-repo",
                    "--commit",
                    "INVALID",
                    "--out",
                    str(out_file),
                ],
            )
        assert exit_code == 2

    def test_nonexistent_output_dir(self, tmp_path: Path) -> None:
        """An output folder that does not exist returns 2."""
        out_file = tmp_path / "nonexistent" / "output.jsonl"
        with patch("aiplatform.jobs.scan_cli.check_runner"):
            exit_code = main(
                argv=[
                    "--root",
                    str(tmp_path),
                    "--repo",
                    "test-repo",
                    "--commit",
                    "a" * 40,
                    "--out",
                    str(out_file),
                ],
            )
        assert exit_code == 2
