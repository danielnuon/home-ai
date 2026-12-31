"""Determine which work items are replays and where they start."""

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import work_plan

PREFIX = "replay-"
FILE = "replay.json"
MAX_CHARS = 1000
UNUSABLE = "refs/replay/unusable"

_HEX40 = re.compile(r"^[0-9a-f]{40}$")


def is_replay(item: object) -> bool:
    """Return True only for a string that starts with PREFIX."""
    if not isinstance(item, str):
        return False
    return item.startswith(PREFIX)


def start_ref(root: Path, task: Mapping[str, Any]) -> str:
    """Return the start reference for a replay work item, or 'origin/main'."""
    item = task.get("work_item")
    if not is_replay(item):
        return "origin/main"
    try:
        assert isinstance(item, str)
        work_dir = root / "work" / item
        if work_dir.is_symlink():
            raise OSError("folder is a symlink")
        replay_file = work_dir / FILE
        if not replay_file.exists():
            raise OSError("file missing")
        if replay_file.is_symlink():
            raise OSError("file is a symlink")
        data = replay_file.read_bytes()
        if len(data) > MAX_CHARS:
            raise OSError("file too large")
        text = data.decode("utf-8")
        obj = work_plan.read_object(text, ("version", "base"))
        base = obj["base"]
        if not isinstance(base, str) or not _HEX40.fullmatch(base):
            raise ValueError("bad base")
        return base
    except (OSError, ValueError):
        return UNUSABLE
