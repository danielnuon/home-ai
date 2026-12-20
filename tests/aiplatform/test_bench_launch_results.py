"""Tests for _launch and _rss edge cases in bench_parallel.py (R-64, bp4)."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "bench_parallel.py"
_SPEC = __import__("importlib.util").util.spec_from_file_location("bench_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
bench = __import__("importlib.util").util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)


def test_launch_failed_exit_with_submitted_file(tmp_path: Path) -> None:
    """A subprocess that exits nonzero returns the sentinel even if result.json exists."""
    t1 = tmp_path / "t1"
    t1.mkdir()
    (t1 / "result.json").write_text(
        json.dumps({"exit_status": "Submitted", "outside_allowed_paths": []})
    )

    def fake_run(cmd, **kwargs):
        assert cmd == [
            str(tmp_path / "python"),
            str(_PATH.with_name("run.py")),
            "--repo",
            "myrepo",
            "--base",
            "main",
            "--spec",
            "s1.md",
        ]
        assert kwargs["capture_output"] is True
        assert kwargs["text"] is True
        assert kwargs["check"] is False
        return SimpleNamespace(
            returncode=1,
            stdout=json.dumps({"task_dir": str(t1)}) + "\n",
            stderr="",
        )

    with patch.object(bench.subprocess, "run", fake_run):
        result = bench._launch(tmp_path / "python", "myrepo", "main", "s1.md")
    assert result == {"exit_status": "no result", "task_dir": None}


def test_launch_missing_result_json(tmp_path: Path) -> None:
    """When result.json is absent, _launch returns the sentinel."""
    t1 = tmp_path / "t1"
    t1.mkdir()

    def fake_run(cmd, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"task_dir": str(t1)}) + "\n",
            stderr="",
        )

    with patch.object(bench.subprocess, "run", fake_run):
        result = bench._launch(tmp_path / "python", "myrepo", "main", "s1.md")
    assert result == {"exit_status": "no result", "task_dir": None}


def test_launch_corrupt_result_json(tmp_path: Path) -> None:
    """When result.json is invalid JSON, _launch returns the sentinel."""
    t1 = tmp_path / "t1"
    t1.mkdir()
    (t1 / "result.json").write_text("not json {{{")

    def fake_run(cmd, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"task_dir": str(t1)}) + "\n",
            stderr="",
        )

    with patch.object(bench.subprocess, "run", fake_run):
        result = bench._launch(tmp_path / "python", "myrepo", "main", "s1.md")
    assert result == {"exit_status": "no result", "task_dir": None}


def test_launch_nonobject_result_json(tmp_path: Path) -> None:
    """When result.json is a list (not an object), _launch returns the sentinel."""
    t1 = tmp_path / "t1"
    t1.mkdir()
    (t1 / "result.json").write_text(json.dumps([1, 2, 3]))

    def fake_run(cmd, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"task_dir": str(t1)}) + "\n",
            stderr="",
        )

    with patch.object(bench.subprocess, "run", fake_run):
        result = bench._launch(tmp_path / "python", "myrepo", "main", "s1.md")
    assert result == {"exit_status": "no result", "task_dir": None}


def test_launch_successful_complete_result(tmp_path: Path) -> None:
    """A valid result.json dict is returned with task_dir appended."""
    t1 = tmp_path / "t1"
    t1.mkdir()
    (t1 / "result.json").write_text(
        json.dumps({"exit_status": "Submitted", "outside_allowed_paths": []})
    )

    def fake_run(cmd, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"task_dir": str(t1)}) + "\n",
            stderr="",
        )

    with patch.object(bench.subprocess, "run", fake_run):
        result = bench._launch(tmp_path / "python", "myrepo", "main", "s1.md")
    assert result["exit_status"] == "Submitted"
    assert result["task_dir"] == str(t1)
    assert result["outside_allowed_paths"] == []


def test_rss_simple_1024_conversion() -> None:
    """_rss converts the ps output to bytes using 1024 multiplier."""
    fake = SimpleNamespace(stdout="2048\n", returncode=0)

    with patch.object(bench.subprocess, "run", return_value=fake):
        result = bench._rss(1)
    assert result == 2048 * 1024


def test_rss_no_output_returns_zero() -> None:
    """_rss with empty stdout returns zero."""
    fake = SimpleNamespace(stdout="", returncode=0)

    with patch.object(bench.subprocess, "run", return_value=fake):
        result = bench._rss(1)
    assert result == 0


def test_rss_173_returns_10240() -> None:
    """_rss(173) returns 10240 for a fake ps result stdout of 10."""
    fake = SimpleNamespace(stdout="10\n", returncode=0)

    with patch.object(bench.subprocess, "run", return_value=fake) as mock_run:
        result = bench._rss(173)
    assert result == 10240
    mock_run.assert_called_once_with(
        ["ps", "-o", "rss=", "-p", "173"],
        capture_output=True,
        text=True,
        check=False,
    )


def test_launch_no_task_dir_in_stdout(tmp_path: Path) -> None:
    """A launch with returncode=0 but stdout without task_dir returns the sentinel."""

    def fake_run(cmd, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout="some other output\n",
            stderr="",
        )

    with patch.object(bench.subprocess, "run", fake_run):
        result = bench._launch(tmp_path / "python", "myrepo", "main", "s1.md")
    assert result == {"exit_status": "no result", "task_dir": None}


def test_calls_empty_directory(tmp_path: Path) -> None:
    """_calls on an empty tmp_path directory returns [] exactly."""
    result = bench._calls(tmp_path)
    assert result == []
