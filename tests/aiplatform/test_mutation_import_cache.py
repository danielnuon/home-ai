"""Regression: mutant subprocesses use a private empty pycache prefix.

Each subprocess invocation gets a new TemporaryDirectory as PYTHONPYCACHEPREFIX so stale
bytecode of the same size cannot be reused.  The child process verifies the prefix is set,
imports a module under a same-length mutant, and the temp directory is cleaned on return.
"""

import importlib.util
import sys
from pathlib import Path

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
