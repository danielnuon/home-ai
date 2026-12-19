"""Tests for the validator main function (task vl3-main)."""

import importlib.util
import json
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "validator.py"
_SPEC = importlib.util.spec_from_file_location("validator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
vl = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = vl
_SPEC.loader.exec_module(vl)


def _load_module(tmp_path: Path, commit: str | None, build_export: str | None) -> None:
    """Monkeypatch COMMIT_FILE and BUILD_EXPORT to files under tmp_path."""
    if commit is not None:
        commit_file = tmp_path / "COMMIT"
        commit_file.write_text(commit)
        vl.COMMIT_FILE = str(commit_file)
    else:
        # Make COMMIT_FILE point to a nonexistent path
        vl.COMMIT_FILE = str(tmp_path / "nonexistent_commit")

    if build_export is not None:
        export_file = tmp_path / "build.json"
        export_file.write_text(build_export)
        vl.BUILD_EXPORT = str(export_file)
    else:
        vl.BUILD_EXPORT = str(tmp_path / "nonexistent_build")


def _run_main(tmp_path: Path, main_sha: str, pages: list[str] | None = None) -> int:
    """Run main with the given parameters and return the exit code."""
    queue_dir = tmp_path / "queue"
    queue_dir.mkdir(exist_ok=True)
    argv = ["--queue", str(queue_dir), "--main-sha", main_sha]
    if pages:
        argv.extend(["--pages", *pages])
    return vl.main(argv)


# Test 1: Good install: exit 0, validation.json has ok true and failures [], no heal/ files.
def test_good_install(tmp_path: Path) -> None:
    """Good install: exit 0, validation.json has ok true and failures [], no heal/ files."""
    _load_module(
        tmp_path,
        commit="abc123def456",
        build_export=json.dumps(
            {
                "areas": [{"path": "page1", "status": "built"}],
            }
        ),
    )
    exit_code = _run_main(tmp_path, main_sha="abc123def456", pages=["page1"])
    assert exit_code == 0

    validation = json.loads((tmp_path / "queue" / "validation.json").read_text())
    assert validation["ok"] is True
    assert validation["failures"] == []

    heal_dir = tmp_path / "queue" / "heal"
    assert not heal_dir.exists()


# Test 2: Behind main and one not-built page: exit 1, two files in <queue>/heal/,
# each valid evidence JSON; validation.json lists both lines.
def test_behind_main_and_not_built(tmp_path: Path) -> None:
    """Behind main and one not-built page: exit 1, two heal files, validation lists both."""
    _load_module(
        tmp_path,
        commit="oldcommit123",
        build_export=json.dumps(
            {
                "areas": [{"path": "page1", "status": "built"}],
            }
        ),
    )
    exit_code = _run_main(tmp_path, main_sha="abc123def456", pages=["page1", "page2"])
    assert exit_code == 1

    validation = json.loads((tmp_path / "queue" / "validation.json").read_text())
    assert validation["ok"] is False
    assert len(validation["failures"]) == 2

    heal_dir = tmp_path / "queue" / "heal"
    assert heal_dir.exists()
    heal_files = list(heal_dir.glob("*.json"))
    assert len(heal_files) == 2
    for hf in heal_files:
        data = json.loads(hf.read_text())
        assert "signature" in data
        assert "check" in data


# Test 3: Missing COMMIT file: the failure "installed commit unknown".
def test_missing_commit(tmp_path: Path) -> None:
    """Missing COMMIT file: the failure 'installed commit unknown'."""
    _load_module(
        tmp_path,
        commit=None,
        build_export=json.dumps(
            {
                "areas": [{"path": "page1", "status": "built"}],
            }
        ),
    )
    exit_code = _run_main(tmp_path, main_sha="abc123def456", pages=["page1"])
    assert exit_code == 1

    validation = json.loads((tmp_path / "queue" / "validation.json").read_text())
    assert "installed commit unknown" in validation["failures"]


# Test 4: Missing build export: every page is "... is not in Brain".
def test_missing_build_export(tmp_path: Path) -> None:
    """Missing build export: every page is '... is not in Brain'."""
    _load_module(tmp_path, commit="abc123def456", build_export=None)
    exit_code = _run_main(tmp_path, main_sha="abc123def456", pages=["page1", "page2"])
    assert exit_code == 1

    validation = json.loads((tmp_path / "queue" / "validation.json").read_text())
    assert len(validation["failures"]) == 2
    for f in validation["failures"]:
        assert "is not in Brain" in f


# Test 5: Running twice with the same failures leaves the same two heal files
# (overwritten, not duplicated).
def test_running_twice(tmp_path: Path) -> None:
    """Running twice with the same failures leaves the same two heal files."""
    _load_module(
        tmp_path,
        commit="oldcommit123",
        build_export=json.dumps(
            {
                "areas": [{"path": "page1", "status": "built"}],
            }
        ),
    )
    _run_main(tmp_path, main_sha="abc123def456", pages=["page1", "page2"])

    heal_dir = tmp_path / "queue" / "heal"
    first_run_files = set(f.name for f in heal_dir.glob("*.json"))
    assert len(first_run_files) == 2

    # Run again with the same parameters
    _run_main(tmp_path, main_sha="abc123def456", pages=["page1", "page2"])

    second_run_files = set(f.name for f in heal_dir.glob("*.json"))
    assert second_run_files == first_run_files
    assert len(second_run_files) == 2
