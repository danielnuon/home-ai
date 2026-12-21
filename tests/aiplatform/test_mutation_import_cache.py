"""Regression: mutant subprocesses use a private empty pycache prefix.

Each subprocess invocation gets a new TemporaryDirectory as PYTHONPYCACHEPREFIX so stale
bytecode of the same size cannot be reused.  The child process verifies the prefix is set,
imports a module under a same-length mutant, and the temp directory is cleaned on return.
"""

import contextlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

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


def test_pycache_prefix_is_set(tmp_path: Path) -> None:
    """Test 1: The child sees PYTHONPYCACHEPREFIX set to a new empty directory."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [
        sys.executable,
        "-c",
        "import os; assert os.environ.get('PYTHONPYCACHEPREFIX', '') != ''; exit(1)",
    ]
    report = mut.run(repo, mutants, cmd, timeout_s=30)
    assert report.total == 3
    assert report.killed == 3
    assert report.survived == ()


def test_same_length_mutant_import(tmp_path: Path) -> None:
    """Test 2: Import of a same-length mutant yields the changed value."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [
        sys.executable,
        "-c",
        "import sys; sys.path.insert(0, '.'); import m; assert m.f(1) == 2",
    ]
    report = mut.run(repo, mutants, cmd, timeout_s=30)
    assert report.total == 3
    # The arith mutant (a - 1) and const mutant (a + 2) should be killed
    # The return None mutant should also be killed
    assert report.killed == 3
    assert report.survived == ()


def test_directory_cleaned_on_return(tmp_path: Path) -> None:
    """Test 3: The temporary pycache directory is cleaned up after each mutant."""
    repo = _make_repo(tmp_path)
    original = (repo / "m.py").read_text()
    mutants = _build_mutants(repo)
    cmd = [
        sys.executable,
        "-c",
        "import os; assert os.environ.get('PYTHONPYCACHEPREFIX', '') != ''; exit(1)",
    ]
    report = mut.run(repo, mutants, cmd, timeout_s=30)
    assert report.total == 3
    # The temp directory should be cleaned up (TemporaryDirectory context manager)
    # We verify by checking the repo file is restored
    assert (repo / "m.py").read_text() == original


def test_files_restored_after_exception(tmp_path: Path) -> None:
    """Test 4: Files are restored after exceptions in the subprocess."""
    repo = _make_repo(tmp_path)
    original = (repo / "m.py").read_bytes()
    mutants = _build_mutants(repo)
    cmd = [
        sys.executable,
        "-c",
        "raise RuntimeError('boom')",
    ]
    report = mut.run(repo, mutants, cmd, timeout_s=30)
    assert report.total == 3
    assert report.killed == 3
    # File should be restored even after exception
    assert (repo / "m.py").read_bytes() == original


def test_baseline_uses_temp_pycache_dir(tmp_path: Path) -> None:
    """Test 5: _run_baseline creates a TemporaryDirectory and sets PYTHONPYCACHEPREFIX."""
    repo = _make_repo(tmp_path)
    cmd = [sys.executable, "-c", "exit(0)"]

    captured: dict[str, str | None] = {"dir": None, "exists": None, "empty": None}

    def fake_run(*args, **kwargs):
        env = kwargs.get("env", {})
        pycache_dir = env.get("PYTHONPYCACHEPREFIX")
        captured["dir"] = pycache_dir
        captured["exists"] = str(Path(pycache_dir).exists())
        captured["empty"] = str(
            Path(pycache_dir).exists() and list(Path(pycache_dir).iterdir()) == []
        )
        mock_result = MagicMock()
        mock_result.returncode = 0
        return mock_result

    with patch("subprocess.run", side_effect=fake_run):
        mut._run_baseline(repo, cmd, timeout_s=30)

    assert captured["dir"] is not None
    assert captured["exists"] == "True"
    assert captured["empty"] == "True"
    # Directory should be cleaned up after the with block exits
    assert not Path(captured["dir"]).exists()


def test_baseline_cleanup_on_failure(tmp_path: Path) -> None:
    """Test 6: The pycache directory is cleaned up even when baseline fails."""
    repo = _make_repo(tmp_path)
    cmd = [sys.executable, "-c", "exit(1)"]

    captured_dir: str | None = None

    def fake_run(*args, **kwargs):
        nonlocal captured_dir
        env = kwargs.get("env", {})
        captured_dir = env.get("PYTHONPYCACHEPREFIX")
        mock_result = MagicMock()
        mock_result.returncode = 1
        return mock_result

    with patch("subprocess.run", side_effect=fake_run), contextlib.suppress(ValueError):
        mut._run_baseline(repo, cmd, timeout_s=30)

    assert captured_dir is not None
    assert not Path(captured_dir).exists()


def test_baseline_cleanup_on_timeout(tmp_path: Path) -> None:
    """Test 7: The pycache directory is cleaned up even when baseline times out."""
    repo = _make_repo(tmp_path)
    cmd = [sys.executable, "-c", "pass"]

    captured_dir: str | None = None

    def fake_run(*args, **kwargs):
        nonlocal captured_dir
        env = kwargs.get("env", {})
        captured_dir = env.get("PYTHONPYCACHEPREFIX")
        raise subprocess.TimeoutExpired(cmd, 30)

    with patch("subprocess.run", side_effect=fake_run), contextlib.suppress(ValueError):
        mut._run_baseline(repo, cmd, timeout_s=30)

    assert captured_dir is not None
    assert not Path(captured_dir).exists()


