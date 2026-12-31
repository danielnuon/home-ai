"""Refuse a symlinked repository root for planner maps."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts" / "local-coder"))

import pytest
from repo_map import repo_map


def test_symlinked_root_raises(tmp_path: Path) -> None:
    """Create a real root with src/module.py, then require ValueError from a symlinked root."""
    root = tmp_path / "root"
    root.mkdir()
    src = root / "src"
    src.mkdir()
    (src / "module.py").write_text("def hello():\n    pass\n")
    assert "hello" in repo_map(root, ["src"])
    alias = tmp_path / "alias"
    os.symlink(root, alias)
    with pytest.raises(ValueError):
        repo_map(alias, ["src"])
