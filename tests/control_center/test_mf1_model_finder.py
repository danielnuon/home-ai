"""Tests for FileFinder in control_center.backends.model_finder."""

import json
import os
from pathlib import Path

from aiplatform.pipeline_engine.standin import standin_lock
from control_center.backends.model_finder import FileFinder


def _write_report(path: Path, report: dict) -> None:
    """Write a report dict to a file as JSON bytes."""
    path.write_bytes(json.dumps(report).encode())


def _make_report(
    started: str = "2026-01-01T00:00:00",
    finished: str = "2026-01-02T00:00:00",
    complete: bool = True,
    measured: list | None = None,
    plan: dict | None = None,
    refused: dict | None = None,
) -> dict:
    """Build a standard report dict."""
    if measured is None:
        measured = []
    if refused is None:
        refused = {}
    report: dict = {
        "version": 1,
        "started": started,
        "finished": finished,
        "complete": complete,
        "measured": measured,
        "refused": refused,
        "plan": plan,
    }
    return report


class TestFullReport:
    """A full report: better model, same model, higher score not measured, equal score."""

    def test_better_model_found(self, tmp_path: Path) -> None:
        """A better model in the plan produces better=True."""
        lock = standin_lock()
        measured = [
            ["standin-converse", "CONVERSE", 0.5],
            ["standin-coder", "CODE", 0.6],
        ]
        plan = {
            "families": {
                "CODE": {"model": "standin-coder-better", "score": 0.8, "decode_tps": 100},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        path = tmp_path / "report.json"
        _write_report(path, report)

        finder = FileFinder(path, lock)
        result = finder.latest()

        assert result.available is True
        assert result.complete is True
        assert result.tested == 2

        # Find the CODE row
        code_row = next(r for r in result.rows if r.family == "CODE")
        assert code_row.found == "standin-coder-better"
        assert code_row.found_score == 0.8
        assert code_row.better is True

    def test_same_model_not_better(self, tmp_path: Path) -> None:
        """Same model as current is not better."""
        lock = standin_lock()
        measured = [
            ["standin-coder", "CODE", 0.6],
        ]
        plan = {
            "families": {
                "CODE": {"model": "standin-coder", "score": 0.7, "decode_tps": 100},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        path = tmp_path / "report.json"
        _write_report(path, report)

        finder = FileFinder(path, lock)
        result = finder.latest()

        code_row = next(r for r in result.rows if r.family == "CODE")
        assert code_row.found == "standin-coder"
        assert code_row.better is False

    def test_higher_score_current_not_measured(self, tmp_path: Path) -> None:
        """Higher score for current model where it wasn't measured is not better."""
        lock = standin_lock()
        measured = [
            ["standin-coder", "CODE", 0.6],
        ]
        # CONVERSE current is standin-converse, which is NOT in measured
        plan = {
            "families": {
                "CONVERSE": {"model": "standin-converse", "score": 0.9, "decode_tps": 50},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        path = tmp_path / "report.json"
        _write_report(path, report)

        finder = FileFinder(path, lock)
        result = finder.latest()

        converse_row = next(r for r in result.rows if r.family == "CONVERSE")
        # current_score is None (not in measured), so both scores not known
        assert converse_row.current_score is None
        assert converse_row.better is False

    def test_equal_score_not_better(self, tmp_path: Path) -> None:
        """Equal score is not better."""
        lock = standin_lock()
        measured = [
            ["standin-coder", "CODE", 0.6],
        ]
        plan = {
            "families": {
                "CODE": {"model": "standin-coder-alt", "score": 0.6, "decode_tps": 100},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        path = tmp_path / "report.json"
        _write_report(path, report)

        finder = FileFinder(path, lock)
        result = finder.latest()

        code_row = next(r for r in result.rows if r.family == "CODE")
        assert code_row.found_score == 0.6
        assert code_row.current_score == 0.6
        assert code_row.better is False


class TestUnfinishedRun:
    """An unfinished run keeps tested and refused, no row is better."""

    def test_unfinished_run(self, tmp_path: Path) -> None:
        """Complete false, plan None keeps tested/refused, no better."""
        lock = standin_lock()
        measured = [
            ["standin-converse", "CONVERSE", 0.5],
            ["standin-coder", "CODE", 0.6],
        ]
        refused = {"bad-model": ["reason1", "reason2"]}
        report = _make_report(
            complete=False,
            plan=None,
            measured=measured,
            refused=refused,
        )
        path = tmp_path / "report.json"
        _write_report(path, report)

        finder = FileFinder(path, lock)
        result = finder.latest()

        assert result.available is True
        assert result.complete is False
        assert result.tested == 2
        assert len(result.refused) == 1
        assert result.refused[0].name == "bad-model"

        for row in result.rows:
            assert row.better is False

    def test_no_plan_report(self, tmp_path: Path) -> None:
        """A no_plan report gives rows without a pick."""
        lock = standin_lock()
        measured = [
            ["standin-converse", "CONVERSE", 0.5],
        ]
        plan = {"status": "no_plan", "problems": ["some issue"]}
        report = _make_report(
            complete=True,
            measured=measured,
            plan=plan,
        )
        path = tmp_path / "report.json"
        _write_report(path, report)

        finder = FileFinder(path, lock)
        result = finder.latest()

        assert result.available is True
        assert result.complete is True
        for row in result.rows:
            assert row.found == ""
            assert row.found_score is None
            assert row.found_tps is None
            assert row.better is False


class TestUnavailableReports:
    """No file, broken JSON, [], version 2, missing measured, NaN score,
    score of true, score of 2, bad time, symlink to good report.
    """

    def test_no_file(self, tmp_path: Path) -> None:
        """Missing file gives unavailable."""
        lock = standin_lock()
        path = tmp_path / "nonexistent.json"
        finder = FileFinder(path, lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "No other models have been tested yet."

    def test_broken_json(self, tmp_path: Path) -> None:
        """Broken JSON gives unavailable."""
        lock = standin_lock()
        path = tmp_path / "report.json"
        path.write_bytes(b"not json{{")
        finder = FileFinder(path, lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."

    def test_empty_list(self, tmp_path: Path) -> None:
        """An empty list gives unavailable."""
        lock = standin_lock()
        path = tmp_path / "report.json"
        path.write_bytes(b"[]")
        finder = FileFinder(path, lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."

    def test_version_2(self, tmp_path: Path) -> None:
        """Version 2 gives unavailable."""
        lock = standin_lock()
        report = {
            "version": 2,
            "started": "2026-01-01T00:00:00",
            "finished": "2026-01-02T00:00:00",
            "complete": True,
            "measured": [],
            "refused": {},
            "plan": None,
        }
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."

    def test_missing_measured(self, tmp_path: Path) -> None:
        """Missing measured key gives unavailable."""
        lock = standin_lock()
        report = {
            "version": 1,
            "started": "2026-01-01T00:00:00",
            "finished": "2026-01-02T00:00:00",
            "complete": True,
            "refused": {},
            "plan": None,
        }
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."

    def test_nan_score(self, tmp_path: Path) -> None:
        """NaN score gives unavailable."""
        lock = standin_lock()
        report = _make_report(
            measured=[["model", "CONVERSE", float("nan")]],
        )
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."

    def test_score_is_true(self, tmp_path: Path) -> None:
        """Score of true (bool) gives unavailable."""
        lock = standin_lock()
        report = _make_report(
            measured=[["model", "CONVERSE", True]],
        )
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."

    def test_score_of_2(self, tmp_path: Path) -> None:
        """Score of 2 gives unavailable."""
        lock = standin_lock()
        report = _make_report(
            measured=[["model", "CONVERSE", 2]],
        )
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."

    def test_bad_time(self, tmp_path: Path) -> None:
        """Bad time gives unavailable."""
        lock = standin_lock()
        report = _make_report(started="not-a-time")
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."

    def test_symlink_to_good_report(self, tmp_path: Path) -> None:
        """Symlink to a good report gives unavailable."""
        lock = standin_lock()
        real_path = tmp_path / "real_report.json"
        report = _make_report(
            measured=[["standin-converse", "CONVERSE", 0.5]],
        )
        _write_report(real_path, report)
        link_path = tmp_path / "link_report.json"
        os.symlink(real_path, link_path)
        finder = FileFinder(link_path, lock)
        result = finder.latest()

        assert result.available is False
        assert result.problem == "The last test run can't be read."


class TestNameAndReasonCleaning:
    """A name with a control character loses it; a reason of 5,000 chars is cut."""

    def test_control_char_in_name(self, tmp_path: Path) -> None:
        """Control characters are stripped from names."""
        lock = standin_lock()
        measured = [
            ["model\x01with\x02control", "CONVERSE", 0.5],
        ]
        report = _make_report(measured=measured)
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is True
        assert result.tested == 1
        # The model name should have control chars removed
        assert "\x01" not in result.rows[0].current
        assert "\x02" not in result.rows[0].current

    def test_long_reason_cropped(self, tmp_path: Path) -> None:
        """A reason of 5,000 characters is cut to 200."""
        lock = standin_lock()
        long_reason = "a" * 5000
        refused = {"bad-model": [long_reason]}
        report = _make_report(refused=refused)
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is True
        assert len(result.refused) == 1
        assert len(result.refused[0].reasons[0]) == 200


class TestNoEMBED:
    """No EMBED row."""

    def test_no_embed_row(self, tmp_path: Path) -> None:
        """EMBED family is excluded from rows."""
        lock = standin_lock()
        measured = [
            ["standin-embed", "EMBED", 0.5],
        ]
        plan = {
            "families": {
                "EMBED": {"model": "standin-embed", "score": 0.5, "decode_tps": 10},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is True
        families_in_rows = [r.family for r in result.rows]
        assert "EMBED" not in families_in_rows


class TestMultipleMeasuredPerFamily:
    """Multiple measured rows per family: last one should not win."""

    def test_last_model_wins_current_score(self, tmp_path: Path) -> None:
        """One family has two measured rows, the current model at 0.9 first and another at 0.5 last.
        The plan finds 0.7. current_score is 0.9 and better is False.
        """
        lock = standin_lock()
        measured = [
            ["standin-converse", "CONVERSE", 0.9],
            ["some-other-model", "CONVERSE", 0.5],
        ]
        plan = {
            "families": {
                "CONVERSE": {"model": "standin-converse", "score": 0.7, "decode_tps": 50},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is True
        converse_row = next(r for r in result.rows if r.family == "CONVERSE")
        # The current model is standin-converse (from lock), its score is 0.9
        assert converse_row.current_score == 0.9
        assert converse_row.found == "standin-converse"
        assert converse_row.found_score == 0.7
        # same model, so better is False
        assert converse_row.better is False

    def test_current_model_not_measured(self, tmp_path: Path) -> None:
        """Only another model was measured for the family. current_score is None and better is False."""
        lock = standin_lock()
        measured = [
            ["some-other-model", "CONVERSE", 0.5],
        ]
        plan = {
            "families": {
                "CONVERSE": {"model": "standin-converse", "score": 0.7, "decode_tps": 50},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is True
        converse_row = next(r for r in result.rows if r.family == "CONVERSE")
        # standin-converse is not in measured, so current_score is None
        assert converse_row.current_score is None
        assert converse_row.found == "standin-converse"
        assert converse_row.found_score == 0.7
        assert converse_row.better is False


class TestCurrentTPSFromLock:
    """current_tps comes from the lock assignment's decode_tps, not from measured."""

    def test_current_tps_from_lock(self, tmp_path: Path) -> None:
        """current_tps comes from the lock (replace one assignment's decode_tps with 30)."""
        from aiplatform.inference.families import Family
        from aiplatform.inference.lock import Assignment, CatalogEntry, ModelsLock, PlanInfo

        catalog = {
            "standin-converse": CatalogEntry(
                repo="standin/standin-converse",
                revision="0" * 40,
                sha256="0" * 64,
                quant="4bit",
                family_of_origin=Family.CONVERSE,
                license="apache-2.0",
                size_gb=1.0,
                path="/var/aiplatform/data/models/standin-converse",
                kv_bytes_per_token=20 * 1024,
            ),
        }
        lock = ModelsLock(
            catalog=catalog,
            assignments={
                Family.CONVERSE: Assignment(
                    "standin-converse",
                    decode_tps=30.0,
                ),
            },
            resident_set=["standin-converse"],
            specialists=[],
            fallback="standin-converse",
            plan=PlanInfo(
                cdr_id="test",
                in_effect_at="2026-01-01T00:00:00",
                expected_switches_per_day=1.0,
            ),
        )
        measured = [
            ["standin-converse", "CONVERSE", 0.5],
        ]
        plan = {
            "families": {
                "CONVERSE": {"model": "standin-converse", "score": 0.6, "decode_tps": 100},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is True
        converse_row = next(r for r in result.rows if r.family == "CONVERSE")
        # current_tps should come from the lock's decode_tps (30.0), not from measured
        assert converse_row.current_tps == 30.0


class TestControlCharAndMissingFamily:
    """Control characters are cleaned and missing families are skipped."""

    def test_control_char_in_found(self, tmp_path: Path) -> None:
        """A control character is removed from found."""
        lock = standin_lock()
        measured = [
            ["standin-converse", "CONVERSE", 0.5],
        ]
        plan = {
            "families": {
                "CONVERSE": {"model": "badmodel", "score": 0.6, "decode_tps": 100},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", lock)
        result = finder.latest()

        assert result.available is True
        converse_row = next(r for r in result.rows if r.family == "CONVERSE")
        # Control characters should be removed from found
        assert "" not in converse_row.found
        assert converse_row.found == "badmodel"

    def test_missing_family_no_row(self, tmp_path: Path) -> None:
        """A family missing from both the lock and the plan has no row."""
        from aiplatform.inference.families import Family
        from aiplatform.inference.lock import Assignment, CatalogEntry, ModelsLock, PlanInfo

        # Create a minimal lock without VISION
        catalog = {
            "standin-converse": CatalogEntry(
                repo="standin/standin-converse",
                revision="0" * 40,
                sha256="0" * 64,
                quant="4bit",
                family_of_origin=Family.CONVERSE,
                license="apache-2.0",
                size_gb=1.0,
                path="/var/aiplatform/data/models/standin-converse",
                kv_bytes_per_token=20 * 1024,
            ),
        }
        minimal_lock = ModelsLock(
            catalog=catalog,
            assignments={Family.CONVERSE: Assignment("standin-converse")},
            resident_set=["standin-converse"],
            specialists=[],
            fallback="standin-converse",
            plan=PlanInfo(
                cdr_id="test",
                in_effect_at="2026-01-01T00:00:00",
                expected_switches_per_day=1.0,
            ),
        )

        measured = [
            ["standin-converse", "CONVERSE", 0.5],
        ]
        plan = {
            "families": {
                "CONVERSE": {"model": "standin-converse", "score": 0.6, "decode_tps": 50},
            }
        }
        report = _make_report(measured=measured, plan=plan)
        _write_report(tmp_path / "report.json", report)
        finder = FileFinder(tmp_path / "report.json", minimal_lock)
        result = finder.latest()

        assert result.available is True
        families_in_rows = [r.family for r in result.rows]
        # VISION is not in the lock nor in the plan, so it should not appear
        assert "VISION" not in families_in_rows
        # CONVERSE is in both, so it should appear
        assert "CONVERSE" in families_in_rows
