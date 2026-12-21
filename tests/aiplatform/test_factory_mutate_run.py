"""Tests for the ``run`` function in scripts/local-coder/mutate.py."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def _make_repo(tmp_path: Path) -> Path:
    """Create a repo with m.py containing a simple function."""
    m = tmp_path / "m.py"
    m.write_text("def f(a):\n    return a + 1\n")
    return tmp_path


def _build_mutants(repo: Path) -> list[mut.Mutant]:
    """Build mutants for m.py in the given repo."""
    source = (repo / "m.py").read_text()
    lines = {2}  # line 2 is `return a + 1`
    return mut.mutants("m.py", source, lines)


def test_kills_every_mutant(tmp_path: Path) -> None:
    """Test 1: The command kills every mutant: killed == total == 3, survived == ()."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [
        sys.executable,
        "-c",
        "import sys; sys.path.insert(0, '.'); import m; assert m.f(1) == 2",
    ]
    report = mut.run(repo, mutants, cmd, timeout_s=30)
    assert report.total == 3
    assert report.killed == 3
    assert report.timed_out == 0
    assert report.survived == ()


def test_all_survived_with_passing_cmd(tmp_path: Path) -> None:
    """Test 2: A command that always exits 0 leaves every mutant survived."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "pass"]
    report = mut.run(repo, mutants, cmd, timeout_s=30)
    assert report.total == 3
    assert report.killed == 0
    assert report.timed_out == 0
    assert len(report.survived) == 3


def test_timeout_kills(tmp_path: Path) -> None:
    """Test 3: timeout_s=1 kills mutants that sleep 5 s."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "import time; time.sleep(5)"]
    report = mut.run(repo, mutants, cmd, timeout_s=1)
    assert report.total == 3
    assert report.killed == 3
    assert report.timed_out == 3
    assert report.survived == ()


def test_file_restored_after_run(tmp_path: Path) -> None:
    """Test 4: After any run the file's bytes equal the original."""
    repo = _make_repo(tmp_path)
    original = (repo / "m.py").read_bytes()
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "pass"]
    mut.run(repo, mutants, cmd, timeout_s=30)
    assert (repo / "m.py").read_bytes() == original


def test_missing_program_propagates(tmp_path: Path) -> None:
    """Test 5: Missing program restores file and propagates error."""
    repo = _make_repo(tmp_path)
    original = (repo / "m.py").read_bytes()
    mutants = _build_mutants(repo)
    cmd = ["/nonexistent/program_xyz"]
    with pytest.raises(FileNotFoundError):
        mut.run(repo, mutants, cmd, timeout_s=30)
    assert (repo / "m.py").read_bytes() == original


def test_missing_mutant_file_raises(tmp_path: Path) -> None:
    """Test 6: A mutant whose path doesn't exist raises FileNotFoundError."""
    repo = _make_repo(tmp_path)
    mutant = mut.Mutant(
        path="nonexistent.py",
        line=1,
        col=0,
        kind="const",
        before="1",
        after="2",
        source="x = 2\n",
    )
    cmd = [sys.executable, "-c", "pass"]
    with pytest.raises(FileNotFoundError):
        mut.run(repo, [mutant], cmd, timeout_s=30)


def test_child_sees_pythondontwritebytecode(tmp_path: Path) -> None:
    """Test 7: The child sees PYTHONDONTWRITEBYTECODE=1."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [
        sys.executable,
        "-c",
        "import os; open('env_check.txt','w').write(os.environ.get('PYTHONDONTWRITEBYTECODE',''))",
    ]
    mut.run(repo, mutants, cmd, timeout_s=30)
    env_file = repo / "env_check.txt"
    assert env_file.read_text() == "1"


def test_empty_todo(tmp_path: Path) -> None:
    """Test 8: run(tmp_path, [], cmd, 5) gives Report(0, 0, 0, ())."""
    repo = _make_repo(tmp_path)
    cmd = [sys.executable, "-c", "pass"]
    report = mut.run(repo, [], cmd, timeout_s=5)
    assert report.total == 0
    assert report.killed == 0
    assert report.timed_out == 0
    assert report.survived == ()
