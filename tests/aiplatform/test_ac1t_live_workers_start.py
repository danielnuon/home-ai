"""The queue's start-up passes the live worker count on, unless a number was given (ac1t)."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue_ac1t", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def start(root: Path, *extra: str) -> tuple[int, Any]:
    """Run ``main`` with the supervisor replaced; the count it got and its live reader."""
    seen: list[tuple[int, Any]] = []

    def supervise(_q: Any, workers: int, _runner: Any, **hooks: Any) -> None:
        seen.append((workers, hooks["count"]))

    queue = SimpleNamespace(root=root, log=lambda _text: None)
    with (
        patch.object(tq, "take_lock", return_value=SimpleNamespace(close=lambda: None)),
        patch.object(tq, "supervise", supervise),
        patch.object(tq, "run_export", SimpleNamespace(prune=lambda _folder: None)),
        patch.object(tq, "Queue", lambda _root, _export, _outbox: queue),
        patch.object(sys, "argv", ["task_queue.py", "run", "--root", str(root), *extra]),
    ):
        tq.main()
    assert len(seen) == 1
    return seen[0]


def test_the_setting_is_read_again(tmp_path: Path) -> None:
    """Without --workers the supervisor gets a reader that sees a later change."""
    (tmp_path / "workers").write_text("4\n")
    workers, count = start(tmp_path)
    assert workers == 4
    assert count() == 4
    (tmp_path / "workers").write_text("5\n")
    assert count() == 5


def test_a_given_number_stays(tmp_path: Path) -> None:
    """With --workers the setting is not read."""
    (tmp_path / "workers").write_text("4\n")
    assert start(tmp_path, "--workers", "3") == (3, None)
