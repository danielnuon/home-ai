"""Guard linear work per file trial: each file is validated at most 4 times."""

import importlib.util
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


def _make_repo(tmp_path: Path) -> Path:
    """Create a repo with 8 files, each containing a simple function."""
    for i in range(8):
        f = tmp_path / f"file{i}.py"
        f.write_text("def f(a):\n    return a + 1\n")
    return tmp_path


def test_visit_bound(tmp_path: Path) -> None:
    """8 files, 1 mutant each: 3-4 visits per path, 8 child calls, 8 survivors."""
    repo = _make_repo(tmp_path)
    mutants: list = []
    for i in range(8):
        source = (repo / f"file{i}.py").read_text()
        m = next(iter(mut.mutants(f"file{i}.py", source, {2})))
        mutants.append(m)

    cmd = [sys.executable, "-c", "pass"]

    call_count = 0

    def fake_run(*args: object, **kwargs: object) -> object:
        nonlocal call_count
        call_count += 1
        return type("Result", (), {"returncode": 0})()

    with (
        patch("subprocess.run", fake_run),
        patch.object(
            mut, "_validate_source_path", wraps=mut._validate_source_path
        ) as mock_validate,
    ):
        report = mut.run(repo, mutants, cmd, timeout_s=30)

    assert call_count == 8
    assert report.total == 8
    assert report.killed == 0
    assert len(report.survived) == 8

    for i in range(8):
        f = repo / f"file{i}.py"
        assert f.read_text() == "def f(a):\n    return a + 1\n"

    # Each file is validated: once in preflight, twice in _run_one (before write, after restore)
    # That's 3 visits per file.
    assert mock_validate.call_count == 24  # 8 files * 3 visits

    # Group calls by rel_path argument to verify per-file bounds
    paths_seen = [call.args[1] for call in mock_validate.call_args_list]
    counts = Counter(paths_seen)
    for i in range(8):
        rel = f"file{i}.py"
        count = counts.get(rel, 0)
        assert 3 <= count <= 4, f"{rel} had {count} visits"
