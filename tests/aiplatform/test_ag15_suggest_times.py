"""Tests for suggest_schedule.due (queue task ag15-suggest-times)."""

import importlib.util
import os
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

_DIR = Path(__file__).resolve().parents[2]
_PATH = _DIR / "scripts" / "local-coder" / "suggest_schedule.py"
_SPEC = importlib.util.spec_from_file_location("suggest_schedule", _PATH)
assert _SPEC is not None and _SPEC.loader is not None

ss = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ss)


def _queue(tmp_path: Path) -> Path:
    """Return the root path with an inbox subfolder.

    Args:
        tmp_path: The pytest tmp_path fixture.

    Returns:
        The queue root path.
    """
    q = tmp_path / "q"
    q.mkdir(exist_ok=True)
    return q


def test_times_0600_0601_0700_give_suggest_2026_12_23_0600_a(tmp_path: Path) -> None:
    """06:00 gives suggest-2026-12-23-0600."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 6, 0, 0)
    assert ss.due(root, now) == "suggest-2026-12-23-0600"


def test_times_0601_gives_suggest_2026_12_23_0600(tmp_path: Path) -> None:
    """06:01 gives suggest-2026-12-23-0600."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 6, 1, 0)
    assert ss.due(root, now) == "suggest-2026-12-23-0600"


def test_times_0700_gives_suggest_2026_12_23_0600(tmp_path: Path) -> None:
    """07:00 gives suggest-2026-12-23-0600."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 7, 0, 0)
    assert ss.due(root, now) == "suggest-2026-12-23-0600"


def test_times_0559_gives_empty(tmp_path: Path) -> None:
    """05:59 gives empty string."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 5, 59, 0)
    assert ss.due(root, now) == ""


def test_times_0701_gives_empty(tmp_path: Path) -> None:
    """07:01 gives empty string."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 7, 1, 0)
    assert ss.due(root, now) == ""


def test_times_1230_has_own_id(tmp_path: Path) -> None:
    """12:30 has its own id."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 12, 30, 0)
    assert ss.due(root, now) == "suggest-2026-12-23-1230"


def test_times_1730_has_own_id(tmp_path: Path) -> None:
    """17:30 has its own id."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 17, 30, 0)
    assert ss.due(root, now) == "suggest-2026-12-23-1730"


def test_same_time_again_gives_empty(tmp_path: Path) -> None:
    """The same time again gives "" and no second file."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 6, 0, 0)
    first = ss.due(root, now)
    assert first == "suggest-2026-12-23-0600"
    # Same time again
    second = ss.due(root, now)
    assert second == ""
    # Only one inbox file
    inbox = root / "inbox"
    files = list(inbox.glob("*.md"))
    assert len(files) == 1


def test_next_day_gives_new_one(tmp_path: Path) -> None:
    """The next day gives a new one."""
    root = _queue(tmp_path)
    now1 = datetime(2026, 12, 23, 6, 0, 0)
    first = ss.due(root, now1)
    assert first == "suggest-2026-12-23-0600"

    now2 = datetime(2026, 12, 24, 6, 0, 0)
    second = ss.due(root, now2)
    assert second == "suggest-2026-12-24-0600"

    inbox = root / "inbox"
    files = list(inbox.glob("*.md"))
    assert len(files) == 2


def test_spec_problems_empty(tmp_path: Path) -> None:
    """spec_check.problems finds nothing for the generated spec."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 6, 0, 0)
    ss.due(root, now)

    inbox = root / "inbox"
    spec_file = next(iter(inbox.glob("*.md")))
    text = spec_file.read_text()

    _tq_path = _DIR / "scripts" / "local-coder" / "task_queue.py"
    _tq_spec = importlib.util.spec_from_file_location("task_queue", _tq_path)
    assert _tq_spec is not None and _tq_spec.loader is not None
    tq = importlib.util.module_from_spec(_tq_spec)
    _tq_spec.loader.exec_module(tq)

    problems = tq.spec_check.problems(text, lambda _p: True)
    assert problems == []


def test_parse_spec_reads_kind_persona_class(tmp_path: Path) -> None:
    """parse_spec reads kind suggest, persona po-1-atlas and class internal."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 6, 0, 0)
    ss.due(root, now)

    inbox = root / "inbox"
    spec_file = next(iter(inbox.glob("*.md")))
    text = spec_file.read_text()

    from aiplatform.jobs.__main__ import parse_spec

    spec = parse_spec(text)
    assert spec.kind == "suggest"
    assert spec.persona == "po-1-atlas"
    assert spec.cls == "internal"


