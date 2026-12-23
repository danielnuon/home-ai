"""Tests that Timeline.step passes tokens_per_second to step_line."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_DIR))


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, _DIR / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tl = _load("timeline")


def test_step_with_speed_writes_value(tmp_path: Path) -> None:
    """Step with tokens_per_second=41.5 writes 41.5 to disk."""
    path = tmp_path / "timeline.jsonl"
    timeline = tl.Timeline(path)
    timeline.step(
        step=1,
        reason="test",
        actions=[],
        outputs=[],
        tokens_per_second=41.5,
    )
    lines = tl.read(path)
    assert len(lines) == 1
    assert lines[0]["tokens_per_second"] == 41.5


def test_step_without_speed_has_no_key(tmp_path: Path) -> None:
    """Step without a speed has no tokens_per_second key on disk."""
    path = tmp_path / "timeline.jsonl"
    timeline = tl.Timeline(path)
    timeline.step(
        step=1,
        reason="test",
        actions=[],
        outputs=[],
    )
    lines = tl.read(path)
    assert len(lines) == 1
    assert "tokens_per_second" not in lines[0]
