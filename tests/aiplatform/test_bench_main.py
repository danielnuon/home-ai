"""Tests for main in bench_parallel.py (R-64, bp3b)."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "bench_parallel.py"
_SPEC = importlib.util.spec_from_file_location("bench_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
bench = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)


def test_main_run_with_task_dir_appends_json_line(tmp_path: Path) -> None:
    """Run with a task_dir gives one JSON line with streams 2, runs 1, passed 1, generated 420."""
    shim_line = (
        "shim: call ab12 prompt 9000 cached 8000 prefill 1000 in 450 ms, "
        "think 300 answer 120 in 5100 ms, streams 2, stop finished"
    )
    t1 = tmp_path / "t1"
    t1.mkdir()
    (t1 / "result.json").write_text(
        json.dumps({"exit_status": "Submitted", "outside_allowed_paths": []})
    )
    (t1 / "model-server.log").write_text(shim_line + "\n")

    def fake_run(cmd, **kwargs):
        if cmd[0] == "ps":
            return SimpleNamespace(stdout="2048\n", returncode=0)
        return SimpleNamespace(stdout=json.dumps({"task_dir": str(t1)}) + "\n", returncode=0)

    with patch.object(bench.subprocess, "run", fake_run):
        out = tmp_path / "out.jsonl"
        bench.main(
            [
                "run",
                "--streams",
                "2",
                "--repo",
                "r",
                "--worker-pid",
                "1",
                "--out",
                str(out),
                "s1.md",
            ]
        )

    lines = out.read_text().strip().split("\n")
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert data["streams"] == 2
    assert data["runs"] == 1
    assert data["passed"] == 1
    assert data["generated"] == 420


def test_main_run_no_task_dir_gives_zero_passed(tmp_path: Path) -> None:
    """Run whose stdout has no task_dir gives passed 0 and runs 1."""

    def fake_run(cmd, **kwargs):
        if cmd[0] == "ps":
            return SimpleNamespace(stdout="2048\n", returncode=0)
        return SimpleNamespace(stdout="", returncode=0)

    with patch.object(bench.subprocess, "run", fake_run):
        out = tmp_path / "out.jsonl"
        bench.main(
            [
                "run",
                "--streams",
                "2",
                "--repo",
                "r",
                "--worker-pid",
                "1",
                "--out",
                str(out),
                "s1.md",
            ]
        )

    lines = out.read_text().strip().split("\n")
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert data["streams"] == 2
    assert data["runs"] == 1
    assert data["passed"] == 0


def test_main_choose_prints_best_stream(capsys, tmp_path: Path) -> None:
    """Choose with streams 2 and 3 lines prints 3."""
    f = tmp_path / "out.jsonl"
    f.write_text(
        json.dumps({"streams": 2, "aggregate_tps": 50, "passed": 6})
        + "\n"
        + json.dumps({"streams": 3, "aggregate_tps": 60, "passed": 6})
        + "\n"
    )
    bench.main(["choose", "--out", str(f)])
    captured = capsys.readouterr()
    assert captured.out.strip() == "3"


def test_main_guard_help(capsys) -> None:
    """Running bench_parallel.py --help exits 0 and lists run and choose."""
    result = subprocess.run(
        [sys.executable, str(_PATH), "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    usage = result.stdout
    assert "run" in usage
    assert "choose" in usage


def test_main_run_missing_repo_exits_2() -> None:
    """Missing --repo causes SystemExit(2) at parse."""
    with (
        patch.object(bench.subprocess, "run", side_effect=RuntimeError("no subprocess")),
        patch.object(bench, "run_set", side_effect=RuntimeError("no run_set")),
    ):
        with pytest.raises(SystemExit) as exc_info:
            bench.main(
                [
                    "run",
                    "--streams",
                    "2",
                    "--worker-pid",
                    "1",
                    "--out",
                    "/tmp/out.jsonl",
                    "s1.md",
                ]
            )
        assert exc_info.value.code == 2


def test_main_run_missing_streams_exits_2() -> None:
    """Missing --streams causes SystemExit(2) at parse."""
    with (
        patch.object(bench.subprocess, "run", side_effect=RuntimeError("no subprocess")),
        patch.object(bench, "run_set", side_effect=RuntimeError("no run_set")),
    ):
        with pytest.raises(SystemExit) as exc_info:
            bench.main(
                [
                    "run",
                    "--repo",
                    "r",
                    "--worker-pid",
                    "1",
                    "--out",
                    "/tmp/out.jsonl",
                    "s1.md",
                ]
            )
        assert exc_info.value.code == 2


def test_main_run_missing_worker_pid_exits_2() -> None:
    """Missing --worker-pid causes SystemExit(2) at parse."""
    with (
        patch.object(bench.subprocess, "run", side_effect=RuntimeError("no subprocess")),
        patch.object(bench, "run_set", side_effect=RuntimeError("no run_set")),
    ):
        with pytest.raises(SystemExit) as exc_info:
            bench.main(
                [
                    "run",
                    "--streams",
                    "2",
                    "--repo",
                    "r",
                    "--out",
                    "/tmp/out.jsonl",
                    "s1.md",
                ]
            )
        assert exc_info.value.code == 2


def test_main_run_missing_out_exits_2() -> None:
    """Missing --out causes SystemExit(2) at parse."""
    with (
        patch.object(bench.subprocess, "run", side_effect=RuntimeError("no subprocess")),
        patch.object(bench, "run_set", side_effect=RuntimeError("no run_set")),
    ):
        with pytest.raises(SystemExit) as exc_info:
            bench.main(
                [
                    "run",
                    "--streams",
                    "2",
                    "--repo",
                    "r",
                    "--worker-pid",
                    "1",
                    "s1.md",
                ]
            )
        assert exc_info.value.code == 2


def test_main_run_no_base_or_python_uses_defaults(tmp_path: Path) -> None:
    """No --base or --python uses origin/main and the default venv path."""
    shim_line = (
        "shim: call ab12 prompt 9000 cached 8000 prefill 1000 in 450 ms, "
        "think 300 answer 120 in 5100 ms, streams 2, stop finished"
    )
    t1 = tmp_path / "t1"
    t1.mkdir()
    (t1 / "result.json").write_text(
        json.dumps({"exit_status": "Submitted", "outside_allowed_paths": []})
    )
    (t1 / "model-server.log").write_text(shim_line + "\n")

    expected_python = Path.home() / "home-ai/local-coder/.venv/bin/python"
    expected_base = "origin/main"

    def fake_run(cmd, **kwargs):
        if cmd[0] == "ps":
            return SimpleNamespace(stdout="2048\n", returncode=0)
        # Verify run.py is launched with the correct defaults
        assert cmd[0] == str(expected_python)
        assert cmd[4] == "--base"
        assert cmd[5] == expected_base
        assert cmd[6] == "--spec"
        assert cmd[7] == "s1.md"
        return SimpleNamespace(stdout=json.dumps({"task_dir": str(t1)}) + "\n", returncode=0)

    with patch.object(bench.subprocess, "run", fake_run):
        out = tmp_path / "out.jsonl"
        bench.main(
            [
                "run",
                "--streams",
                "2",
                "--repo",
                "r",
                "--worker-pid",
                "1",
                "--out",
                str(out),
                "s1.md",
            ]
        )

    lines = out.read_text().strip().split("\n")
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert data["streams"] == 2


def test_main_run_twice_same_out_two_json_lines(tmp_path: Path) -> None:
    """Running twice with identical --out produces two parseable JSON lines and a final newline."""
    shim_line = (
        "shim: call ab12 prompt 9000 cached 8000 prefill 1000 in 450 ms, "
        "think 300 answer 120 in 5100 ms, streams 2, stop finished"
    )
    t1 = tmp_path / "t1"
    t1.mkdir()
    (t1 / "result.json").write_text(
        json.dumps({"exit_status": "Submitted", "outside_allowed_paths": []})
    )
    (t1 / "model-server.log").write_text(shim_line + "\n")

    def fake_run(cmd, **kwargs):
        if cmd[0] == "ps":
            return SimpleNamespace(stdout="2048\n", returncode=0)
        return SimpleNamespace(stdout=json.dumps({"task_dir": str(t1)}) + "\n", returncode=0)

    out = tmp_path / "out.jsonl"

    with patch.object(bench.subprocess, "run", fake_run):
        bench.main(
            [
                "run",
                "--streams",
                "2",
                "--repo",
                "r",
                "--worker-pid",
                "1",
                "--out",
                str(out),
                "s1.md",
            ]
        )
        bench.main(
            [
                "run",
                "--streams",
                "2",
                "--repo",
                "r",
                "--worker-pid",
                "1",
                "--out",
                str(out),
                "s1.md",
            ]
        )

    raw = out.read_text()
    # Verify there is a final newline
    assert raw.endswith("\n")
    lines = raw.strip().split("\n")
    assert len(lines) == 2
    # Both lines must be independently parseable JSON
    data1 = json.loads(lines[0])
    data2 = json.loads(lines[1])
    assert data1["streams"] == 2
    assert data2["streams"] == 2
