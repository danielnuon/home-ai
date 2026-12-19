"""Tests for load_ledger and save_ledger in integrator.py."""

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "integrator.py"
_LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_LOCAL_CODER))

_SPEC = importlib.util.spec_from_file_location("integrator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ig = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ig
_SPEC.loader.exec_module(ig)


def test_missing_file_returns_empty_ledger(tmp_path: Path) -> None:
    """A missing file gives {"version": 1, "merges": [], "seeded": [], "prs": {}}."""
    ledger = ig.load_ledger(str(tmp_path / "nonexistent.json"))
    assert ledger == {
        "version": 1,
        "merges": [],
        "seeded": [],
        "prs": {},
    }


def test_save_load_roundtrip(tmp_path: Path) -> None:
    """Save then load round-trips a ledger with one merge, two seeded results and one PR."""
    ledger = {
        "version": 1,
        "merges": [
            {
                "task_id": "task-1",
                "branch": "feature-1",
                "sha": "abc123",
                "date": "2025-01-15",
                "reason": "approved",
            }
        ],
        "seeded": [True, False],
        "prs": {"task-1": 42},
    }
    path = str(tmp_path / "ledger.json")
    ig.save_ledger(path, ledger)
    loaded = ig.load_ledger(path)
    assert loaded == ledger


def test_json_list_raises_valueerror(tmp_path: Path) -> None:
    """A file holding a JSON list raises ValueError."""
    path = str(tmp_path / "list.json")
    with open(path, "w") as f:
        json.dump([1, 2, 3], f)
    with pytest.raises(ValueError, match="not a JSON object"):
        ig.load_ledger(path)


def test_json_null_raises_valueerror(tmp_path: Path) -> None:
    """A file holding JSON null raises ValueError."""
    path = str(tmp_path / "null.json")
    with open(path, "w") as f:
        json.dump(None, f)
    with pytest.raises(ValueError, match="not a JSON object"):
        ig.load_ledger(path)


def test_json_boolean_raises_valueerror(tmp_path: Path) -> None:
    """A file holding a JSON boolean raises ValueError."""
    path = str(tmp_path / "bool.json")
    with open(path, "w") as f:
        json.dump(True, f)
    with pytest.raises(ValueError, match="not a JSON object"):
        ig.load_ledger(path)


def test_json_number_raises_valueerror(tmp_path: Path) -> None:
    """A file holding a JSON number raises ValueError."""
    path = str(tmp_path / "number.json")
    with open(path, "w") as f:
        json.dump(42, f)
    with pytest.raises(ValueError, match="not a JSON object"):
        ig.load_ledger(path)


def test_json_string_raises_valueerror(tmp_path: Path) -> None:
    """A file holding a JSON string raises ValueError."""
    path = str(tmp_path / "string.json")
    with open(path, "w") as f:
        json.dump("hello", f)
    with pytest.raises(ValueError, match="not a JSON object"):
        ig.load_ledger(path)


def test_wrong_version_raises_valueerror(tmp_path: Path) -> None:
    """{"version": 2, ...} raises ValueError."""
    path = str(tmp_path / "v2.json")
    with open(path, "w") as f:
        json.dump({"version": 2, "merges": [], "seeded": [], "prs": {}}, f)
    with pytest.raises(ValueError, match="version"):
        ig.load_ledger(path)


def test_save_no_temp_file(tmp_path: Path) -> None:
    """save_ledger leaves no temp file behind in the folder."""
    path = str(tmp_path / "ledger.json")
    ig.save_ledger(path, {"version": 1, "merges": [], "seeded": [], "prs": {}})
    files = os.listdir(tmp_path)
    assert files == ["ledger.json"]


def test_save_file_ends_with_newline(tmp_path: Path) -> None:
    """The file ends with a newline."""
    path = str(tmp_path / "ledger.json")
    ig.save_ledger(path, {"version": 1, "merges": [], "seeded": [], "prs": {}})
    with open(path, "rb") as f:
        content = f.read()
    assert content.endswith(b"\n")


def test_save_overwrites_existing(tmp_path: Path) -> None:
    """Saving over an existing file replaces it (the old content is gone)."""
    path = str(tmp_path / "ledger.json")
    old_ledger = {"version": 1, "merges": [], "seeded": [], "prs": {}}
    ig.save_ledger(path, old_ledger)
    new_ledger = {
        "version": 1,
        "merges": [
            {
                "task_id": "x",
                "branch": "b",
                "sha": "s",
                "date": "2025-01-01",
                "reason": "ok",
            }
        ],
        "seeded": [True],
        "prs": {"x": 1},
    }
    ig.save_ledger(path, new_ledger)
    loaded = ig.load_ledger(path)
    assert loaded == new_ledger
    # Verify old content is gone
    assert loaded["merges"] == new_ledger["merges"]
    assert loaded["seeded"] == new_ledger["seeded"]
    assert loaded["prs"] == new_ledger["prs"]


@pytest.mark.parametrize(
    "change",
    [
        {"version": True},
        {"version": 1.0},
        {"merges": None},
        {"merges": [None]},
        {"seeded": [1]},
        {"seeded": "bad"},
        {"prs": []},
        {"prs": {"id": False}},
        {"prs": {"id": 0}},
    ],
)
def test_invalid_fields_stop_the_pass(tmp_path: Path, change: dict) -> None:
    """A malformed ledger cannot reset or silently reinterpret the brake."""
    file = tmp_path / "ledger.json"
    data = {"version": 1, "merges": [], "seeded": [], "prs": {}} | change
    file.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        ig.load_ledger(str(file))


def test_dangling_link_is_not_a_new_ledger(tmp_path: Path) -> None:
    """An old link with a missing target cannot reset history."""
    file = tmp_path / "ledger.json"
    file.symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError):
        ig.load_ledger(str(file))


def test_failed_replace_cleans_up_and_preserves_old_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Abort after writing the temp file and check that the old one survives."""
    file = tmp_path / "ledger.json"
    file.write_bytes(b"old")

    def fail(source: Path, target: Path) -> None:
        assert source.parent == target.parent == tmp_path
        assert source != target and target == file
        assert json.loads(source.read_bytes()) == {"updated": True}
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="replace failed"):
        ig.save_ledger(str(file), {"updated": True})
    assert file.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [file]


def test_nan_cannot_leave_a_partial_ledger(tmp_path: Path) -> None:
    """Serialization errors should not write invalid JSON or leave temporary files."""
    path = tmp_path / "ledger.json"
    with pytest.raises(ValueError):
        ig.save_ledger(str(path), {"value": float("nan")})
    assert list(tmp_path.iterdir()) == []
