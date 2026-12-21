"""Regression tests proving a test cannot redirect a later mutation or restoration to a link."""

import importlib.util
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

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


def _build_mutants(repo: Path) -> list[Any]:
    """Build mutants for m.py in the given repo."""
    source = (repo / "m.py").read_text()
    lines = {2}
    return list(mut.mutants("m.py", source, lines))


def test_symlink_restoration_refused(tmp_path: Path) -> None:
    """Case 1: fake subprocess.run replaces m.py with a symlink; run refuses restoration."""
    repo = _make_repo(tmp_path)
    mutants = _build_mutants(repo)
    cmd = [sys.executable, "-c", "pass"]

    sentinel = tmp_path / "sentinel.txt"
    sentinel.write_bytes(b"SENTINEL")

    def fake_run(*args: object, **kwargs: object) -> object:
        (repo / "m.py").unlink()
        (repo / "m.py").symlink_to(sentinel)
        return type("Result", (), {"returncode": 0})()

    with patch("subprocess.run", fake_run), pytest.raises(ValueError, match="symlink"):
        mut.run(repo, [mutants[0]], cmd, timeout_s=30)

    assert sentinel.read_bytes() == b"SENTINEL"


def test_symlink_preflight_refused(tmp_path: Path) -> None:
    """Case 2: n.py becomes a symlink during preflight; run refuses before second subprocess."""
    repo = tmp_path
    m = repo / "m.py"
    n = repo / "n.py"
    m.write_text("def f(a):\n    return a + 1\n")
    n.write_text("def g(b):\n    return b + 2\n")

    sentinel = tmp_path / "sentinel.txt"
    sentinel.write_bytes(b"SENTINEL")

    source_m = m.read_text()
    source_n = n.read_text()
    mutants_m = mut.mutants("m.py", source_m, {2})
    mutants_n = mut.mutants("n.py", source_n, {2})
    mutants = [mutants_m[0], mutants_n[0]]
    cmd = [sys.executable, "-c", "pass"]

    call_count = 0

    def fake_run(*args: object, **kwargs: object) -> object:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            n.unlink()
            n.symlink_to(sentinel)
        return type("Result", (), {"returncode": 0})()

    with patch("subprocess.run", fake_run), pytest.raises(ValueError, match="symlink"):
        mut.run(repo, mutants, cmd, timeout_s=30)

    assert m.read_bytes() == source_m.encode()
    assert sentinel.read_bytes() == b"SENTINEL"
    assert call_count == 1