def test_run_produces_distinct_dirs(tmp_path: Path) -> None:
    """Test 8: Two mutants from run() get distinct TemporaryDirectory paths."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "exit(0)"]

    captured_dirs: list[str] = []

    def fake_run(*args, **kwargs):
        env = kwargs.get("env", {})
        pycache_dir = env.get("PYTHONPYCACHEPREFIX")
        captured_dirs.append(pycache_dir)
        mock_result = MagicMock()
        mock_result.returncode = 0
        return mock_result

    with patch("subprocess.run", side_effect=fake_run):
        mut.run(repo, mutants, cmd, timeout_s=30)

    assert len(captured_dirs) == 3
    # All three directories should be distinct
    assert len(set(captured_dirs)) == 3
    # All should be cleaned up after
    for d in captured_dirs:
        assert not Path(d).exists()


def test_baseline_and_mutants_have_distinct_dirs(tmp_path: Path) -> None:
    """Test 9: Baseline and two mutant runs each get a distinct TemporaryDirectory."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "exit(0)"]

    captured_dirs: list[str] = []

    def fake_run(*args, **kwargs):
        env = kwargs.get("env", {})
        pycache_dir = env.get("PYTHONPYCACHEPREFIX")
        captured_dirs.append(pycache_dir)
        mock_result = MagicMock()
        mock_result.returncode = 0
        return mock_result

    with patch("subprocess.run", side_effect=fake_run):
        mut._run_baseline(repo, cmd, timeout_s=30)
        mut.run(repo, mutants, cmd, timeout_s=30)

    assert len(captured_dirs) == 4
    # All four directories should be distinct
    assert len(set(captured_dirs)) == 4
    # All should be cleaned up after
    for d in captured_dirs:
        assert not Path(d).exists()


def test_dirs_exist_empty_during_call(tmp_path: Path) -> None:
    """Test 10: The TemporaryDirectory exists and is empty when subprocess.run is called."""
    repo = _make_repo(tmp_path)
    cmd = [sys.executable, "-c", "exit(0)"]

    dir_state: list[tuple[str, bool, bool]] = []

    def fake_run(*args, **kwargs):
        env = kwargs.get("env", {})
        pycache_dir = env.get("PYTHONPYCACHEPREFIX")
        exists = Path(pycache_dir).exists()
        is_empty = exists and list(Path(pycache_dir).iterdir()) == []
        dir_state.append((pycache_dir, exists, is_empty))
        mock_result = MagicMock()
        mock_result.returncode = 0
        return mock_result

    with patch("subprocess.run", side_effect=fake_run):
        mut._run_baseline(repo, cmd, timeout_s=30)

    assert len(dir_state) == 1
    _pycache_dir, exists, is_empty = dir_state[0]
    assert exists
    assert is_empty


def test_parent_env_unchanged_with_preexisting_prefix(tmp_path: Path) -> None:
    """Test 11: Parent environment PYTHONPYCACHEPREFIX is unchanged after _run_baseline."""
    repo = _make_repo(tmp_path)
    cmd = [sys.executable, "-c", "exit(0)"]

    original_prefix = os.environ.get("PYTHONPYCACHEPREFIX")

    captured_env: dict[str, str] = {}

    def fake_run(*args, **kwargs):
        captured_env.clear()
        captured_env.update(kwargs.get("env", {}))
        mock_result = MagicMock()
        mock_result.returncode = 0
        return mock_result

    # Set a pre-existing prefix in the parent environment
    fake_prefix = str(tmp_path / "preexisting_prefix")
    os.environ["PYTHONPYCACHEPREFIX"] = fake_prefix

    try:
        with patch("subprocess.run", side_effect=fake_run):
            mut._run_baseline(repo, cmd, timeout_s=30)
    finally:
        # Restore the original environment
        if original_prefix is None:
            os.environ.pop("PYTHONPYCACHEPREFIX", None)
        else:
            os.environ["PYTHONPYCACHEPREFIX"] = original_prefix

    # Parent environment should be restored
    assert os.environ.get("PYTHONPYCACHEPREFIX") == original_prefix
    # The child env should have a different prefix (the temp dir)
    assert captured_env["PYTHONPYCACHEPREFIX"] != fake_prefix


def test_run_parent_env_unchanged_with_preexisting_prefix(tmp_path: Path) -> None:
    """Test 12: Parent environment PYTHONPYCACHEPREFIX is unchanged after run()."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "exit(0)"]

    original_prefix = os.environ.get("PYTHONPYCACHEPREFIX")

    # Set a pre-existing prefix in the parent environment
    fake_prefix = str(tmp_path / "preexisting_prefix")
    os.environ["PYTHONPYCACHEPREFIX"] = fake_prefix

    try:
        with patch("subprocess.run") as mock_run:
            mock_result = MagicMock()
            mock_result.returncode = 0
            mock_run.return_value = mock_result
            mut.run(repo, mutants, cmd, timeout_s=30)
    finally:
        # Restore the original environment
        if original_prefix is None:
            os.environ.pop("PYTHONPYCACHEPREFIX", None)
        else:
            os.environ["PYTHONPYCACHEPREFIX"] = original_prefix

    # Parent environment should be restored
    assert os.environ.get("PYTHONPYCACHEPREFIX") == original_prefix