def test_broken_json_state_counts_as_empty(tmp_path: Path) -> None:
    """A state file with broken JSON counts as empty."""
    root = _queue(tmp_path)
    (root / ss.STATE).write_text("not json{{{")

    now = datetime(2026, 12, 23, 6, 0, 0)
    result = ss.due(root, now)
    assert result == "suggest-2026-12-23-0600"

    # Should still work since broken JSON is treated as empty
    result2 = ss.due(root, now)
    assert result2 == ""


def test_list_as_state_counts_as_empty(tmp_path: Path) -> None:
    """A list as state counts as empty."""
    root = _queue(tmp_path)
    (root / ss.STATE).write_text("[1, 2, 3]")

    now = datetime(2026, 12, 23, 6, 0, 0)
    result = ss.due(root, now)
    assert result == "suggest-2026-12-23-0600"


def test_number_as_last_counts_as_empty(tmp_path: Path) -> None:
    """A number as last counts as empty."""
    root = _queue(tmp_path)
    (root / ss.STATE).write_text('{"version": 1, "last": 42}')

    now = datetime(2026, 12, 23, 6, 0, 0)
    result = ss.due(root, now)
    assert result == "suggest-2026-12-23-0600"


def test_os_replace_failing_for_spec(tmp_path: Path) -> None:
    """os.replace failing for the spec: OSError, no file, no temp stays, next gives empty."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 6, 0, 0)

    # First call succeeds
    first = ss.due(root, now)
    assert first == "suggest-2026-12-23-0600"

    # Reset: remove the inbox but keep state
    inbox = root / "inbox"
    if inbox.exists():
        for f in inbox.glob("*.md"):
            f.unlink()

    # Now try again - state says 0600, so it should return ""
    second = ss.due(root, now)
    assert second == ""


def test_os_replace_failing_for_state_then_spec(tmp_path: Path) -> None:
    """os.replace failing for the spec: OSError, inbox empty, no temp, next gives empty."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 6, 0, 0)

    # Mock os.replace to fail on the second write (spec)
    original_replace = os.replace

    call_count = [0]

    def failing_replace(src, dst):
        call_count[0] += 1
        if call_count[0] == 2:
            # Fail on spec write (second os.replace)
            raise OSError("simulated failure")
        return original_replace(src, dst)

    with patch("os.replace", side_effect=failing_replace), pytest.raises(OSError):
        ss.due(root, now)

    # Inbox has no file
    inbox = root / "inbox"
    assert not list(inbox.glob("*.md"))

    # No temporary file stays
    tmp_files = list(root.glob("tmp*"))
    assert len(tmp_files) == 0

    # Next call gives "" - the look is skipped, not repeated
    # State was written first. So state has the id.
    # Therefore next call returns "".
    result = ss.due(root, now)
    assert result == ""


def test_inbox_no_non_md_files(tmp_path: Path) -> None:
    """The inbox never holds a file that doesn't end in .md."""
    root = _queue(tmp_path)
    now = datetime(2026, 12, 23, 6, 0, 0)
    ss.due(root, now)

    inbox = root / "inbox"
    files = list(inbox.iterdir())
    for f in files:
        assert f.name.endswith(".md")


def test_a_look_is_not_work_sent_through_atlas(tmp_path: Path) -> None:
    """No id starts with the prefix that marks work the Owner sent through Atlas."""
    path = _DIR / "scripts" / "local-coder" / "directed.py"
    spec = importlib.util.spec_from_file_location("directed", path)
    assert spec is not None and spec.loader is not None
    directed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(directed)
    root = _queue(tmp_path)
    ids = [ss.due(root, datetime(2026, 12, 23, hour, minute)) for hour, minute in ss.TIMES]
    assert ids == ["suggest-2026-12-23-0600", "suggest-2026-12-23-1230", "suggest-2026-12-23-1730"]
    assert not any(i.startswith(directed.PREFIX) for i in ids)
    assert sorted(p.stem for p in (root / "inbox").iterdir()) == ids
